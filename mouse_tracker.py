"""mouse_tracker.py — Automatic Mouse Click Tracker & Tier-0 Learned Touch Cache.

Automatically tracks BOTH:
  1. Verified AI clicks (from click_text / click_website_result / smart_click / click_element)
  2. Passive user left-clicks across Windows apps (lightweight Win32 GetAsyncKeyState watcher)

For every tracked click, records window-relative coordinates `(rel_x, rel_y)` plus physical
`(px_x, px_y)` and auto-identifies the control label via Windows UIA `ControlFromPoint` or
the cached 1080p OCR index.

Persists a clean, human-readable Markdown skill map directly to `MOUSE_TRACKING.md` so:
  - Tier-0 Fast-Touch can re-hit known app buttons in **< 2 ms** (even after window resize/move!)
  - Users and open-source contributors can inspect, edit, or share click maps as plain Markdown!
"""

from __future__ import annotations

import ctypes
import datetime
from dataclasses import dataclass
from difflib import SequenceMatcher
import logging
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import mouse

log = logging.getLogger("VayuTouch.tracker")

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

if IS_WIN:
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    VK_LBUTTON = 0x01
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

# Skip recording password/private fields or empty junk labels
_SENSITIVE_HINTS = ("password", "passcode", "pin", "otp", "secret", "cvv", "card number", "api key")


@dataclass
class TrackedClick:
    app: str
    label: str
    rel_x: float
    rel_y: float
    px_x: int
    px_y: int
    hits: int
    source: str
    updated: str


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\u0d00-\u0d7f]+", " ", (s or "").lower()).strip()


def _clean_label(raw: str) -> str:
    s = re.sub(r"[\r\n\t|]+", " ", (raw or "")).strip()
    # Strip leading "[ButtonControl] " or "Button: " prefixes if present
    s = re.sub(r"^(?:\[?[A-Za-z]+Control\]?:?\s*|Button:\s*|Text:\s*)", "", s).strip()
    if len(s) > 48:
        s = s[:48].strip()
    return s


def get_foreground_app_and_rect() -> tuple[str, tuple[int, int, int, int]]:
    """Returns (app_name_lower, (left, top, right, bottom)) across Windows, macOS, and Ubuntu."""
    if not IS_WIN:
        if IS_MAC:
            try:
                r = subprocess.run(
                    ["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'],
                    capture_output=True, text=True, timeout=1.2,
                )
                app = (r.stdout.strip() or "macos").lower()
            except Exception:
                app = "macos"
            return app, (0, 0, 1920, 1080)
        try:
            r = subprocess.run(["xdotool", "getactivewindow", "getwindowclassname"], capture_output=True, text=True, timeout=1.2)
            app = (r.stdout.strip() or "linux").lower()
        except Exception:
            app = "linux"
        return app, (0, 0, 1920, 1080)

    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return "desktop", (0, 0, 1920, 1080)

    rect = _RECT()
    if _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        box = (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    else:
        box = (0, 0, 1920, 1080)

    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    app = "windows"
    if pid.value:
        hproc = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if hproc:
            try:
                buf = ctypes.create_unicode_buffer(512)
                size = wintypes.DWORD(512)
                if _kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                    app = Path(buf.value).name.lower()
            except Exception:
                pass
            finally:
                _kernel32.CloseHandle(hproc)
    return app, box


def _to_rel(px: int, py: int, box: tuple[int, int, int, int]) -> tuple[float, float]:
    l, t, r, b = box
    w = max(1, r - l)
    h = max(1, b - t)
    rx = max(0.0, min(1.0, (px - l) / w))
    ry = max(0.0, min(1.0, (py - t) / h))
    return round(rx, 4), round(ry, 4)


class MouseTracker:
    """Thread-safe automatic mouse click tracker + Tier-0 fast-touch lookup + MOUSE_TRACKING.md writer."""

    def __init__(self, md_path: Path, vision=None, ocr=None):
        self.md_path = Path(md_path)
        self.vision = vision
        self.ocr = ocr
        self._lock = threading.Lock()
        self._entries: dict[tuple[str, str], TrackedClick] = {}
        self._stop = threading.Event()
        self._watcher_thread: threading.Thread | None = None
        self._dirty = False
        self._last_flush = 0.0
        self._load_markdown()
        # Ensure MOUSE_TRACKING.md exists immediately on startup
        self._write_markdown()

    def start_passive_tracking(self) -> None:
        """Starts lightweight background mouse click watcher (30ms poll, zero hook freeze risk)."""
        if self._watcher_thread and self._watcher_thread.is_alive():
            return
        self._stop.clear()
        self._watcher_thread = threading.Thread(target=self._watch_loop, name="MouseTracker", daemon=True)
        self._watcher_thread.start()
        log.info("Automatic Mouse Tracker started -> %s (%d learned buttons)", self.md_path, len(self._entries))

    def stop(self) -> None:
        self._stop.set()
        if self._dirty:
            with self._lock:
                self._write_markdown()

    def _watch_loop(self) -> None:
        if not IS_WIN:
            try:
                from pynput import mouse as pmouse

                def _on_click(x, y, button, pressed):
                    if self._stop.is_set():
                        return False
                    if pressed and str(button).endswith("left"):
                        if not (y < 75 and 600 <= x <= 1320):
                            self._capture_passive_click(int(x), int(y))

                with pmouse.Listener(on_click=_on_click) as listener:
                    while not self._stop.is_set():
                        if self._dirty and (time.monotonic() - self._last_flush >= 3.0):
                            with self._lock:
                                self._write_markdown()
                        time.sleep(0.25)
                    listener.stop()
            except Exception:
                while not self._stop.is_set():
                    if self._dirty and (time.monotonic() - self._last_flush >= 3.0):
                        with self._lock:
                            self._write_markdown()
                    time.sleep(0.5)
            return

        was_down = False
        last_rec_ts = 0.0
        while not self._stop.is_set():
            try:
                is_down = bool(_user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
                if is_down and not was_down:
                    now = time.monotonic()
                    if now - last_rec_ts >= 0.35:
                        last_rec_ts = now
                        px, py = mouse.get_cursor_pos()
                        # Skip our own floating HUD pill top center
                        if not (py < 65 and 620 <= px <= 1300):
                            self._capture_passive_click(px, py)
                was_down = is_down

                if self._dirty and (time.monotonic() - self._last_flush >= 3.0):
                    with self._lock:
                        self._write_markdown()
            except Exception:
                pass
            time.sleep(0.03)

    def _capture_passive_click(self, px: int, py: int) -> None:
        label = ""
        # 1. Try cached 1080p OCR word at exact cursor position (0 ms, zero COM overhead!)
        if self.ocr is not None and hasattr(self.ocr, "word_at_point"):
            try:
                label = self.ocr.word_at_point(px, py) or ""
            except Exception:
                label = ""
        # 2. Fallback to lightweight UIA ControlFromPoint
        if not label and self.vision is not None:
            try:
                raw = self.vision.element_at_point(px, py)
                if raw and "unknown" not in raw.lower():
                    label = raw
            except Exception:
                pass
        label = _clean_label(label)
        if not label or len(label) < 2:
            return
        if any(s in label.lower() for s in _SENSITIVE_HINTS):
            return
        self.record_click(label=label, px=px, py=py, source="user", flush_now=False)

    def record_click(
        self,
        label: str,
        px: int,
        py: int,
        source: str = "ai",
        app: str | None = None,
        flush_now: bool = True,
    ) -> None:
        """Records a verified click with window-relative coords into memory & MOUSE_TRACKING.md."""
        clean = _clean_label(label)
        if not clean or len(clean) < 2:
            return
        if any(s in clean.lower() for s in _SENSITIVE_HINTS):
            return

        fg_app, box = get_foreground_app_and_rect()
        app_name = (app or fg_app).lower()
        rx, ry = _to_rel(px, py, box)
        key = (app_name, _norm(clean))
        if not key[1]:
            return

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        with self._lock:
            prev = self._entries.get(key)
            if prev:
                # Exponential moving average keeps coordinates rock-solid while adapting smoothly
                w = min(0.65, 1.0 / (prev.hits + 1))
                prev.rel_x = round(prev.rel_x * (1 - w) + rx * w, 4)
                prev.rel_y = round(prev.rel_y * (1 - w) + ry * w, 4)
                prev.px_x = int(px)
                prev.px_y = int(py)
                prev.hits += 1
                prev.source = source
                prev.updated = now_str
            else:
                self._entries[key] = TrackedClick(
                    app=app_name,
                    label=clean,
                    rel_x=rx,
                    rel_y=ry,
                    px_x=int(px),
                    px_y=int(py),
                    hits=1,
                    source=source,
                    updated=now_str,
                )
            # Keep top 250 most-used entries so MOUSE_TRACKING.md stays crisp and fast
            if len(self._entries) > 250:
                sorted_keys = sorted(
                    self._entries.keys(),
                    key=lambda k: (self._entries[k].hits, self._entries[k].updated),
                    reverse=True,
                )
                self._entries = {k: self._entries[k] for k in sorted_keys[:250]}

            self._dirty = True
            if flush_now:
                self._write_markdown()

    def lookup(self, target: str, app: str | None = None, min_hits: int = 1) -> dict | None:
        """Tier-0 Instant Lookup (< 1 ms): maps learned window-relative button coords to current screen px."""
        q = _norm(target)
        if not q or len(q) < 2:
            return None
        fg_app, box = get_foreground_app_and_rect()
        app_name = (app or fg_app).lower()
        l, t, r, b = box
        win_w = max(1, r - l)
        win_h = max(1, b - t)

        best_score = 0.0
        best_entry: TrackedClick | None = None
        with self._lock:
            for (e_app, e_norm), entry in self._entries.items():
                if e_app != app_name or entry.hits < min_hits:
                    continue
                if e_norm == q:
                    score = 1.0
                else:
                    score = SequenceMatcher(None, q, e_norm).ratio()
                if score > best_score:
                    best_score = score
                    best_entry = entry

        if not best_entry or best_score < 0.88:
            return None

        cx = int(round(l + best_entry.rel_x * win_w))
        cy = int(round(t + best_entry.rel_y * win_h))
        # Sanity bounds check inside active monitor
        if not (0 <= cx <= 3840 and 0 <= cy <= 2160):
            return None
        return {
            "found": True,
            "score": round(best_score, 3),
            "app": app_name,
            "label": best_entry.label,
            "cx": cx,
            "cy": cy,
            "hits": best_entry.hits,
            "source": best_entry.source,
        }

    def prompt_summary(self, app: str | None = None, limit: int = 18) -> str:
        """Compact learned-click hint block for the current app."""
        fg_app, _ = get_foreground_app_and_rect()
        app_name = (app or fg_app).lower()
        with self._lock:
            items = [e for e in self._entries.values() if e.app == app_name]
            items.sort(key=lambda e: (-e.hits, e.label))
            top = items[:limit]
        if not top:
            return ""
        lines = [f"- `{e.label}` -> rel({e.rel_x:.3f}, {e.rel_y:.3f}) [hits={e.hits}]" for e in top]
        return f"LEARNED MOUSE TRACKING MAP ({app_name}):\n" + "\n".join(lines)

    def _load_markdown(self) -> None:
        if not self.md_path.exists():
            return
        try:
            text = self.md_path.read_text(encoding="utf-8")
            row_re = re.compile(
                r"^\|\s*`?([^|`]+?)`?\s*\|\s*([^|]+?)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*(\d+),\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$"
            )
            for line in text.splitlines():
                m = row_re.match(line.strip())
                if not m:
                    continue
                app = m.group(1).strip().lower()
                label = _clean_label(m.group(2))
                key = (app, _norm(label))
                if not key[1]:
                    continue
                self._entries[key] = TrackedClick(
                    app=app,
                    label=label,
                    rel_x=float(m.group(3)),
                    rel_y=float(m.group(4)),
                    px_x=int(m.group(5)),
                    px_y=int(m.group(6)),
                    hits=int(m.group(7)),
                    source=m.group(8).strip(),
                    updated=m.group(9).strip(),
                )
        except Exception as exc:
            log.warning("Could not parse existing MOUSE_TRACKING.md: %s", exc)

    def _write_markdown(self) -> None:
        try:
            self.md_path.parent.mkdir(parents=True, exist_ok=True)
            entries = sorted(self._entries.values(), key=lambda e: (e.app, -e.hits, e.label))
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            lines = [
                "---",
                "name: mouse-tracking-memory",
                "description: Auto-tracked per-app button & UI click coordinate map for Tier-0 (<2 ms) Fast-Touch precision.",
                f"updated: {now_str}",
                f"total_tracked_targets: {len(entries)}",
                "---",
                "",
                "# Automatic Mouse Tracking & Fast-Touch Skill Map",
                "",
                "This Markdown file is **automatically maintained** by `mouse_tracker.py`.",
                "Every verified AI click and user click records window-relative coordinates (`rel_x`, `rel_y`)",
                "so **Tier-0 Fast-Touch** can re-hit familiar buttons in **< 2 ms** even after moving or resizing windows.",
                "",
                "> Privacy & Open-Source Safe: Password fields, OTP inputs, and API keys are never logged here.",
                "",
                "| App | Control / Text Label | Rel X | Rel Y | Last Px (x, y) | Hits | Source | Updated |",
                "| --- | --- | ---: | ---: | --- | ---: | --- | --- |",
            ]
            if not entries:
                lines.append("| `chrome.exe` | New Tab | 0.1450 | 0.0220 | 278, 24 | 1 | seed | initial |")
                lines.append("| `capcut.exe` | Split | 0.2150 | 0.6180 | 412, 667 | 1 | seed | initial |")
                lines.append("| `mspaint.exe` | Brushes | 0.2780 | 0.1050 | 534, 113 | 1 | seed | initial |")
            else:
                for e in entries:
                    safe_label = e.label.replace("|", "/")
                    lines.append(
                        f"| `{e.app}` | {safe_label} | {e.rel_x:.4f} | {e.rel_y:.4f} | {e.px_x}, {e.px_y} | {e.hits} | {e.source} | {e.updated} |"
                    )
            lines.append("")
            self.md_path.write_text("\n".join(lines), encoding="utf-8")
            self._dirty = False
            self._last_flush = time.monotonic()
        except Exception as exc:
            log.warning("Failed writing MOUSE_TRACKING.md: %s", exc)

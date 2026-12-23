"""vision.py — DPI-Aware Screen Capture, Fast Set-of-Mark UIA Scanner & Paint Canvas Detector."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import io
import json
import logging
import math
import re
import subprocess
import sys
import threading
import time

import mss
import numpy as np
from PIL import Image, ImageDraw

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
if IS_WIN:
    import uiautomation as auto
    import win32gui
else:
    auto = None
    win32gui = None

from config import API_BASE, CAPTURE_MAX_W, CAPTURE_QUALITY, FAST_MODEL, http_client, thinking_config_for

log = logging.getLogger("VayuTouch.vision")

INTERACTIVE_TYPES = {
    "ButtonControl": "Btn",
    "HyperlinkControl": "Link",
    "TabItemControl": "Tab",
    "MenuItemControl": "Menu",
    "ListItemControl": "Item",
    "TreeItemControl": "Tree",
    "EditControl": "Input",
    "ComboBoxControl": "Drop",
    "CheckBoxControl": "Check",
    "RadioButtonControl": "Radio",
    "SplitButtonControl": "Split",
}


@dataclass
class UIElement:
    id: int
    kind: str
    name: str
    left: int
    top: int
    right: int
    bottom: int

    @property
    def cx(self) -> int:
        return (self.left + self.right) // 2

    @property
    def cy(self) -> int:
        return (self.top + self.bottom) // 2

    def short(self) -> str:
        return f"[{self.id}] {self.kind}: {self.name}"


class Vision:
    """Fast, thread-safe screen capture + bounded Windows UI Automation scanner."""

    def __init__(self):
        self._local = threading.local()
        with mss.MSS() as sct:
            mon = sct.monitors[1]
            self.left = int(mon["left"])
            self.top = int(mon["top"])
            self.width = int(mon["width"])
            self.height = int(mon["height"])
        self.elements: dict[int, UIElement] = {}
        self._prev_stream_thumb: np.ndarray | None = None
        log.info("Physical monitor: %dx%d at (%d,%d)", self.width, self.height, self.left, self.top)

    def _sct(self):
        if not hasattr(self._local, "sct"):
            self._local.sct = mss.MSS()
        return self._local.sct

    def to_px(self, nx: float, ny: float) -> tuple[int, int]:
        px = self.left + int(max(0.0, min(1000.0, float(nx))) / 1000.0 * (self.width - 1))
        py = self.top + int(max(0.0, min(1000.0, float(ny))) / 1000.0 * (self.height - 1))
        return px, py

    def px_to_norm(self, px: int, py: int) -> tuple[float, float]:
        return (
            round((px - self.left) / max(1, self.width) * 1000.0, 1),
            round((py - self.top) / max(1, self.height) * 1000.0, 1),
        )

    def grab_rgb(self) -> Image.Image:
        sct = self._sct()
        shot = sct.grab(sct.monitors[1])
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def foreground_title(self) -> str:
        if IS_WIN and win32gui is not None:
            try:
                hwnd = win32gui.GetForegroundWindow()
                return (win32gui.GetWindowText(hwnd) or "").strip()
            except Exception:
                return ""
        if IS_MAC:
            try:
                r = subprocess.run(
                    ["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'],
                    capture_output=True, text=True, timeout=1.5,
                )
                return r.stdout.strip()
            except Exception:
                return ""
        # Ubuntu/Linux via xdotool
        try:
            r = subprocess.run(["xdotool", "getactivewindow", "getwindowname"], capture_output=True, text=True, timeout=1.5)
            return r.stdout.strip()
        except Exception:
            return ""

    def list_windows(self) -> list[dict]:
        if not IS_WIN or win32gui is None:
            fg = self.foreground_title()
            return [{"hwnd": 0, "title": fg, "active": True, "x1": 0, "y1": 0, "x2": 1000, "y2": 1000}] if fg else []
        fg = win32gui.GetForegroundWindow()
        out = []

        def _cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = (win32gui.GetWindowText(hwnd) or "").strip()
            if not title or title in ("VayuTouch", "VayuTouch Overlay", "Program Manager"):
                return
            try:
                l, t, r, b = win32gui.GetWindowRect(hwnd)
            except Exception:
                return
            if r - l < 90 or b - t < 60:
                return
            out.append({
                "hwnd": hwnd,
                "title": title[:70],
                "active": hwnd == fg,
                "x1": round((l - self.left) / self.width * 1000),
                "y1": round((t - self.top) / self.height * 1000),
                "x2": round((r - self.left) / self.width * 1000),
                "y2": round((b - self.top) / self.height * 1000),
            })

        win32gui.EnumWindows(_cb, None)
        return out[:15]

    def focus_window_matching(self, keyword: str) -> str | None:
        kw = keyword.lower().strip()
        if not IS_WIN or win32gui is None:
            if IS_MAC:
                try:
                    subprocess.run(["osascript", "-e", f'tell application "{keyword}" to activate'], capture_output=True, timeout=2)
                    time.sleep(0.2)
                    return keyword
                except Exception:
                    return None
            try:
                subprocess.run(["wmctrl", "-a", keyword], capture_output=True, timeout=2)
                time.sleep(0.2)
                return keyword
            except Exception:
                return None
        for w in self.list_windows():
            if kw in w["title"].lower():
                hwnd = w["hwnd"]
                try:
                    # Restore if minimized (SW_RESTORE = 9)
                    if win32gui.IsIconic(hwnd):
                        win32gui.ShowWindow(hwnd, 9)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.15)
                    return w["title"]
                except Exception:
                    pass
        return None

    def scan_uia(
        self,
        scope: str = "active",
        max_items: int = 45,
        max_depth: int = 6,
        time_budget_s: float = 0.45,
    ) -> list[UIElement]:
        """Fast, time-bounded Windows UI Automation scan (returns [] on non-Windows)."""
        if not IS_WIN or auto is None:
            self.elements = {}
            return []
        t_end = time.perf_counter() + time_budget_s
        results: list[UIElement] = []
        seen: set[tuple[int, int]] = set()
        next_id = 1

        try:
            with auto.UIAutomationInitializerInThread():
                roots = []
                if scope in ("active", "all"):
                    fg = auto.GetForegroundControl()
                    if fg and fg.Name not in ("VayuTouch", "VayuTouch Overlay"):
                        roots.append(fg)
                if scope in ("taskbar", "all"):
                    tb = auto.PaneControl(ClassName="Shell_TrayWnd")
                    if tb.Exists(0.08):
                        roots.append(tb)
                if scope == "desktop":
                    desk = auto.GetRootControl().PaneControl(ClassName="Progman")
                    roots.append(desk if desk.Exists(0.08) else auto.GetRootControl())

                # BFS traversal finds top-level toolbars/tabs/buttons BEFORE deep web DOMs!
                queue_nodes = [(r, 0) for r in roots if r is not None]
                idx = 0
                while idx < len(queue_nodes) and len(results) < max_items and time.perf_counter() < t_end:
                    ctrl, depth = queue_nodes[idx]
                    idx += 1
                    if depth > max_depth:
                        continue
                    try:
                        children = ctrl.GetChildren()
                    except Exception:
                        continue
                    for ch in children:
                        if len(results) >= max_items or time.perf_counter() >= t_end:
                            break
                        try:
                            ctype = ch.ControlTypeName
                            if ctype in INTERACTIVE_TYPES:
                                r = ch.BoundingRectangle
                                w, h = r.right - r.left, r.bottom - r.top
                                if (
                                    w >= 8
                                    and h >= 8
                                    and r.right > self.left
                                    and r.left < self.left + self.width
                                    and r.bottom > self.top
                                    and r.top < self.top + self.height
                                ):
                                    nm = (ch.Name or "").strip().replace("\n", " ")[:44]
                                    if nm:
                                        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
                                        key = (cx // 10, cy // 10)
                                        if key not in seen:
                                            seen.add(key)
                                            results.append(
                                                UIElement(
                                                    id=next_id,
                                                    kind=INTERACTIVE_TYPES[ctype],
                                                    name=nm,
                                                    left=max(self.left, r.left),
                                                    top=max(self.top, r.top),
                                                    right=min(self.left + self.width, r.right),
                                                    bottom=min(self.top + self.height, r.bottom),
                                                )
                                            )
                                            next_id += 1
                            if depth < max_depth:
                                queue_nodes.append((ch, depth + 1))
                        except Exception:
                            pass
        except Exception as exc:
            log.warning("UIA scan error: %s", exc)

        self.elements = {el.id: el for el in results}
        return results

    def find_element_by_name(self, query: str) -> UIElement | None:
        q = query.strip().lower()
        if not q:
            return None
        items = list(self.elements.values())
        for el in items:
            if el.name.lower() == q:
                return el
        sub = [el for el in items if q in el.name.lower()]
        if sub:
            sub.sort(key=lambda e: len(e.name))
            return sub[0]
        q_tokens = set(re.findall(r"\w+", q))
        best, best_score = None, 0.0
        for el in items:
            e_tokens = set(re.findall(r"\w+", el.name.lower()))
            if not e_tokens:
                continue
            score = len(q_tokens & e_tokens) / max(1, len(q_tokens))
            if score > best_score and score >= 0.5:
                best, best_score = el, score
        return best

    def draw_som_and_grid(self, img: Image.Image, elements: list[UIElement]) -> Image.Image:
        """Resize to compact 1024px + overlay Set-of-Mark red badges + subtle 0..1000 edge ruler."""
        out = img
        if out.width > CAPTURE_MAX_W:
            out = out.resize((CAPTURE_MAX_W, int(out.height * CAPTURE_MAX_W / out.width)), Image.Resampling.BILINEAR)
        else:
            out = out.copy()

        draw = ImageDraw.Draw(out, "RGBA")
        w, h = out.size
        # Subtle 0..1000 edge ruler ticks
        for g in range(100, 1000, 100):
            lx = int(g / 1000.0 * w)
            ly = int(g / 1000.0 * h)
            draw.line([(lx, 0), (lx, h)], fill=(0, 229, 255, 22), width=1)
            draw.line([(0, ly), (w, ly)], fill=(0, 229, 255, 22), width=1)
            draw.rectangle([(lx - 11, 0), (lx + 11, 11)], fill=(15, 23, 42, 160))
            draw.text((lx - 9, 0), str(g), fill=(0, 240, 255, 235))
            draw.rectangle([(0, ly - 6), (22, ly + 6)], fill=(15, 23, 42, 160))
            draw.text((1, ly - 5), str(g), fill=(0, 240, 255, 235))

        sx = w / max(1, self.width)
        sy = h / max(1, self.height)
        for el in elements:
            x1 = int((el.left - self.left) * sx)
            y1 = int((el.top - self.top) * sy)
            x2 = int((el.right - self.left) * sx)
            y2 = int((el.bottom - self.top) * sy)
            draw.rectangle([(x1, y1), (x2, y2)], outline=(0, 229, 255, 125), width=1)
            tag = str(el.id)
            bw = 7 + len(tag) * 6
            bx = max(0, min(w - bw - 1, x1))
            by = max(0, min(h - 13, y1 - 11 if y1 > 13 else y1))
            draw.rectangle([(bx, by), (bx + bw, by + 12)], fill=(220, 38, 38, 225), outline=(255, 255, 255, 230), width=1)
            draw.text((bx + 2, by + 1), tag, fill=(255, 255, 255, 255))
        return out

    def capture_live_stream_frame(self, only_if_changed: bool = True, threshold: float = 3.2) -> str | None:
        """Ultra-compact (~16 KB) full-screen JPEG with 0..1000 ruler ticks for continuous live screen sharing."""
        img = self.grab_rgb()
        thumb = np.asarray(img.convert("L").resize((96, 54)), dtype=np.float32)
        if only_if_changed and self._prev_stream_thumb is not None:
            if float(np.mean(np.abs(thumb - self._prev_stream_thumb))) < threshold:
                return None
        self._prev_stream_thumb = thumb
        out = img.resize((896, int(img.height * 896 / img.width)), Image.Resampling.BILINEAR)
        draw = ImageDraw.Draw(out, "RGBA")
        w, h = out.size
        for g in range(100, 1000, 100):
            lx, ly = int(g / 1000.0 * w), int(g / 1000.0 * h)
            draw.line([(lx, 0), (lx, h)], fill=(0, 229, 255, 22), width=1)
            draw.line([(0, ly), (w, ly)], fill=(0, 229, 255, 22), width=1)
            draw.rectangle([(lx - 11, 0), (lx + 11, 11)], fill=(15, 23, 42, 165))
            draw.text((lx - 9, 0), str(g), fill=(0, 240, 255, 235))
            draw.rectangle([(0, ly - 6), (22, ly + 6)], fill=(15, 23, 42, 165))
            draw.text((1, ly - 5), str(g), fill=(0, 240, 255, 235))
        buf = io.BytesIO()
        out.save(buf, format="JPEG", quality=54, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")

    def capture_for_agent(self, scan_scope: str = "active") -> tuple[str, list[UIElement], str]:
        """Captures compact (~22 KB) JPEG + fast BFS UIA Set-of-Mark list in < 0.25s."""
        fg_title = self.foreground_title()
        els = self.scan_uia(scope=scan_scope, max_items=32, max_depth=5, time_budget_s=0.22)
        img = self.grab_rgb()
        annotated = self.draw_som_and_grid(img, els)
        buf = io.BytesIO()
        annotated.save(buf, format="JPEG", quality=CAPTURE_QUALITY, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return b64, els, fg_title

    def zoom_crop_b64(self, nx: float, ny: float, radius: float = 135) -> tuple[str, dict]:
        img = self.grab_rgb()
        r = max(45.0, min(320.0, float(radius)))
        x0, x1 = max(0.0, float(nx) - r), min(1000.0, float(nx) + r)
        y0, y1 = max(0.0, float(ny) - r), min(1000.0, float(ny) + r)
        px0, py0 = int(x0 / 1000.0 * img.width), int(y0 / 1000.0 * img.height)
        px1, py1 = int(x1 / 1000.0 * img.width), int(y1 / 1000.0 * img.height)
        crop = img.crop((px0, py0, max(px0 + 10, px1), max(py0 + 10, py1)))
        scale = min(2.2, 800.0 / max(1, crop.width))
        crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(crop, "RGBA")
        step = 25
        gx = int(math.ceil(x0 / step) * step)
        while gx <= x1:
            lx = int((gx - x0) / (x1 - x0) * crop.width)
            draw.line([(lx, 0), (lx, crop.height)], fill=(0, 229, 255, 115), width=1)
            draw.text((lx + 2, 2), str(gx), fill=(0, 255, 255, 245))
            gx += step
        gy = int(math.ceil(y0 / step) * step)
        while gy <= y1:
            ly = int((gy - y0) / (y1 - y0) * crop.height)
            draw.line([(0, ly), (crop.width, ly)], fill=(0, 229, 255, 115), width=1)
            draw.text((2, ly + 2), str(gy), fill=(0, 255, 255, 245))
            gy += step
        buf = io.BytesIO()
        crop.save(buf, format="JPEG", quality=76)
        return base64.b64encode(buf.getvalue()).decode("ascii"), {
            "crop_x0": round(x0), "crop_x1": round(x1), "crop_y0": round(y0), "crop_y1": round(y1)
        }

    def element_at_point(self, px: int, py: int) -> str:
        """UIA FromPoint verification: tells exactly what control sits under physical (px, py)."""
        if not IS_WIN or auto is None:
            return ""
        try:
            with auto.UIAutomationInitializerInThread():
                el = auto.ControlFromPoint(int(px), int(py))
                for _ in range(4):
                    if el is None:
                        break
                    ctype = el.ControlTypeName or ""
                    nm = (el.Name or "").strip()[:50]
                    if ctype in INTERACTIVE_TYPES and nm:
                        return f"{INTERACTIVE_TYPES[ctype]}: {nm}"
                    if nm and ctype not in ("PaneControl", "GroupControl", "CustomControl"):
                        return f"{ctype.replace('Control', '')}: {nm}"
                    el = el.GetParentControl()
        except Exception:
            pass
        return ""

    def _strip_json(self, raw: str) -> str:
        s = raw.strip()
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
        return s.strip()

    def smart_visual_ground(self, api_key: str, target: str) -> dict:
        """2-Stage Coarse-to-Fine Visual Grounding with 2.5x high-res zoom crop.

        Pass 1: Locate approximate center on 1280px screenshot with 0..1000 ruler ticks.
        Pass 2: Crop a 2.5x LANCZOS magnified region around Pass 1 with fine 25-unit grid
                and refine exact pixel coordinates! Never guesses when element isn't visible.
        """
        img = self.grab_rgb()
        # Pass 1: crisp 1280px image with ruler ticks
        p1 = img.resize((1280, int(img.height * 1280 / img.width)), Image.Resampling.BILINEAR)
        p1 = self.draw_som_and_grid(p1, [])
        buf1 = io.BytesIO()
        p1.save(buf1, format="JPEG", quality=74)
        b64_1 = base64.b64encode(buf1.getvalue()).decode("ascii")

        def _ask_json(b64: str, prompt: str) -> dict | None:
            client = http_client()
            for model in (FAST_MODEL, "gemini-3.1-flash-lite"):
                body = {
                    "contents": [{"parts": [{"inlineData": {"mimeType": "image/jpeg", "data": b64}}, {"text": prompt}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "temperature": 0.0,
                        "maxOutputTokens": 120,
                        "thinkingConfig": thinking_config_for(model),
                    },
                }
                try:
                    r = client.post(
                        f"{API_BASE}/{model}:generateContent",
                        headers={"x-goog-api-key": api_key},
                        json=body,
                        timeout=12.0,
                    )
                    if r.status_code in (429, 500, 503, 504):
                        continue
                    r.raise_for_status()
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    txt = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                    return json.loads(self._strip_json(txt))
                except Exception as exc:
                    log.warning("Visual ground (%s) err: %s", model, exc)
            return None

        coarse = _ask_json(
            b64_1,
            f"Find the EXACT center of this clickable UI element on screen: {target!r}.\n"
            "Use the cyan 0..1000 ruler ticks along the top and left edges.\n"
            'Return ONLY JSON: {"found": true/false, "x": <0..1000>, "y": <0..1000>, "label": "<short text>"}.\n'
            'If NOT clearly visible on screen, return {"found": false, "x": 0, "y": 0, "label": ""}.',
        )
        if not coarse or not coarse.get("found"):
            return {"found": False, "x": 0, "y": 0, "label": ""}

        cx, cy = float(coarse["x"]), float(coarse["y"])
        # Pass 2: 2.5x zoomed crop with 25-unit grid for pinpoint accuracy!
        crop_b64, meta = self.zoom_crop_b64(cx, cy, radius=130)
        refined = _ask_json(
            crop_b64,
            f"This is a 2.5x ZOOMED view of the screen from x={meta['crop_x0']}..{meta['crop_x1']}, "
            f"y={meta['crop_y0']}..{meta['crop_y1']} with exact cyan grid numbers every 25 units.\n"
            f"Find the EXACT clickable center of: {target!r}.\n"
            'Return ONLY JSON: {"found": true/false, "x": <exact global 0..1000 x>, "y": <exact global 0..1000 y>, "label": "<text>"}.',
        )
        if refined and refined.get("found"):
            rx, ry = float(refined["x"]), float(refined["y"])
            if meta["crop_x0"] - 20 <= rx <= meta["crop_x1"] + 20 and meta["crop_y0"] - 20 <= ry <= meta["crop_y1"] + 20:
                log.info("2-stage SmartGround refined (%.0f,%.0f) -> (%.0f,%.0f) for %r", cx, cy, rx, ry, target)
                return {"found": True, "x": rx, "y": ry, "label": refined.get("label") or coarse.get("label", target)}
        return {"found": True, "x": cx, "y": cy, "label": coarse.get("label", target)}

    def detect_paint_canvas(self) -> tuple[int, int, int, int]:
        """Detect MS Paint's white drawing canvas in physical pixels."""
        img = self.grab_rgb()
        arr = np.asarray(img.convert("RGB"))
        h, w, _ = arr.shape
        y_min, y_max = int(h * 0.16), int(h * 0.92)
        sub = arr[y_min:y_max, :, :]
        is_white = (sub[:, :, 0] > 240) & (sub[:, :, 1] > 240) & (sub[:, :, 2] > 240)

        good_rows = np.where(is_white.mean(axis=1) > 0.30)[0]
        if len(good_rows) < 60:
            return (self.left + int(w * 0.18), self.top + int(h * 0.28), self.left + int(w * 0.82), self.top + int(h * 0.82))
        cy1 = y_min + int(good_rows[0])
        cy2 = y_min + int(good_rows[-1])
        band = is_white[int(good_rows[0]):int(good_rows[-1]) + 1, :]
        good_cols = np.where(band.mean(axis=0) > 0.50)[0]
        if len(good_cols) < 80:
            return (self.left + int(w * 0.18), self.top + int(h * 0.28), self.left + int(w * 0.82), self.top + int(h * 0.82))
        cx1, cx2 = int(good_cols[0]), int(good_cols[-1])
        mx = max(28, int((cx2 - cx1) * 0.08))
        my = max(24, int((cy2 - cy1) * 0.08))
        return (self.left + cx1 + mx, self.top + cy1 + my, self.left + cx2 - mx, self.top + cy2 - my)

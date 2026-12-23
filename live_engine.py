"""live_engine.py — VayuTouch Live Engine: 5-Tier Fast-Touch + Auto Mouse Tracking (.md) + Pluggable SKILL.md Engine.

5-Tier Zero-Miss Fast-Touch Grounding Engine (instant & ±1 pixel accurate!):
  Tier 0 — Automatic Mouse Tracker (`mouse_tracker.py` -> `MOUSE_TRACKING.md`, < 2 ms, 0 KB net!):
           * Re-hits learned window-relative app buttons instantly (verified under cursor!).
           * Auto-learns from BOTH AI clicks and user clicks!
  Tier 1 — Background Pre-Indexed 1080p Windows Hardware OCR (`ocr_engine.py`, ~2 ms warm / ~300 ms fresh, ±1 px!):
           * `click_text("Save and Quit")` clicks the EXACT word/phrase center!
           * `click_website_result(rank=1)` clicks the #1 real URL/link (skipping ads & address bar)!
           * `read_screen_text()` reads crisp 1080p text (prices, timings, menus, code)!
  Tier 2 — Windows UI Automation (`click_element(id)` / `smart_click`, ±0 px, 0 KB net!)
  Tier 3 — 2-Stage 2.5x Zoom Visual Grounder (fallback ONLY for unlabeled graphics).
  Tier 4 — `ControlFromPoint` verification + automatic recording back into `MOUSE_TRACKING.md`.

Plus:
  - Pluggable Markdown Agent Skills (`skills/*/SKILL.md` loaded by `skill_loader.py`).
  - Video Editor Rough-Cut engine (`video_edit`) for CapCut, DaVinci Resolve, and Premiere Pro.
  - Persistent Memory (`memory.py`) + Fitts's Law ballistic Win32 `SendInput` mouse (`mouse.py`).
"""

from __future__ import annotations

import asyncio
import base64
from collections import deque
import datetime
import json
import logging
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
MOD_KEY = "command" if IS_MAC else "ctrl"
if IS_WIN:
    import winsound
else:
    winsound = None

import numpy as np
import pyautogui
import sounddevice as sd
import websockets

from artist import (
    build_handwriting_plan,
    build_shape_plan,
    plan_drawing,
    render_in_paint,
    render_on_overlay,
    resolve_target,
    select_paint_tool,
)
from config import IN_RATE, LIVE_MODELS, LIVE_VOICE, WS_BASE
from memory import MemoryStore
import mouse
from mouse_tracker import MouseTracker
from ocr_engine import LocalOCR
from overlay import OverlayHUD
from skill_loader import SkillRegistry
from skills import ensure_chrome_focused, open_app_via_start_menu, type_unicode
from vision import Vision

log = logging.getLogger("VayuTouch.live")

OUT_RATE = 24000
IN_CHUNK = 1600  # 100ms at 16kHz


def _chime(on: bool) -> None:
    if IS_WIN and winsound is not None:
        try:
            threading.Thread(target=lambda: winsound.Beep(920 if on else 520, 65), daemon=True).start()
        except Exception:
            pass
    elif IS_MAC:
        try:
            snd = "/System/Library/Sounds/Glass.aiff" if on else "/System/Library/Sounds/Pop.aiff"
            threading.Thread(target=lambda: subprocess.run(["afplay", snd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), daemon=True).start()
        except Exception:
            pass


def _live_system_prompt(memory: MemoryStore, skill_registry: SkillRegistry | None = None, tracker: MouseTracker | None = None) -> str:
    today = datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)
    skills_block = skill_registry.build_prompt_block() if skill_registry else ""
    track_block = tracker.prompt_summary() if tracker else ""
    return f"""You are VayuTouch, an ultra-fast live Windows desktop assistant with 5-Tier Fast-Touch Grounding, Automatic Mouse Tracking (`MOUSE_TRACKING.md`), Pluggable `SKILL.md` Touch Knowledge, 1080p Hardware OCR, Persistent Memory, and Video Rough-Cut Editing, speaking natural Malayalam (മലയാളം) and English.
Today: {today.isoformat()} (Tomorrow: {tomorrow.isoformat()}).

{memory.prompt_block()}
{skills_block}
{track_block}

CRITICAL ACCURACY RULES (10X PRECISION — FOLLOW STRICTLY!):
1. **CLICKING BUTTONS WITH VISIBLE TEXT ("Save and Quit", "Sign in", "Export", "Accept", "Split", "Download"):**
   - **ALWAYS call `click_text(text="Save and Quit")` FIRST!**
   - It uses local 1920x1080 Windows Hardware OCR (~0.4s, ±1 pixel exact!) to click RIGHT ON the exact text words — NEVER misses and takes 0 KB internet!

2. **CLICKING WEBSITES / GOOGLE SEARCH RESULTS ("ഫസ്റ്റ് കാണുന്ന വെബ്സൈറ്റ് എടുക്കൂ", "രണ്ടാമത്തെ ലിങ്ക് തുറക്കൂ"):**
   - **ALWAYS call `click_website_result(rank=1)`** (or `rank=2`, or `keyword="makemytrip"`)!
   - It scans real URLs & search result headings via 1080p OCR (skipping Chrome's address bar and Sponsored ads) and clicks DIRECTLY on the #1 website URL/link — NEVER clicks random description text!

3. **READING SMALL TEXT / PRICES / MENUS:**
   - Call `read_screen_text()` anytime you need to read exact text, flight fares, code, or buttons clearly at full 1080p resolution!

4. **CLICKING ICON-ONLY BUTTONS OR COMPLEX UI:**
   - If it has a numbered red badge `[id]` -> `click_element(id=...)` (±0 px!).
   - Otherwise -> `smart_click(target="...")` (tries 1080p OCR -> UIA -> 2-stage 2.5x Zoom!).
   - Use `clicks=2` for desktop icons, File Explorer drives, and folders.
   - To close a window: `close_window()` (visibly glides mouse to Close X).

5. **VIDEO EDITING & ROUGH CUTTING (CapCut / DaVinci Resolve / Premiere):**
   - When the user says "വീഡിയോ എഡിറ്റ് ചെയ്യൂ / റഫ് കട്ട് ചെയ്യൂ / ഇവിടെ കട്ട് ചെയ്യൂ / ഇടതുഭാഗം ട്രിം ചെയ്യൂ / ഈ ക്ലിപ്പ് കളയൂ / പ്ലേ ചെയ്യൂ":
     * Use **`video_edit(action=...)`** IMMEDIATELY!
     * Actions: `play_pause`, `split`, `trim_left`, `trim_right`, `delete_clip`, `rough_cut_trim`, `jump_forward`, `jump_back`, `zoom_in`, `zoom_out`, `undo`, `redo`!
     * For clicking labeled editor tabs/buttons (`Text`, `Audio`, `Effects`, `Captions`, `Export`), use `click_text(...)`! Ask before final `Export`.

6. **FLIGHTS, BOOKINGS & MEMORY:**
   - When asked to book a flight/ticket, ask missing details first (From, To, Date, Passengers), save EVERY answer with `remember(key, value)`, open named websites directly (`browser_search("https://www.makemytrip.com/flights/")`), and stop before payment/final booking!
   - Never call `wait_and_see` more than ONCE after opening a page. Keep `scroll` amount between `3` and `6`.

7. **MS PAINT & SCREEN OVERLAY:**
   - `write_handwriting(text, target="auto")`, `draw_shape(...)`, `select_paint_tool(...)`, `draw_custom(...)`, `clear_drawings()`.

8. **BREVITY & SAFETY:**
   - Reply concisely in natural spoken Malayalam (1–2 short sentences).
   - Ask verbally before downloads (e.g. Blender), payments, file deletions, or UAC dialogs.
   - Never press `alt+f4` or `delete` blindly outside `video_edit`.
"""


LIVE_TOOLS = [
    {
        "functionDeclarations": [
            {
                "name": "click_text",
                "description": "FASTEST & MOST ACCURATE (±1 px, ~0.4s local 1080p OCR!) for clicking ANY button, link, menu, or tab with visible text (e.g. 'Save and Quit', 'Sign in', 'Get API key', 'Export', 'Split', 'Accept'). ALWAYS use this when the target has visible text!",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "Exact text shown on the button/link (e.g. 'Save and Quit')"},
                        "clicks": {"type": "integer", "enum": [1, 2]},
                        "occurrence": {"type": "integer", "description": "1 for first match (default), 2 for second match"},
                    },
                    "required": ["text"],
                },
            },
            {
                "name": "click_website_result",
                "description": "Clicks the EXACT #1, #2, or #3 website URL/link on a Google search or web results page (automatically skips Chrome's address bar and Sponsored ads — NEVER clicks random body text!). Use whenever user says 'ഫസ്റ്റ് കാണുന്ന വെബ്സൈറ്റ് എടുക്കൂ' or 'click the first website'!",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "rank": {"type": "integer", "description": "1 for first website (default), 2 for second, 3 for third"},
                        "keyword": {"type": "string", "description": "Optional domain/brand filter like 'aistudio', 'github', 'makemytrip'"},
                    },
                },
            },
            {
                "name": "read_screen_text",
                "description": "Runs local 1920x1080 Windows Hardware OCR (~0.4s) and returns all crisp visible text lines with their (x, y) pixel positions so you can read small text, URLs, prices, and menus accurately!",
                "parametersJsonSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "smart_click",
                "description": "4-Tier Zero-Miss click (1080p OCR -> Windows UIA -> 2-Stage 2.5x Zoom -> FromPoint check). Best for icon buttons or targets when click_text/click_website_result don't apply.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string"},
                        "clicks": {"type": "integer", "enum": [1, 2]},
                        "button": {"type": "string", "enum": ["left", "right"]},
                    },
                    "required": ["target"],
                },
            },
            {
                "name": "click_element",
                "description": "Clicks the exact ±0 px center of a red numbered Set-of-Mark element [id] from visible_elements.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "clicks": {"type": "integer", "enum": [1, 2]},
                        "button": {"type": "string", "enum": ["left", "right"]},
                    },
                    "required": ["id"],
                },
            },
            {
                "name": "video_edit",
                "description": "Fast rough-cut video editing tool (auto-detects CapCut, DaVinci Resolve, Premiere!). Use for splitting clips, ripple-trimming left/right, deleting bad takes, playing/pausing, jumping timeline, zooming, undoing.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "play_pause",
                                "split",
                                "trim_left",
                                "trim_right",
                                "delete_clip",
                                "rough_cut_trim",
                                "jump_forward",
                                "jump_back",
                                "zoom_in",
                                "zoom_out",
                                "undo",
                                "redo",
                            ],
                        },
                        "steps": {"type": "integer", "description": "Optional repeat count or seconds for jump/rough_cut (default 1)"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "remember",
                "description": "Saves user facts or task details (name, home city, flight From/To/Date/Passengers) to memory so you never forget.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string"},
                        "value": {"type": "string"},
                        "permanent": {"type": "boolean"},
                    },
                    "required": ["key", "value"],
                },
            },
            {
                "name": "open_app",
                "description": "Focuses an already-open app (Chrome, Paint, CapCut, DaVinci Resolve, File Explorer, Notepad, Settings, Spotify, WhatsApp, VS Code) or opens it via Start Menu GUI. Never opens extra tabs.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                    "required": ["name"],
                },
            },
            {
                "name": "browser_search",
                "description": "Focuses Chrome, reuses New Tab, navigates directly to a URL (e.g. 'https://www.makemytrip.com/flights/', 'https://github.com/trending') OR runs a Google search.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"query_or_url": {"type": "string"}},
                    "required": ["query_or_url"],
                },
            },
            {
                "name": "click_xy",
                "description": "Fallback click at normalized 0..1000 coordinates (only when OCR and UIA don't apply).",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                        "clicks": {"type": "integer", "enum": [1, 2]},
                        "button": {"type": "string", "enum": ["left", "right"]},
                    },
                    "required": ["x", "y"],
                },
            },
            {
                "name": "close_window",
                "description": "Visibly glides mouse to the active window's Close (X) button and clicks it.",
                "parametersJsonSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "type_text",
                "description": "Types English, Malayalam, numbers, symbols, or code into the focused field.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}, "press_enter": {"type": "boolean"}},
                    "required": ["text"],
                },
            },
            {
                "name": "press_key",
                "description": "Presses any single key (a-z, 0-9, f1-f12, win, enter, esc, tab, backspace, space, up, down, left, right, home, end, pageup, pagedown).",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"key": {"type": "string"}},
                    "required": ["key"],
                },
            },
            {
                "name": "hotkey",
                "description": "Presses a shortcut like ['ctrl','t'], ['ctrl','l'], ['ctrl','w'], ['ctrl','c'], ['ctrl','v'], ['ctrl','z'], ['alt','tab'], ['win','e'].",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
                    "required": ["keys"],
                },
            },
            {
                "name": "scroll",
                "description": "Scrolls smoothly up or down by 1 to 8 wheel notches (typical: 4).",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "direction": {"type": "string", "enum": ["up", "down"]},
                        "amount": {"type": "integer"},
                    },
                    "required": ["direction"],
                },
            },
            {
                "name": "wait_and_see",
                "description": "Waits ONCE (1-2s) for a page to finish loading, then captures a fresh screenshot. Never call twice in a row!",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"seconds": {"type": "number"}},
                },
            },
            {
                "name": "write_handwriting",
                "description": "Hand-writes letters, numbers, names, or keyboard symbols with crisp Win32 SendInput brush strokes in MS Paint or glowing pen on Screen Overlay.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "target": {"type": "string", "enum": ["auto", "paint", "overlay"]},
                        "color": {"type": "string"},
                    },
                    "required": ["text"],
                },
            },
            {
                "name": "draw_shape",
                "description": "Instantly draws crisp shapes or flowcharts with smooth SendInput strokes in MS Paint or persistent pen on Screen Overlay: house, car, circle, box, button, flowchart (with START!), star, arrow.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "shape": {"type": "string", "enum": ["house", "car", "circle", "box", "button", "flowchart", "star", "arrow"]},
                        "label": {"type": "string"},
                        "target": {"type": "string", "enum": ["auto", "paint", "overlay"]},
                        "color": {"type": "string"},
                    },
                    "required": ["shape"],
                },
            },
            {
                "name": "select_paint_tool",
                "description": "Selects Brush, Pencil, Eraser, Fill, or a Color swatch inside MS Paint.",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "enum": ["brush", "pencil", "eraser", "fill", "text"]},
                        "color": {"type": "string"},
                    },
                },
            },
            {
                "name": "draw_custom",
                "description": "Draws any custom object (lorry, bike, tree, flower, cat, mind map).",
                "parametersJsonSchema": {
                    "type": "object",
                    "properties": {"subject": {"type": "string"}, "target": {"type": "string", "enum": ["auto", "paint", "overlay"]}},
                    "required": ["subject"],
                },
            },
            {
                "name": "clear_drawings",
                "description": "Erases all persistent drawings on the screen overlay (ONLY when user asks to clear/erase).",
                "parametersJsonSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "undo_drawing",
                "description": "Undoes the last drawing on the screen overlay.",
                "parametersJsonSchema": {"type": "object", "properties": {}},
            },
        ]
    }
]


class LiveAudioIO:
    """Noise-gated 16kHz mic uplink + smooth 24kHz speaker downlink."""

    def __init__(self, loop: asyncio.AbstractEventLoop, on_chunk):
        self.loop = loop
        self.on_chunk = on_chunk
        self.out_q: queue.Queue[np.ndarray] = queue.Queue()
        self.in_stream: sd.InputStream | None = None
        self.out_stream: sd.OutputStream | None = None
        self._out_buf = np.zeros(0, dtype=np.int16)
        self.ai_speaking = False
        self.last_speak = 0.0
        self.active = False

        self._noise_rms = 0.014
        self._pre_roll: deque[bytes] = deque(maxlen=3)
        self._gate_open_until = 0.0

    def start(self) -> None:
        if self.active:
            return
        self.active = True
        self.clear_output()
        self._noise_rms = 0.014
        self._pre_roll.clear()

        def out_cb(outdata, frames, time_info, status):
            filled = 0
            while filled < frames:
                if len(self._out_buf) == 0:
                    try:
                        self._out_buf = self.out_q.get_nowait()
                    except queue.Empty:
                        outdata[filled:, 0] = 0
                        break
                take = min(frames - filled, len(self._out_buf))
                outdata[filled:filled + take, 0] = self._out_buf[:take]
                self._out_buf = self._out_buf[take:]
                filled += take
            if filled > 0:
                self.ai_speaking = True
                self.last_speak = time.monotonic()
            elif time.monotonic() - self.last_speak > 0.20:
                self.ai_speaking = False

        def in_cb(indata, frames, time_info, status):
            if not self.active:
                return
            now = time.monotonic()
            if self.ai_speaking or (now - self.last_speak < 0.28):
                self._pre_roll.clear()
                return

            raw = indata[:, 0]
            rms = float(np.sqrt(np.mean(raw.astype(np.float32) ** 2))) / 32768.0
            pcm = raw.tobytes()
            thresh = max(0.019, self._noise_rms * 2.5)

            if rms > thresh:
                if now >= self._gate_open_until:
                    for prev in list(self._pre_roll):
                        self.loop.call_soon_threadsafe(self.on_chunk, prev)
                    self._pre_roll.clear()
                self._gate_open_until = now + 0.85
                self.loop.call_soon_threadsafe(self.on_chunk, pcm)
            elif now < self._gate_open_until:
                self.loop.call_soon_threadsafe(self.on_chunk, pcm)
            else:
                self._noise_rms = 0.96 * self._noise_rms + 0.04 * min(rms, 0.04)
                self._pre_roll.append(pcm)

        self.out_stream = sd.OutputStream(samplerate=OUT_RATE, channels=1, dtype="int16", blocksize=960, callback=out_cb)
        self.in_stream = sd.InputStream(samplerate=IN_RATE, channels=1, dtype="int16", blocksize=IN_CHUNK, callback=in_cb)
        self.out_stream.start()
        self.in_stream.start()
        log.info("LiveAudio started (in=%s, out=%s)", sd.query_devices(kind="input")["name"], sd.query_devices(kind="output")["name"])

    def play_pcm(self, pcm: bytes) -> None:
        if not self.active or not pcm:
            return
        if len(pcm) % 2 == 1:
            pcm = pcm[:-1]
        self.out_q.put(np.frombuffer(pcm, dtype=np.int16).copy())

    def clear_output(self) -> None:
        self._out_buf = np.zeros(0, dtype=np.int16)
        while not self.out_q.empty():
            try:
                self.out_q.get_nowait()
            except queue.Empty:
                break
        self.ai_speaking = False

    def stop(self) -> None:
        self.active = False
        self.clear_output()
        for s in (self.in_stream, self.out_stream):
            if s is not None:
                try:
                    s.stop()
                    s.close()
                except Exception:
                    pass
        self.in_stream = None
        self.out_stream = None


class FastLiveEngine:
    """VayuTouch Live Engine — 5-Tier Fast-Touch + 1080p Hardware OCR + Auto Mouse Tracking + Video Rough-Cut."""

    def __init__(self, api_key: str, vision: Vision, ui: OverlayHUD):
        self.api_key = api_key
        self.vision = vision
        self.ui = ui
        self.memory = MemoryStore()
        self.ocr = LocalOCR()
        self.ocr.start_background_indexer(interval_s=0.65)
        repo_root = Path(__file__).resolve().parent
        self.skill_registry = SkillRegistry(repo_root / "skills")
        self.tracker = MouseTracker(repo_root / "MOUSE_TRACKING.md", vision=vision, ocr=self.ocr)
        self.tracker.start_passive_tracking()
        self.loop = asyncio.new_event_loop()
        self.audio = LiveAudioIO(self.loop, self._on_mic)
        self.live_on = False
        self.quit_flag = False
        self.abort_event = threading.Event()
        self._consecutive_waits = 0
        self._mic_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=35)
        self._text_q: asyncio.Queue[str] = asyncio.Queue(maxsize=10)
        self._session_task: asyncio.Task | None = None
        threading.Thread(target=self._run_loop, daemon=True).start()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def _on_mic(self, pcm: bytes):
        if self.live_on:
            try:
                self._mic_q.put_nowait(pcm)
            except asyncio.QueueFull:
                pass

    def toggle(self):
        if not self.quit_flag:
            self.loop.call_soon_threadsafe(self._toggle_async)

    def send_text(self, text: str):
        clean = text.strip()
        if not clean or self.quit_flag:
            return
        if clean.lower() in ("stop", "നിർത്തൂ", "മതി", "മതി മതി"):
            self.abort_current()
            return
        if not self.live_on:
            self.toggle()
        self.loop.call_soon_threadsafe(self._enqueue_text, clean)

    def _enqueue_text(self, text: str):
        try:
            self._text_q.put_nowait(text)
        except asyncio.QueueFull:
            pass

    def abort_current(self):
        self.abort_event.set()
        self.audio.clear_output()
        self.ui.set_status("Stopped", "#F59E0B", self.live_on)

    def _toggle_async(self):
        if self.live_on:
            self.live_on = False
            self.abort_event.set()
            _chime(False)
            self.audio.stop()
            if self._session_task:
                self._session_task.cancel()
                self._session_task = None
            self.ui.set_status("Mic Off • Ctrl+Space", "#64748B", False)
            log.info("Live mode OFF")
        else:
            self.live_on = True
            self.abort_event.clear()
            self._consecutive_waits = 0
            _chime(True)
            while not self._mic_q.empty():
                try:
                    self._mic_q.get_nowait()
                except asyncio.QueueEmpty:
                    break
            self.ui.set_status("Connecting VayuTouch…", "#F59E0B", True)
            self._session_task = asyncio.create_task(self._session_loop())
            log.info("Live mode ON")

    def shutdown(self):
        self.quit_flag = True
        self.live_on = False
        self.abort_event.set()
        try:
            self.ocr.stop_background_indexer()
        except Exception:
            pass
        try:
            self.tracker.stop()
        except Exception:
            pass
        try:
            self.audio.stop()
        except Exception:
            pass

        async def _clean():
            if self._session_task:
                self._session_task.cancel()
                try:
                    await self._session_task
                except BaseException:
                    pass
            self.loop.stop()

        if self.loop.is_running():
            asyncio.run_coroutine_threadsafe(_clean(), self.loop)
        self.ui.quit_ui()

    async def _send_som_frame(self, ws) -> list[str]:
        b64, els, _fg = await asyncio.to_thread(self.vision.capture_for_agent, "active")
        await ws.send(json.dumps({"realtimeInput": {"video": {"mimeType": "image/jpeg", "data": b64}}}))
        return [e.short() for e in els[:25]]

    async def _send_stream_frame(self, ws, only_if_changed: bool = True) -> None:
        b64 = await asyncio.to_thread(self.vision.capture_live_stream_frame, only_if_changed)
        if b64:
            await ws.send(json.dumps({"realtimeInput": {"video": {"mimeType": "image/jpeg", "data": b64}}}))

    def _visible_click(
        self, px: int, py: int, clicks: int = 1, button: str = "left", track_label: str = ""
    ) -> str:
        under = self.vision.element_at_point(px, py)

        def _step(x: int, y: int):
            self.ui.move_pointer_px(x, y, False, "#00E5FF", "cursor")

        mouse.click_at(px, py, clicks=clicks, button=button, glide_s=0.055, on_step=_step)
        self.ui.move_pointer_px(px, py, True, "#22C55E", "cursor")
        rec_label = track_label or under
        if rec_label:
            self.tracker.record_click(label=rec_label, px=px, py=py, source="ai", flush_now=False)
        return under

    def _try_tier0_cached_click(self, query: str, clicks: int = 1, button: str = "left") -> dict | None:
        """Tier-0 (< 2 ms) learned click from MOUSE_TRACKING.md — verified live under target before clicking!"""
        cand = self.tracker.lookup(query, min_hits=1)
        if not cand:
            return None
        cx, cy = cand["cx"], cand["cy"]
        # Instant live safety verification so scrolled/shifted UI never causes a stale misclick
        ocr_word = self.ocr.word_at_point(cx, cy, pad=14).lower()
        q_low = query.lower()
        verified = bool(ocr_word and (q_low in ocr_word or ocr_word in q_low))
        if not verified:
            uia_under = self.vision.element_at_point(cx, cy).lower()
            verified = bool(uia_under and (q_low in uia_under or any(w in uia_under for w in q_low.split() if len(w) >= 3)))
        if not verified:
            return None
        under = self._visible_click(cx, cy, clicks=clicks, button=button, track_label=cand["label"])
        time.sleep(0.07)
        log.info("TIER0_TRACKER_HIT: %r -> (%d,%d) app=%s hits=%d", query, cx, cy, cand["app"], cand["hits"])
        return {"ok": True, "method": "TIER0_MOUSE_TRACKER", **cand, "under_cursor": under}

    def _run_video_edit(self, action: str, steps: int = 1) -> dict:
        fg = self.vision.foreground_title().lower()
        is_resolve = "davinci" in fg or "resolve" in fg
        is_premiere = "premiere" in fg
        editor = "DaVinci Resolve" if is_resolve else ("Premiere" if is_premiere else "CapCut")
        n = max(1, min(10, int(steps or 1)))

        if action == "play_pause":
            pyautogui.press("space")
        elif action == "split":
            if is_resolve:
                pyautogui.hotkey(MOD_KEY, "\\")
            elif is_premiere:
                pyautogui.hotkey(MOD_KEY, "k")
            else:
                pyautogui.hotkey(MOD_KEY, "b")
        elif action == "trim_left":
            if is_resolve:
                pyautogui.hotkey(MOD_KEY, "shift", "[")
            else:
                pyautogui.press("q")
        elif action == "trim_right":
            if is_resolve:
                pyautogui.hotkey(MOD_KEY, "shift", "]")
            else:
                pyautogui.press("w")
        elif action == "delete_clip":
            if not any(k in fg for k in ("capcut", "resolve", "davinci", "premiere", "filmora", "clipchamp", "shotcut", "kdenlive", "final cut")):
                return {"ok": False, "error": "No video editor window is active; focus CapCut or DaVinci Resolve first!"}
            pyautogui.press("backspace" if IS_MAC else "delete")
        elif action == "rough_cut_trim":
            # Fast rough-cut macro: split at playhead, skip forward ~n*1s, split again!
            split_keys = (MOD_KEY, "\\") if is_resolve else ((MOD_KEY, "k") if is_premiere else (MOD_KEY, "b"))
            pyautogui.hotkey(*split_keys)
            time.sleep(0.12)
            for _ in range(n * 5):
                pyautogui.press("right")
                time.sleep(0.02)
            pyautogui.hotkey(*split_keys)
        elif action == "jump_forward":
            for _ in range(n * 5):
                pyautogui.press("right")
                time.sleep(0.015)
        elif action == "jump_back":
            for _ in range(n * 5):
                pyautogui.press("left")
                time.sleep(0.015)
        elif action == "zoom_in":
            for _ in range(n):
                pyautogui.hotkey(MOD_KEY, "=")
                time.sleep(0.05)
        elif action == "zoom_out":
            for _ in range(n):
                pyautogui.hotkey(MOD_KEY, "-")
                time.sleep(0.05)
        elif action == "undo":
            pyautogui.hotkey(MOD_KEY, "z")
        elif action == "redo":
            pyautogui.hotkey(MOD_KEY, "shift", "z")
        else:
            return {"ok": False, "error": f"unknown video action {action}"}

        time.sleep(0.18)
        return {"ok": True, "editor": editor, "action": action, "steps": n}

    def _exec_tool_sync(self, name: str, args: dict) -> tuple[dict, bool]:
        self.abort_event.clear()
        log.info("TOOL: %s(%s)", name, json.dumps(args, ensure_ascii=False))
        self.ui.set_status(f"▶ {name}", "#38BDF8", True)

        if name != "wait_and_see":
            self._consecutive_waits = 0

        try:
            if name == "click_text":
                query = str(args.get("text", "")).strip()
                clicks = int(args.get("clicks") or 1)
                occ = int(args.get("occurrence") or 1)
                # Tier 0: Learned MOUSE_TRACKING.md (< 2 ms when verified!)
                if occ == 1:
                    t0_hit = self._try_tier0_cached_click(query, clicks=clicks)
                    if t0_hit:
                        return t0_hit, True

                # Tier 1: Background pre-indexed 1080p OCR (~2 ms warm / ~300 ms fresh, ±1 px!)
                hit = self.ocr.find_phrase(query, occurrence=occ)
                if hit:
                    under = self._visible_click(hit["cx"], hit["cy"], clicks=clicks, track_label=hit["text"])
                    time.sleep(0.08)
                    log.info("OCR_CLICK_HIT: %r -> (%d,%d) matched=%r score=%.2f", query, hit["cx"], hit["cy"], hit["text"], hit["score"])
                    return {"ok": True, "method": "OCR_1080P_EXACT", **hit, "under_cursor": under}, True

                # Tier 2: Fallback to UIA if text is an accessible label
                self.vision.scan_uia(scope="all", max_items=55, max_depth=7, time_budget_s=0.28)
                el = self.vision.find_element_by_name(query)
                if el:
                    under = self._visible_click(el.cx, el.cy, clicks=clicks, track_label=el.name or query)
                    time.sleep(0.08)
                    return {"ok": True, "method": "UIA_FALLBACK", "clicked": el.short(), "px": [el.cx, el.cy], "under_cursor": under}, True

                return {
                    "ok": False,
                    "found": False,
                    "message": f"Text '{query}' was NOT found on the 1080p screen! Do NOT click blindly — scroll or tell the user in Malayalam.",
                    "sample_visible_text": self.ocr.read_visible_text(max_lines=15),
                }, False

            if name == "click_website_result":
                rank = max(1, int(args.get("rank") or 1))
                kw = str(args.get("keyword") or "").strip()
                results = self.ocr.find_website_results(keyword=kw)
                log.info("OCR_WEBSITES_FOUND (%d): %s", len(results), [r["title"][:45] for r in results[:5]])
                if not results:
                    return {
                        "ok": False,
                        "found": False,
                        "message": "No website URLs detected on screen yet. Scroll gently or tell the user!",
                        "visible_text": self.ocr.read_visible_text(max_lines=15),
                    }, False
                chosen = results[min(rank - 1, len(results) - 1)]
                under = self._visible_click(chosen["cx"], chosen["cy"], clicks=1, track_label=chosen["title"][:36])
                time.sleep(0.22)
                return {
                    "ok": True,
                    "method": "OCR_URL_EXACT",
                    "clicked_website": chosen["title"],
                    "url": chosen["url_text"],
                    "px": [chosen["cx"], chosen["cy"]],
                    "under_cursor": under,
                }, True

            if name == "read_screen_text":
                lines = self.ocr.read_visible_text(max_lines=45)
                return {"ok": True, "lines_count": len(lines), "text_lines": lines}, False

            if name == "smart_click":
                target = str(args.get("target", "")).strip()
                clicks = int(args.get("clicks") or 1)
                btn = str(args.get("button") or "left")

                clean_ocr_q = target
                for suffix in (" button", " link", " tab", " icon", " menu", " first search result"):
                    if clean_ocr_q.lower().endswith(suffix):
                        clean_ocr_q = clean_ocr_q[:-len(suffix)].strip()

                # Tier 0: Learned MOUSE_TRACKING.md (< 2 ms when verified!)
                t0_hit = self._try_tier0_cached_click(clean_ocr_q, clicks=clicks, button=btn)
                if t0_hit:
                    return t0_hit, True

                # Tier 1: Background pre-indexed 1080p OCR exact phrase (~2 ms warm, ±1 px, 0 KB net!)
                hit = self.ocr.find_phrase(clean_ocr_q)
                if hit and hit["score"] >= 0.84:
                    under = self._visible_click(hit["cx"], hit["cy"], clicks=clicks, button=btn, track_label=hit["text"])
                    time.sleep(0.08)
                    return {"ok": True, "method": "OCR_1080P_EXACT", **hit, "under_cursor": under}, True

                # Tier 2: Windows UIA exact control (±0 px, 0 KB net!)
                self.vision.scan_uia(scope="all", max_items=55, max_depth=7, time_budget_s=0.28)
                el = self.vision.find_element_by_name(clean_ocr_q)
                if el:
                    under = self._visible_click(el.cx, el.cy, clicks=clicks, button=btn, track_label=el.name or clean_ocr_q)
                    time.sleep(0.08)
                    return {"ok": True, "method": "UIA_EXACT", "clicked": el.short(), "under_cursor": under, "px": [el.cx, el.cy]}, True

                # Tier 3: 2-Stage 2.5x Zoom Visual Grounder (fallback for graphical icons)
                self.ui.set_status(f"Locating: {target[:20]}…", "#A855F7", True)
                res = self.vision.smart_visual_ground(self.api_key, target)
                log.info("SMART_GROUND(%r) -> %s", target, res)
                if not res.get("found"):
                    return {"ok": False, "found": False, "message": f"'{target}' is NOT visible on screen."}, True

                px, py = self.vision.to_px(res["x"], res["y"])
                under = self._visible_click(px, py, clicks=clicks, button=btn, track_label=res.get("label", clean_ocr_q))
                time.sleep(0.10)
                return {"ok": True, "method": "2STAGE_ZOOM", "label": res.get("label", target), "under_cursor": under, "px": [px, py]}, True

            if name == "click_element":
                el_id = int(args["id"])
                el = self.vision.elements.get(el_id)
                if not el:
                    return {"ok": False, "error": f"Element [{el_id}] not found; use click_text or smart_click."}, True
                under = self._visible_click(
                    el.cx, el.cy, clicks=int(args.get("clicks") or 1), button=str(args.get("button") or "left"), track_label=el.name or ""
                )
                time.sleep(0.08)
                return {"ok": True, "clicked": el.short(), "under_cursor": under, "px": [el.cx, el.cy]}, True

            if name == "video_edit":
                res = self._run_video_edit(str(args.get("action", "")), int(args.get("steps") or 1))
                return res, True

            if name == "remember":
                return self.memory.remember(str(args.get("key", "")), str(args.get("value", "")), bool(args.get("permanent", True))), False

            if name == "open_app":
                app = str(args["name"]).strip()
                if app.lower() in ("chrome", "google chrome", "browser"):
                    ensure_chrome_focused(self.vision)
                    return {"ok": True, "focused": "Chrome"}, True
                if self.vision.focus_window_matching(app):
                    return {"ok": True, "focused": app}, True
                open_app_via_start_menu(app)
                return {"ok": True, "opened": app}, True

            if name == "browser_search":
                q = str(args["query_or_url"]).strip()
                ensure_chrome_focused(self.vision)
                if "new tab" not in self.vision.foreground_title().lower():
                    pyautogui.hotkey(MOD_KEY, "t")
                    time.sleep(0.22)
                pyautogui.hotkey(MOD_KEY, "l")
                time.sleep(0.08)
                type_unicode(q, press_enter=True)
                time.sleep(1.7)
                return {"ok": True, "navigated": q}, True

            if name == "click_xy":
                px, py = self.vision.to_px(args["x"], args["y"])
                under = self._visible_click(px, py, clicks=int(args.get("clicks") or 1), button=str(args.get("button") or "left"))
                time.sleep(0.25)
                return {"ok": True, "px": [px, py], "under_cursor": under}, True

            if name == "close_window":
                self.vision.scan_uia(scope="active", max_items=25, max_depth=4, time_budget_s=0.25)
                el = self.vision.find_element_by_name("Close")
                if el:
                    self._visible_click(el.cx, el.cy, clicks=1)
                    time.sleep(0.25)
                    return {"ok": True, "clicked_close_x": [el.cx, el.cy]}, True
                return {"ok": False, "error": "Close button not visible."}, True

            if name == "type_text":
                type_unicode(str(args.get("text", "")), bool(args.get("press_enter", False)))
                time.sleep(0.20)
                return {"ok": True}, True

            if name == "press_key":
                key = str(args.get("key", "")).lower().strip()
                key = {"windows": "win", "escape": "esc", "return": "enter", "control": "ctrl"}.get(key, key)
                if key == "delete":
                    return {"ok": False, "error": "Safety block: use video_edit('delete_clip') in video editors or clear_drawings for overlay."}, False
                pyautogui.press(key)
                time.sleep(0.20)
                return {"ok": True, "key": key}, True

            if name == "hotkey":
                keys = [{"windows": "win", "escape": "esc", "control": "ctrl", "return": "enter"}.get(str(k).lower().strip(), str(k).lower().strip()) for k in (args.get("keys") or [])]
                if set(keys) == {"alt", "f4"}:
                    return {"ok": False, "error": "Blocked accidental Alt+F4; use close_window() only when user asks."}, False
                pyautogui.hotkey(*keys)
                time.sleep(0.20)
                return {"ok": True, "hotkey": keys}, True

            if name == "scroll":
                raw_amt = int(args.get("amount") or 4)
                notches = max(1, min(8, raw_amt // 100 if raw_amt > 15 else raw_amt))
                mouse.scroll_vertical(-notches if args.get("direction", "down") == "down" else notches)
                time.sleep(0.22)
                return {"ok": True, "scrolled_notches": notches}, True

            if name == "wait_and_see":
                self._consecutive_waits += 1
                if self._consecutive_waits > 1:
                    return {"ok": False, "instruction": "Page is ALREADY loaded! Read screen now using read_screen_text or act immediately!"}, False
                sec = max(0.5, min(2.5, float(args.get("seconds") or 1.5)))
                time.sleep(sec)
                return {"ok": True, "foreground": self.vision.foreground_title()}, True

            if name == "write_handwriting":
                txt = str(args.get("text", "HI")).strip() or "HI"
                tgt = resolve_target(self.vision, str(args.get("target") or "auto"))
                color = str(args.get("color") or "")
                art = build_handwriting_plan(txt, color=color if color.startswith("#") else "#00E5FF")
                if tgt == "paint":
                    if color and not color.startswith("#"):
                        select_paint_tool(self.vision, tool="brush", color=color)
                    n = render_in_paint(self.ui, self.vision, art, self.abort_event, ensure_brush=True)
                    return {"ok": True, "wrote": txt, "in": "paint", "strokes": n}, True
                n = render_on_overlay(self.ui, self.vision, art)
                return {"ok": True, "wrote": txt, "in": "overlay", "strokes": n}, False

            if name == "draw_shape":
                shp = str(args.get("shape", "circle"))
                lbl = str(args.get("label") or "")
                tgt = resolve_target(self.vision, str(args.get("target") or "auto"))
                color = str(args.get("color") or "")
                art = build_shape_plan(shp, lbl)
                if tgt == "paint":
                    if color and not color.startswith("#"):
                        select_paint_tool(self.vision, tool="brush", color=color)
                    n = render_in_paint(self.ui, self.vision, art, self.abort_event, ensure_brush=True)
                    return {"ok": True, "drew": art["title"], "in": "paint", "strokes": n}, True
                n = render_on_overlay(self.ui, self.vision, art)
                return {"ok": True, "drew": art["title"], "in": "overlay", "strokes": n}, False

            if name == "select_paint_tool":
                msg = select_paint_tool(self.vision, str(args.get("tool") or "brush"), str(args.get("color") or ""))
                return {"ok": True, "detail": msg}, True

            if name == "draw_custom":
                subj = str(args.get("subject", "house"))
                tgt = resolve_target(self.vision, str(args.get("target") or "auto"))
                art = plan_drawing(self.api_key, subj, tgt)
                if tgt == "paint":
                    n = render_in_paint(self.ui, self.vision, art, self.abort_event, ensure_brush=True)
                    return {"ok": True, "drew": art.get("title"), "in": "paint", "strokes": n}, True
                n = render_on_overlay(self.ui, self.vision, art)
                return {"ok": True, "drew": art.get("title"), "in": "overlay", "strokes": n}, False

            if name == "clear_drawings":
                self.ui.clear_drawings()
                return {"ok": True, "cleared": True}, False

            if name == "undo_drawing":
                self.ui.undo_drawing()
                return {"ok": True, "undone": True}, False

            return {"ok": False, "error": f"unknown tool {name}"}, False
        except Exception as exc:
            log.warning("Tool %s error: %s", name, exc)
            return {"ok": False, "error": str(exc)}, False

    async def _session_loop(self):
        model_idx = 0
        resume_handle = None
        while self.live_on and not self.quit_flag:
            model = LIVE_MODELS[model_idx % len(LIVE_MODELS)]
            url = f"{WS_BASE}?key={self.api_key}"
            try:
                t0 = time.perf_counter()
                async with websockets.connect(
                    url, open_timeout=14, ping_interval=30, ping_timeout=60, close_timeout=4, max_size=8 * 1024 * 1024
                ) as ws:
                    setup = {
                        "setup": {
                            "model": f"models/{model}",
                            "generationConfig": {
                                "responseModalities": ["AUDIO"],
                                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": LIVE_VOICE}}},
                            },
                            "systemInstruction": {"parts": [{"text": _live_system_prompt(self.memory, self.skill_registry, self.tracker)}]},
                            "inputAudioTranscription": {},
                            "outputAudioTranscription": {},
                            "realtimeInputConfig": {"automaticActivityDetection": {"silenceDurationMs": 220}},
                            "contextWindowCompression": {"slidingWindow": {}},
                            "sessionResumption": {"handle": resume_handle} if resume_handle else {},
                            "tools": LIVE_TOOLS,
                        }
                    }
                    await ws.send(json.dumps(setup))
                    first = json.loads(await asyncio.wait_for(ws.recv(), timeout=14))
                    if "setupComplete" not in first:
                        raise RuntimeError(f"Unexpected setup response: {str(first)[:160]}")
                    log.info(
                        "VAYUTOUCH LIVE READY (%s in %.2fs) — 5-Tier Fast-Touch + %d SKILL.md Plugins + Auto MOUSE_TRACKING.md!",
                        model,
                        time.perf_counter() - t0,
                        len(self.skill_registry.skills),
                    )
                    self.audio.start()
                    self.ui.set_status("VayuTouch Live (Fast-Touch)", "#22C55E", True)

                    await self._send_stream_frame(ws, only_if_changed=False)

                    async def mic_sender():
                        while self.live_on:
                            pcm = await self._mic_q.get()
                            await ws.send(json.dumps({
                                "realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=16000", "data": base64.b64encode(pcm).decode("ascii")}}
                            }))

                    async def screen_streamer():
                        while self.live_on:
                            await asyncio.sleep(2.2)
                            await self._send_stream_frame(ws, only_if_changed=True)

                    async def text_sender():
                        while self.live_on:
                            txt = await self._text_q.get()
                            log.info("TYPED COMMAND: %s", txt)
                            await self._send_som_frame(ws)
                            await ws.send(json.dumps({
                                "clientContent": {"turns": [{"role": "user", "parts": [{"text": txt}]}], "turnComplete": True}
                            }))

                    async def receiver():
                        nonlocal resume_handle
                        async for raw in ws:
                            msg = json.loads(raw)
                            if "sessionResumptionUpdate" in msg:
                                upd = msg["sessionResumptionUpdate"]
                                if upd.get("resumable") and upd.get("newHandle"):
                                    resume_handle = upd["newHandle"]
                            if "goAway" in msg:
                                log.info("goAway received; rotating cleanly...")
                                return
                            sc = msg.get("serverContent")
                            if sc:
                                if sc.get("interrupted"):
                                    self.audio.clear_output()
                                    self.ui.set_status("VayuTouch Live (Fast-Touch)", "#22C55E", True)
                                it = sc.get("inputTranscription", {}).get("text")
                                if it:
                                    log.info("USER: %s", it)
                                ot = sc.get("outputTranscription", {}).get("text")
                                if ot:
                                    self.ui.set_status(ot.strip()[:30], "#38BDF8", True)
                                    log.info("AI: %s", ot)
                                mt = sc.get("modelTurn")
                                if mt:
                                    for p in mt.get("parts", []):
                                        inline = p.get("inlineData")
                                        if inline and inline.get("data") and inline.get("mimeType", "").startswith("audio/"):
                                            self.audio.play_pcm(base64.b64decode(inline["data"]))
                                if sc.get("turnComplete"):
                                    self.ui.set_status("VayuTouch Live (Fast-Touch)", "#22C55E", True)

                            tc = msg.get("toolCall")
                            if tc:
                                responses = []
                                need_frame = False
                                need_full_som = False
                                for fc in tc.get("functionCalls", []):
                                    res, nf = await asyncio.to_thread(self._exec_tool_sync, fc["name"], fc.get("args") or {})
                                    if nf:
                                        need_frame = True
                                        if fc["name"] in ("look_at_screen", "wait_and_see"):
                                            need_full_som = True
                                    responses.append({"id": fc.get("id", ""), "name": fc["name"], "response": res})
                                if need_full_som:
                                    els = await self._send_som_frame(ws)
                                    if responses:
                                        responses[-1]["response"]["visible_elements"] = els[:18]
                                elif need_frame:
                                    # Fast ~18 ms JPEG visual refresh (saves ~330 ms UIA block on every click!)
                                    await self._send_stream_frame(ws, only_if_changed=False)
                                await ws.send(json.dumps({"toolResponse": {"functionResponses": responses}}))

                    tasks = [
                        asyncio.create_task(mic_sender()),
                        asyncio.create_task(screen_streamer()),
                        asyncio.create_task(text_sender()),
                        asyncio.create_task(receiver()),
                    ]
                    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for t in pending:
                        t.cancel()
                    for t in done:
                        exc = t.exception()
                        if exc and not isinstance(exc, asyncio.CancelledError):
                            raise exc
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if not self.live_on or self.quit_flag:
                    break
                log.warning("Live %s hiccup (%s) — switching/reconnecting...", model, str(exc)[:100])
                model_idx += 1
                resume_handle = None
                self.audio.stop()
                self.ui.set_status("Reconnecting…", "#F59E0B", True)
                await asyncio.sleep(0.7)
        self.audio.stop()

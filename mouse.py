"""mouse.py — Cross-Platform Precision Ballistic Mouse Engine (Windows SendInput + macOS/Ubuntu).

- On Windows 11: Uses native 64-bit Win32 `SendInput` with 65535 virtual-desktop physical
  pixel mapping (zero DPI drift at 125%/130%/150% scaling!) and explicit stroke-commit
  delays for crisp WinUI 3 MS Paint strokes.
- On macOS & Ubuntu/Linux: Uses Fitts's-Law eased `pyautogui` movements, clicks, wheel
  scrolling, and clean stroke drawing.
"""

from __future__ import annotations

import ctypes
import math
import sys
import threading
import time

import pyautogui

IS_WIN = sys.platform == "win32"

if IS_WIN:
    from ctypes import wintypes

    INPUT_MOUSE = 0
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010
    MOUSEEVENTF_MIDDLEDOWN = 0x0020
    MOUSEEVENTF_MIDDLEUP = 0x0040
    MOUSEEVENTF_WHEEL = 0x0800
    MOUSEEVENTF_VIRTUALDESK = 0x4000
    MOUSEEVENTF_ABSOLUTE = 0x8000

    SM_XVIRTUALSCREEN = 76
    SM_YVIRTUALSCREEN = 77
    SM_CXVIRTUALSCREEN = 78
    SM_CYVIRTUALSCREEN = 79

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

    _user32 = ctypes.windll.user32
    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _user32.SendInput.restype = wintypes.UINT

    def get_cursor_pos() -> tuple[int, int]:
        pt = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(pt))
        return int(pt.x), int(pt.y)

    def _abs_coords(px: int, py: int) -> tuple[int, int]:
        vx = _user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        vy = _user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        vw = max(1, _user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
        vh = max(1, _user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
        ax = int(round((px - vx) * 65535.0 / max(1, vw - 1)))
        ay = int(round((py - vy) * 65535.0 / max(1, vh - 1)))
        return max(0, min(65535, ax)), max(0, min(65535, ay))

    def _send_mouse(px: int, py: int, flags: int, data: int = 0) -> None:
        ax, ay = _abs_coords(px, py)
        inp = _INPUT(
            type=INPUT_MOUSE,
            union=_INPUT_UNION(
                mi=_MOUSEINPUT(
                    dx=ax,
                    dy=ay,
                    mouseData=data & 0xFFFFFFFF,
                    dwFlags=flags | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))

    def move_smooth(px: int, py: int, duration: float = 0.055, on_step=None) -> None:
        """Fast Fitts's-Law ballistic eased glide from current cursor position to (px, py)."""
        sx, sy = get_cursor_pos()
        dist = math.hypot(px - sx, py - sy)
        if dist < 2:
            _send_mouse(px, py, MOUSEEVENTF_MOVE)
            if on_step:
                on_step(px, py)
            return
        steps = max(3, min(14, int(dist / 65) + 3))
        dt = max(0.003, duration / steps)
        for i in range(1, steps + 1):
            t = i / steps
            ease = 1.0 - (1.0 - t) ** 2.4
            cx = int(round(sx + (px - sx) * ease))
            cy = int(round(sy + (py - sy) * ease))
            _send_mouse(cx, cy, MOUSEEVENTF_MOVE)
            if on_step and (i % 3 == 0 or i == steps):
                on_step(cx, cy)
            time.sleep(dt)

    def click_at(px: int, py: int, clicks: int = 1, button: str = "left", glide_s: float = 0.055, on_step=None) -> None:
        """Ballistically glides cursor to exact physical (px, py) and executes ultra-fast click(s)."""
        move_smooth(px, py, duration=glide_s, on_step=on_step)
        time.sleep(0.008)
        if button == "right":
            dn, up = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
        elif button == "middle":
            dn, up = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
        else:
            dn, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
        for i in range(max(1, clicks)):
            _send_mouse(px, py, MOUSEEVENTF_MOVE | dn)
            time.sleep(0.014)
            _send_mouse(px, py, MOUSEEVENTF_MOVE | up)
            if i + 1 < clicks:
                time.sleep(0.045)

    def scroll_vertical(delta_notches: int) -> None:
        x, y = get_cursor_pos()
        _send_mouse(x, y, MOUSEEVENTF_WHEEL, data=int(delta_notches) * 120)

    def draw_paint_stroke(
        points: list[tuple[int, int]],
        abort_event: threading.Event | None = None,
        on_step=None,
    ) -> None:
        """Draws ONE clean, independent stroke in MS Paint with explicit Win32 commit delays."""
        if len(points) < 2:
            return
        x0, y0 = int(points[0][0]), int(points[0][1])
        _send_mouse(x0, y0, MOUSEEVENTF_MOVE)
        if on_step:
            on_step(x0, y0)
        time.sleep(0.035)
        _send_mouse(x0, y0, MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTDOWN)
        time.sleep(0.030)
        try:
            lx, ly = x0, y0
            for idx, (px, py) in enumerate(points[1:], 1):
                if abort_event and abort_event.is_set():
                    break
                nx, ny = int(px), int(py)
                dist = math.hypot(nx - lx, ny - ly)
                sub = max(1, int(dist / 7))
                for s in range(1, sub + 1):
                    ix = int(round(lx + (nx - lx) * (s / sub)))
                    iy = int(round(ly + (ny - ly) * (s / sub)))
                    _send_mouse(ix, iy, MOUSEEVENTF_MOVE)
                    time.sleep(0.004)
                lx, ly = nx, ny
                if on_step and (idx % 4 == 0 or idx == len(points) - 1):
                    on_step(lx, ly)
            time.sleep(0.025)
        finally:
            _send_mouse(lx, ly, MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTUP)
            time.sleep(0.055)
else:
    # ---- macOS & Ubuntu/Linux Cross-Platform Backend ----
    def get_cursor_pos() -> tuple[int, int]:
        p = pyautogui.position()
        return int(p.x), int(p.y)

    def move_smooth(px: int, py: int, duration: float = 0.055, on_step=None) -> None:
        sx, sy = get_cursor_pos()
        dist = math.hypot(px - sx, py - sy)
        if dist < 2:
            pyautogui.moveTo(px, py, _pause=False)
            if on_step:
                on_step(px, py)
            return
        steps = max(3, min(12, int(dist / 75) + 3))
        dt = max(0.003, duration / steps)
        for i in range(1, steps + 1):
            t = i / steps
            ease = 1.0 - (1.0 - t) ** 2.4
            cx = int(round(sx + (px - sx) * ease))
            cy = int(round(sy + (py - sy) * ease))
            pyautogui.moveTo(cx, cy, _pause=False)
            if on_step and (i % 3 == 0 or i == steps):
                on_step(cx, cy)
            time.sleep(dt)

    def click_at(px: int, py: int, clicks: int = 1, button: str = "left", glide_s: float = 0.055, on_step=None) -> None:
        move_smooth(px, py, duration=glide_s, on_step=on_step)
        time.sleep(0.008)
        pyautogui.click(x=px, y=py, clicks=max(1, clicks), interval=0.05, button=button, _pause=False)

    def scroll_vertical(delta_notches: int) -> None:
        mult = 2 if sys.platform == "darwin" else 3
        pyautogui.scroll(int(delta_notches) * mult, _pause=False)

    def draw_paint_stroke(
        points: list[tuple[int, int]],
        abort_event: threading.Event | None = None,
        on_step=None,
    ) -> None:
        if len(points) < 2:
            return
        x0, y0 = int(points[0][0]), int(points[0][1])
        pyautogui.moveTo(x0, y0, _pause=False)
        if on_step:
            on_step(x0, y0)
        time.sleep(0.025)
        pyautogui.mouseDown(x=x0, y=y0, button="left", _pause=False)
        try:
            lx, ly = x0, y0
            for idx, (px, py) in enumerate(points[1:], 1):
                if abort_event and abort_event.is_set():
                    break
                nx, ny = int(px), int(py)
                pyautogui.moveTo(nx, ny, _pause=False)
                lx, ly = nx, ny
                if on_step and (idx % 4 == 0 or idx == len(points) - 1):
                    on_step(lx, ly)
                time.sleep(0.006)
        finally:
            pyautogui.mouseUp(x=lx, y=ly, button="left", _pause=False)
            time.sleep(0.04)

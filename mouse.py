"""mouse.py — Native Win32 SendInput Precision Mouse Engine (DPI-V2 Physical Pixels).

Why native Win32 SendInput instead of pyautogui.mouseDown/moveTo:
- Exact 65535 virtual-desktop physical pixel mapping (zero DPI drift at 125%/130%/150%!).
- Clean, explicit MOUSEEVENTF_LEFTDOWN / MOVE / LEFTUP timing with stroke-commit
  delays so Windows 11 WinUI 3 MS Paint NEVER drops clicks or connects separate
  strokes into scribbles!
- Smooth ease-in/ease-out visible pointer glide before every click so the user
  always sees the cursor move naturally to the target.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import threading
import time

# Win32 constants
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
    px_points: list[tuple[int, int]],
    step_delay: float = 0.007,
    abort_event: threading.Event | None = None,
    on_step=None,
) -> None:
    """Draws ONE crisp, cleanly separated mouse-drag stroke inside MS Paint / any app!

    Includes settle delays before press, after press, before release, and after release
    so WinUI 3 MS Paint NEVER merges two separate strokes into a stray connecting line!
    """
    if len(px_points) < 2:
        return
    x0, y0 = px_points[0]
    # 1. Lift-free move to start point & settle
    move_smooth(x0, y0, duration=0.05)
    _send_mouse(x0, y0, MOUSEEVENTF_MOVE)
    time.sleep(0.035)

    # 2. Press & hold at exact start point
    _send_mouse(x0, y0, MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTDOWN)
    time.sleep(0.030)
    try:
        for i, (px, py) in enumerate(px_points[1:], 1):
            if abort_event and abort_event.is_set():
                break
            _send_mouse(px, py, MOUSEEVENTF_MOVE)
            if on_step and (i % 4 == 0 or i == len(px_points) - 1):
                on_step(px, py)
            time.sleep(step_delay)
    finally:
        # 3. Settle at end point, release cleanly, and WAIT so Paint commits the stroke!
        xe, ye = px_points[-1]
        _send_mouse(xe, ye, MOUSEEVENTF_MOVE)
        time.sleep(0.025)
        _send_mouse(xe, ye, MOUSEEVENTF_MOVE | MOUSEEVENTF_LEFTUP)
        time.sleep(0.055)

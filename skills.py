"""skills.py — Instant 0.1s Fast-Path Local Skills (Zero LLM Wait!).

Handles frequent desktop commands immediately before touching the network:
- Open new browser tab (focuses Chrome or launches it via Start Menu + Ctrl+T)
- Direct Google search in Chrome ("11 labs സെർച്ച് ചെയ്യൂ", "search X")
- Scroll up / down / close tab / go back / go forward
- Clear / Undo screen overlay drawings
- Instant human-pen drawing of a button / house / car on screen overlay
Returns a Malayalam confirmation string if handled, or None to delegate to the
Autonomous Multi-Step Agent (for flights, multi-step tasks, clicking specific
buttons, Paint drawings, etc.).
"""

from __future__ import annotations

import ctypes
import logging
import re
import shutil
import subprocess
import sys
import time

import pyautogui

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
MOD_KEY = "command" if IS_MAC else "ctrl"

if IS_WIN:
    from ctypes import wintypes

from artist import plan_drawing, render_in_paint, render_on_overlay
from overlay import OverlayHUD
from vision import Vision

log = logging.getLogger("VayuTouch.skills")


def set_clipboard_text(text: str) -> None:
    if not IS_WIN:
        if IS_MAC:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=False)
            return
        for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"], ["wl-copy"]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, input=text.encode("utf-8"), check=False)
                return
        return
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p

    raw = (text + "\0").encode("utf-16-le")
    for _ in range(5):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        raise RuntimeError("Could not open clipboard")
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
        ptr = kernel32.GlobalLock(handle)
        ctypes.memmove(ptr, raw, len(raw))
        kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(CF_UNICODETEXT, handle)
    finally:
        user32.CloseClipboard()


def type_unicode(text: str, press_enter: bool = False) -> None:
    if text.isascii() and len(text) <= 80 and "\n" not in text:
        pyautogui.write(text, interval=0.008)
    else:
        set_clipboard_text(text)
        pyautogui.hotkey(MOD_KEY, "v")
    if press_enter:
        time.sleep(0.05)
        pyautogui.press("enter")


def open_app_via_start_menu(app_name: str) -> None:
    """Opens an app via OS native launcher GUI (Start Menu on Win, Spotlight on macOS, Super/Launcher on Ubuntu)."""
    if IS_WIN:
        pyautogui.press("win")
        time.sleep(0.45)
        type_unicode(app_name, press_enter=True)
        time.sleep(1.1)
    elif IS_MAC:
        pyautogui.hotkey("command", "space")
        time.sleep(0.35)
        type_unicode(app_name, press_enter=True)
        time.sleep(1.0)
    else:
        pyautogui.press("win")
        time.sleep(0.45)
        type_unicode(app_name, press_enter=True)
        time.sleep(1.0)


def ensure_chrome_focused(vision: Vision) -> bool:
    for kw in ("google chrome", "chrome", "microsoft edge", "brave", "firefox", "safari"):
        if vision.focus_window_matching(kw):
            return True
    open_app_via_start_menu("Google Chrome" if IS_MAC else "Chrome")
    time.sleep(0.4)
    return bool(vision.focus_window_matching("chrome"))


def try_fast_skill(text: str, vision: Vision, ui: OverlayHUD, api_key: str) -> str | None:
    """Returns short Malayalam reply if handled instantly, else None."""
    raw = text.strip()
    low = raw.lower()

    # Never hijack complex multi-step requests (flights, prices, booking, reading results, clicking)
    multi_step_hints = (
        "flight", "ഫ്ലൈറ്റ്", "വിമാനം", "ticket", "ടിക്കറ്റ്", "പറഞ്ഞു തരൂ", "നോക്കി പറ",
        "price", "വില", "download", "ഡൗൺലോഡ്", "install", "blender", "ബ്ലെൻഡർ",
        "color", "നിറം", "കളർ", "click", "ക്ലിക്ക്", "ഞെക്കൂ", "അമർത്തൂ", "drive", "ഡ്രൈവ്",
        "github", "ഗിറ്റബ്", "code", "കോഡ്", "mind map", "മൈൻഡ് മാപ്പ്",
    )
    if any(h in low for h in multi_step_hints):
        return None

    # 1. Clear / Erase screen overlay drawings
    if any(k in low for k in ("clear screen", "erase screen", "മായ്ച്ചു കള", "മായ്ക്കൂ", "ക്ലിയർ ചെയ്യൂ")):
        ui.clear_drawings()
        return "സ്ക്രീനിലെ വരകൾ മുഴുവൻ മായ്ച്ചു."

    if low in ("undo", "അൺഡു", "തിരിച്ചു വിടൂ"):
        ui.undo_drawing()
        return "അവസാന വര മാറ്റി."

    # 2. Instant Scroll
    if any(k in low for k in ("scroll down", "താഴേക്ക് സ്ക്രോൾ", "താഴോട്ട് സ്ക്രോൾ")):
        pyautogui.scroll(-600)
        return "താഴേക്ക് സ്ക്രോൾ ചെയ്തു."
    if any(k in low for k in ("scroll up", "മുകളിലേക്ക് സ്ക്രോൾ", "മേലോട്ട് സ്ക്രോൾ")):
        pyautogui.scroll(600)
        return "മുകളിലേക്ക് സ്ക്രോൾ ചെയ്തു."

    # 3. Instant App Open / Focus (NEVER opens extra tabs!)
    open_words = ("open", "launch", "start", "തുറക്കൂ", "ഓപ്പൺ", "എടുക്കൂ", "ഓൺ ആക്കൂ")
    if any(w in low for w in open_words) and not any(
        k in low for k in ("tab", "ടാബ്", "search", "സെർച്ച്", "വരയ്ക്കൂ", "draw", "in ", "ൽ ", "ഇൽ ")
    ):
        app_map = [
            (("chrome", "ക്രോം", "browser", "ബ്രൗസർ"), "Chrome", "ക്രോം തുറന്നു."),
            (("paint", "പെയിന്റ്", "പെയിൻറ്"), "Paint", "പെയിന്റ് തുറന്നു."),
            (("file explorer", "file manager", "ഫയൽ എക്സ്പ്ലോറർ", "ഫയൽ മാനേജർ"), "File Explorer", "ഫയൽ എക്സ്പ്ലോറർ തുറന്നു."),
            (("notepad", "നോട്ട്പാഡ്"), "Notepad", "നോട്ട്പാഡ് തുറന്നു."),
            (("settings", "സെറ്റിംഗ്സ്"), "Settings", "സെറ്റിംഗ്സ് തുറന്നു."),
            (("calculator", "കാൽക്കുലേറ്റർ"), "Calculator", "കാൽക്കുലേറ്റർ തുറന്നു."),
            (("spotify", "സ്പോട്ടിഫൈ"), "Spotify", "സ്പോട്ടിഫൈ തുറന്നു."),
            (("whatsapp", "വാട്സാപ്പ്", "വാട്സ്ആപ്പ്"), "WhatsApp", "വാട്സാപ്പ് തുറന്നു."),
            (("vs code", "vscode", "വി എസ് കോഡ്"), "Visual Studio Code", "വി എസ് കോഡ് തുറന്നു."),
        ]
        for keys, app_name, reply in app_map:
            if any(k in low for k in keys):
                if app_name == "Chrome":
                    ensure_chrome_focused(vision)
                elif not vision.focus_window_matching(app_name):
                    open_app_via_start_menu(app_name)
                return reply

    # 4. Instant New Tab
    if any(k in low for k in ("new tab", "പുതിയ ടാബ്", "ന്യൂ ടാബ്")) and not any(
        k in low for k in ("search", "സെർച്ച്", "തിരയൂ", "open ")
    ):
        ensure_chrome_focused(vision)
        pyautogui.hotkey("ctrl", "t")
        return "പുതിയ ടാബ് തുറന്നു."

    # 5. Instant Close Tab
    if low in ("close tab", "ടാബ് അടയ്ക്കൂ", "ഈ ടാബ് അടയ്ക്കൂ"):
        pyautogui.hotkey("ctrl", "w")
        return "ടാബ് അടച്ചു."

    # 6. Instant Direct Search (e.g., "11 labs സെർച്ച് ചെയ്യൂ", "search elevenlabs")
    m_en = re.match(r"^(?:please\s+)?search\s+(?:for\s+)?(.+?)(?:\s+on\s+google)?$", raw, re.IGNORECASE)
    m_ml = re.match(r"^(?:സെർച്ച് ബാറിൽ പോയി\s+)?(.+?)\s*(?:സെർച്ച് ചെയ്യൂ|സെർച്ച് ആക്കൂ|തിരയൂ)$", raw)
    query = None
    if m_en:
        query = m_en.group(1).strip()
    elif m_ml:
        query = m_ml.group(1).strip()
        query = re.sub(r"^(?:ഗൂഗിളിൽ|ക്രോമിൽ)\s+", "", query).strip()

    if query and 2 <= len(query) <= 70:
        query = re.sub(r"11\s*ലാബ്സ്|ഇലവൻ\s*ലാബ്സ്", "ElevenLabs", query, flags=re.IGNORECASE)
        ensure_chrome_focused(vision)
        # Reuse existing New Tab instead of spamming extra tabs!
        if "new tab" not in vision.foreground_title().lower():
            pyautogui.hotkey("ctrl", "t")
            time.sleep(0.22)
        pyautogui.hotkey("ctrl", "l")
        time.sleep(0.08)
        type_unicode(query, press_enter=True)
        return f"{query} സെർച്ച് ചെയ്തു."

    # 6. Instant Human-Like Pen Drawing on Screen Overlay (button / house / car)
    if any(k in low for k in ("വരയ്ക്കൂ", "draw")) and not any(k in low for k in ("paint", "പെയിന്റ്")):
        fg = vision.foreground_title().lower()
        target = "paint" if "paint" in fg else "overlay"
        if any(k in low for k in ("ബട്ടൺ", "ബട്ടൻ", "button")):
            art = plan_drawing(api_key, raw, target)
            if target == "paint":
                render_in_paint(ui, vision, art)
                return "പെയിന്റിൽ ബട്ടൺ വരച്ചു."
            render_on_overlay(ui, vision, art)
            return "ഇതാ, പെൻ ഉപയോഗിച്ച് സ്ക്രീനിൽ ബട്ടൺ വരച്ചു."
        if any(k in low for k in ("വീട്", "house")):
            art = plan_drawing(api_key, "house", target)
            if target == "paint":
                render_in_paint(ui, vision, art)
                return "പെയിന്റിൽ വീട് വരച്ചു."
            render_on_overlay(ui, vision, art)
            return "ഇതാ, സ്ക്രീനിൽ ഒരു വീട് വരച്ചു."
        if any(k in low for k in ("കാർ", "car")):
            art = plan_drawing(api_key, "car", target)
            if target == "paint":
                render_in_paint(ui, vision, art)
                return "പെയിന്റിൽ കാർ വരച്ചു."
            render_on_overlay(ui, vision, art)
            return "ഇതാ, സ്ക്രീനിൽ ഒരു കാർ വരച്ചു."

    return None

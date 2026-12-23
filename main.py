"""main.py — VayuTouch Entrypoint (Windows 11, macOS & Ubuntu/Linux).

Usage (CMD / Terminal):
  python main.py              Start live voice mode (prompts for Gemini API key once!)
  python main.py --manual     Start with mic paused (press Ctrl+Space when ready)
  python main.py --reset-key  Update your saved encrypted Gemini API key

Controls:
  Ctrl + Space       : Live Voice ON / OFF (noise-gated!)
  HUD Input Box      : Type any command + Enter
  Clear Button       : Erase persistent screen drawings
  Ctrl + Shift + Q   : Quit cleanly
  Console X / Ctrl+C : INSTANT STOP!
"""

from __future__ import annotations

import ctypes
import sys
import threading

IS_WIN = sys.platform == "win32"

# ---- Enable Per-Monitor DPI Awareness V2 on Windows BEFORE GUI / capture imports ----
if IS_WIN:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

import pyautogui

from config import APP_NAME, APP_VERSION, close_http_client, load_api_key, setup_logging
from live_engine import FastLiveEngine
from overlay import OverlayHUD
from vision import Vision

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.012


def _hotkey_loop_windows(on_toggle, on_quit, log):
    from ctypes import wintypes

    WM_HOTKEY = 0x0312
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000
    VK_SPACE = 0x20
    VK_Q = 0x51
    HOTKEY_TOGGLE = 1
    HOTKEY_QUIT = 2

    user32 = ctypes.windll.user32
    ok1 = user32.RegisterHotKey(None, HOTKEY_TOGGLE, MOD_CONTROL | MOD_NOREPEAT, VK_SPACE)
    ok2 = user32.RegisterHotKey(None, HOTKEY_QUIT, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_Q)
    log.info("Hotkeys registered: Ctrl+Space=%s, Ctrl+Shift+Q=%s", bool(ok1), bool(ok2))
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == WM_HOTKEY:
            if msg.wParam == HOTKEY_TOGGLE:
                on_toggle()
            elif msg.wParam == HOTKEY_QUIT:
                on_quit()
                break
    user32.UnregisterHotKey(None, HOTKEY_TOGGLE)
    user32.UnregisterHotKey(None, HOTKEY_QUIT)


def _hotkey_loop_posix(on_toggle, on_quit, log):
    try:
        from pynput import keyboard

        hotkeys = {
            "<ctrl>+<space>": on_toggle,
            "<ctrl>+<shift>+q": on_quit,
        }
        if sys.platform == "darwin":
            hotkeys["<cmd>+<shift>+<space>"] = on_toggle
        with keyboard.GlobalHotKeys(hotkeys) as listener:
            log.info("Cross-platform hotkeys registered (Ctrl+Space, Ctrl+Shift+Q)")
            listener.join()
    except Exception as exc:
        log.warning("Global hotkeys unavailable (%s) — use the Liquid Glass HUD Mic/Close buttons.", exc)


def main():
    if "--help" in sys.argv or "-h" in sys.argv:
        print(
            "VayuTouch — Cross-Platform Live Voice & 5-Tier Fast-Touch Desktop AI\n"
            "Supports Windows 11, macOS, and Ubuntu/Linux\n\n"
            "Usage:\n"
            "  python main.py              Start VayuTouch in live voice mode (default)\n"
            "  python main.py --manual     Start with mic paused (press Ctrl+Space to speak)\n"
            "  python main.py --reset-key  Re-enter and update your saved Gemini API key\n"
        )
        return

    log = setup_logging()
    log.info("Starting %s v%s on %s (5-Tier Fast-Touch + Live Voice)...", APP_NAME, APP_VERSION, sys.platform)
    force_reset = "--reset-key" in sys.argv
    api_key = load_api_key(interactive=True, force_reset=force_reset)
    vision = Vision()

    eng_box: list[FastLiveEngine] = []
    ui_box: list[OverlayHUD] = []

    def toggle_live():
        if eng_box:
            eng_box[0].toggle()

    def on_text(txt: str):
        if eng_box:
            eng_box[0].send_text(txt)

    def clear_screen():
        if ui_box:
            ui_box[0].clear_drawings()

    def stop_task():
        if eng_box:
            eng_box[0].abort_current()

    def quit_all():
        log.info("Shutting down %s cleanly...", APP_NAME)
        if eng_box:
            eng_box[0].shutdown()
        close_http_client()

    ui = OverlayHUD(vision, toggle_live, on_text, clear_screen, stop_task, quit_all)
    ui_box.append(ui)

    eng = FastLiveEngine(api_key, vision, ui)
    eng_box.append(eng)

    hk_fn = _hotkey_loop_windows if IS_WIN else _hotkey_loop_posix
    threading.Thread(target=hk_fn, args=(toggle_live, quit_all, log), daemon=True).start()

    if "--manual" not in sys.argv:
        ui.root.after(250, eng.toggle)

    log.info("%s v%s ready! Speak directly or type in HUD. Close this window or Ctrl+C to STOP.", APP_NAME, APP_VERSION)
    try:
        ui.run()
    except KeyboardInterrupt:
        quit_all()


if __name__ == "__main__":
    main()

"""config.py — Cross-Platform Configuration, Pooled HTTP Client & Secure Key Storage.

Supports Windows 11, macOS, and Ubuntu/Linux!
Zero API keys are ever stored in the repository. One FREE Google Gemini API key
powers everything (Live Voice, Vision, Smart Clicking, Drawing & Video Editing):
  - Windows : Encrypted via Windows DPAPI (%APPDATA%\\VayuTouch\\gemini.dpapi)
  - macOS   : Saved via macOS Keychain (or 0600 ~/Library/Application Support/VayuTouch/gemini.key)
  - Ubuntu  : Saved with 0600 owner-only permissions (~/.config/VayuTouch/gemini.key)
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
from pathlib import Path
import subprocess
import sys

import httpx

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

APP_NAME = "VayuTouch"
APP_VERSION = "1.1.0"


def _resolve_app_dir() -> Path:
    if IS_WIN:
        return Path(os.environ.get("APPDATA", Path.home())) / "VayuTouch"
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / "VayuTouch"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "VayuTouch"


APP_DIR = _resolve_app_dir()
APP_DIR.mkdir(parents=True, exist_ok=True)
TTS_CACHE_DIR = APP_DIR / "tts_cache"
TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
KEY_FILE = APP_DIR / ("gemini.dpapi" if IS_WIN else "gemini.key")
LOG_FILE = APP_DIR / "vayutouch.log"

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

LIVE_MODELS = (
    os.environ.get("VAYUTOUCH_LIVE_MODEL", "gemini-3.8-live"),
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-latest",
)
LIVE_VOICE = os.environ.get("VAYUTOUCH_LIVE_VOICE", "Puck")
WS_BASE = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)

FAST_MODEL = os.environ.get("VAYUTOUCH_FAST_MODEL", "gemini-3.5-flash-lite")
SMART_MODEL = os.environ.get("VAYUTOUCH_SMART_MODEL", "gemini-3.8-flash")
STT_MODELS = (
    os.environ.get("VAYUTOUCH_STT_MODEL", "gemini-3.5-flash-lite"),
    "gemini-3.1-flash-lite",
)
TTS_MODELS = (
    os.environ.get("VAYUTOUCH_TTS_MODEL", "gemini-3.8-flash-tts"),
    "gemini-3.8-flash-lite-tts",
)

CAPTURE_MAX_W = 960
CAPTURE_QUALITY = 58
IN_RATE = 16000
VAD_FRAME_MS = 30
VAD_SILENCE_S = 0.55
VAD_MIN_SPEECH_S = 0.25
VAD_MAX_SPEECH_S = 14.0
MAX_AGENT_STEPS = 15

_HTTP_CLIENT: httpx.Client | None = None
_VOICE_HTTP_CLIENT: httpx.Client | None = None


def http_client() -> httpx.Client:
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None or _HTTP_CLIENT.is_closed:
        _HTTP_CLIENT = httpx.Client(
            timeout=httpx.Timeout(24.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=6, max_connections=12),
        )
    return _HTTP_CLIENT


def voice_http_client() -> httpx.Client:
    global _VOICE_HTTP_CLIENT
    if _VOICE_HTTP_CLIENT is None or _VOICE_HTTP_CLIENT.is_closed:
        _VOICE_HTTP_CLIENT = httpx.Client(
            timeout=httpx.Timeout(18.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=4, max_connections=8),
        )
    return _VOICE_HTTP_CLIENT


def close_http_client() -> None:
    global _HTTP_CLIENT, _VOICE_HTTP_CLIENT
    for c in (_HTTP_CLIENT, _VOICE_HTTP_CLIENT):
        if c is not None and not c.is_closed:
            try:
                c.close()
            except Exception:
                pass
    _HTTP_CLIENT = None
    _VOICE_HTTP_CLIENT = None


def setup_logging() -> logging.Logger:
    handlers: list[logging.Handler] = [logging.FileHandler(LOG_FILE, encoding="utf-8")]
    if sys.stdout and hasattr(sys.stdout, "write"):
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
        force=True,
    )
    return logging.getLogger("VayuTouch")


# ---- Cross-Platform Secure API Key Storage ----
if IS_WIN:
    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def dpapi_protect(data: bytes) -> bytes:
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DATA_BLOB()
        if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), APP_NAME, None, None, None, 0, ctypes.byref(blob_out)
        ):
            raise OSError("CryptProtectData failed")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)

    def dpapi_unprotect(data: bytes) -> bytes:
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DATA_BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        ):
            raise OSError("CryptUnprotectData failed")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def save_api_key(key: str) -> None:
    clean = key.strip()
    if not clean:
        raise ValueError("API key cannot be empty")
    if IS_WIN:
        KEY_FILE.write_bytes(dpapi_protect(clean.encode("utf-8")))
        return
    if IS_MAC:
        try:
            subprocess.run(
                ["security", "add-generic-password", "-U", "-s", "VayuTouch", "-a", "GEMINI_API_KEY", "-w", clean],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except Exception:
            pass
    KEY_FILE.write_text(clean, encoding="utf-8")
    try:
        os.chmod(KEY_FILE, 0o600)
    except Exception:
        pass


def _load_saved_key() -> str:
    if IS_WIN:
        if KEY_FILE.exists():
            try:
                return dpapi_unprotect(KEY_FILE.read_bytes()).decode("utf-8").strip()
            except Exception:
                return ""
        return ""
    if IS_MAC:
        try:
            res = subprocess.run(
                ["security", "find-generic-password", "-s", "VayuTouch", "-a", "GEMINI_API_KEY", "-w"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    if KEY_FILE.exists():
        try:
            return KEY_FILE.read_text(encoding="utf-8").strip()
        except Exception:
            return ""
    return ""


def _read_dotenv_key() -> str:
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return ""
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip() in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
                val = v.strip().strip('"').strip("'")
                if val and "your_gemini_api_key" not in val.lower():
                    return val
    except Exception:
        pass
    return ""


def verify_gemini_key(key: str) -> tuple[bool, str]:
    """Quickly checks that the pasted Google Gemini API key is active & accepted."""
    try:
        r = httpx.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": key, "pageSize": 1},
            timeout=8.0,
        )
        if r.status_code == 200:
            return True, "Verified! Gemini API key is active."
        if r.status_code in (400, 401, 403):
            msg = r.text[:160].replace("\n", " ")
            return False, f"Google rejected this key (HTTP {r.status_code}): {msg}"
        return True, f"Saved (HTTP {r.status_code} temporary notice)."
    except Exception as exc:
        return True, f"Saved offline (could not verify right now: {exc})."


def load_api_key(interactive: bool = False, force_reset: bool = False) -> str:
    if not force_reset:
        env_key = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
        if env_key:
            return env_key
        dotenv_key = _read_dotenv_key()
        if dotenv_key:
            return dotenv_key
        saved = _load_saved_key()
        if saved:
            return saved

    if interactive:
        store_desc = (
            f"Windows DPAPI ({KEY_FILE})"
            if IS_WIN
            else ("macOS Keychain" if IS_MAC else f"0600 local keyfile ({KEY_FILE})")
        )
        print("\n" + "=" * 74)
        print("  VayuTouch — One-Time Google Gemini API Key Setup")
        print("=" * 74)
        print("  One FREE Google Gemini API key powers EVERYTHING (Voice + Vision +")
        print("  Smart Clicking + Drawing + Video Rough-Cut Editing)!")
        print()
        print("  Step 1: Open https://aistudio.google.com/apikey in your browser")
        print("  Step 2: Click 'Create API key' and copy it")
        print("  Step 3: Paste it below and press Enter")
        print()
        print(f"  Saved securely via: {store_desc}")
        print("  You will NEVER need to enter it again!")
        print("  (Run `python main.py --reset-key` anytime to change your key.)")
        print("=" * 74)
        while True:
            entered = input("\n  Paste your Google GEMINI_API_KEY: ").strip().strip('"').strip("'")
            if len(entered) < 15:
                print("  [!] That looks too short to be a valid Gemini API key. Please try again.")
                continue
            print("  Checking key with Google Gemini...")
            ok, msg = verify_gemini_key(entered)
            if not ok:
                print(f"  [!] {msg}")
                print("  Please check your key from https://aistudio.google.com/apikey and try again.")
                continue
            save_api_key(entered)
            print(f"  [OK] {msg}")
            print("  [OK] Saved permanently! Starting VayuTouch...\n")
            return entered
    raise RuntimeError(
        "No GEMINI_API_KEY found. Run `python main.py` in Terminal/CMD to enter it once, or set GEMINI_API_KEY."
    )


def thinking_config_for(model: str) -> dict:
    """gemini-3.5-flash-lite supports 'minimal'; gemini-3.8/4 models require 'low'."""
    if "3.5-flash-lite" in model or "3.1-flash-lite" in model:
        return {"thinkingLevel": "minimal"}
    return {"thinkingLevel": "low"}

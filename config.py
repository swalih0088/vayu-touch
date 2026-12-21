"""config.py — Configuration, pooled HTTP client, and Windows DPAPI key storage for VayuTouch.

Zero API keys are ever stored in the repository. Keys are loaded from:
  1. GEMINI_API_KEY environment variable (or local .env), OR
  2. DPAPI-encrypted %APPDATA%\\VayuTouch\\gemini.dpapi (entered once in CMD!)
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
from pathlib import Path
import sys
import httpx

APP_NAME = "VayuTouch"
APP_VERSION = "1.0.0"

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "VayuTouch"
APP_DIR.mkdir(parents=True, exist_ok=True)
TTS_CACHE_DIR = APP_DIR / "tts_cache"
TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
KEY_FILE = APP_DIR / "gemini.dpapi"
LOG_FILE = APP_DIR / "vayutouch.log"

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

# Benchmarked best Free-Tier Gemini Live models:
# - gemini-3.8-live: flagship heavy-task + vision + multilingual live voice
# - gemini-3.1-flash-live-preview: ultra-fast fallback
# - gemini-2.5-flash-native-audio-latest: secondary fallback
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

# Capture & Audio tuning for slow internet & snappy response
CAPTURE_MAX_W = 960         # ~20-25 KB per JPEG frame!
CAPTURE_QUALITY = 58
IN_RATE = 16000             # 16 kHz mono mic
VAD_FRAME_MS = 30           # 30 ms VAD frames
VAD_SILENCE_S = 0.55        # snappy end-of-utterance pause (was 0.85s)
VAD_MIN_SPEECH_S = 0.25
VAD_MAX_SPEECH_S = 14.0
MAX_AGENT_STEPS = 15

# Separate persistent keep-alive HTTP clients so voice never stalls agent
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


# ---- Windows DPAPI encryption (keeps API key encrypted per Windows user) ----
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
    KEY_FILE.write_bytes(dpapi_protect(clean.encode("utf-8")))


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


def load_api_key(interactive: bool = False, force_reset: bool = False) -> str:
    if not force_reset:
        env_key = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
        if env_key:
            return env_key
        dotenv_key = _read_dotenv_key()
        if dotenv_key:
            return dotenv_key
        if KEY_FILE.exists():
            try:
                key = dpapi_unprotect(KEY_FILE.read_bytes()).decode("utf-8").strip()
                if key:
                    return key
            except Exception:
                pass

    if interactive:
        print("\n" + "=" * 72)
        print("  VayuTouch — One-Time Gemini API Key Setup")
        print("=" * 72)
        print("  1. Get a FREE Google Gemini API key here:")
        print("     https://aistudio.google.com/apikey")
        print("  2. Paste your API key below and press Enter.")
        print("  3. It will be encrypted locally using Windows DPAPI:")
        print(f"     {KEY_FILE}")
        print("     You will NEVER need to enter it again!")
        print("     (Run `python main.py --reset-key` anytime to update your key.)")
        print("=" * 72)
        while True:
            entered = input("\n  Paste your GEMINI_API_KEY: ").strip().strip('"').strip("'")
            if len(entered) >= 15:
                save_api_key(entered)
                print("\n  [OK] API key encrypted & saved permanently! Starting VayuTouch...\n")
                return entered
            print("  [!] That looks too short to be a valid Gemini API key. Please try again.")
    raise RuntimeError(
        "No GEMINI_API_KEY found. Run `python main.py` in CMD to enter it once, or set GEMINI_API_KEY."
    )


def thinking_config_for(model: str) -> dict:
    """gemini-3.5-flash-lite supports 'minimal'; gemini-3.8/4 models require 'low'."""
    if "3.5-flash-lite" in model or "3.1-flash-lite" in model:
        return {"thinkingLevel": "minimal"}
    return {"thinkingLevel": "low"}

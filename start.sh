#!/usr/bin/env bash
# VayuTouch — Portable Launcher for macOS & Ubuntu/Linux
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "============================================================================"
echo "  VayuTouch — Live Voice & 5-Tier Fast-Touch Desktop AI (macOS / Ubuntu)"
echo "  - First run: paste your FREE Google Gemini API key once (saved securely!)"
echo "  - Press Ctrl+Space (or Cmd+Shift+Space on macOS) to pause/resume mic"
echo "  - Close this terminal or press Ctrl+C anytime to STOP immediately"
echo "============================================================================"
echo

PY_CMD=""
if command -v python3 >/dev/null 2>&1; then
    PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PY_CMD="python"
else
    echo "[ERROR] Python 3.11+ was not found! Install Python 3 first."
    exit 1
fi

if [ ! -d "$DIR/.venv" ]; then
    echo "[Setup] Creating isolated Python virtual environment (.venv)..."
    "$PY_CMD" -m venv "$DIR/.venv"
fi

# shellcheck disable=SC1091
source "$DIR/.venv/bin/activate"

if ! python -c "import websockets, mss, sounddevice, pyautogui, PIL" >/dev/null 2>&1; then
    echo "[Setup] Installing required Python packages from requirements.txt..."
    python -m pip install --upgrade pip >/dev/null 2>&1 || true
    python -m pip install -r "$DIR/requirements.txt"
    echo
fi

exec python "$DIR/main.py" "$@"

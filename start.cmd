@echo off
title VayuTouch — Live Voice & 5-Tier Fast-Touch Desktop AI (Close X or Ctrl+C to STOP)
cd /d "%~dp0"

echo ============================================================================
echo   VayuTouch — Live Voice ^& 5-Tier Fast-Touch Desktop AI for Windows 11
echo   - First run: paste your FREE Gemini API key once (saved encrypted!)
echo   - Press Ctrl+Space anytime to pause/resume live mic
echo   - Close this window [X] or press Ctrl+C anytime to STOP immediately
echo ============================================================================
echo.

where python >nul 2>&1
if %ERRORLEVEL%==0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>&1
    if %ERRORLEVEL%==0 (
        set "PY_CMD=py -3"
    ) else (
        echo [ERROR] Python 3.11+ was not found in PATH!
        echo Download Python from: https://www.python.org/downloads/
        echo (Make sure to check "Add python.exe to PATH" during install.)
        pause
        exit /b 1
    )
)

%PY_CMD% -c "import websockets, mss, sounddevice, uiautomation, winrt.windows.media.ocr" >nul 2>&1
if not %ERRORLEVEL%==0 (
    echo [Setup] Installing required Python packages from requirements.txt...
    %PY_CMD% -m pip install -r "%~dp0requirements.txt"
    if not %ERRORLEVEL%==0 (
        echo [ERROR] Failed to install dependencies. Run: pip install -r requirements.txt
        pause
        exit /b 1
    )
    echo.
)

%PY_CMD% "%~dp0main.py" %*
echo.
echo VayuTouch stopped.
pause

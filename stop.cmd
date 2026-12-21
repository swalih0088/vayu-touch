@echo off
echo Stopping VayuTouch...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python' -and $_.CommandLine -match 'VayuTouch|main\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo Done! VayuTouch has been stopped.
timeout /t 2 >nul

@echo off
cd /d "%~dp0"
curl.exe --noproxy "*" -fsS --max-time 2 http://127.0.0.1:18746/health 2>nul | findstr /c:"true" >nul
if not errorlevel 1 (
    start "" http://127.0.0.1:18746/
    exit /b
)
echo Starting Relay. Keep this window open during your meeting.
echo When "Open http://127.0.0.1:18746" appears, reload that address in Chrome.
powershell.exe -NoProfile -File "%~dp0Start-Relay.ps1"
if errorlevel 1 pause

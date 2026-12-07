@echo off
cd /d "%~dp0"
echo Opening Real Time Meeting Translator. Keep this window open during your meeting.
python launch.py
if errorlevel 1 pause

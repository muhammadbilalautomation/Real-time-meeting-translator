@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_BIN=C:\Users\waleed\AppData\Local\Programs\Python\Python313\python.exe"
if not exist "%PYTHON_BIN%" set "PYTHON_BIN=python"
if not exist "venv\Scripts\python.exe" "%PYTHON_BIN%" -m venv venv || exit /b 1
"venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
"venv\Scripts\python.exe" main.py

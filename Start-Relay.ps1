$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& .venv/Scripts/python.exe -m pip install -r bridge/requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& .venv/Scripts/python.exe bridge/server.py

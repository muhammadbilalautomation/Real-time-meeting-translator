$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& .venv/Scripts/python.exe -m pip install -r bridge/requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$protectedKey = Join-Path $env:LOCALAPPDATA 'Relay/speech.dpapi'
if (!$env:DEEPGRAM_API_KEY -and (Test-Path $protectedKey)) {
    $secret = (Get-Content -Raw $protectedKey).Trim() | ConvertTo-SecureString
    $env:DEEPGRAM_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
}
& .venv/Scripts/python.exe bridge/server.py

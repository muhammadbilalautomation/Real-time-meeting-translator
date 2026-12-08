$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
$python = '.venv/Scripts/python.exe'
& $python -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ('faster_whisper','transformers','sentencepiece','torch','numpy','sacremoses','websockets','google.genai')))"
if ($LASTEXITCODE) {
    & $python -m pip install -r bridge/requirements.txt
}
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$protectedKey = Join-Path $env:LOCALAPPDATA 'Relay/speech.dpapi'
if (!$env:DEEPGRAM_API_KEY -and (Test-Path $protectedKey)) {
    $secret = (Get-Content -Raw $protectedKey).Trim() | ConvertTo-SecureString
    $env:DEEPGRAM_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
}
$env:OMP_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
& .venv/Scripts/python.exe bridge/server.py --open

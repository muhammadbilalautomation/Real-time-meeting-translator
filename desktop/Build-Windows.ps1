$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$releaseRoot = Join-Path $env:USERPROFILE 'Downloads\RTMT-release'
$python = Join-Path $root 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Run Open-Desktop.cmd once to create the Python environment.'
}
Push-Location $root
try {
    & $python -m pip install --disable-pip-version-check -r build-requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Build dependencies could not be installed.' }
    & $python assets\generate_icon.py
    if ($LASTEXITCODE -ne 0) { throw 'The application icon could not be generated.' }
    & $python -m PyInstaller --noconfirm --onedir --windowed `
        --name 'Real Time Meeting Translator' `
        --icon 'assets\app-icon.ico' `
        --add-data 'assets\app-icon.ico;assets' `
        --collect-data customtkinter `
        --collect-binaries capture_system_or_process_audio `
        --distpath $releaseRoot --workpath 'build' --specpath '.' 'main.py'
    if ($LASTEXITCODE -ne 0) { throw 'The Windows application build failed.' }
    Write-Host "Built: $releaseRoot\Real Time Meeting Translator\Real Time Meeting Translator.exe"
}
finally {
    Pop-Location
}

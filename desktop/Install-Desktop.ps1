$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$source = Join-Path $env:USERPROFILE 'Downloads\RTMT-release\Real Time Meeting Translator'
$desktop = Join-Path $env:USERPROFILE 'Desktop'
$destination = Join-Path $desktop 'Real Time Meeting Translator'
$exe = Join-Path $destination 'Real Time Meeting Translator.exe'
if (-not (Test-Path -LiteralPath (Join-Path $source 'Real Time Meeting Translator.exe'))) {
    throw 'Run Build-Windows.ps1 first.'
}
$resolvedDesktop = [IO.Path]::GetFullPath($desktop).TrimEnd('\') + '\'
$resolvedDestination = [IO.Path]::GetFullPath($destination).TrimEnd('\') + '\'
if (-not $resolvedDestination.StartsWith($resolvedDesktop, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The destination must be inside your Desktop folder.'
}
New-Item -ItemType Directory -Path $destination -Force | Out-Null
Get-ChildItem -LiteralPath $source | Copy-Item -Destination $destination -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root 'README.md') -Destination (Join-Path $destination 'README.md') -Force
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $desktop 'Real Time Meeting Translator Desktop.lnk'))
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $destination
$shortcut.IconLocation = "$exe,0"
$shortcut.Description = 'Urdu and English live meeting translator'
$shortcut.Save()
Write-Host "Installed: $exe"

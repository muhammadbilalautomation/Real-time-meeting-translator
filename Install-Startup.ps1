$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$pythonw = (Get-Command pythonw.exe -ErrorAction Stop).Source
$startup = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startup 'Real Time Meeting Translator.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '"' + (Join-Path $root 'launch.py') + '" --no-open'
$shortcut.WorkingDirectory = $root
$shortcut.Description = 'Start the local meeting translator when this Windows user signs in.'
$shortcut.Save()
Write-Output "Startup shortcut installed: $shortcutPath"

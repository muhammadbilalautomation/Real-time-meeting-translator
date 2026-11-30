$ErrorActionPreference='Stop'
$runtime = (Get-Command pdftoppm).Source.Substring(0,(Get-Command pdftoppm).Source.IndexOf("\dependencies\")) + "\dependencies\python\python.exe"
$env:PYTHONPATH="$env:USERPROFILE\Downloads\jarvis\Video editing\deliverables\oct30-editorial\compat;$env:USERPROFILE\Documents\ChatGPT\video-review-tools"
$model="$env:USERPROFILE\Downloads\jarvis\Video editing\edit_assets\whisper-small"
& $runtime "$PSScriptRoot\server.py" $model

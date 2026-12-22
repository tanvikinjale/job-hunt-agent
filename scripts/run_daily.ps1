# Runs one job hunt. Used by the scheduled task; you can also run it by hand.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force -Path "$root\outputs" | Out-Null
& "$root\.venv\Scripts\python.exe" -m jobhunt run *>> "$root\outputs\daily.log"

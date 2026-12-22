# Creates a Windows scheduled task that runs the job hunt every day.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1 [-Time "09:30"]
param([string]$Time = "09:30")
$script = Join-Path $PSScriptRoot "run_daily.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "JobHuntAgent" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Scheduled 'JobHuntAgent' daily at $Time. Remove it with: Unregister-ScheduledTask -TaskName JobHuntAgent"

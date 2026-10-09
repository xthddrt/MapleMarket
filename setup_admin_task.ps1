# One-time setup: run this in a PowerShell opened as administrator.
# Registers the "MapleMarketCrawler" task, which runs task_runner.py with administrator rights
# when started (it has no schedule). Afterwards it can be started without a UAC prompt:
#     schtasks /Run /TN MapleMarketCrawler
# To remove it later:
#     Unregister-ScheduledTask -TaskName MapleMarketCrawler -Confirm:$false

$root = $PSScriptRoot   # the folder this script is in (where the repository was cloned)
$action = New-ScheduledTaskAction -Execute "$root\.venv\Scripts\pythonw.exe" `
    -Argument "`"$root\task_runner.py`"" -WorkingDirectory $root
# Interactive: runs on your desktop so it can see and click the game. Highest: as administrator.
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
# No time limit (zero): a full sweep of every channel runs for many hours, and a 2-hour limit once
# killed one mid-shop (2026-10-09).
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'MapleMarketCrawler' -Action $action -Principal $principal `
    -Settings $settings -Force | Out-Null
Write-Host 'MapleMarketCrawler task registered.'

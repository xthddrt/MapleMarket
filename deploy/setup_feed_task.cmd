@echo off
rem Create (or replace) the scheduled task that refreshes the pricing feed every 15 minutes on this PC (desk1), hidden.
rem   deploy\setup_feed_task.cmd            create / replace it
rem   deploy\setup_feed_task.cmd remove     delete it
rem It runs while you're logged on (it needs the SSH key in your profile). Each run: fetch the server's data, rebuild
rem the fair events, write the feed, push it to the server (/api/feed); about 1.5 minutes. Log:
rem research\optimize\refresh_scalp.log
cd /d "%~dp0.."
if /i "%~1"=="remove" (
  schtasks /delete /tn MapleMarketFeed /f
  exit /b
)
schtasks /create /f /tn MapleMarketFeed /sc minute /mo 15 /tr "wscript.exe \"%CD%\deploy\feed_task.vbs\""
rem Normal priority (owner, 2026-10-15: the feed as fast as possible): schtasks makes tasks priority 7, below normal in
rem CPU, disk and memory, and beside the game every step took about twice as long.
powershell -NoProfile -Command "$t = Get-ScheduledTask -TaskName MapleMarketFeed; $t.Settings.Priority = 4; Set-ScheduledTask -InputObject $t | Out-Null"

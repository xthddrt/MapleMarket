@echo off
rem Create (or replace) the scheduled task that refreshes the website's Fair price tab every 6 hours on this PC
rem (desk1; owner, 2026-10-15), hidden.
rem   deploy\setup_fair_task.cmd            create / replace it
rem   deploy\setup_fair_task.cmd remove     delete it
rem It runs while you're logged on (it needs the SSH key in your profile). Each run: fetch the server's data, freeze it,
rem rebuild the fair events, export the Fair tab, push it (about 3-13 minutes). It shares research.db and the caches with
rem the 15-minute feed run (deploy\setup_feed_task.cmd): the refresh's lock lets only one run at a time, and the other
rem waits for it (--wait-lock: this one up to 30 min, the feed's up to 12). Log: research\optimize\refresh_scalp.log
cd /d "%~dp0.."
if /i "%~1"=="remove" (
  schtasks /delete /tn MapleMarketFairTab /f
  exit /b
)
schtasks /create /f /tn MapleMarketFairTab /sc hourly /mo 6 /tr "wscript.exe \"%CD%\deploy\fair_task.vbs\""
rem Normal priority (owner, 2026-10-15: the feed as fast as possible): schtasks makes tasks priority 7, below normal in
rem CPU, disk and memory, and beside the game every step took about twice as long.
powershell -NoProfile -Command "$t = Get-ScheduledTask -TaskName MapleMarketFairTab; $t.Settings.Priority = 4; Set-ScheduledTask -InputObject $t | Out-Null"

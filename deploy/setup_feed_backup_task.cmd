@echo off
rem Create (or replace) the scheduled task that backs up desk1's pricing feed every 15 minutes on this PC, hidden.
rem   deploy\setup_feed_backup_task.cmd            create / replace it
rem   deploy\setup_feed_backup_task.cmd remove     delete it
rem Each run: if the server's feed is over 30 minutes old, build and push it here (deploy\feed_backup.py, the same
rem refresh_scalp.py --feed --push as desk1). Needs the SSH key in your profile (~\.ssh\maple-lightsail.pem) and
rem .venv-research. Log: research\optimize\feed_backup.log
cd /d "%~dp0.."
if /i "%~1"=="remove" (
  schtasks /delete /tn MapleMarketFeedBackup /f
  exit /b
)
schtasks /create /f /tn MapleMarketFeedBackup /sc minute /mo 15 /tr "wscript.exe \"%CD%\deploy\feed_backup_task.vbs\""

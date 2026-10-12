' The pricing feed's backup (Windows scheduled task "MapleMarketFeedBackup", created by deploy\setup_feed_backup_task.cmd):
' deploy\feed_backup.py every 15 minutes, run HIDDEN (a console window would take the focus from the game and pause the
' scraper). It builds the feed only when desk1's is over 30 minutes old. Its log: research\optimize\feed_backup.log.
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = repo
sh.Run """" & repo & "\.venv\Scripts\python.exe"" deploy\feed_backup.py", 0, False

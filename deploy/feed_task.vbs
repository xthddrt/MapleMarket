' The pricing feed every 15 minutes (Windows scheduled task "MapleMarketFeed", created by deploy\setup_feed_task.cmd):
' research\optimize\refresh_scalp.py --feed --push with the research packages (.venv-research), run HIDDEN: a console
' window would take the focus from the game and pause the scraper. Its log: research\optimize\refresh_scalp.log.
' --wait-lock 12 (owner, 2026-10-15: a new feed every 15 minutes): a run that finds the last one still busy (its hourly
' item stats, the 6-hourly Fair tab) waits for it instead of being skipped.
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = repo
sh.Run """" & repo & "\.venv-research\Scripts\python.exe"" research\optimize\refresh_scalp.py --feed --push --wait-lock 12", 0, False

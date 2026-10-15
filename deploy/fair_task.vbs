' The website's Fair price tab every 6 hours (Windows scheduled task "MapleMarketFairTab", created by
' deploy\setup_fair_task.cmd; owner, 2026-10-15): research\optimize\refresh_scalp.py --fair --push with the research
' packages (.venv-research), run HIDDEN (a console window would take the focus from the game). It waits up to 30 min
' for a 15-minute feed run that holds the refresh's lock (--wait-lock), instead of skipping. Log:
' research\optimize\refresh_scalp.log.
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = repo
sh.Run """" & repo & "\.venv-research\Scripts\python.exe"" research\optimize\refresh_scalp.py --fair --push --wait-lock 30", 0, False

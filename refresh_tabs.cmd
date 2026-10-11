@echo off
rem Refresh the Fair price tab on the newest data and publish it to the website (about 2-3 minutes). The Scalp and
rem Backtest tabs are left as they are (owner, 2026-10-11: they take too long); to refresh them too, run
rem   .venv-research\Scripts\python.exe research\optimize\refresh_scalp.py --push
rem Double-click this file, or run it from a terminal. Needs the research packages in .venv-research (one time:
rem   py -3.12 -m venv .venv-research
rem   .venv-research\Scripts\python -m pip install --only-binary=:all: -r research\requirements.txt )
rem and the server's SSH key (~\.ssh\maple-lightsail.pem). The full log: research\optimize\refresh_scalp.log
cd /d "%~dp0"
if not exist ".venv-research\Scripts\python.exe" (
  echo .venv-research is missing: see the top of this file.
  pause
  exit /b 1
)
".venv-research\Scripts\python.exe" research\optimize\refresh_scalp.py --fair --push
echo.
if errorlevel 1 (echo The refresh FAILED: see research\optimize\refresh_scalp.log) else (echo Done: the Fair price tab on maplestory-market.com shows the newest data.)
pause

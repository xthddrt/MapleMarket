@echo off
rem Refresh the Scalp, Backtest and Fair price tabs on the newest data and publish them to the website (about 5 minutes).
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
".venv-research\Scripts\python.exe" research\optimize\refresh_scalp.py --push
echo.
if errorlevel 1 (echo The refresh FAILED: see research\optimize\refresh_scalp.log) else (echo Done: the tabs on maplestory-market.com show the newest data.)
pause

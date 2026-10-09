# Setting up a scraping PC

The scraper reads the game's screen and drives its mouse and keyboard, so the scraping PC is given over
to the game while it runs (it pauses whenever another window is in front).

## 1. The game
- MapleStory installed and logged in, on the **same character** as before: its key settings (M for the
  minimap, Shift to jump, arrow keys, Esc menu for Change Channel) are saved with the character.
- Game window **1366 x 768**, windowed. The minimap and other windows where the game puts them by default.
- Window title "MapleStory" (the default).

## 2. Windows settings (so the screen stays readable)
- Never sleep, never turn the screen off, no lock screen / screensaver (a locked or off screen reads as
  black). Settings > System > Power: Screen and sleep: Never.
- Stay logged in (the scraper runs on your desktop session).

## 3. Software
```
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
winget install --id GitHub.cli -e
gh auth login --hostname github.com --git-protocol https --web
git clone https://github.com/xthddrt/MapleMarket.git maple-market
cd maple-market
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## 4. Data to copy from the old scraping PC (USB stick; not through git)
Copy into the new `maple-market` folder:
- `market.db`: everything scraped so far, and the game's item data the scraper checks names against.
- `sync_state.db` (if there is one): what has already been uploaded, so it isn't sent again.
- `config.local.json`: the upload settings (machine name, server, token). Keep the same machine name
  (`desk1`): it's the same scraper, moved. **Then delete config.local.json on the old PC**, so two PCs
  never upload as the same machine.
- Optional: `captures/` (screenshots; the last 14 days are uploaded, and they're the evidence for
  re-checking readings) and `ocr_cache.db` (speeds up regression checks).

## 5. Register the scraper task (once, as administrator)
The game runs as administrator, so the scraper must too. Open PowerShell **as administrator**:
```
cd <path to maple-market>
powershell -ExecutionPolicy Bypass -File setup_admin_task.ps1
```

## 6. Run
Start (every channel, every room, over and over; uploads every minute while it runs):
```
Set-Content task_args.txt "--mover --channel 1-18 --repeat"
schtasks /Run /TN MapleMarketCrawler
```
- Watch: `logs/crawler.log` (the scrape), `logs/sync.log` (the uploads).
- Stop after the current pass: create an empty file `stop_after_pass.txt` in the folder.
- Stop now: `schtasks /End /TN MapleMarketCrawler`
- Code updates: stop, `git pull`, start again.

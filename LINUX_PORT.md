# The scraper on Linux

The game is the Windows client under Wine. Its window, screenshot, mouse and keyboard code is
**`game_io/linux.py`** (python-xlib), chosen by `sys.platform` like `game_io/win.py` and `game_io/mac.py`
([MAC_PORT.md](MAC_PORT.md)). Everything else is the same scraper. Where Linux differs, it takes the Mac's ways,
because the Mac's client is the same Windows game under Wine. Windows is unchanged.

## Setup (once)

1. **The game**: MapleStory under Wine, started from the Nexon launcher in a Wine prefix (this PC: `~/.wine-nexon`,
   launcher wrapper `~/.local/bin/nexon-launcher`). Log in on this PC's own character with the same key settings as
   the other PCs (M minimap, Shift jump, arrows, Esc menu > Change Channel). **1366 x 768 windowed.**
   **winecfg > Graphics > "Emulate a virtual desktop" off**: the game's window must be an X window of its own.
   **The real Windows fonts in the prefix** (game and launcher closed):
   `WINEPREFIX=~/.wine-nexon winetricks -q corefonts tahoma`. Without them Wine draws Arial as Liberation Sans and
   Tahoma as its own look-alike, and no shop name or price reads exactly (2026-11-09: 0 of 19 before; 233 of 233
   names and prices, 19 of 19 titles after, with the default look "mac").
2. **The desktop session**: an **Xorg session** is the plainest ("Ubuntu on Xorg" at the login screen's gear). A
   Wayland session works for the scraper itself, because the game draws through XWayland. That was checked on this PC:
   the window is found, screenshots are exact, and idle time comes from GNOME. Its limits are under Known risks below.
   **Owner**: Settings > Power: Screen Blank **Never**, Automatic Suspend **Off**; Settings > Privacy > Screen Lock
   **off**. A locked or blanked screen means the game isn't in front, so the scraper pauses.
3. **Python packages** (Python **3.12 or older**: the OCR package doesn't install on 3.13):
   ```
   sudo apt install python3.12-venv python3.12-dev build-essential   # (venv; pynput's evdev is compiled from source)
   cd ~/MapleMarket
   python3.12 -m venv .venv
   .venv/bin/python -m pip install -r requirements-linux.txt
   ```
4. **config.local.json**: as README "Scraping PC" step 4 (this PC's own `machine` name, never `desk1`/`desk2`/`mac`,
   `server`, `token`), then `.venv/bin/python sync_client.py --bootstrap`. Linux settings, all optional:

   | Key | Default | What |
   |---|---|---|
   | `wine_prefix` | `$WINEPREFIX`, else `~/.wine` | the game's Wine prefix (this PC: `"~/.wine-nexon"`): the launcher, and the game data `build_game_items.py` reads |
   | `launcher_command` | `wine "C:\...\Nexon Launcher\nexon_launcher.exe"` | how the client restart starts the launcher (this PC: `"~/.local/bin/nexon-launcher"`; a Lutris/Bottles command works too) |
   | `google_account` | none | the account the client restart picks in Google's "Choose an account" (as on the other PCs) |
   | `look` | `"mac"` | how Wine draws the game's text and boxes here: `"mac"` = the Mac's pictures (`templates/*_mac.png`) and font shapes first, `"win"` = Windows'. Check it with `tools/linux_probe.py` |
   | `linux_client_offset` | measured | `[x, y]` of the 1366 x 768 client area inside the game's X window, if the measurement is wrong |
   | `ocr_threads` | 4 | threads per OCR call (`tools/ocr_bench.py`) |

   On the website PC, `"mac_look_machines": ["<this PC's machine name>"]` lets `deploy/verify_central.py` read this
   PC's uploaded screenshots the Mac's way (unless this PC's `look` is `"win"`).
5. **Check** with the game open. Nothing is sent:
   ```
   .venv/bin/python tools/linux_probe.py
   ```
   It shows the session, the game's window and client area, a screenshot and its timing, and every template's score.
   Where a Windows and a Mac picture both exist, it scores both side by side; the higher one is how this PC's Wine
   draws it. Then double-click a shop sign by hand, so a shop window is open, and run it again. It reads the shop and
   says whether every name and price read exactly. Run it once more with `MM_READ_AS=win` in front to compare. Set
   `look` to whichever reads exactly.
6. **Input check**: this moves the mouse to the game window's centre and does nothing else. Click on the game first:
   ```
   .venv/bin/python tools/mac_input_test.py --yes
   ```

## Running

No scheduled task and no administrator rights. Start the runner from a terminal **inside the desktop session**
(DISPLAY set), with the arguments on its command line. `task_args.txt` still works too:
```
.venv/bin/python task_runner.py --mover --channel 1-9 --repeat
tail -f logs/crawler.log          # in another terminal
```
- Stop after the current pass: `touch stop_after_pass.txt`.
- Stop now: Ctrl+C, or `.venv/bin/python tools/stop_runner.py`. It ends the `task_runner.py` processes and lets go of
  the movement keys in the game.
- Pause rule: the same as on Windows. While another window is in front, nothing is sent or read. Once the keyboard
  and mouse have been idle 10 s, the game is brought back and the run carries on.
- F8/F10 hotkeys: pynput's X11 backend.
- Alerts: desktop notifications through `notify-send` (libnotify), as well as `logs/alerts.jsonl`.

### The website PC's scheduled jobs on Linux
Use cron in place of `deploy/setup_*_task.cmd` and the `.vbs` launchers. These jobs open no window, so they can't
take the focus from the game. `crontab -e`, with `<repo>` this folder:
```
*/15 * * * * cd <repo> && .venv-research/bin/python research/optimize/refresh_scalp.py --feed --push --wait-lock 12
0 */6 * * *  cd <repo> && .venv-research/bin/python research/optimize/refresh_scalp.py --fair --push --wait-lock 30
*/15 * * * * cd <repo> && .venv/bin/python deploy/feed_backup.py
```
They write their own logs, as on Windows. The first two are desk1's (the feed every 15 min, the Fair tab every 6 h);
the third is the backup on the other PCs. Make `.venv-research` with Python 3.12 (scipy 1.13.1 has no wheels for
3.13). `./refresh_tabs.sh` is `refresh_tabs.cmd`. The SSH key `~/.ssh/maple-lightsail.pem` must be `chmod 600`;
`deploy/provision_lightsail.py` and `deploy/push_server.py` now write their key and secrets that way.

## Running on a display of its own

(Full step-by-step guide, for another agent to repeat: `linux/RUN_ON_OWN_DISPLAY.md`.)

`linux/own_display.sh <command>` runs the scraper (or monitor-filter's live loop) with the game in its own window,
"Xwayland on :5", so the PC stays free: the scraper's clicks, keys and screenshots stay inside it, and a window over it
on the desktop doesn't stop them. Don't click inside it while the scraper runs.

```
linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat
```

- **Once**: sign the display's own Chrome (`~/.config/google-chrome-maple`, profile "Profile 2") in to the
  `google_account` by hand, in that window. Don't copy a signed-in profile there: Google signs the copy out and holds
  new sign-ins for hours (2026-11-12).
- It sets `MM_NESTED=1` (game_io/linux.py: the focus the desktop takes is given back, no pause; a window brought
  forward is raised, since there's no window manager), `MM_CHROME_DIR` (the sign-in's Chrome), and Wine's browser in
  the prefix to `linux/xdg-open` (web pages go to that Chrome on :5, to the normal browser anywhere else).
- `linux/nexon-launcher` (linked from `~/.local/bin`) draws the launcher's page without the GPU and with Chromium's
  occlusion check off on :5: otherwise the page stayed white until a real click.
- `tools/record_display.py` records clicks, keys, focus and a screenshot a second on :5 (`DISPLAY=:5`).

## How the Linux backend works

- **Window**: the window manager's `_NET_CLIENT_LIST_STACKING`, front to back, matched on the title "MapleStory"
  (`_NET_WM_NAME`; Wine copies the Windows title). Windows of 500 x 300 or smaller are skipped (the maintenance popup
  has the same title); if several match, the largest. With no window manager, the root window's children are used.
  The handle is the X window id. `window_info`/`list_windows` give the same dicts as the Mac (owner = WM_CLASS: under
  Wine the program's file name, `maplestory.exe`, `nexon_client.exe`), for the code shared with the Mac.
- **In front**: `_NET_ACTIVE_WINDOW` is the game's window, and it isn't minimised (`_NET_WM_STATE_HIDDEN`). With no
  window manager, the keyboard focus is used. Under Wayland a native Wayland app in front reads as no X window in
  front, which is correct: the scraper pauses. **Bringing it back**: a `_NET_ACTIVE_WINDOW` request with source "pager",
  which window managers honour without focus-stealing prevention; failing that, a raise and the keyboard focus.
- **Coordinates**: root-window pixels, as on Windows. Wine's X window *is* the game's client area when the window
  manager draws the title bar (Wine's default; on this PC: 1366 x 768 under GNOME's 37 px title bar). When Wine draws
  the Windows frame itself (winecfg "Allow the window manager to decorate the windows" off), the X window is bigger
  (1372 x 800 for a 3 px border and a 26 px title bar). The client area is then measured from the size, with a
  one-time warning, or `linux_client_offset` sets it.
- **Screenshots**: XGetImage of the game's own window, not of the screen. Under XWayland a screenshot of the screen
  (mss) is black. 1366 x 768 in 11-17 ms on this PC, pixel-exact (a known pattern read back exactly, 0 pixels
  different). Other windows over the game don't show on a compositing desktop.
- **Mouse**: XTest motion events (the game follows events), button 1. **Double-clicks** are Wine's own, from the
  timing: two presses within 500 ms (the prefix's DoubleClickSpeed). `double_click_seconds()` is 0.5. **Wheel**: X
  buttons 5 (down) and 4 (up), one `WM_MOUSEWHEEL` notch each, at least 1.2 s apart. That gap is copied from the Mac,
  where the game under Wine ignored a quicker notch; it has not been measured on Linux yet.
- **Keys**: X keysyms through XTest. Wine turns them into the Windows VK codes the game reads, with the arrows as
  extended keys (checked for every key name). X auto-repeats a key held through XTest: a held Left gave the program
  22 `WM_KEYDOWN` in 1.5 s, where Windows and the Mac give one. So `key_down` turns off that key's auto-repeat until
  `key_up` turns it on again. Modifier keys are left alone; they don't repeat in X's keymaps. If a run is killed in
  the middle of a hold, the runner's next start lets go of every movement key, which turns repeat back on.
- **Idle**: the MIT-SCREEN-SAVER extension (Xorg). XWayland has none, so under GNOME it comes from Mutter's
  IdleMonitor over D-Bus (`gdbus`). With neither, idle can't be told and reads 0, with a warning: after a pause the
  game is then never taken back on its own; bring it to the front by hand.
- **Process**: nothing to change: no priority or power-throttling settings, no administrator rights.

## Linux differences (each behind `game_io.LOOK`, `game_io.WINE` or `sys.platform`; Windows is unchanged)

| What | Where | Why |
|---|---|---|
| The Mac's pictures and font shapes first (`look`, default `"mac"`): `templates/*_mac.png`, `shop_font_mac.json`, the "Remaining Enhancements" label, the tooltip stats read at two cuts and checked only when they agree | `shop_reader.py`, `store.py`, `trade.py`, `tests/trade_names_live.py` (removed 2026-12-10, git history) | Wine draws the text. The prefix on this PC has no Windows fonts, so it uses Wine's own, as CrossOver does on the Mac. The stricter tooltip reading never stores a digit as verified unless two readings agree |
| The Mac's careful ways with the game's boxes: OK hovered then pressed; 1 s for a box's picture, then read by its text; no fast permit path; no click into the name field; the tab scrolled until it shows its top | `store.py` | the game under Wine (`game_io.WINE`) |
| 3 s for the game menu after Esc (Windows 1.5 s) | `channel.py` | the same |
| the minimap title bar's narrow part too | `room_mover.py` | needed on this PC in FM1: the whole template scored 0.64 there, the narrow part found the minimap |
| own learned files `templates/room_dots_linux.json`, `portal_dots_linux.json` (started as copies of the shared ones) | `room_mover.py` | each PC learns its own |
| the client restart: the Mac's steps (`account_recover_mac.py`), with Linux's own launcher start (`launcher_command`), close (the windows' close request), process list, and the browser read from its own window | `login.py`, `account_recover_mac.py` | the same Nexon launcher under Wine |
| the maintenance popup found and closed | `maintenance.py` | as on the Mac |
| the client's age for the 12-hour restart from `ps` | `client_refresh.py` | as on the Mac |
| the uploader opens market.db with `query_only`, not `mode=ro` | `sync_client.py` | as on the Mac, where `mode=ro` made the crawler's writes fail ("disk I/O error"); safe everywhere |
| `--script tests\x.py` in task_args.txt is read as `tests/x.py` | `task_runner.py` | the live tests' docstrings give Windows paths |

## What is checked

- **The real game on this PC** (2026-11-08, read-only; nothing was sent to it). Wine 11, prefix `~/.wine-nexon`, GNOME
  on Wayland, in Free Market <1>. The game's window was found (`maplestory.exe`, 1366 x 768) and the screenshots are
  exact. The minimap is found with the narrow title-bar part, and 24 shop signs. Every bar and button template that
  was on screen scored 1.000. No dialog that has a `_mac` picture was open, so the look still has to be checked with
  a shop window open (Setup step 5).
- **A real Wine window** in a private X server (Xvfb), with no input on this desktop. A small Windows program, built
  with winegcc, has the game's title and a 1366 x 768 client area, shows a known pixel pattern, and logs every
  message it gets. All 45 checks passed: finding it, client area, exact pixels, bringing it to the front, mouse moves
  at the right client pixel, clicks, Wine's double-clicks (and clicks 0.6 s apart staying single), the wheel and its
  gap, all 18 key names giving the right VK codes and extended flags, a held key giving one `WM_KEYDOWN` and its
  repeat back on afterwards, idle time, closing it, and errors once it's gone. The same through `shop_reader`'s own
  glides, clicks, double-clicks and holds. A Wine-drawn frame (decorations off) gives the right client area.
- **Offline tests** (`tests/test_*.py`, Python 3.12, with `game_items` built by `build_game_items.py` from this PC's
  own game files in the Wine prefix: 7361 items). 40 of 42 files end with FAILURES: 0, including the new
  `test_game_io_linux.py`, and the Mac's `test_launcher_update_mac.py`, which Linux now shares. `test_launcher_update.py`
  tests the Windows launcher module (pywin32). (Both removed 2026-12-03: the Windows and Mac launchers aren't run.) `test_server_integrity.py` has 1 failure, check L8: the server's
  long-lived ops database connection counts as left open. It fails the same way without this port.

**Not yet run on Linux**: the scraper, buyer or store against the live game (any input into the real game); a shop
window read with each look; the client restart (launcher, Google sign-in, PLAY); the wheel gap; `regress.py`.

## Known risks

- **Look**: whether this PC's Wine draws the shop text, tooltips and boxes like the Mac's (CrossOver's fonts), like
  Windows, or like neither. If neither reads exactly, readings fall back to OCR and are stored unverified, never
  wrongly verified. Then `tools/learn_mac_font.py` (and new `_mac`-style pictures) would be needed for this PC.
- **Wayland session**: XTest input may need a one-time "allow remote control" on newer GNOME. Outside GNOME, idle can't
  be told (see Idle). **The client restart's Google step reads the browser's window**: Chrome or Firefox running as a
  native Wayland app is invisible to it, so that step stops and alerts the owner (nothing is typed). To avoid that,
  run the browser under XWayland (Chrome: `--ozone-platform=x11`; Firefox: `MOZ_ENABLE_WAYLAND=0`), or use an Xorg
  session.
- **Scaling**: the game must be drawn 1:1. Under Wayland fractional scaling, XWayland may scale X windows; keep the
  display at 100 % (or integer scaling with XWayland's native scaling).
- **Machine roles**: `money_swap.py` names the scrape-only machine `"mac"` (`MAC = "mac"`). If this PC takes the
  Mac's role under another name, that's the owner's change to make there.

# The scraper on Linux

The game is the Windows client under Wine. Its window, screenshot, mouse and keyboard code is
**`game_io/linux.py`** (python-xlib), chosen by `sys.platform` like `game_io/win.py` and `game_io/mac.py`
([MAC_PORT.md](MAC_PORT.md)). Everything else is the same scraper. Where Linux differs, it takes the Mac's ways,
because the Mac's client is the same Windows game under Wine.

A new PC or display: follow `linux/NEW_PC_SETUP.md`; its scripts do most of the setup below. How a display works:
`linux/RUN_ON_OWN_DISPLAY.md`. This file: the settings, the checks, the backend, and what is different on Linux.

## Setup (once)

1. **The game**: MapleStory under Wine, started from the Nexon launcher in a Wine prefix (`~/.wine-nexon`, on later displays
   `~/.wine-nexon-N`). Log in on this display's own character with the usual key settings (M minimap, Shift jump,
   arrows, Esc menu > Change Channel). **1366 x 768 windowed.**
   **winecfg > Graphics > "Emulate a virtual desktop" off**: the game's window must be an X window of its own.
   **The real Windows fonts in the prefix** (game and launcher closed):
   `WINEPREFIX=~/.wine-nexon winetricks -q corefonts tahoma`. Without them Wine draws look-alikes of Arial and Tahoma,
   and no shop name or price reads exactly.
2. **The desktop session**: GNOME on Wayland; the game draws through XWayland.
   **Owner**: Settings > Power: Screen Blank **Never**, Automatic Suspend **Off**; Settings > Privacy > Screen Lock
   **off**.
3. **Python packages** (Python **3.12** only: numpy needs 3.12 or newer, the OCR package doesn't install on 3.13):
   ```
   sudo apt install python3.12-venv python3.12-dev build-essential   # (venv; pynput's evdev is compiled from source)
   cd ~/MapleMarket
   python3.12 -m venv .venv
   .venv/bin/python -m pip install -r requirements-linux.txt
   ```
4. **config.local.json**: as README "Scraping PC" step 4 (a `machine` name of its own, never `desk1`/`desk2`/`mac`,
   `server`, `token`), then `.venv/bin/python sync_client.py --bootstrap`. Linux settings, all optional:

   | Key | Default | What |
   |---|---|---|
   | `wine_prefix` | `$WINEPREFIX`, else `~/.wine` | the game's Wine prefix: the launcher, and the game data `build_game_items.py` reads |
   | `launcher_command` | `wine "C:\...\Nexon Launcher\nexon_launcher.exe"` | how the client restart starts the launcher (`"~/.local/bin/nexon-launcher"`). In a display's sandbox it always runs `linux/nexon-launcher`, whatever this says |
   | `google_account` | the one account the display's Chrome is signed in to, else none | the account the client restart picks in Google's "Choose an account" |
   | `look` | `"mac"` | how Wine draws the game's text and boxes here: `"mac"` = the Mac's pictures (`templates/*_mac.png`) and font shapes first, `"win"` = Windows'. Check it with `tools/linux_probe.py` |
   | `linux_client_offset` | measured | `[x, y]` of the 1366 x 768 client area inside the game's X window, if the measurement is wrong |
   | `ocr_threads` | 4 | threads per OCR call (`tools/ocr_bench.py`) |

   On the website PC, `"mac_look_machines": ["<this PC's machine name>"]` lets `deploy/verify_central.py` read this
   PC's uploaded screenshots (none since 2026-11-24) the Mac's way (unless this PC's `look` is `"win"`).
5. **Check** with the game open. Nothing is sent. For a game on its own display, put `DISPLAY=:N MM_NESTED=1` in front:
   ```
   .venv/bin/python tools/linux_probe.py
   ```
   It shows the session, the game's window and client area, a screenshot and its timing, and every template's score.
   Where a Windows and a Mac picture both exist, it scores both; the higher one is how this PC's Wine draws it. Then
   double-click a shop sign by hand, so a shop window is open, and run it again: it says whether every name and price
   reads exactly. Run it once more with `MM_READ_AS=win` in front to compare. Set `look` to whichever reads exactly.
6. **Input check**: this moves the mouse to the game window's centre and does nothing else. Click on the game first
   (or add `--activate`). The same `DISPLAY=:N MM_NESTED=1` in front:
   ```
   .venv/bin/python tools/mac_input_test.py --yes
   ```

## Running

On a PC with shifts a timer starts and stops the runners (`linux/shift_follow.sh`); the sandbox's VPN needs passwordless sudo
(`linux/NEW_PC_SETUP.md`, part 1). The runner starts only through `linux/own_display.sh`, on a display of the game's own with
its sandbox; without them `task_runner.py` says what is missing and ends (exit 2):
```
MM_DISPLAY=:N linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat
tail -f logs/crawler.log          # in another terminal
```
- Run it in the display's own checkout; without `MM_DISPLAY` the display is `:5`. `linux/keep_runner.sh` starts it and keeps
  it up (`linux/RUN_ON_OWN_DISPLAY.md`, "Quick start"). With no arguments, `task_args.txt` is read.
- The game is in a window of its own, "Xwayland on :N": the scraper's clicks, keys and screenshots stay inside it, and a
  window over it on the desktop doesn't stop them. Don't click inside it while the scraper runs.
- Stop after the current pass: `touch stop_after_pass.txt` (the keeper ends too).
- Stop now: Ctrl+C, or `.venv/bin/python tools/stop_runner.py`. It ends this checkout's `task_runner.py` and lets go of
  the movement keys in the game. A keeper starts the runner again.
- No pause while you use the PC: another window that comes in front on the game's display is put behind the game at once.
- F8/F10 hotkeys: pynput's X11 backend.
- Alerts: desktop notifications through `notify-send` (libnotify), as well as `logs/alerts.jsonl`.
- **Once**: sign the display's own Chrome (`~/.config/google-chrome-maple` for `:5`, `~/.config/google-chrome-maple-N` for the
  others) in to the `google_account` by hand, in that window. Don't copy a signed-in profile there: Google signs the copy out
  and holds new sign-ins for hours (2026-11-12).
- `own_display.sh` sets `MM_NESTED=1` (game_io/linux.py: the focus the desktop takes is given back, no pause; a window
  brought forward is raised, since there's no window manager), `MM_CHROME_DIR` (the sign-in's Chrome), and Wine's browser
  in the prefix to `linux/xdg-open` (sign-in pages go to that Chrome on the game's display, to the normal browser
  anywhere else).
- `linux/nexon-launcher` (linked from `~/.local/bin`) draws the launcher's page there without the GPU and with Chromium's
  occlusion check off: otherwise the page stayed white until a real click.
- `tools/record_display.py` records clicks, keys, focus and a screenshot a second on a display (`DISPLAY=:5`).

### The website PC's scheduled jobs
None any more: the central server refreshes the Fair tab and the pricing feed itself (README.md, "The website's tabs", also names
the old jobs that must not run). The research's own venv, `.venv-research`, is Python 3.12 (scipy 1.13.1 has no wheels for 3.13);
the SSH key `~/.ssh/maple-lightsail.pem` must be `chmod 600`.

## How the Linux backend works

- **Window**: the window manager's `_NET_CLIENT_LIST_STACKING`, front to back, matched on the title "MapleStory"
  (`_NET_WM_NAME`; Wine copies the Windows title). Windows of 500 x 300 or smaller are skipped (the maintenance popup
  has the same title); if several match, the largest. With no window manager (a display of its own), the root window's
  children are used. The handle is the X window id. `window_info`/`list_windows` give the same dicts as the Mac
  (owner = WM_CLASS: under Wine the program's file name, `maplestory.exe`, `nexon_client.exe`), for the code shared with
  the Mac.
- **In front**: `_NET_ACTIVE_WINDOW` is the game's window, and it isn't minimised (`_NET_WM_STATE_HIDDEN`). With no
  window manager, the keyboard focus is used. On the desktop, a native Wayland app in front reads as no X window in
  front. **Bringing it back**: with `MM_NESTED`, a raise and the keyboard focus. Else a `_NET_ACTIVE_WINDOW` request with
  source "pager", which window managers honour without focus-stealing prevention; failing that, the same raise and focus.
- **Coordinates**: root-window pixels, as on Windows. Wine's X window *is* the game's client area when the window
  manager draws the title bar (Wine's default). When Wine draws the Windows frame itself (winecfg "Allow the window
  manager to decorate the windows" off), the X window is bigger (1372 x 800 for a 3 px border and a 26 px title bar). The
  client area is then measured from the size, with a one-time warning, or `linux_client_offset` sets it.
- **Screenshots**: of the game's own window, not of the screen (under XWayland a screenshot of the screen, mss, is
  black), pixel-exact: MIT-SHM (`game_io/xshm.py`, a few ms), else python-xlib's slower XGetImage. Other windows over the
  game don't show on a compositing desktop.
- **Mouse**: XTest motion events (the game follows events), button 1. **Double-clicks** are Wine's own, from the
  timing: two presses within 500 ms (the prefix's DoubleClickSpeed). `double_click_seconds()` is 0.5. **Wheel**: X
  buttons 5 (down) and 4 (up), one `WM_MOUSEWHEEL` notch each. The notches of one call follow each other in 0.05-0.115 s and
  the game takes them all; two calls are at least 1.2 s apart, a gap copied from the Mac, where the game ignored a notch
  0.2-0.9 s after the last (not measured on Linux).
- **Keys**: X keysyms through XTest. Wine turns them into the Windows VK codes the game reads, with the arrows as
  extended keys. X auto-repeats a key held through XTest: a held Left gave the program 22 `WM_KEYDOWN` in 1.5 s, where
  Windows and the Mac give one. So `key_down` turns off that key's auto-repeat until `key_up` turns it on again. Modifier
  keys are left alone; they don't repeat in X's keymaps. If a run is killed in the middle of a hold, the runner's next
  start lets go of every movement key, which turns repeat back on.
- **Idle** (used only off a display of its own): the MIT-SCREEN-SAVER extension (Xorg). XWayland has none, so under GNOME
  it comes from Mutter's IdleMonitor over D-Bus (`gdbus`). With neither, idle can't be told and reads 0, with a warning.
- **Process**: nothing to change: no priority or power-throttling settings, no administrator rights.

## Linux differences (each behind `game_io.LOOK`, `game_io.WINE` or `sys.platform`; Windows is unchanged)

| What | Where | Why |
|---|---|---|
| The Mac's pictures and font shapes first (`look`, default `"mac"`): `templates/*_mac.png`, `shop_font_mac.json`, the "Remaining Enhancements" label, the tooltip stats read at two cuts and checked only when they agree | `shop_reader.py`, `store.py`, `trade.py` | Wine draws the text, as on the Mac. The stricter tooltip reading never stores a digit as verified unless two readings agree |
| The Mac's careful ways with the game's boxes: OK hovered then pressed; 1 s for a box's picture, then read by its text; no click into the name field; the tab scrolled until it shows its top | `store.py` | the game under Wine (`game_io.WINE`) |
| 3 s for the game menu after Esc (Windows 1.5 s) | `channel.py` | the same |
| the minimap title bar's narrow part too | `room_mover.py` | the whole template scored 0.64 in FM1, the narrow part found the minimap |
| own learned files `templates/room_dots_linux.json`, `portal_dots_linux.json` | `room_mover.py` | the Mac sees some entrances elsewhere on the minimap, and one shared file would get conflicting counts from the PCs |
| the client restart: the Mac's steps (`account_recover_mac.py`), with Linux's own launcher start, close (the windows' close request), process list, and the browser read from its own window | `login.py`, `account_recover_mac.py` | the same Nexon launcher under Wine |
| the maintenance popup found and closed | `maintenance.py` | as on the Mac |
| the client's age for its 16-hour restart from `ps` | `client_refresh.py` | as on the Mac |
| the uploader opens market.db with `query_only`, not `mode=ro` | `sync_client.py` | as on the Mac, where `mode=ro` made the crawler's writes fail ("disk I/O error"); safe everywhere |
| `--script tests\x.py` in task_args.txt is read as `tests/x.py` | `task_runner.py` | Windows paths in the live tests' docstrings |

## What is checked

- **A real Wine window** in a private X server (Xvfb, 2026-11-08): a small Windows program built with winegcc, with the
  game's title and a 1366 x 768 client area, a known pixel pattern, and a log of every message it gets. All 45 checks
  passed: finding it, client area (a Wine-drawn frame too), exact pixels, bringing it to the front, mouse moves at the
  right client pixel, clicks, Wine's double-clicks (and clicks 0.6 s apart staying single), the wheel and its gap, all 18
  key names giving the right VK codes and extended flags, a held key giving one `WM_KEYDOWN` and its repeat back on
  afterwards, idle time, closing it, and errors once it's gone. The same through `shop_reader`'s own glides, clicks,
  double-clicks and holds.
- **Offline**: `tests/test_game_io_linux.py`.

## Known risks

- **Look**: a PC whose Wine draws the shop text like neither the Mac nor Windows falls back to OCR, and its readings are
  stored unverified, never wrongly verified. First check the prefix's fonts (Setup step 1); then `tools/learn_mac_font.py`
  (and new `_mac`-style pictures) would be needed for it.
- **The client restart's Google step reads the browser's window**: a browser running as a native Wayland app is invisible
  to it, so that step stops and alerts the owner (nothing is typed). `linux/xdg-open` starts the display's Chrome with
  `--ozone-platform=x11` for that; Firefox would need `MOZ_ENABLE_WAYLAND=0`.
- **Scaling**: the game must be drawn 1:1. Under Wayland fractional scaling, XWayland may scale X windows; keep the
  display at 100 % (or integer scaling with XWayland's native scaling).
- **Machine roles**: `money_swap.py` names the scrape-only machine `"mac"` (`MAC = "mac"`). If a PC takes the
  Mac's role under another name, that's the owner's change to make there.

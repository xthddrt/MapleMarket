# The scraper on a Mac

The Mac is retired as a scraping PC (owner, 2026-12-10, OWNER_DECISIONS 154); its code is still here, and Linux shares
much of it ([LINUX_PORT.md](LINUX_PORT.md)).

The scraper's window, screenshot, mouse and keyboard code lives in **`game_io/`**, one backend per platform, chosen by
`sys.platform`:

| File | What |
|---|---|
| `game_io/__init__.py` | picks the backend; the interface, documented in its docstring |
| `game_io/win.py` | Windows (desk1, desk2). The glide, click and key timing is in `shop_reader.py`, for every platform |
| `game_io/mac.py` | macOS: pyobjc (Quartz + AppKit) |
| `game_io/linux.py` | Linux |

Keys are named, not Windows VK codes: `"left" "right" "up" "down" "shift" "esc" "enter" "alt" "ctrl"`, letters and
digits (`"m"`). `shop_reader.press_key / key_down / key_up / hold_key` take these names (on Windows a VK code still
works too).

## Setup (once)

1. **The game**: the Mac client (a CrossOver/Wine wrapper app, started from its launcher), logged in on this Mac's
   own character with the same key settings as the other PCs
   (M minimap, Shift jump, arrows, Esc menu > Change Channel). **1366 x 768 windowed** (the window is then 1366 x 796
   points: a 28-point macOS title bar over the game). Don't turn on CrossOver's "Retina mode" for the bottle: the game
   must draw at 1x.
2. **Python packages** (Python 3.9 from the Xcode command line tools is fine):
   ```
   cd ~/MapleMarket
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements-mac.txt
   ```
3. **Permissions** (System Settings > Privacy & Security), for the app Python is started from: **Terminal** when you
   run it yourself, the **Claude** app when Claude runs it. Quit and reopen that app after changing them.
   - **Screen Recording**: screenshots of the game, and seeing window titles.
   - **Accessibility**: sending clicks and keys. Without it macOS drops them silently, so the scraper stops with
     a message saying so instead of carrying on.
   - **Input Monitoring**: only for the F8 / F10 hotkeys (`shop_reader.py` live mode, "stop after this shop").
4. **Check**, with the game open (sends nothing):
   ```
   .venv/bin/python tools/mac_probe.py
   ```
   It lists the windows and the one it picked, the permissions, the title bar and Retina scale, takes the
   screenshots three ways (saved in the system temp folder, `mac_probe/`) and scores every template on them.
   Run it again with a shop window open (double-click a sign by hand): it then says whether every name and price was
   read exactly.
5. **Input check** (moves the mouse to the game window's centre, nothing else): click on the game, then
   ```
   .venv/bin/python tools/mac_input_test.py --yes
   ```
   It says whether the mouse got there and whether the game drew its cursor there.
6. **Server**: `config.local.json` with this Mac's own machine name (never `desk1` / `desk2`) and the token, then
   `.venv/bin/python sync_client.py --bootstrap`, as in README "Scraping PC" step 4.

## Running

No scheduled task and no administrator rights on the Mac: start the same entry point from Terminal, with the
arguments on its command line (`task_args.txt` still works too):
```
.venv/bin/python task_runner.py --mover --channel 1-9 --repeat
tail -f logs/crawler.log          # in another Terminal tab (task_runner writes everything there)
```
Stop after the current pass: `touch stop_after_pass.txt`. Stop now: Ctrl+C in its Terminal (the next start lets go
of any key it was holding). A launchd job is possible too: `tools/com.maplemarket.crawler.plist.template` (not
installed; its comments say how, and that the permissions then belong to Python itself, not Terminal).

The pause rule is the same as on Windows: when another window is in front, nothing is sent or read; once the
keyboard and mouse have been idle 10 s, the game is brought back and the run carries on.

`tools/sample_profile.py` shows where a run's time goes (all threads, waits included).

## Settings (config.local.json, all optional)

| Key | Default | What |
|---|---|---|
| `mac_window_owners` | none: any app | app names the game's window may belong to (an app with "Launcher" in its name never counts); needed only without Screen Recording (no window titles then) |
| `mac_window_title` | `"MapleStory"` | the game window's title |
| `mac_title_bar_pt` | measured: window height - 768 | the macOS title bar's height in points |
| `mac_capture` | `"window"` | `"mss"`: screenshots of the screen instead of the game window (for comparison) |
| `ocr_threads` | 2 on the Mac, 4 elsewhere | threads per OCR call (`tools/ocr_bench.py`: on the M2, 2 threads x 2 stats workers is fastest, 119 ms a tooltip vs 172 ms with 4 x 2) |
| `stats_workers` | 2 | background tooltip-stats readers |

Environment variables `MM_MAC_WINDOW_OWNERS` (comma-separated), `MM_MAC_WINDOW_TITLE`, `MM_MAC_CAPTURE` override them.

## How the Mac backend works

- **Window**: `CGWindowListCopyWindowInfo`, a window titled as on Windows ("MapleStory"; titles need Screen
  Recording), at any ordinary or floating level (the game floats its window at level 26 while it is active), from
  any app except one with "Launcher" in its name (or only the apps in `mac_window_owners`); the largest if several.
  Its handle is the CGWindowID.
- **In front**: the topmost real window (levels 0-999, at least 50 x 50, system UI skipped) is the game's, AND the
  app with keyboard focus (Accessibility's focused application) is the game: Spotlight, or Finder after a click on the
  desktop, take keys while the game's window is still on top. If the focused app can't be told, the window order alone
  decides. Bringing it back: activation (NSRunningApplication) plus an Accessibility raise (the Wine app's windows don't
  come up on activation alone).
- **Coordinates**: global points (top-left of the main display). Client area = window bounds minus the title bar.
- **Screenshots** (`capture_client_fast`): `CGWindowListCreateImage` of the client area of the game window alone at
  best resolution (2732 x 1536 on this Retina display), every 2nd pixel taken as whole 32-bit words, then (if the
  display profile isn't sRGB) converted to sRGB on the 1x pixels: 1366 x 768, one pixel per game pixel, ~15 ms
  (~10 ms with the sRGB profile). The same pixels as the careful whole-window path (`capture_window`, used if the scale
  isn't a whole number). Other windows over the game don't show in it.
- **Colours**: macOS hands the pixels over in the display's profile ("Color LCD" shifted our minimap marker's yellow
  255,238,34 to 252,239,86); they are converted back to sRGB (within +-1). Set Displays > Color profile >
  sRGB IEC61966-2.1 for exact pixels and no conversion.
- **Mouse**: `CGEventCreateMouseEvent` posted at the HID level: moves as mouse-moved events (the game follows events,
  not the cursor's position), presses with a click count (2 for the second press of a double-click: within the
  double-click time and 4 px, like the game's Wine bottle settings, DoubleClickSpeed 500 ms). Wheel: one line a notch (the
  bottle has "UsePreciseScrolling" off).
- **Keys**: `CGEventCreateKeyboardEvent` with macOS key codes (arrows 123-126, Esc 53, Return 36, M 46...). Shift,
  Option (Alt) and Control are sent as flags-changed events with their flags, as a keyboard does, and held
  modifiers are added to later keys' flags; arrows carry the number-pad/Fn flags a real keyboard's arrows have.
- **Idle**: `CGEventSourceSecondsSinceLastEventType` (any input). **Process**: `NSProcessInfo` activity (no App Nap,
  no idle sleep while it runs).

## Mac-only differences (Linux shares most of them, see LINUX_PORT.md; Windows is unchanged)

| What | Where | Why |
|---|---|---|
| more font shapes: "d", and pairs that touch ("st", "sy", "mw", and some in shop titles and seller names) | `templates/shop_font_mac.json`: the names' learned by `tools/learn_mac_font.py`, the titles' and sellers' labelled by eye | the Mac draws "d" with a rounder bottom and some pairs touch: 29% of name lines didn't read exactly (each then cost an OCR pass and up to 3 fresh screenshots) |
| a space after "M" needs 4 blank columns, not 3 | `shop_reader.py` after `FONT = ...` | "M ithril", "M achete", "M okbi"; real spaces are 4-5 wide on the Mac |
| "Remaining Enhancements" label template | `templates/remaining_enhancements_mac.png` | the Windows one didn't match: every equipment tooltip was re-hovered as "stats cut off" |
| room entrances on the minimap | `templates/room_dots_mac.json` | the Mac sees them elsewhere |
| portal success counts | `templates/portal_dots_mac.json` | one shared file would get conflicting counts from the PCs |
| minimap title bar: a narrower part of the template too (its first 70 columns) | `room_mover.py` | in rooms with a narrow minimap (FM4) the panel's -/+ buttons fall inside `minimap_titlebar.png`'s width: the whole scored 0.66 (needs 0.9), the narrow part 0.999 |
| 2 OCR threads (Windows 4) | `shop_reader.OCR_THREADS` | fastest on the M2 |
| tooltip stats: read at the brightness cuts 160 and 175 (and 150 if they differ), checked only when two readings agree (Windows: one reading at 190) | `shop_reader.read_tooltip_stats`, `STATS_CUTS_MAC` | the Mac draws tooltip text with twice the soft edge pixels: at 190 digits broke up, 3% of stats unverified and some read wrong yet verified ("Remaining Enhancements 3" for 5); no single cut reads every digit (a "5" over a bright patch: 6 at 160-165, 5 at 150 and 170+). 396 tooltips: 0 unverified, none different from a single verified reading; ~0.8 s OCR a tooltip instead of 0.4 (background workers) |
| the uploader opens market.db normally with `query_only` (Windows: `mode=ro`) | `sync_client.sync_once` | a `mode=ro` reader made the crawler's writes fail with "disk I/O error" (6 rooms skipped in 4.5 h) |
| wheel notches at least 1.2 s apart | `game_io/mac.py` `wheel_down` | the game ignored a notch 0.2-0.9 s after the last (12% of page turns retried, 1.25 s each) |
| a minimised game window is found and un-minimised | `game_io/mac.py` `window_info`, `_ax_raise` | after a game restart its window wasn't returned by its ID |

`tools/learn_mac_font.py` labels the Mac's unread name lines by the one game item name that fits them, keeps a new
shape only if at least 3 lines that read back exactly back it, and refuses to write if any line would read
differently from its label. If names stop reading exactly after a game update, run it again (`--write`) after a run with
`SAVE_SHOP_IMAGES = True` in `shop_reader.py`: it reads the saved shop lists, not kept since 2026-11-24.

## What is checked

Live on the Mac (2026-10-11): entering, crawling and leaving rooms, mouse, double-click, wheel, M, Esc / Enter, logging back in
after a disconnect, changing channel. Official run 01:34-06:12 (machine "mac", channels 13-18, `--repeat`): 3357 scans, every
name, price and item verified; passes of 98-118 min.

The buyer up to the confirmation: a row re-checked (`row_matches`) and double-clicked, the message box and a stack's
quantity and total-price boxes read, Esc cancels, LEAVE STORE leaves. Its own store (2026-10-16) and real purchases (2026-10-17)
were run there later.

`regress.py`'s baseline screenshots are the Windows PCs' own, so on the Mac it checks little.

## Known risks

- **Retina / scaling**: exact matching needs the game's own pixels. Taking every 2nd pixel is exact only while the
  game draws at 1x and macOS scales it up by exactly 2 (any Retina "scaled" display setting keeps that; CrossOver's
  Retina mode, or a window that isn't 1366 x 768, would not). `mac_probe.py` shows the block uniformity (99.67% of the
  2x2 blocks one colour, 2026-10-10) and the template scores.
- **Minimap title bar**: Windows may need the narrow part too in narrow-minimap rooms (not checked there). The minimap's
  bottom edge (used only when an announcement covers the title bar) scored 0.84 in FM4 for the same reason, and the full
  panel's edge there sat 133 px below the title bar, not the 137 in `BOTTOM_EDGE_BELOW`: not changed, to check live.
- **Title bar height**: measured as the window's height minus 768; if the game window isn't 1366 points wide a
  28-point default is used with a warning (`mac_title_bar_pt` sets it).
- **Speed**: a room's first visit is slower than a revisit (no shop history yet: cut-off names are hovered, except most
  equipment's).
- **Permissions** belong to the app Python runs from; after a macOS or app update they can be reset: the probe and
  the scraper's start say so.
- `CGWindowListCreateImage` is deprecated from macOS 14 (ScreenCaptureKit replaces it); fine on 13.4.

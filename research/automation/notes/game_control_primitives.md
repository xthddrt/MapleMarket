# Lens: existing game-control primitives (read-only analysis, 2026-10-10)

What the scraper can already see and do in the game, and how close that comes to each thing the
three-account trader needs. Line numbers are as of commit f5a95ce.

## 1. How the scraper sees and acts

| Primitive | Where | Notes |
|---|---|---|
| Find the window | `shop_reader.find_game_window` (190) | `FindWindow(None, "MapleStory")`; `_game_is_in_front` follows a new hwnd of the same process |
| Focus | `shop_reader.bring_to_front` (290) | SwitchToThisWindow, then AttachThreadInput + SetForegroundWindow, then a click on the title bar |
| Pause when the user touches the PC | `shop_reader.require_game_in_front` (222) | called by `grab`, `key_down`, `press`. If another window is in front: send nothing, wait until 10 s of idle input (`GetLastInputInfo`), refocus, carry on; stop after 30 min. Bumps `sr.PAUSES`; callers re-check state (`room_mover.known_location`, `room_crawler.recheck_after_pause`, `channel.STATE["pauses"]`) |
| Screenshot | `shop_reader.grab` (274) | `mss`, client rectangle only, BGR numpy array; `SKIP_BLANK` waits out black frames during crawls |
| Mouse | `move_mouse` (328), `press` (389), `click` (400) | `win32api.SetCursorPos` along a randomised Bezier glide, `mouse_event` LEFTDOWN/UP; single or double click, jitter, waits out Windows' double-click time for repeated singles; cursor clamped inside the client |
| Wheel | `scroll_list_down` (2026) | `mouse_event(MOUSEEVENTF_WHEEL, -120)`: exactly one page of a shop list |
| Keys | `press_key`, `key_down`, `key_up`, `hold_key` (357-386) | `win32api.keybd_event` with the scan code; arrow keys get EXTENDEDKEY. **There is no typing of text or numbers** (no letters, digits, Shift handling, Backspace) |
| Admin rights | `setup_admin_task.ps1`, `task_runner.py` | the game runs elevated, so input only reaches it from an elevated process: the `MapleMarketCrawler` scheduled task (Interactive, RunLevel Highest). `task_runner` sets normal priority, turns off power throttling, sets DPI awareness, releases held keys on start |
| Template matching | `cv2.matchTemplate` TM_CCOEFF_NORMED everywhere | templates/: `shop_buttons.png` (the visitor shop window anchor), `ok_button.png`, `character_info_title.png`, `channel_window_title.png`, `game_menu_title.png`, minimap pieces, `coin_*`, `slot_*`, `booth_*`, `balloon_*`, `cursor_hand.png`, `scroll_thumb*`, `remaining_enhancements.png`, `digits/0-9.png` (UI.wz Basic.img ItemNo). `my_name_tag.png` ("AMWF") is in the repo but **no code uses it** |
| Exact bitmap font | `font_reader.py`, `templates/shop_font.json` | shop list font (item names, price lines, shop title, seller box). Unknown shape -> line is None, never a guess. `tooltip_font.json` exists (bold), but tooltip titles and stats are still read with OCR (`tooltip_title_text`, `read_tooltip_stats`) and checked against game data |
| OCR | RapidOCR (`ocr`, `ocr_small`, `stats_ocr`) | fallback only; results flagged unverified |
| Logging | stdout -> `logs/crawler.log` + `logs/crawl_<time>.log` (`task_runner.HangWatchLog`, which also dumps stacks after 60 s of silence); failure screenshots `captures/<day>/failed/*`; SQLite tables `crawls`, `crawl_shops`, `channel_log` | `sync_client` uploads `crawls, scans, listings, crawl_shops, channel_log, item_kinds` only (`central_server.TABLES`) |
| Stop controls | F10 (pynput listener) stops after the current shop; `stop_after_pass.txt`; `schtasks /End` | |

## 2. Reading a shop window (visitor view)
- Anchor: `find_anchor` on the SELLER INFO / BUY ITEM / LEAVE STORE block. All offsets are from it:
  title `TITLE_BOX`, seller `SELLER_BOX`, rows at `ROW_TOP + k*ROW_H` (6 visible, 40 px), icon `ICON_INSIDE`,
  quantity digits on the icon at `QTY_X, QTY_Y`, `LEAVE_STORE = (42, 58)` (room_crawler).
- `scan_live` (2039): parks the cursor on the scrollbar, reads each page (`parse_rows`: exact name, exact
  "N for X mesos", `read_quantity` from icon digits, `row_is_sold` by grey text), turns pages with the wheel
  (`judge_scroll` + exact scrollbar thumb), hovers cut-off names and equipment for tooltips
  (`hover`, `wait_for_tooltip`, `read_tooltip`, `read_tooltip_stats`, `check_stats_against_game`), confirms the
  seller by two exact readings. Returns items with `position`, `item_name`, `name_checked`, `price`,
  `bundle_size`, `quantity`, `price_checked`, `sold`, `stats`, `stats_checked`.
- **Not read today:** the BUY ITEM button, the meso box next to the coin, the visitor slots. In
  samples/shop_top.webp (seller A) and samples/shop_sneak_live.png (seller B) the box shows 900 in
  both: almost certainly **our own mesos** (the visitor's), not the seller's. To be confirmed live.
- Open shops in a room: `room_crawler.find_shops` (coins, booth counters, balloon tails, cut-off signs),
  `look_round`, double-click the board (`BOARD_CLICKS`), `wait_for_shop`, full-shop detection
  (`sign_is_full`, "The room is full." popup), wrong-shop detection (`judge_title`, `same_shop`,
  `remembered_spot`), `close_character_info`, `dismiss_popup`, `leave_shop` (Esc, then LEAVE STORE).

## 3. Movement and location
- Entrance: compact minimap dot (`my_dot`, `find_dot`), `walk_to_dot` (hold/tap arrows), learned portal spots
  (`portal_dots.json`, `go_through_portal`), floors (`change_floor`), `enter_room` / `leave_room`
  (`up_into_new_map` watches the fade). Map name read by OCR twice (`map_name_now`).
- Inside a room: `room_dot` (our exact yellow marker on the room minimap), `walk_to_x`, `to_bottom_level`
  (Down+Shift), ladder climb for rooms 7-11, `back_to_room_entrance` (the owner's method), `room_dots.json`.
- Why the no-move rule: the code relies on arriving at the same spot in each room. Shops are identified by
  their sign's screen position from that spot (`look_round` docstring, `remembered_spot`, `crawl_shops.x/y`),
  and `leave_room` presses Up because "crawling doesn't move us". Moving breaks shop identity on the website
  and the way out. (The README states the rule but gives no other reason. Ban caution may be part of it:
  ask the owner.)
- Channel: `channel.change_channel` (Esc menu, CHANGE CHANNEL, double-click CH.n, fade, re-read),
  only in the Entrance.
- Login: `login.ensure_in_game` (OCR of the buttons; saved ID; world Windia; CH.18 or a lit one; the
  highlighted character).

## 4. Owner needs: what exists, what is close, what is missing

### Buy from an open shop (scraper accounts)
- Exists: open the shop, read every row with verified flags and stats, page positions, scroll, close.
  `_crawl_room` holds the shop open between `scan_live` and `leave_shop`; that is where a buy hook goes.
- Close: row click point (`hover` already computes the row's screen point); BUY ITEM is in the anchor
  template (about (42, 38) from the anchor, between SELLER INFO and LEAVE STORE: measure it); `popup_ok_button`
  for message boxes; `row_is_sold` / `read_quantity` to see the result; `cursor_drawn_at` for "the game
  caught up".
- Missing: select row -> BUY ITEM (or a double-click on the row?) -> quantity dialog (template, a number
  typed or arrowed, OK) -> result read-back (row quantity drop or grey, our meso box drop, error texts
  such as not enough mesos / inventory full / item already sold). A digit-typing primitive. A per-buy record
  table (and server upload). Re-reading the row just before clicking (another visitor may have bought it).

### Read our own inventory and mesos
- Exists: the item-count digit templates are the game's ItemNo font, which also draws counts in the inventory;
  the tooltip finder and stats reader work on any hover tooltip; game data (`game_items`).
- Close: the meso box in any shop window we visit (see above); icons are in every saved shop row image
  (`rows_img`, `ICON_INSIDE`), so an icon library (name -> 32x32 icon) can be built from scans already saved.
- Missing: the inventory window (key I by default; check the character's key settings), its tabs
  (Equip/Use/Setup/Etc/Cash), slot grid, meso readout and scrolling; icon matching; a local ledger of what
  each account holds (the safer source of truth: we know what we bought), reconciled with the window.

### Open our own store from a permit (shop host)
- Exists: walking inside a room (`walk_to_x`, `to_bottom_level`, ladder, `room_dot`), sign detection to see
  occupied spots (`find_shops`), room minimap (other players' markers are red, per `room_dot`'s docstring).
- Missing, all of it: choosing a free legal spot (the game refuses spots too close to a portal or another
  store: messages unknown), the permit in the Cash tab (double-click), the title entry (text typing),
  the owner's store window (a different layout from the visitor one: none of the offsets apply), moving
  items in (drag or double-click from inventory), the price / bundle-count dialog per item, Open, then
  verifying our own store from the outside (we can't visit our own; another account can, with `scan_live`).
  Watching sales while open (owner view rows) and closing.

### Trade window between two characters
- Exists: `close_character_info` knows the CHARACTER INFO window (a double-click on a player opens it).
- Missing: finding the other account's character on screen (a name-tag template per account, as
  `my_name_tag.png` for AMWF; each account's tag must be captured), the invite (CHARACTER INFO button or
  right-click menu: not known for this client), accept on the other PC, the trade window (item slots, mesos
  field kept empty, both confirmations), a check of what arrived. Cross-PC coordination (each PC runs one
  account): there is no channel between PCs except the central server, which has no such endpoint.

### Walk to a spot
- Exists in the Entrance (minimap dot to the half pixel, learned portal spots) and in rooms (`walk_to_x`,
  levels, ladder). Close for the shop host. Jumping onto platforms other than the bottom one / the 7-11
  central rock is not done.

### Find another character on screen
- Close: `my_name_tag.png` (unused) shows the approach: an exact name-tag template. Seller names are read
  exactly in the shop window's seller box; map name tags use another (white-on-dark) rendering, not learned.
  Room minimap red markers give positions but not names.

## 5. Risks and gotchas for a new layer
- Every click and key goes through `require_game_in_front`; a pause can happen between a decision and the
  click. A buy (and anything typed followed by Enter) must re-check `sr.PAUSES` and the screen first.
- Enter and Esc are dangerous while a dialog of unknown kind is open (Esc opens the game menu when nothing
  is open: `channel.open_window` relies on it).
- `key_down` uses `keybd_event`; text fields in the game may need WM_CHAR-producing input (keybd_event does
  produce it through the message loop) or IME handling. Untested.
- Black frames, the cursor drawn into screenshots, see-through tooltips and other players over windows are all
  handled for the visitor shop window only; new windows need the same care.
- A shop takes 3 visitors: a buy decision must be quick; the fair-price data must be local.

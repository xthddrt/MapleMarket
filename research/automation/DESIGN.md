# Three-account trader: design (draft for the owner, 2026-10-10)

> **Pricing update (2026-10-10, final):** where this design says "sell at fair + b/2 sigma", b 0.5/0.5/0.75 or a
> 20k mesos cap, the owner has since settled on: buy at fair x 10^(-1.0 sigma) for every kind and at least 20% below
> fair (2026-10-11), **sell at fair**, at
> no mesos cap, and of any item at most max(1, 10% of its 12 h volume) held (2026-10-11). See OWNER_DECISIONS.md and
> research/optimize/strategy.py.

This is a design only. No code has been written for it. It builds on the owner's decisions in
[OWNER_DECISIONS.md](OWNER_DECISIONS.md) and on four read-only analyses:
- the game-control primitives ([notes/game_control_primitives.md](notes/game_control_primitives.md));
- the game mechanics;
- the fair-value service;
- three-account coordination.

Line numbers are as of commit f5a95ce.

Words used below:
- **host**: the account sitting in its store.
- **scraper**: an account walking channels, reading shops and buying.
- **lot**: one purchase, kept with its own cost.
- **key**: an item_id. Equipment pools every stat roll into one fair price.
- **fair, sigma**: from fair_v3. sigma is a log10 spread.
- **buy_k, sell_k**: the owner's b and b/2. buy_k is 0.5 for stackables and NX pieces and 0.75 for equipment;
  sell_k is half of that.

---

## 0. Before anything is built: three things the owner must settle

1. **The server.** The owner runs this game server (OWNER_DECISIONS #1); it is an automation research project.
   Phase 1 below adds no new game actions; phases 2-4 do.
2. **Screenshots of the screens the code has never seen** (OWNER_DECISIONS #6), saved to samples/:
   - the buy quantity dialog, and the messages for not enough mesos, inventory full and sold meanwhile;
   - the inventory window (each tab, and its meso display);
   - using a store permit: the title prompt, the owner-side store window, the add-item / price / bundle dialog,
     the Open button, and the refusal for a bad spot;
   - the trade invite (right-click menu or CHARACTER INFO), the trade window and its confirm steps.

   Every UI step in phases 2-4 is built from these screenshots.
3. **Hardware.** OWNER_DECISIONS #3 says two Windows desktops and one Mac. All game control today is
   Windows-only (pywin32, the elevated scheduled task). Until a macOS platform layer exists (phase 5), the
   Mac account cannot take part, and the rotation runs with two accounts (section 5.8).

---

## 1. What we are optimising and what the evidence says matters

ROI is the goal; cash flow is assumed not to be a problem. The backtest of the owner's rules (one 24 h window,
6% fill share, so treat the figures as indicative):

| Lever | Effect on total J (the backtest's profit measure) | Consequence for the design |
|---|---|---|
| Fair price refreshed every 15 / 60 / 180 min instead of continuously | -2% / -3% / -6% (the 9 passing items: within noise) | The hourly server refresh is enough. Buy decisions are made locally from a cached file; no network call while a shop window is open (except a short cap reservation) |
| Extrapolating fair along the published path instead of holding it flat | recovers about half of that loss | Publish a short forward path |
| Repricing every 2 h vs never | +8% (all items), +5% (passing 9) | The host reprices, at most every 2 h |
| Listing delay: bought items waiting in a scraper's bag | 90 / 180 / 360 min cost 3-7% on lots bought in the first 12 h (more in the raw window) | **This matters more than price freshness.** Items should reach the store soon. See the optional restock in section 5.7 |

The stock cap keeps the money at stake small. 20,000 mesos at cost per item, for the 9 items that pass today,
is at most about 180,000 mesos of stock across all three accounts. Pan Lid's buy limit (about 28,600) is above
the cap, so only cheaper pieces of it can ever be bought.

---

## 2. Architecture

```
 PC (desk1 / desk2 / Mac), one game client, one account               central server (Lightsail)
 ┌──────────────────────────────────────────────────────┐            ┌──────────────────────────────────────┐
 │ task_runner --trader (elevated scheduled task)       │            │ refresh_scalp.py (hourly)            │
 │   role loop: SCRAPER | HOST | HANDOVER               │            │   + new step "trader prices"         │
 │                                                      │  HTTPS     │     -> trader_web/prices.json        │
 │ existing scraper: room_mover, room_crawler,          │  Bearer    │                                      │
 │   shop_reader, channel, login, sync_client           │  per-PC    │ central_server.py                    │
 │                                                      │  token     │   /api/trader/*  (trader_server.py)  │
 │ new trader/ package:                                 │ <────────> │   trader.db (separate from           │
 │   prices.py   poll + cache prices.json               │            │     central.db: never in /api/snapshot│
 │   rules.py    buy_ok, bundles, ask, floor (stdlib)   │            │     or the research freeze)          │
 │   buy.py      in-shop buy flow                       │            │   rotation orchestrator              │
 │   inventory.py, mesos (readers)                      │            │   kill switch                        │
 │   store.py    own store: open, price, read, close    │            │                                      │
 │   spots.py    find a store spot                      │            │ review page: "Trader" tab (password) │
 │   trade.py    trade window, partner by name tag      │            └──────────────────────────────────────┘
 │   ledger.py   local outbox + audit log               │
 │   safety.py   limits, kill switch, dry run           │
 │   keys.py     type digits/text (new primitive)       │
 │   platform.py win32 now, macOS later                 │
 └──────────────────────────────────────────────────────┘
```

### 2.1 What is reused from the scraper

| Need | Reused | Source |
|---|---|---|
| Window, focus, pause when the user touches the PC, screenshots | `find_game_window`, `bring_to_front`, `require_game_in_front`, `grab`, `sr.PAUSES` | shop_reader.py:190-325 |
| Mouse, wheel, keys | `move_mouse`, `click`, `press_key`, `key_down/up`, `hold_key`, wheel as in `scroll_list_down` | shop_reader.py:328-431, 2026 |
| Read a shop exactly | `scan_live`, `find_anchor`, `parse_rows`, `read_quantity`, `row_is_sold`, tooltip and stats readers | shop_reader.py:497-706, 2039-2505 |
| The buy hook point | `room_crawler._crawl_room`'s `save()`, after `sr.save_scan` and before `leave_shop` (the shop is still open) | room_crawler.py:751-764 |
| Message boxes, full shops, closing windows | `popup_ok_button`, `dismiss_popup`, `sign_is_full`, `leave_shop`, `close_character_info` | room_crawler.py:236-520 |
| Signs in a room (for free spots) | `find_shops`, `look_round`, and `crawl_shops.x/y` from every crawl | room_crawler.py:91, 542; schema.py:55 |
| Walking | Entrance: `my_dot`, `walk_to_dot`, `enter_room`, `leave_room`. Rooms: `room_dot`, `walk_to_x`, `to_bottom_level`, the ladder, `back_to_room_entrance` | room_mover.py |
| Channels, login | `channel.change_channel` (Entrance only), `login.ensure_in_game` (lands on CH.18) | channel.py, login.py |
| Bitmap font, digits | `font_reader.read_line` (`shop_font.json`), `templates/digits` (the game's ItemNo font, also drawn on inventory icons) | font_reader.py |
| Finding a character by name | the approach of the unused `templates/my_name_tag.png` ("AMWF"): one exact template per account | templates/ |
| Running elevated, logs, stop controls | `task_runner` modes, `HangWatchLog`, F10, `stop_after_pass.txt`, `setup_admin_task.ps1` | task_runner.py |
| HTTP with a token, the server's write pattern | `sync_client.get/post/load_config`; `central_server` `write_lock` and all-or-nothing writes | sync_client.py, central_server.py:282-332 |
| Pricing maths | `engine.buy_threshold`, `target_ask` (ask_cap False), lot floor `cost/(1-fee)+1`, the cap cut; `export_scalp.B_KIND`, `swap_in` | research/backtest/engine.py:809-836, 1185-1226; research/optimize/export_scalp.py:64-122 |
| Fair model with a forward path | `FairModel.from_db`, `predict` (closed form between observations) | research/fairprice/fair_v3.py:243-253 |

### 2.2 What is new
- **Primitives:** typing digits and text; the inventory and meso readers; the owner-side store window; the
  trade window; name tags.
- **Server side:** the trader prices step, trader.db, the `/api/trader/*` routes and the orchestrator.
- **Packaging:** research/ is untracked in git. Anything the PCs or the server import (trader rules, the
  prices step) must be committed, and new server files added to `FILES` in deploy/push_server.py.

---

## 3. Pricing rules: one module, used everywhere

`trader/rules.py` uses the standard library only (the scraping PCs have no pandas or scipy). Its unit tests
compare it with `engine.py` on recorded data (section 9.1).

```
fee       = 0.03
fair_now  = log-interpolate(item.path, minutes since snapshot_at); held flat after the last point
buy_limit = floor(min(fair_now * 10**(-buy_k*sigma),
                      0.97 * ceil(fair_now * 10**(sell_k*sigma)) - 1))     # threshold_only: the planned ask still earns after the fee
ask_each  = ceil(max(cost_each / (1 - fee) + 1,                           # floor: never below cost/0.97 (+1 as in the engine)
                     fair_now * 10**(sell_k*sigma)))
price_bundle (listing) = ask_each * bundle_size
```

- **Buy only when** `price_bundle / bundle_size <= buy_limit` (strictly not above it) and every other check in
  section 4.2 passes.
- **Cap:** `cap_left(key) = 20,000 - (cost of every unsold unit of that key held by any of the three
  accounts, listed or not) - (open reservations)`.
- **Merged lots in one store slot:** the floor uses the highest lot cost in the slot (conservative; owner
  question 11).
- **A held key that has no fair price, or has left the buy list,** keeps being listed: at its last ask, or at
  its floor if it was never listed. Never below the floor.

---

## 4. Logic 2 (built first): buying, using the fair value tracker

### 4.1 Where the numbers come from
The server publishes one file every hour, computed in its own light step of refresh_scalp.py, right after
"fair events" and before the heavy export. A failing export then never stops the prices. (The analysis found
the export may now fail: `engine.check_config` refuses the default fair fit, and export_scalp passes no
`fair_t_fit`.)

The file is swapped in atomically with `export_scalp.swap_in(..., 'link')` and served at
`GET /api/trader/prices` (section 7.2). Each PC polls it every 5-10 min (about 36 KB gzipped), keeps the last
good copy on disk (`trader_cache/prices.json`), and decides locally.

| Age of the cached file (`now - snapshot_at`) | Buying | Listing / repricing |
|---|---|---|
| up to 180 min | normal | normal |
| 180 min to 24 h | **no new buys** | allowed (the floor protects cost) |
| over 24 h | no buys | relist only at old asks, no price-driven reprices |
| unknown `schema` | no buys | no reprices |

### 4.2 The buy decision, made at the moment a shop has been read
The hook is `trader.buy.consider(hwnd, scan, ctx)`, called in `_crawl_room.save()` while the shop is still
open. It returns at once (no clicks) unless every one of these holds for a row:

1. Mode is `live` (otherwise the decision is only logged; section 9.2), and no kill switch is set
   (section 8).
2. The reading is verified: `name_checked`, `price_checked` and `item_id_checked`, plus `stats_checked` for
   equipment, and not `quantity_doubtful`. Only exact readings are bought; this is the data-accuracy rule
   applied to money.
3. The row is not sold (`sold` False, `quantity > 0`), and the bundle price is under the placeholder
   (10,000,000).
4. The key is in `buy_list` and `eligible_buy` in the cached prices, and that file is at most 180 min old.
5. The seller is not one of our three characters. Names are compared with I and l folded together, because
   they are one shape in the game's font.
6. The item can move between accounts: not `tradeBlock` and not `accountSharable` in game_items. If it is
   one-of-a-kind (`only`), none of our accounts may already hold one.
7. `price_each <= buy_limit(now)`.
8. Our mesos are known: the visitor meso box in this shop window, read exactly. (It is believed to show our own
   mesos; confirm live.) An unread meso box means no buy.

Bundles to take:
```
bundles = min(row.quantity,
              floor(cap_left(key) / price_bundle),
              floor(mesos / price_bundle),
              floor(limits.max_per_buy / price_bundle),
              floor(pass_budget_left / price_bundle))
```
If several rows qualify, they go in order of expected value, `(buy_limit - price_each) * units`, at most
`limits.max_rows_per_shop` (5) rows per visit.

### 4.3 The buy flow on screen (needs the owner's screenshots and the Windows PC)
For each chosen row:
1. **Reserve.** `POST /api/trader/reserve`, about 0.1-0.3 s. The server independently re-checks the buy list,
   the price against its own copy of the limit, the cap across all accounts, and the daily limit. If the
   server cannot be reached, nothing is bought (fail closed).
2. **Get to the row's page.** `scan_live` ends on the last page, so rows are bought from the last page
   backwards. Paging up is one wheel notch the other way (new, trivial).
3. **Re-read just before clicking.** Check `sr.PAUSES` is unchanged since the decision. Grab a fresh frame,
   park the cursor (`cursor_drawn_at`), and re-parse that row exactly. Name and price must be identical and
   quantity at least `bundles`; otherwise buy fewer or release. Another of the shop's 3 visitors may have
   bought it.
4. **Buy.** Click the row, then BUY ITEM. Its offset from the anchor is estimated at about (42, 38); measure
   it. Whether a double-click on the row also works is an owner question.
5. **Quantity dialog.** Template-match it, type `bundles` with the new `keys.type_digits`, and read the typed
   number back exactly. Press OK only if it matches. A dialog that does not match the template means Esc
   (Esc only once a dialog is known to be open; with nothing open, Esc opens the GAME MENU), release, and log
   a failure screenshot.
6. **Read the result.** The message boxes (sold out, not enough mesos, inventory full) are matched by
   template from the owner's screenshots. Then the row's quantity must drop by `bundles` or the row turn grey,
   **and** the meso box must drop by exactly `bundles * price_bundle`.
   - Both agree: `buy` confirmed.
   - Mesos unchanged: `buy_failed`, reservation released.
   - Anything else: `buy_unknown`. That account stops buying until its inventory and mesos are reconciled
     (section 8.3).
7. **Record.** Append an event to the local outbox (`trader_local.db`) and `POST /api/trader/events`. Before
   and after screenshots go to `captures/<day>/trader/`. The listing id is tagged as lifted by us, so the
   server can keep our own lifts out of the fair inputs if the owner wants (owner question 12).

**Triggers for a rotation.** Mesos below `M_low`, or a "wouldn't fit" or inventory-full message, makes the
scraper send `POST /api/trader/rotation/request`. `M_low` defaults to 5,000 or to the cheapest buy-list
bundle it would have bought, whichever is larger. The scraper keeps scraping, and buying when it can afford
to, until the server sends a command.

**Speed.** A buy adds about 5-10 s per row to a room visit (65-90 s today). The scrape pass gets a little
longer, and the public data a little older.

---

## 5. Logic 3: handover coordination (one shop owner at a time, all items to them)

### 5.1 Roles
- The server assigns roles, not `task_args.txt`. There are three: `SCRAPER_LO` (channels 1-9), `SCRAPER_HI`
  (channels 10-18) and `HOST`.
- Each PC asks for its role and current command with `GET /api/trader/me`: at every room boundary (65-90 s)
  while scraping, every 60 s while hosting, and every 5 s during a rotation.

### 5.2 When a rotation starts
- **Trigger.** Scraper X runs low (section 4.3). The server accepts the request only when all of these hold:
  - no other rotation is running;
  - the kill switch is off;
  - X's heartbeat is under 3 min old;
  - the last rotation was more than `rotation_cooldown_min` ago (default 120; owner question 9).
- **If both scrapers are low,** the one with fewer mesos becomes host.
- **The owner's rule:** X (out of mesos) becomes the new host. The old host H, holding the sale mesos, takes
  X's channel range. The other scraper Y gives its items to X too, then goes back to its own range.

### 5.3 Meeting point
- The handover happens in the **Free Market Entrance of the host's channel**, at two fixed x positions on the
  Entrance minimap: `giver_x` and `receiver_x`, about 60 map px apart, in a quiet stretch the owner picks.
  - Scrapers already walk the Entrance with `walk_to_dot`.
  - Channels change only in the Entrance.
  - Nobody walks inside a room except the host, which keeps OWNER_DECISIONS #2.
- **Partner identification.**
  - Each account's name tag gets an exact template (as `my_name_tag.png` for AMWF).
  - The invite is sent only to a tag that matches exactly and stands near the expected x.
  - An invite is accepted only from the partner the server named for the current step; anyone else is
    declined.

### 5.4 Rotation sequence (each step is a server command; each result is a `POST /api/trader/step`)

```
REQUESTED
  -> GATHER       X and Y finish their current room, go to the Entrance of the host channel
                  (change channel there), walk to receiver_x / their wait spot.
                  H keeps selling (the store spot stays occupied as long as possible).
  -> CLOSE        once X reports AT_MEETING: H reads its owner window (final sales), closes the store
                  (unsold items return to its inventory), reads inventory + mesos,
                  back_to_room_entrance, Up, walks to giver_x.
  -> TRADE_H_X    rounds of up to S items (S = trade window slots, unknown; plan assumes 9) planned by the
                  server from H's lots and X's free slots per tab. Each round: section 5.5.
  -> RELEASE_H    H becomes SCRAPER for X's old range and leaves.
  -> TRADE_Y_X    Y moves to giver_x and gives its items the same way, then returns to its range.
  -> OPEN         X, now HOST: enters the store room, finds a spot (section 6.1), opens the store priced
                  from /api/trader/store_plan (section 6.3).
  -> DONE
any step: deadline exceeded or failed -> ROLLBACK (section 5.6)
```

Typical duration, estimated: gathering 3-8 min (finish a room, walk, change channel). Each trade round 1-2 min.
Opening 3-10 min. The store spot sits empty from CLOSE until X's store is open: about 10-25 min.

### 5.5 One trade round (giver G, receiver R)
1. G finds R's name tag. G sends the invite (right-click menu or CHARACTER INFO; unknown for this client).
   R's PC sees the invite, reads the inviter's name exactly, checks it against the partner, and accepts.
2. G places the planned items. A stackable gets its full quantity typed and read back. **The meso field is
   never touched.**
3. G checks its own side against the plan, and that the meso field shows 0.
4. R reads G's side (names exactly; quantities from the ItemNo digits; equipment stats by hovering) and checks
   it against `expected`. R's own side must be empty and its meso field 0.
5. Both press Trade or Confirm, as the window requires. Any mismatch means cancel; it is never confirmed.
6. Both re-read their inventories (and mesos: they must not change) and post the step with what they observed.
   The server moves the lots to R only when both sides' observations agree. Otherwise the lots in that round
   become `unknown` and the rotation stops for reconciliation.

### 5.6 Rollback rules (simple on purpose)
- **No item has moved yet:** H reopens its store at its spot with its own items, X and Y resume scraping, and
  the rotation is `ROLLED_BACK`.
- **At least one H→X round succeeded:** X is committed to hosting. X opens with what it holds. What did not
  move stays with its giver (H or Y), keeps its lots in the ledger, and is handed over at the next rotation or
  restock.
- **A crashed or stale partner** (heartbeat over 3 min): its step fails at the deadline. The rotation goes on
  without it where it can:
  - Y missing: X hosts with H's items and its own.
  - H missing: X hosts with its own items. H's store is assumed closed (a store ends at logout).

### 5.7 Optional: restock without a full rotation (owner question 10)
Bought items wait in scrapers' bags until the next rotation, and listing delay is the biggest measured cost.
The host already closes its store every 2 h to reprice. A scraper holding at least `restock_min_value` (for
example 10,000 at cost) could meet the host at that moment for an item-only handover (scraper gives, host
receives), using the same trade round. This needs a short walk by the host to the Entrance and back, which only
the host is allowed to do anyway.

### 5.8 Until the Mac can play (two accounts)
The scraper runs channels 1-18 (about 4 h a pass). The host stays. When the scraper runs low, the two swap
(H→X only). It is the same state machine without Y.

---

## 6. Logic 1: the host finds a spot, opens the store and prices every item

### 6.1 Finding a good spot
1. **Rank channels and rooms** with `GET /api/trader/spots`. The server builds it from the latest crawl of
   each room (`crawl_shops.x/y`, the sign points seen from the room's arrival spot), and adds:
   - sales per 100 listed rows: room 1 has 9.4 and rooms 6-11 have 6.0-6.8; channel 1 has 11.4 and
     channel 7 has 4.9;
   - how full the room is: rooms 1-3 have a median of 22 shops and up to 24-25.

   Default preference: the last spot that worked, then room 1, 2, 3 on channel 1, then channel 2, and so on
   (owner question 14).
2. **Free gaps, worked out from the signs.**
   - Group the signs into platforms by y (within 40 px, `SAME_ROW_PX`).
   - On each platform, a gap between neighbouring signs, or between a sign and the platform's end, is usable
     when it is at least `2 x 130` px wide. The data shows signs on one platform are almost never closer than
     120-130 px.
   - The candidate spot is the middle of the gap.
   - Keep `portal_clearance` px away from the room's portal. Start at 150 px; the true rule is unknown, and is
     learned from the refusal messages.
   - Prefer the bottom level (`to_bottom_level`), and the upstairs rock in rooms 7-11 (the ladder), because
     those can already be reached.
3. **On arrival, look again** with `look_round` from the arrival spot. Spots taken since the last crawl are
   dropped, and spots with a player standing there (a red marker on the room minimap) are moved down the
   list.
4. **Walk:** `to_bottom_level` (and the ladder in rooms 7-11), then `walk_to_x(target_dot_x)`.
   - Turning screen x into room-minimap x needs a per-room calibration table, `spot_map.json` (the minimap
     scale, each platform's y and x range, the portal x).
   - It is measured once per room in an owner-attended live session, as `room_dots.json` was.
   - Confirm the position with `room_dot`.
5. **Try to open** (section 6.2). A refusal message is matched by template:
   - The spot is marked bad, with the reason, in `spots`.
   - Try the next candidate, at most 5 per room. Then the next room. Then the next channel, through the
     Entrance: `back_to_room_entrance`, Up, `change_channel`.
6. **Remember** spots that worked (channel, room, platform, minimap x) for next time.

### 6.2 Opening the store (needs the owner's screenshots and the Windows PC)
1. **Pre-checks.**
   - Read the inventory with `inventory.read_all()`, and refresh it first by opening and leaving the Cash Shop
     or relogging if a store was just closed (the Oct 7 notice).
   - Read the mesos.
   - Check the permit is in the Cash tab. Each account needs its own; it is probably untradeable.
   - Fetch `GET /api/trader/store_plan`.
2. Double-click the permit, wait for the title prompt, type the title (owner question 15), and confirm. A
   refusal here (bad spot) goes back to section 6.1.
3. **Owner store window.** It has a new anchor and new offsets, measured from the screenshots. For each planned
   slot, in rank order:
   - put the item in (drag or double-click, whichever the client uses);
   - in the price / bundle dialog, type the bundle size, the number of bundles and the price per bundle;
   - read each field back exactly before OK;
   - **re-check the floor locally with rules.py before typing the price** (a second check after the server's);
   - after OK, read the new row in the owner window (name, "N for X mesos", bundles) and compare it with the
     plan. A mismatch means removing the item and trying once more; after a second failure, close the store
     and alert.
4. Press Open. Confirm the store is open (the owner window's state, or our sign seen on screen).
5. Post `listed` events and a `store_session`.
6. **Check from outside.** The scraper covering the host's channel reads our store like any other shop on its
   next pass, with `scan_live` and verified flags. The server compares that scan with the intended listing,
   and a difference is an alert. This is free, independent verification that the prices typed are right.

### 6.3 Pricing every item: the store plan
The server computes it at the moment of opening (`GET /api/trader/store_plan`), from the ledger (lot costs)
and the current prices. If the server cannot be reached, the host computes the same thing locally from the
cached prices.json and its local copy of the ledger.

- **Every key held is priced:**
  - `ask_each = ceil(max(cost_each/0.97 + 1, fair_now * 10**(sell_k*sigma)))`;
  - `cost_each` is the highest lot cost among the lots merged into the slot;
  - a key with no fair price keeps its last listed ask, or its floor.
- **Bundles.**
  - Stackables are listed as `bundle_size = 1` with `bundles = units`, split across slots only if one slot
    cannot hold them (unknown: owner question 16). 98% of listed rows in the market are bundles of 1, and
    buyers take a median of 10.
  - Equipment is one piece per slot. Stats are read and kept with the lot.
- **Choosing slots** (18 with Pink or Fall, 12 with Regular, 24 with the Special permit): rank by
  `J_per_slot_hour` from prices.json. Held items no longer on the buy list keep their last known rank, with
  unranked items last. Whatever does not fit stays in the inventory and is listed when slots free up.

### 6.4 While the store is open
- **Every 10 min:** read the owner window (sold rows and bundles left) and the mesos, post `sold` events and a
  heartbeat.
  - The server also learns our sales from the scrapers' visits to our store (`sales.py`, seller = our host),
    and reconciles the two.
  - If neither source reports sales, holdings never go down, and the cap stops buying of that key. The
    failure is on the safe side.
- **Reprice** (close and reopen at the same spot, without walking) at most every `reprice_min` (120). Only when:
  - some slot's desired ask differs from its listed ask by more than 0.1 sigma (about 4%), or
  - at least a third of the slots are sold out (sold rows keep their slot until a relist).
- **Disconnect:** `login.ensure_in_game` lands on CH.18. Then change channel in the Entrance, enter the room,
  walk to the spot, refresh the inventory and reopen at the current prices. If the spot is taken, use
  section 6.1.
- **Leaving the store:** always `back_to_room_entrance` before Up. The host must never crawl from where it
  stands, because the crawler's sign positions assume the arrival spot.

---

## 7. Shared state and APIs

### 7.1 Storage
- **trader.db on the server.** A separate SQLite file next to central.db, so it is never copied by
  `/api/snapshot` or the research freeze, and never touches sales rebuilds. The server is the single writer
  behind a write lock, and each request is all-or-nothing.
- **trader_local.db on each PC.** An outbox of events not yet acknowledged, plus a mirror of that account's
  lots. Events are retried until accepted; the ids make retries harmless.

Tables in trader.db:

| Table | Columns (main ones) |
|---|---|
| `accounts` | account, machine, character, role, channels, state, mesos, mesos_checked_at, free_slots_json, location_json, heartbeat_at, code_version, mode (`dry_run`/`live`), version |
| `lots` | lot_id, key, name, stats_json, units, units_left, cost_each, bought_at, buyer, source_listing (machine + local id), seller, channel, room, holder, where (`inventory`/`in_trade`/`listed`/`sold`/`unknown`), store_session, slot, ask_each |
| `reservations` | reservation_id, account, key, bundles, price_bundle, created_at, expires_at, state (`open`/`confirmed`/`released`/`expired`) |
| `events` | id (client-made, unique), account, type, at, body_json, received_at. Append-only: the audit log |
| `rotations` | rotation_id, requested_by, x, h, y, state, step, step_deadline, created_at, ended_at, why |
| `commands` | command_id, rotation_id, account, do, args_json, deadline, state, result_json |
| `trades` | trade_id, rotation_id, round, giver, receiver, plan_json, giver_observed_json, receiver_observed_json, state |
| `store_sessions` | session_id, account, channel, room, spot_json, title, slots, opened_at, closed_at, why_closed |
| `spots` | channel, room, platform_y, dot_x, result (`ok`/`refused:<reason>`/`taken`), at |
| `settings` | kill, kill_reason, limits_json, M_low, rotation_cooldown_min, buy_list_override_json |

### 7.2 Endpoints
- **Authentication.** Every route takes `Authorization: Bearer <TRADER_TOKEN of that machine>` plus
  `X-Machine: desk1`, checked against `TRADER_TOKENS` in `/srv/market/env`. These are per-machine tokens, not
  the shared upload token, so one PC cannot act as another, and a leaked upload token cannot steer the
  accounts. A PC can write only its own account.
- **Request ids.** Every POST carries `op_id` and is idempotent.
- **Times.** All times are ISO 8601 UTC, and the server's clock decides deadlines.

**GET /api/trader/prices** is the hourly file, served as is (about 245 KB, 36 KB gzipped).
```json
{"schema": "trader_prices/1",
 "generated_at": "2026-10-10T19:12:40Z",
 "snapshot_at": "2026-10-10T19:05:35Z",
 "source": {"keep_days": 3, "uploads": [{"machine": "desk1", "last_at": "2026-10-10T19:05:10Z"},
                                         {"machine": "desk2", "last_at": "2026-10-10T19:04:52Z"}], "scans_waiting": 0},
 "fair_model": {"name": "fair_v3", "fit_cutoff": "2026-10-10T18:05:35Z", "k": 1.0},
 "policy": {"fee": 0.03, "k_min_sales": 10, "cap_mesos_at_cost": 20000, "reprice_min": 120,
            "placeholder_bundle": 10000000, "path_minutes": [0, 15, 30, 60, 90, 120, 180],
            "max_age_buy_min": 180, "max_age_reprice_min": 1440,
            "buy_k": {"stackable": 0.5, "NX piece": 0.5, "equip piece": 0.75}, "sell_k_ratio": 0.5},
 "buy_list": ["4010001", "4000049", "4010000", "4010002", "4003002", "2040001", "1072128", "1092002", "1442004"],
 "items": {"4010001": {"name": "Iron Ore", "kind": "stackable", "group": "Etc", "stack": true,
                       "buy_k": 0.5, "sell_k": 0.25, "fair": 403.9, "sigma": 0.107,
                       "path": [[0, 403.9], [15, 403.8], [30, 403.6], [60, 403.3], [90, 403.0], [120, 402.8], [180, 402.4]],
                       "buy_limit": 357, "ask": 430, "n_sales": 212, "last_obs_at": "2026-10-10T19:01:12Z",
                       "eligible_buy": true, "why_not": null, "passes": true, "rank": 1, "J_per_slot_hour": 2155.3}}}
```
`why_not` is one of `unpriced`, `few_sales`, `not_listed`, `owner_off`, `tradeblock`, or null.
`buy_list` = passing items, with hysteresis (an item stays on the list until it has failed for 3 refreshes in a
row), and the owner's overrides from `settings`.

**GET /api/trader/me?account=acctA**
```json
{"schema": "trader_me/1", "at": "2026-10-10T20:15:03Z", "account": "acctA", "machine": "desk1",
 "character": "AMWF", "role": "SCRAPER_LO", "channels": "1-9", "mode": "dry_run",
 "kill": false, "kill_reason": null,
 "limits": {"max_per_buy": 20000, "max_per_pass": 100000, "max_per_day": 300000,
            "max_rows_per_shop": 5, "max_bundle_price": 50000},
 "partners": [{"account": "acctB", "character": "<name>"}, {"account": "acctC", "character": "<name>"}],
 "command": null,
 "version": 42}
```
A command, when there is one:
```json
{"command_id": "rot-17/3", "rotation_id": 17, "do": "give",
 "channel": 1, "meet": {"map": "entrance", "giver_x": 112.0, "receiver_x": 118.0},
 "partner": {"account": "acctC", "character": "<name>"},
 "plan": [{"round": 1, "lots": [{"lot_id": "L-101", "key": "4010001", "units": 56}, {"lot_id": "L-140", "key": "1072128", "units": 1, "stats": {"DEX": 3}}]}],
 "deadline": "2026-10-10T20:35:00Z"}
```
`do` is one of `go_to_meeting`, `close_store`, `give`, `receive` (with `expected` instead of `plan`),
`open_store`, `reopen_store`, `resume_scraping` (with `channels`) or `wait`.

**POST /api/trader/heartbeat**
```json
{"account": "acctA", "op_id": "acctA-hb-000913", "at": "2026-10-10T20:15:01Z", "state": "SCRAPING",
 "location": {"channel": 4, "map": "room 6"}, "mesos": {"value": 45210, "checked": true, "at": "2026-10-10T20:14:40Z"},
 "free_slots": {"equip": 12, "use": 20, "setup": 24, "etc": 18, "cash": 30},
 "prices_snapshot_at": "2026-10-10T19:05:35Z", "command_id": null, "pauses": 3, "code_version": "f5a95ce"}
```
`free_slots` is null until the inventory reader exists.

**POST /api/trader/reserve**
```json
{"account": "acctA", "op_id": "acctA-rs-000311", "key": "4010001", "bundles": 20, "bundle_size": 1,
 "price_bundle": 290, "price_each": 290, "prices_snapshot_at": "2026-10-10T19:05:35Z",
 "listing": {"machine": "desk1", "listing_local_id": 1234567, "scan_local_id": 98765, "seller": "ExampleSeller", "channel": 4, "room": 6}}
```
The answer is one of these:
```json
{"ok": true, "reservation_id": "r-981", "granted_bundles": 20, "cap_left_after": 14200, "expires_at": "2026-10-10T20:17:05Z"}
{"ok": false, "why": "killed | dry_run | cap | pass_limit | day_limit | stale_prices | above_limit | not_on_buy_list | own_seller | untradeable"}
```

**POST /api/trader/events**
```json
{"account": "acctA", "events": [
  {"id": "acctA-000123", "type": "buy", "at": "2026-10-10T20:15:20Z", "reservation_id": "r-981",
   "key": "4010001", "bundles": 20, "bundle_size": 1, "units": 20, "price_bundle": 290, "cost_each": 290,
   "seller": "ExampleSeller", "channel": 4, "room": 6, "listing": {"machine": "desk1", "listing_local_id": 1234567},
   "check": {"row_after": "qty 37->17", "mesos_before": 45210, "mesos_after": 39410},
   "screens": ["captures/2026-10-10/trader/acctA-000123-before.png", "captures/2026-10-10/trader/acctA-000123-after.png"]},
  {"id": "acctA-000124", "type": "buy_failed", "at": "...", "reservation_id": "r-982", "why": "sold_meanwhile"},
  {"id": "acctA-000125", "type": "buy_unknown", "at": "...", "reservation_id": "r-983", "why": "meso box unreadable after OK"},
  {"id": "acctC-000051", "type": "listed", "at": "...", "store_session": 7, "slot": 1, "lots": ["L-101"],
   "key": "4010001", "units": 56, "bundle_size": 1, "bundles": 56, "price_bundle": 431},
  {"id": "acctC-000052", "type": "sold", "at": "...", "store_session": 7, "slot": 1, "bundles": 10,
   "price_bundle": 431, "proceeds": 4181, "seen": "owner_window"},
  {"id": "acctC-000053", "type": "store_closed", "at": "...", "store_session": 7, "why": "reprice"},
  {"id": "acctB-000077", "type": "inventory", "at": "...", "tabs": {"etc": [{"slot": 3, "key": "4010001", "units": 17, "checked": true}]}}
]}
```
Answer: `{"accepted": ["acctA-000123"], "duplicates": [], "rejected": [{"id": "...", "why": "..."}]}`.
A `decision` event type carries dry-run decisions (section 9.2).

**GET /api/trader/holdings** returns live SQL over `lots` plus open reservations:
```json
{"at": "...", "by_key": {"4010001": {"units": 66, "cost": 19140, "reserved": 0,
                                    "by_account": {"acctA": {"units": 10, "cost": 2900}, "acctC": {"units": 56, "cost": 16240}}}}}
```

**GET /api/trader/store_plan?account=acctC&slots=18**
```json
{"at": "...", "prices_snapshot_at": "...", "slots": 18, "title": "<owner's title>",
 "plan": [{"slot": 1, "key": "4010001", "name": "Iron Ore", "lots": ["L-101", "L-130"], "units": 56,
           "bundle_size": 1, "bundles": 56, "floor_each": 301, "ask_each": 431, "price_bundle": 431, "rank": 1}],
 "left_in_inventory": [{"key": "4003002", "units": 40, "why": "no slot"}]}
```

**GET /api/trader/spots?channel=1**
```json
{"channel": 1, "rooms": [{"room": 1, "crawl_at": "...", "signs": 22, "fill_per_100_rows": 9.4,
  "gaps": [{"platform_y": 520, "x0": 410, "x1": 700, "center_x": 555}], "last_ok": {"dot_x": 61.5, "at": "..."}}]}
```

**The other routes:**
- `POST /api/trader/rotation/request`, with `{"account", "op_id", "why": "mesos_low|inventory_full", "mesos": 2100}`.
  It answers `{"ok": true, "rotation_id": 17}`, or `{"ok": false, "why": "rotation_running|cooldown|killed|stale_heartbeat"}`.
- `POST /api/trader/step`, with `{"account", "op_id", "command_id", "result": "done|failed", "observed": {...}, "why": null}`.
- `POST /api/trader/kill`, with `{"kill": true, "reason": "..."}`. It needs the review password, not a PC
  token.

---

## 8. Failure handling and safety

### 8.1 Safety limits (defaults; the owner sets the numbers)
- **Price.** Never buy above `buy_limit(now)`, and never at or above the placeholder price. Never list below
  the floor. The floor is checked twice: by the server's plan, and locally just before typing.
- **Only verified readings** are bought, traded or priced.
- **Spending:**
  - `max_per_buy` 20,000;
  - `max_bundle_price` 50,000;
  - `max_rows_per_shop` 5;
  - `max_per_pass` 100,000 per account per 9-channel pass;
  - `max_per_day` 300,000 across all accounts.

  For the first live days these are 1,000 / 1,000 / 1 / 5,000 / 10,000 (section 9.4).
- **Prices stale over 180 min, an unknown schema, or the server unreachable:** no buys (fail closed).
- **An unknown outcome** (a `buy_unknown` or a trade mismatch) stops all buying and trading for that account
  until it has been reconciled.
- **Trades:** never with anyone but the partner the server named for the current step. The meso field is never
  typed into, and must read 0 on both sides before confirming. Trade invites from strangers are declined.
- **Kill switch, three layers:**
  1. A local file `STOP_TRADING.txt` in the repo folder stops every money action at once, while scraping goes
     on.
  2. The server flag (`/api/trader/kill`, or a toggle on the review page). It is checked before every money
     action: `reserve` refuses when killed, and the cached `me` answer may be at most 60 s old.
  3. F10 or `schtasks /End` stops everything.

  A host that is killed keeps its store open; selling is safe.
- **Dry run is the default.** `mode` is `live` only when the server says so for that account **and** the PC's
  `config.local.json` has `"trader_live": true`. Both must agree.
- **Audit log:** every decision, reservation, buy, listing, sale, trade round and command result is an
  append-only `events` row on the server and a line in `logs/trader.log`, with before and after screenshots.
  How long the screenshots are kept is the owner's choice (central images are kept 14 days today).

### 8.2 Failures

| What happens | What the code does |
|---|---|
| The user touches the PC between a decision and the click | `sr.PAUSES` changed: abort before OK, release the reservation, re-read the screen |
| Another visitor buys the row first | the re-read shows less quantity: buy fewer, or release |
| A message box: sold out / not enough mesos / inventory full | release; refresh the meso reading; not enough mesos or inventory full requests a rotation |
| The shop closes while we are inside | popup, then `leave_shop`, release |
| Disconnect during a buy | `buy_unknown`; after login, read the mesos and inventory: an exact meso drop confirms it, otherwise it failed |
| Server unreachable | no buys; scraping and uploads go on as today; the host keeps selling; rotation steps wait, and roll back at the deadline once the server is back |
| Spot refused or taken | next candidate (section 6.1) |
| Typed price or quantity reads back wrong | remove and retry once, then close the store and alert |
| Host disconnects | store assumed closed; log in again, change channel, back to the spot, reopen |
| Partner not found at the meeting point | look again; nudge ±10 map px; step fails after 5 min |
| Trade cancelled or declined | up to 3 retries, then the step fails (rollback, section 5.6) |
| Trade contents differ from the plan | cancel before confirming; never confirm |
| Disconnect during a trade | both sides read their inventories; the server moves only lots both sides observed; the rest are `unknown` until reconciled |
| Receiver's inventory full | the round plan uses the free slots per tab; leftovers stay with the giver |
| Ledger and game disagree | lots marked `unknown`, alert, that account stops buying; never guessed (data-accuracy rule) |
| login lands on CH.18 during a step | every step re-checks the channel read from the game against the command before acting |
| A GM or player whispers | can't be answered; the chat is logged and an alert raised (owner question 17) |

### 8.3 Reconciliation
After every trade, store close, disconnect and `buy_unknown`, the account reads its whole inventory and its
mesos and posts an `inventory` event.
- The server compares the reading with the lots it holds for that account.
- Lots it cannot match are marked `unknown`, with no invented cost.
- An item found that has no lot becomes an `orphan` lot with cost null. It is listed only at fair price, never
  at a floor.
- Item identity in the inventory comes from icon matching (an icon library built from saved shop row images)
  and the ledger. The tooltip title, read by OCR (about 88% right), is a hint only.

---

## 9. Testing without risking mesos

### 9.1 Offline (no game needed; can be done on the website PC or the Mac now)
- **Unit tests for `trader/rules.py` against `engine.py`.** Replay a saved prices.json and the recorded scans
  of one day. The buy decisions, bundle counts, asks and floors must equal the engine's for the same
  configuration (export_scalp `BASE`, with `fair_t_fit` set).
- **Server tests:**
  - the trader prices step on a copy of research.db;
  - the routes against a temporary trader.db: idempotent ids, the cap with two scrapers reserving at the same
    time, the kill switch, stale-price refusals;
  - the rotation state machine driven by fake PCs, through every rollback path.
- **Replay against saved screenshots.** The way tests/ and reverify.py work today. For each new window (the
  quantity dialog, inventory, owner store, trade window, refusal messages), the owner's screenshots in samples/
  become fixtures, and the readers must read them exactly or return None. Runs in `regress.py`'s quick mode
  (5 minutes at most).

### 9.2 Dry run on the live scrapers (Windows PCs; no new game actions)
- The buy hook runs in every room. It reads the meso box (a read only) and logs `decision` events: "would buy
  20 x Iron Ore at 290 (limit 357), cost 5,800, cap left 14,200". It clicks nothing.
- The server keeps them, and a review tab shows them.
- After a few days this shows:
  - how many buys the rules would make, and how many mesos they would spend;
  - which rows tempt it, with screenshots to check by eye;
  - whether the "would buy" rows later sold to someone else at those prices (evidence of real edge);
  - whether the meso box really is our mesos.

### 9.3 Owner-attended single-item tests (Windows PC with the game; owner present)
- **Buy from our own store.** The owner opens a store by hand on one of our accounts, with 1 Leather at, for
  example, 150 mesos. A scraper account in live mode with `max_per_buy` 200 buys it. Both sides are ours; the
  only loss is the 3% fee on 150 mesos. Repeat with a 2-bundle row to test the quantity dialog.
- **Trade test.** Two of our accounts, in the Entrance of one channel: one item, then one stack, then a full
  round. Also try a cancel and a decline.
- **Store test.** Open a store with 1 item on a chosen spot. Try a deliberately bad spot to capture the refusal
  messages. Reprice once, close.

### 9.4 Staged live
- **Day 1-2:** live buying with `max_per_buy` 1,000, `max_per_pass` 5,000 and only stackables. The owner checks
  each buy's screenshots.
- **Then:** the full limits; equipment only after its stats checks have been looked at.
- **Rotation:** first attended, then unattended.

---

## 10. Phased build plan (value early)

| Phase | What | Needs the Windows PC with the game? | Value |
|---|---|---|---|
| **0** | Owner settles section 0 (which server; screenshots; permits; trade facts; Mac) | owner | unblocks everything |
| **1** | Pricing service and the buy decision in dry run: the trader prices step and `/api/trader/prices`; `trader/rules.py` and tests; trader.db, reserve / events / holdings; the PC poller and cache; the dry-run hook in `_crawl_room`; the meso-box reader; a review tab for decisions | Server parts and rules: **no** (website PC or Mac, tested offline). Hook and meso box: **yes**, but read-only, deployed with the next scraper update | daily list of buyable deals with exact prices; checks the edge before any meso is spent |
| **2** | Live buying: `keys.type_digits`; BUY ITEM offset; quantity dialog; result reading and message boxes; reservations wired; limits; kill switch | **yes**: every step is a live UI step, built from the owner's screenshots and tested with the single-item test (9.3) | stock accumulates. Until phase 3 the owner can list it by hand (the store plan endpoint tells them the prices) |
| **3** | Shop host: the inventory reader (tabs, icons, counts, free slots); permit use and title typing; the owner store window (add, price, bundles, open, read sales, close); `spot_map.json` per room (attended calibration); the spot finder; `store_plan`; repricing; reopening after a disconnect | **yes** (all live UI; calibration attended) | items sell automatically at the owner's prices |
| **4** | Handover: name-tag templates for the three characters; trade-window driver; the server orchestrator and commands; the role loop in task_runner (`--trader`); rollback; reconciliation | **yes, two or three PCs at once** (trade tests need two of our accounts on one channel) | the full rotation with no person needed |
| **5** | macOS platform layer (capture, window lookup, input, scaling; Accessibility and Screen Recording permissions instead of the elevated task), so the Mac account can join | **the Mac with the game** | the third account; scraping speed back to two 9-channel ranges |
| **6** (optional) | Restock without rotation (5.7); exclude our own lifts and store from the fair inputs and the public site; Hired Merchant support if one can be obtained | mixed | less listing delay; cleaner fair prices |

Rough size: phase 1 is the smallest and safest. Phases 2-4 each bring a run of live fixes like the ones the
shop window needed: the cursor drawn into screenshots, see-through tooltips, black frames, other players'
effects over windows.

---

## 11. Open questions for the owner

1. **Server.** Answered: the owner's own server (OWNER_DECISIONS #1).
2. **Accounts.** Which character name is on which machine
   (desk1, desk2, Mac)? Can you capture each one's name tag?
3. **Buying in this client.** Do you select the row and press BUY ITEM, or double-click the row? What does the
   quantity dialog look like? What messages appear (not enough mesos, inventory full, sold meanwhile)? Is the
   number next to the coin in a shop window your own mesos?
4. **Opening a store.** Double-click the permit in the Cash tab? Then the title, the owner window, how items
   are added, the price and bundle dialog, Open. What are the refusals for a bad spot (portal, another store)?
   Does every account have its own permit (Regular 12 / Pink or Fall 18 / Special 24 slots)?
5. **Trading.** How is a trade started (right-click, CHARACTER INFO, a command)? How many item slots per
   trade? Which confirm steps? Is an item-only trade free of any fee? Can Cash items go in the trade window?
6. **Inventory.** Which key opens it on each character? How many slots does each tab have?
7. **Store behaviour.** Does a store close and give the items back when its owner disconnects or the client
   crashes? Does it keep its spot?
8. **The no-move rule.** Besides keeping shop spots identifiable, is there another reason for it (looking less
   like a bot)? Is the Entrance as meeting point fine?
9. **Rotation numbers.** `M_low` (default 5,000)? A minimum gap between rotations (default 2 h)? If both
   scrapers are low, should the poorer one host?
10. **Restock.** Should scrapers hand items to the host at its 2-hourly reprice (5.7), or should items wait for
    the next rotation?
11. **Merged lots.** Should the floor use the highest lot cost / 0.97 (default) or the average cost?
12. **Our own data.** Should our own store's listings and sales, and the sales our buys create, be left out of
    the fair price and the public website?
13. **Buy list.** Only the hourly "passes" items (with hysteresis), or a list that changes only when you say?
    For equipment, buy any verified stat roll at the pooled fair price, or only clean or above-average rolls?
14. **Spots.** Preferred room and channel (data: room 1 and channel 1-2 sell best, but rooms 1-3 are nearly
    full)? May the host move to another room or channel on its own when its spot is taken?
15. **Store title** for each account?
16. **Store slots.** Can one store slot hold more than one stack of a stackable (bundles x bundle size above
    max_stack)?
17. **People.** Should a person be reachable while the store is open (GM checks, whispers)?
18. **Limits and staleness.** The spending limits in 8.1, and stopping buys when prices are over 3 h old: OK?
19. **Server changes.** May the central server get trader.db, `/api/trader/*` and a separate token per PC
    (kept like the upload token, never in git or chat)?
20. **Third machine.** Its machine name (e.g. `mac1`)? Is the game installed there with the same key settings?

---

## 12. Review (adversarial, 2026-10-10)

A read-only review of sections 0-11. Line numbers are as of f5a95ce. Severity: **blocker** (must be settled
before the phase it gates), **high** (will lose money or break the rotation in normal use), **medium** (will
break in a predictable case), **low** (cleanup). Each finding ends with the change I propose.

### 12.1 Blockers

1. **The server (resolved).** The owner runs the server (OWNER_DECISIONS #1), so no outside terms apply.
2. **The 3% meso-trade fee is assumed, not measured (blocker for phase 4, high for ROI).** The whole rotation
   exists to avoid that fee. No source confirms it for the trade window: the 3% that is confirmed is the store
   fee on sales. Old GMS taxed trades on a sliding scale, close to 0% for small amounts. If the real fee on
   the sums we would move (tens of thousands) is small, a **fixed host plus item+meso top-ups at its 2-hourly
   reprice** beats the rotation easily. It needs no new host each time, no spot search, no vacancy and no
   bag delay.
   - Rough cost of the rotation: about 20 min with the store closed (section 5.4), so 4 rotations a day is
     about 5.6% of store time, or about 11k a day against the backtest's roughly 200k/day J for the passing 9.
     It also costs a 10-30 min scraping gap for both scrapers, and the spot can be lost (12.2.3).
   - Rough cost of the fee: 3% of the mesos moved is at most 9k a day even at the 300k `max_per_day`.
   - **Change:** phase 0 adds one test trade of a few thousand mesos between two of our accounts, with the
     meso readings before and after. Then put both options in front of the owner with the measured fee.
     Owner question 5 should ask this as a measurement, not only "is it free".
3. **The level-9 characters may not be allowed to trade or open stores (blocker for phase 3-4, unknown).**
   The samples show LV 9 Beginners with about 900 mesos. Gifting needs level 12 and megaphones level 10. No
   source gives a level or new-account rule for trading or store permits on this server, and servers often add
   trade locks for new or low-level characters. **Change:** add this to owner
   question 5. Phase 0's trade test must use the real scraper characters, not the owner's main.

### 12.2 High

1. **Items can sit unlisted for as long as the scrapers have mesos.** A rotation fires only on low mesos
   (section 4.3). The owner says cash flow is not a constraint, so rotations will be rare, and items stay in
   scrapers' bags. Section 1 measured this as the largest cost. It also blocks buying: `cap_left` counts
   unsold units in bags, so once a scraper holds 20k of a key, nobody buys it again until a rotation.
   **Change:** make the restock (5.7) part of phase 4, not optional phase 6. Its trigger is time or value:
   at the host's reprice, when a scraper holds at least `restock_min_value` at cost or its oldest unlisted
   lot is older than 2 h. Also add a rotation trigger for "items waiting", not only for low mesos.
2. **Our own trades feed the fair price, and the backtest never saw that.** fair_v3 is driven by sales
   (fair_v3.py docstring, "sale scan y = median log10 price of the item's sales"). sales.py turns the quantity
   drop on the next visit into a sale. Our effect on it is two-sided:
   - Every buy we make shows up 1.5 h later as a sale at about fair x 10^(-0.5 sigma), which pulls fair down.
   - Every sale from our store shows up at about fair x 10^(+0.25 sigma), which pulls it up. Our next asks
     then follow our own last sale.
   On thin items we could be a large share of the tape. The design leaves this to owner question 12 and phase
   6. **Change:** split it in two.
   - Leaving our own lifts and our own store out of the **model's inputs** is a correctness requirement, due
     before phase 2 goes live. The buyer records listing id, bundles and time, so sales.py can subtract our
     part of a drop. Our store is identified by seller name.
   - Whether our trades show on the **public site** stays the owner's decision (README rule).
3. **The store spot is at risk during every rotation, and the "free gap" data overstates free floor.**
   - Rooms 1-3 hold a median of 22 shops, and shops last a median of 2.8 h. That is about 8 openings an hour
     per room, so roughly 1-3 new shops arrive during a 10-25 min vacancy.
   - I ran a read-only query of research.db (complete crawls, signs grouped by y within 40 px). It found an
     internal gap of at least 260 px in 75-81% of room 1-3 crawls. But the top gaps recur at the same screen
     x (about 800 and 1100 on the main row) in 26-44% of crawls. That looks like structural floor nobody can
     use (the arrival portal, or where our scraper stands), not free spots. The sign gaps are therefore an
     upper bound.
   - **Changes:**
     (a) Move TRADE_Y_X **before** CLOSE. Y can give to X in the Entrance while H is still selling. As
         written, the spot also stays empty during Y's rounds.
     (b) Ask the owner (question 8) whether X, as the incoming host, may walk to H's spot. H would then close
         and trade X right there, and X would open on the same spot. That removes both walks and the
         Entrance step.
     (c) Before the spot finder relies on gap data, mask the recurring structural gaps found in
         `spot_map.json` calibration.
4. **Stray keys and popups while typing.** `keys.type_digits` and the Enter/Esc confirms run while any player
   can push a trade, party or friend invite, or a whisper, to our character.
   - With nothing focused, Enter opens the chat line, so the typed digits are sent to public chat.
   - An Enter meant for the quantity dialog could accept a stranger's trade invite instead.
   **Change:** before every key press, check by template that the expected dialog is on top and has focus.
   Confirm by clicking the OK button found by template, never with a blind Enter. If the client has an
   option to refuse trade, party or friend invites, scrapers turn it on; the receiver turns it off only during
   its own trade step.
5. **Fair carried forward for idle items.** fair_v3 holds sigma constant between observations
   (fair_v3.py:243-253), and the buy rule only checks the age of the file (`snapshot_at`). An item with no
   sale for a day keeps a confident fair, and the cheap quote may be the new market.
   **Change:** add `max_obs_age_min` per item, for example 12 h on `last_obs_at`: no buys beyond it. Or widen
   sigma with the time since the last observation. Add a breaker as well: if one pass sees N rows of a key
   under its `buy_limit` (a falling market), stop buying that key until the next refresh.

### 12.3 Medium

1. **The buy hook placed in `save()` sometimes runs with the shop already closed.**
   - In `_crawl_room`, `save()` is called after `leave_shop` in two places: the doubt path
     (room_crawler.py:933 then 956) and the end-of-room `doubted` loop (line 988).
   - The normal path (lines 967/971, then 972) is the only one where the shop is still open.
   **Change:** call `trader.buy.consider` at those two call sites, before line 972. Do not put it inside
   `save()`. Check `find_anchor` on a fresh frame first. Wrap it in try/except with a time limit, so a trader
   bug cannot stop a crawl. Poll prices in a background thread, never in the room loop.
2. **Rotation without a second meso condition.** Section 5.2 drops the coordination lens's `M_high`.
   - The scrapers today hold about 900 mesos, under the default `M_low` of 5,000. On the first live day every
     scraper asks for a rotation, and the host has no sales yet.
   - In two-account mode the accounts could swap back and forth, every cooldown, for no gain.
   **Change:** accept a rotation only when H's mesos are at least `M_high` and above X's by a margin. Give
   the first live day an explicit starting state (the owner seeds mesos, or rotations are off for day 1).
3. **Two ways of counting our sales.** The host's owner-window read and the scrapers' inferred sales of our
   store are both said to be "reconciled" (6.4). Counting a sale twice lowers holdings and lets buying
   overshoot the cap.
   **Change:**
   - The owner window is the authority. Scraper-inferred sales of our store never change `lots`; they only
     cross-check it.
   - Lots marked `unknown` still count against the cap.
   - A reservation whose buy ended `buy_unknown` stays counted until reconciled instead of expiring after
     2 min.
4. **Phase 2 cannot reconcile on its own.** Section 8.3 needs the inventory reader, which comes in phase 3.
   The meso reading exists only inside a visitor shop window, so after a disconnect there is no meso reading
   until the next shop is opened. **Change:** state that in phase 2 every `buy_unknown` stops the account
   until the owner reconciles by hand. Or move the inventory meso display and a basic inventory read into
   phase 2.
5. **A server outage in the middle of a rotation leaves the store closed.** Section 8.2 says the steps wait,
   then roll back once the server is back, so the store stays shut for the whole outage. **Change:** add a
   local rule for losing the server mid-rotation (more than 10 min unreachable). The account that holds the
   store's items (H before any trade, X after) reopens on its own, from cached prices.json and its local
   ledger, then reports when the server is back.
6. **The price feed depends on a job that is not running yet.** The hourly refresh is a draft
   (SERVER_REFRESH.md: "Nothing below has been run on the server yet"). It runs close to MemoryMax=1200M, and
   it does nothing when no scan arrives. **Change:** make "the refresh deployed and green for a week" a
   phase 1 exit criterion. Publish `generated_at`/`snapshot_at` on the review tab and alert at 2 h.
7. **Market regime changes.** Big server events, patches or maintenance shift prices faster than
   a 3-day sales model follows. **Change:** a `settings.buy_freeze_until` the owner sets around launch and
   maintenance. Resume only after a day of fresh sales.
8. **Partner check in a crowded Entrance.** Characters overlap there, and a click opens the CHARACTER INFO of
   whoever is on top. **Change:** read the name in CHARACTER INFO (or the trade window header) exactly before
   pressing Trade, not only the name tag on the map. Measure the spacing of `giver_x`/`receiver_x` in game
   pixels.
9. **The host runs on the Mac, which is the website PC.** The Mac in OWNER_DECISIONS #3 is the machine this
   review ran on. Pause-on-input means every time the owner works there, a host or trade step stalls.
   **Change:** the Mac is never the host or a trade step's actor while the owner is using it, or the owner
   names a dedicated machine.

### 12.4 Low

1. **README and CLAUDE.md still say "Scraping PC: never move the character inside a Free Market room"**,
   with no exception for the host. A later Claude session on a scraping PC will follow them. **Change:** once
   the owner confirms OWNER_DECISIONS #2, add the host exception to both.
2. **Unclear units.** "About 60 map px apart" (5.3) against the example's `giver_x 112.0, receiver_x 118.0`,
   which is 6 minimap px or 96 game px (MINIMAP_SCALE 16). **Change:** state which unit is meant.
3. **Two-account pass time** is given as "about 4 h" (5.8), but 2 x 1.5 h makes 3 h. Halving the scrapers
   also halves the freshness of both the fair prices and the public site; say so to the owner.
4. **Equipment stats are not exact readings.** `stats_checked` is OCR checked against game data, not a bitmap
   read. Section 4.2 calls equipment buys "only exact readings". **Change:** reword that line, and keep
   equipment off until 9.4 (as planned).
5. **Kill switch on a host keeps the store open** (8.1). With a mispriced slot, that is the wrong default.
   **Change:** add a "kill and close store" variant.
6. **Clock skew:** the PCs compare their own clock with the server's `snapshot_at`. **Change:** use the `at`
   from the last `me` answer as "now".

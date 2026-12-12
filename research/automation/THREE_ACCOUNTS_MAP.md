# Three money accounts (AMWF, Thrifty, Brahma): what assumes two today

Made on the Mac, 2026-10-16, for the owner's plan (OWNER: Brahma, the Mac's character, becomes the 3rd money account;
rules in pc_share note #386). A read of the code at origin/main of 2026-10-16 ~12:00 MDT; line numbers drift. Brahma's
facts (live probe, tests/brahma_probe_mac_live.py): level 2 Beginner, 0 mesos, a store permit (Cash slot 0), Use and
Deco tabs empty. Phase A (2026-10-16 13:10, tests/trade_names_live.py): name tags over characters are drawn the same
on the Mac and Windows (Thrifty's Mac tag identical to templates/name_tag_Thrifty.png), but the trade window's name
bars differ (Thrifty 31x10 on Windows, 30x10 on the Mac): trade_name_ pictures per platform; the Mac's
trade_mesos_zero check passes as it is.

## 1. The two-account lifecycle today
- Roles shop / buyer / swap (money_swap.py:156 `beat`; server `shops` {account: since}, `money_accounts`, one open swap).
  `role()` = shop if in `shops(st)` (money_swap.py:285-288). Heartbeat thread every 30 s (:169-187; task_runner.py:136).
- task_runner.py:118-229: `dual = orders.is_money() and money_swap.dual()`; each turn `run_turn` (money_swap.py:1927)
  then a scraping pass. Between rooms `between_rooms` (money_swap.py:485; room_mover.py:1370-1375): SwapTime / ShopTime
  / `_policy_buyer`.
- Shop count `target_shops` (money_swap.py:198-239): total over `ACCOUNTS` (both must be known, `_mesos_of` :209-214);
  >= NO_SHOP_AT 800k: 0; >= TWO_SHOPS_UNDER 400k: 1; else with `MAC` not scraping: 2 if < MAC_OFF_TWO_UNDER 200k; with
  the Mac scraping: 2 if listings >= 36 or < 100k. `scraping` = machines with a crawl in the last 10 min
  (central_server.py:980-996).
- `_policy_buyer` (money_swap.py:501-539): add ourselves as 2nd shop; one shop wanted: receiver `_fewer`, giver the other;
  two: a `both_shops` swap. Server cooldown SWAP_COOLDOWN_S 3600, global (central_server.py:897-906).
- Hourly `shop_loop` / `_hour_decision` (money_swap.py:1538-1652, 1672-1694): close / swap (partner fewer mesos) /
  refresh / stay; cash read every 150 s; `_serve_as_shop` every 5 s; `give_up_shop` :1895; TooFew MIN_LISTINGS 12,
  REOPEN_MIN 18.
- Swap protocol (money_swap.py:812-1412; trade.py): both post stock (`_post_stock` :882-909); server plan (`_add_plan`
  central_server.py:1279-1295: `fill_plan` :1217-1261, `swap_plan` :1168-1211 with TOP_ACCOUNT "AMWF" ranks 1-18, the
  other 19-36; SWAP_MODES `top_scrolls` :1264-1276); no trade needed -> spot handover (`_give_nothing` :963-982,
  `_take_over` :1020-1054, `store.go_to_spot`, `_open_here`); trade needed -> `_close_ours`, `_buy_swap_order`, `meet()`
  (:625-680; MEET_CHANNEL 13, SPOT {"Thrifty": 130.5, "AMWF": 120.5}, AMWF's ledge :683-720), rounds of 9 (`rounds_of`
  :843), receiver `_receive_round` (:1315-1385), giver `_give_round` (:1153-1214), ROUND_ATTEMPTS 3, `_ledger`
  (:1412-1436); done -> server shops = {receiver} (+ giver if both_shops) (central_server.py:1326-1330).
- Name checks (trade.py): CHARACTER INFO name; notice accepted only from the partner; both trade-window name bars pixel
  for pixel (`check_parties` :184-195, `same_text` tol 1, exact size, NO OCR fallback); both mesos boxes 0.
- Buy orders: non-money PCs send dry-run would-buys (buyer.py:539-553); a money buyer that can't pay sends `for_shop`
  (buyer.py:628-657, `for_account = partner()`); server `post_orders` (central_server.py:640-672), `claim_orders`
  (:675-714; race per machine, `raced_by`), `/api/orders/pending` (:1574-1612), `order_results` (:717-759: a pass with
  `to_account` reopens it for that account, first pass only); clients `orders.claim` (orders.py:186-215),
  `serves_orders` / `races_orders` (money_swap.py:291-307), `room_mover._serve_orders` / `split_affordable` /
  `hand_rest` / `pass_on` (room_mover.py:1081-1098, 1187-1293), shop side `_serve_as_shop` (money_swap.py:1717-1844,
  BACKUP_AFTER_S 15).
- Two stores' spots: `open_store` sets `store.AVOID_CHANNELS/ROOMS` from the partner's heartbeat note (`partner_store`
  money_swap.py:1704-1710); `store.open_somewhere` (store.py:2111-2213), SECOND_STORE order (store.py:1892-1908);
  `partner_held_ids` (store.py:528-542): split scrolls not listed.

## 2. Everything that assumes exactly two accounts, and what three need
Client (money_swap.py):
- `ACCOUNTS = ("AMWF", "Thrifty")` (:36); `account()` None unless named there, so `dual()` False (:94-101).
  DANGER: a Mac with `money_account: true` but Brahma not in ACCOUNTS runs the old single-account path
  (`serves_orders()` always True: it would grab every order; store_watch; StoreTime; task_runner.py:138-146, 236-255).
- `partner()` (:104-106) = the first other account. Callers: `request` (:330-336), `ask_for_order`, `partner_holding`,
  `partner_running` (:317), `designate_lower`, `_policy_buyer`, `_hour_decision`, `partner_store`, `_serve_as_shop`,
  `_partner_moving`, `run_turn` (:1942); buyer.py:640; room_mover.py:1088, 1194-1205; store.py:537. Each needs its own
  rule: who to swap with, who to hand an order to (next not passed, can pay), who is "running", AVOID = all other shops.
- SPOT / ON_SCREEN (:42, :49): two spots; ledge logic AMWF-only (:661-677). A 3rd ground-floor spot, ON_SCREEN per
  (viewer, target) pair; the Mac's Entrance minimap x may read offset (room_mover.py:682-685: +9 for rooms 1-2's dots).
- `_mesos_of` / worth (:209-214, :255-263): all ACCOUNTS known, so one account down blocks every decision.
- `target_shops` (:217-239) and the MAC scraping cap: new owner rules (note #386).
- `_policy_buyer` giver `ACCOUNTS[1] if low == ACCOUNTS[0] else ACCOUNTS[0]` (:527, :531); `if cur != [partner()]`
  (:512).
- `_hour_decision` (:1683-1694): two shops treated as all; `m[account()]` vs `m[partner()]`; tie by ACCOUNTS[0];
  swap/refresh posts with partner() (:1612, :1623).
- `_serve_as_shop` (:1732-1801): `two = len(shops) >= 2`, `we_fewer` vs partner, race only with two shops.
- `serves_orders` / `races_orders` (:291-307): race only with no shop; with 1 shop + 2 buyers the buyers race.
- `partner_store` (:1704-1710): one (channel, room).
- `handle()` / SECOND_STORE (:1973-1983; store.py:1906-1908): two search orders.
- `run_turn` (:1942-1948): "take all the stock first" from the partner.
- `shop_loop` (:1583-1584) prints `st["shop"]` (legacy single).
- `designate_lower`, `ask_for_order`, `partner_holding` (:549-558, :570-600, :277-282). `__main__` set-shop doc (:1991).
Other client files:
- buyer.py `for_shop` (:640-654) `for_account = partner()`; `own_store` (:660-664) uses ACCOUNTS (add Brahma or the
  desks would buy from Brahma's store).
- room_mover.py `hand_rest` (:1081-1098), `pass_on` (:1187-1205): `to_account = partner()`; "both" = any other machine
  passed (:1092, :1202), so with 3 the 2nd passer says "neither" without asking the 3rd.
- store.py `partner_held_ids` (:528-542): one partner's record; `NAME_TAGS` for (AMWF, Thrifty), `_ME = ["AMWF"]`,
  `our_name` from STATUS_BAR_NAME (:1253-1268); `name_tag` (:1287-1293) falls back to AMWF's tag on an unknown name.
Server (central_server.py):
- `money_swap` (:1070-1095): one open swap globally, one global cooldown; `money_state["swap"]` single (:970-975).
- `swaps` table (:872-879): receiver/giver pairs only (fine if every move is a pair).
- `_add_plan` / `fill_plan` / `swap_plan` / `_swap_candidates` (:1111-1295): two sides; TOP_ACCOUNT "AMWF" (:1108); the
  split-scroll rule implicit as the non-top side (:1200-1205).
- `money_worth` (:1018-1053): sums mesos over every `money_accounts` row ever written (no age filter, :965-968);
  `listings` over rows[0] + rows[1:].
- `_shop_follows_stock` / `money_step` done (:952-956, :1326-1330) and `money_shop` op "set" (:1349-1350): SET all shops
  (would drop a 3rd account's shop): needs add/remove.
- `order_results` `to_account` first pass only (:735-751): needs a chain; "neither" = all accounts passed.
- `claim_orders` / pending race per machine: already fine for N.

## 3. Game-UI steps and their pictures (Mac status)
- Platform: game_io win/mac; Windows-only calls in the money path: only `client_refresh._started_windows` (has a Mac
  branch). The Mac wheel is 1.2 s a notch: `store.tab_to_top` fixed on the Mac 2026-10-16 (stops at the top: 0.7 s).
- Mac variants that exist: character_info_left_mac.png, remaining_enhancements_mac.png, maintenance_popup_mac.png,
  shop_font_mac.json, room_dots_mac.json, portal_dots_mac.json, name_tag_Brahma_mac.png. No store or trade picture.
- Checked live on the Mac (phase A): the trade request, the trade window (anchor), both name bars (OCR 'THRIFTY',
  'BRAHMA'), `mesos_zero` both sides True, CANCEL.
- Inventory (store.py:26-33, 98-158, 291-405): inventory_title.png matches 0.999 on the Mac (probe 2026-10-16); TABS,
  SLOT0, SLOT_PITCH geometry held; the permit icon recognised (store_permit_icon.png). Hovered names untested on the Mac
  (Brahma's tabs empty).
- Mesos: visitor `buyer.read_mesos` (Mac-checked); own store `store_watch.read_cash` (untested on the Mac).
- Store opening (store.py stage 3/4; tests/store_open_live.py): permit double-click, store_name_prompt.png,
  store_cant_open_here.png, NAME_FIELD, store_to_sell_title.png, count/price fields (OCR read-back), OK/CANCEL offsets,
  OPEN STORE, store_open_confirm.png, `store_opened`, store_close_button.png, CLOSE STORE + store_close_confirm.png:
  all Windows-rendered text templates (0.8-0.9), untested on the Mac.
- Trade (trade.py:41-75): trade_cancel_button.png, trade_mesos_row.png, trade_dialog_sure/success/qty.png,
  trade_notice_buttons.png (O/X in (400,450,1366,740)); `trade_mesos_zero.png` matched exactly (tolerance 0): likely to
  fail on the Mac's rendering (it passed live, 2026-10-16); trade_name_<name>.png needed per platform for every name (no OCR fallback; `_known` looks
  in templates/ and logs/trade_names/ only, no platform suffix); charinfo/notice names fall back to OCR and are learned
  per PC; name_tag_<name>.png per platform (`name_tag_at`, `TAG_TO_BODY`).
- Movement used by money steps: Mac-checked by scraping (back_to_entrance, set_minimap, find_dot, walk_to_dot,
  change_floor, change_channel, enter_room, walk_to_x); chat_box.keep_minimized untested on the Mac.

## 4. Config and state per money account
- config.local.json: `machine`, `account` (in ACCOUNTS), `money_account: true`, `buy_live: true`, optional
  `buy_keep_trying`, `accept_test_orders`, `trading_mesos`, `order_max_age_min`, `money_channel_retry_min`,
  `google_account`, `server`/`token`. The Mac today: machine mac, send_buy_orders, buy_live false, no account.
- Per-PC logs the money code reads (none on the Mac yet): logs/buys.jsonl, inventory.json, store_location.json,
  store_last_spot.json, store_open_rows.json, trade_names/, store_here_only.txt, store_reprice.txt,
  store_relist_full.txt (tools/relist.py: the quick relist and the full one), client_restart.json.
- Server: money.db (money_accounts, money_shop, swaps), ops.db (buy_orders, channel_claims, inventory); endpoints
  /api/money, /api/money/{beat,swap,step,shop}, /api/orders*, /api/inventory. A first Brahma heartbeat creates its row.

## 5. Before Brahma can run as a money account (order of work)
1. Trade test phase A (tests/trade_names_live.py): each PC's pictures of Brahma's and its partner's names; the owner
   checks them before they go into templates/ (`_mac` suffix on the Mac; `_known` / `_known_tag` / store.NAME_TAGS to
   look for the platform's picture first).
2. Phase B: an item trade Thrifty -> Brahma (2-3 cheap scrolls) through the real checked steps; a Mac
   trade_mesos_zero picture if needed; a 3rd meeting spot.
3. Brahma's store: open/close with those items (store pictures checked on the Mac), its own cash read.
4. A first real purchase on the Mac.
5. The shared 3-account code (section 2) and the owner's rules (note #386), then Brahma in ACCOUNTS everywhere at once
   (never before: the single-account trap above).

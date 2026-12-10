# Test suite trim plan (2026-12-10)

Read-only review of every file in `tests/` against main 71d8402, plus one serial timed run of all 190 offline tests
(`DISPLAY` unset, as `tests/run_offline.sh` runs them). Nothing changed yet.

## Totals

| | Files now | Lines now | Cut | Files after |
|---|---|---|---|---|
| Offline `tests/test_*.py` | 190 | 24,421 | ~3,600 lines (7 files cut, 28 merged into others, ~70 trimmed) | ~155 |
| Live `tests/*_live.py` + probes | 61 | 4,759 | 3,963 lines (51 files) | 10 |

Serial run time: 455 s. `test_keeper_restarts` (101 s) and `test_keeper_no_room` (45 s) are a third of it.

## Broken today (fix or cut first)

| Test | What happens | Do |
|---|---|---|
| test_lean_refresh | `KeyError: 'whole'`: tests the old fair model; refresh moved to sales_fair on 12-05 | cut (test_sales_fair covers the live refresh) |
| test_open_store_no_read | `TypeError` in shop_reader.crop: its fake frame broke when store_open_live changed 12-09 | fix (the restart no-reread rule is tested nowhere else) |
| test_etc_trading | 1 failure: the "equip, stars, scrolls, then Etc" store order check | fix (store order changed: fullest tab first, star sets) |
| test_portal_restart | prints FAILURES before its last 3 asserts | move the print last |
| test_google_account_click, test_google_address_page, test_launcher_first_install, test_restart_everything | need an X display, so they always fail in run_offline.sh | make them run with no display (or have run_offline give them one) |

## Offline: cut whole files

| File | Lines | Why |
|---|---|---|
| test_lean_refresh | 400 | old fair model, broken (above) |
| test_sales_store | 167 | Sales list off since 12-06; test forces it on |
| test_list_schedule | 83 | Sales/Quotes lists off since 12-06 |
| test_buyer_patrol | 180 | buyer patrol off since 12-08 (code still there: owner decision) |
| test_relist_prices_first | 28 | only greps store_open_live source |
| test_opcodes_20261124 | 70 | superseded game build; test_opcodes_20261209 runs the same parsers on current bodies |
| test_pull_learned_dots | 86 | portal learning paused since 11-30 |

## Offline: merge (unique checks move, file goes)

| From | Into |
|---|---|
| test_buyers | test_buyers_tab |
| test_fair_line_forward | test_fair_trim |
| test_hot_claim | test_traders |
| test_new_items | test_game_items_first_build |
| test_pcs_signin | test_pcs_view |
| test_setup_patrol | cut with the patrol, or setup_shops checks to test_buyer_patrol |
| test_order_hold | test_orders |
| test_order_resend | test_order_back_live |
| test_store_scrolls_equip_first, test_store_star_sets | test_store_plan |
| test_packets_win | test_packet_channel |
| test_same_shop_ids, test_signs_20261209 (yellow-booth checks) | test_packet_room |
| test_shop_react | test_packet_confirm |
| test_shop_sell_only | test_traders (until-format parsing only) |
| test_store_put_20261209 | test_opcodes_20261209 |
| test_own_keys | test_server_integrity (ingest checks; migration checks cut) |
| test_portal_late | test_portal_restart |
| test_rush_pass | test_rush_taps |
| test_to_fm_revive | test_to_fm_fare |
| test_up_here | test_packet_dot |
| test_walk_spot | test_rock_runup |
| test_disconnect | test_back_at_login |
| test_exit_watch | test_exit_drift_restart |
| test_keeper_stale_stop | test_keeper_restarts |
| test_login_front | test_login_fast |
| test_signin_meanwhile | test_google_account_click |
| test_vpn_new_exit | test_vpn_final_connect |

## Offline: trim inside files (kept)

Same three kinds of dead weight everywhere:
- **Source-text greps** ("task_runner.py contains X", "no step above fair left in the code"): test the code's spelling, not behaviour. ~20 files.
- **Constant pins** (UNSOLD_H == 3, S_CURVE numbers, ROOM_FRESH_MIN, ATTEMPTS_MAX, PC_NAMES): break on every owner-approved change, catch nothing. ~20 files.
- **`bash -n` checks** on scripts the same test already runs. 6+ files.

Bigger trims:
- test_offers: 23 scenarios -> ~10 (review-tool SQL view, not money; ~150 lines)
- test_store_plan: switched-off KIND_TIERS / LIQUIDATION_TOP / SELL_NX=False / location table blocks (~95)
- test_etc_trading: KIND_TIERS block, Deviation page checks, duplicates of test_not_traded (~110)
- test_server_integrity: review-JSON section that needs the lists on (~90)
- test_traders: shifts section (switch off; keep the scraper-set check, the PCs tab uses it) (~75)
- test_display_walls: one-off move_display.sh migration checks (~80, if every PC is migrated)
- test_sandbox_hardware: retired CPU-brand patch + identity checks repeated from test_sandbox_identity (~60)
- test_equip_excluded: the one-time 2M cut's build checks (~60)
- test_packet_shop: same_shop 25 cases -> ~6, 7 "server wins" scan checks -> 1 (~50)
- test_orders: 10-15 ops.db copy-once migration (~38)
- test_low_history: size section (~38)
- test_keeper_restarts / test_keeper_no_room: 146 s of fake-clock stepping; a coarser step should cut most of it

## Live scripts: keep 10, cut 51

Keep: account_recover_live, channel_cycle_live, login_live, npc_trip_live, order_test_send, room_tour_live,
storage_live, store_close_live, store_open_live (production code, not a test: the runner imports it), and
order_now_live (owner question below).

Cut (51): every Windows/Mac recorder and probe (several no longer import on Linux), the October screen-buy and
calibration probes (buy_flow, buy_in_scan, buy_max_stack, buy_stack, buy_timing, edge_click, tail_click, floors,
move_calib, slot_board_click, store_spots, tooltip_lab, hover*, inventory_read, look, scan_shops, room_look,
room_entrances, room_recovery, profile_room, leave_shop*, close_popups, channel_live, channel_cursor), the money-swap
and Brahma-handover era (swap_trade, trade_items, trade_names, brahma_*, record_stock, location_by_clicks,
probe_location_clicks, orders_only, read_store), done experiments (rush_entry, rush_variants, fast_routes,
route_replay, order_retry, buy_order_here), audit_review, no_throttle. Docs to fix after: README lines 516, 613,
661, 684; MAC_PORT.md line 148.

## Owner decisions

1. Switched-off features: cut their tests only, or the code too? Buyer/setup patrol, Sales/Quotes lists, shifts
   schedule, portal learning, the unreliable-exit skip, the CPU-brand patch, KIND_TIERS. Cutting only the test leaves
   code that is untested if it is ever switched back on.
2. order_now_live.py: do you still force specific buy orders by hand?
3. Mac and Windows: retired for good? (The plan cuts their live scripts.)

## Owner answers (2026-12-10)

1. Switched-off features stay, and so do their tests ("i might bring them back. like sales quote list tabs are
   important to me. and patrol, etc."): test_sales_store, test_list_schedule, test_buyer_patrol, test_setup_patrol,
   test_pull_learned_dots, the shifts sections, KIND_TIERS / LIQUIDATION_TOP / SELL_NX blocks, the review-JSON section,
   the unreliable-exit (BAD_SKIP) checks, the CPU-brand patch checks, test_offers' scenarios: all kept.
2. order_now_live.py: cut ("no i don't anymore").
3. Mac and Windows retired for good: their live scripts and Mac/Windows-only checks cut.

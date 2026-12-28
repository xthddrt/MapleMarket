# Handoff: where the research / trader work stands (2026-10-10, late evening)

Read this first if you are a Claude session picking up the trading work. Then: `research/automation/OWNER_DECISIONS.md`
(binding decisions), `research/automation/DESIGN.md` (the trader design), README "Research" section.

## Settled — do not re-open without the owner asking
- **Server:** the owner runs this game server (a private server they own); this is an automation research project
  (OWNER_DECISIONS.md #1). Settled; do not stop on it.
- **Automation:** fully automated buying, store hosting and handovers.
- **Pricing / strategy** (`research/optimize/strategy.py` is the single source): fair_v3 (clip 1.25 sigma); buy at
  or below fair x 10^(-1.0 sigma) for every kind, and at least 25% below fair (2026-10-11); sell at fair (never below cost / 0.97), repriced to the current fair every hour (2026-10-11); no limits
  (no mesos cap; of any item at most max(1, 10% of its 12 h volume) held, 2026-10-11); 18-slot store; items ranked by realized
  profit per slot-hour. Chosen with walk-forward tests: `b_grid.py`, `cap_test.py`, clip test in FAIR_V3 harness runs.
- **Rotation:** two accounts scrape and buy, one hosts the shop; a buyer out of mesos collects all items and becomes
  the host; the old host goes buying. Mesos are never traded between accounts (3% loss). Cash flow is not modelled.
- **Machines:** desk1 and desk2 (Windows) plus the owner's Mac, one account each. All game-control code must work on
  macOS too.
- **Movement:** only the shop-hosting account may walk inside a Free Market room.

## Done
- Fair price model, backtest engine (A_rank selling model), Scalp strategy, Backtest and Scalp tabs (local only),
  hourly refresh pipeline (local; server setup script written, NOT run), code review with 61 fixes re-verified.
- Key numbers (data to 2026-10-10 22:25 MT): one 18-slot store realizes about 79k per 6 h out of sample (~150k per
  12 h); recent 12 h unlimited-slot realized 939k on 5.3M spent (17.6%). See `research/optimize/RERUN_RESULTS.md`
  (written before the last pricing changes) and the scripts' printed outputs.

## Next (website PC first) — the trader
1. **Pricing feed** on the central server: per item fair, sigma, buy limit, ask, stock limit, Scalp-list membership
   and data age, computed by the hourly refresh, served at an authenticated endpoint (one token per PC). Reuse
   `strategy.py` / `engine.buy_threshold` / fair_v3 so the feed and the backtest can never disagree.
2. **Ledger + coordination service** on the central server (DESIGN.md: trader.db kept apart from central.db; lots
   with cost basis, holder account, location; reservations against the stock limit; rotations; handover steps;
   append-only event log; idempotent request ids), with a dry-run mode first.
3. **Game PCs** (needs the owner and the screenshots below): buying in an open shop (hook after the shop is read in
   `room_crawler._crawl_room`), reading our inventory and mesos, typing digits, opening and pricing the store, the
   trade window, walking the host to a spot, recognising our own characters, and the macOS platform layer.

## Still open — ask the owner (do not guess)
- **Screenshots** of every screen the code has never seen: buy dialog / quantity prompt and its result messages
  (not enough mesos, inventory full, already sold); inventory tabs and meso display; using a Store Permit, the
  owner-side store window (title, adding an item with price and bundle, open) and a "can't open here" refusal; the
  trade window from both sides (invite, add items, confirm, done).
- Is a trade with items only free of any fee? Minimum level to trade / open a store? Trade window slot count?
- Rotation settings: mesos threshold that triggers it; minimum time between rotations; meeting point.
- Should bought items be handed to the host at each 2-hourly reprice, or wait for the next rotation?
- Spend limits per buy / pass / day for the first live days; stop buying when prices are older than N hours?
- Which channel/room the host should prefer; store titles; character names per machine (desk1, desk2, Mac).
- Exclude our own buys and our store's sales from the fair price (recommended; not done yet)?

## Pending owner go-ahead (never do without asking)
- Deploying the Backtest/Scalp tabs and `review/chart.js` to maplestory-market.com (`deploy/push_server.py`), and the
  hourly refresh on the server (`deploy/setup_scalp_server.py`: venv, 2 GB swap, systemd timer).

## Equipment pricing by copy (2026-11-16): research, not wired in
`research/equip_scrolled/README.md`: a first-principles fair price for each equipment copy (scrolled copies, clean
copies with unusual rolls), what was tried, the scores and what is left. The model is `research/equip_scrolled/ov.py` (a
copy is worth what it can still become; the ladder's level solved from the scrolls' fair prices at the time). Scrolled
copies: 28.5% price-weighted miss against 55% before; the equipment fair line misses clean typical copies by 51%, the
median of the item's last 50 clean typical sales by 29%. Two days of data. Nothing changed in buying. **Evening:**
identical copies first (`cells.py`, the README's "2026-11-16 evening"): over every equipment sale the formula alone
misses by 40.6%; earlier sales and live asks of the same item, stats and slots, the formula only for the gaps, 20.9%.
Also there: a tree fitted to real prices (`tree.py`: doesn't beat the ladder overall), the failed-slot rules. **Night,
round two** (`round2.py`, the README's "round two"): the better-copy ceiling on the gap price only, a clean price from
1-2 earlier sales, slots-left copies as "what it is + half of what it could become" with the fitted tree: like for like
21.2% -> 20.4%, 93% -> 97% of the mesos priced (the added 4% at 37%: low confidence), slots left 44% -> 41%. The local
tree from real next-cell prices lost: slots-left copies sell at ~x0.86 of the scroll bet. **Late night, round three**
(`fundamental.py`, the README's "round three"): the owner's first-principles formulation (wearer's ladder, fair-bet
tree, fair = W + lam (V - W), three chosen numbers), tested as written: 20.7% against round two's 20.9% (ratio 0.99; the
bar was 0.9), lam comes out 1, location does nothing, "better is never cheaper" and the move to nearby sales earn a
point each. **2026-11-17, the baseline** (owner: "Yes, make it baseline"): `fundamental.py`'s `baseline()`, the
formulation with round two's weights for identical sales and asks and "better is never cheaper" on the gap price only:
20.4% (round two 20.9%), three chosen numbers, the later half 19.4% against 20.3%. Research only; rerun as the data
grows. **2026-11-17, on the website** (not in buying): `research/equip_scrolled/model.py` prices every equipment sale
and listed copy; `research/optimize/export_equip_deviation.py` (run by `refresh_scalp.py --fair` before the Fair export)
writes the Equipment deviation tab (`/equip-deviation`) and the factors behind the Fair tab's Stat-adjusted switch and
the equipment fair lines. The repo README, "Equipment on the website".

**2026-11-17, the next formula (research; the owner will build it into the website's model later):**
`research/equip_scrolled/standalone/FORMULA.md` is the specification: a closed-form "ledger" for copies without
identical ones (the ladder's height from a fair bet with one scroll kind, growth 1.4 weapons / 1.6 the rest, clean
rolls as the higher of a wearer's and a scroller's bid) and each item's own numbers from its other copies. On one
scorer, the whole model: 20.4% price-weighted against today's 21.4%; the copies the formula prices 36.8% against 40.6%
(the typical copy 29.0% against 59.1%). `standalone/README.md` has how it was found and every table; `std.py` scores
any candidate; `explain.py` prints one copy piece by piece. Nothing of it is in `model.py` yet.

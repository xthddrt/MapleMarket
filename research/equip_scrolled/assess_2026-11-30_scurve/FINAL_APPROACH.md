# Fair, buying and selling: what we agreed (2026-12-01)

Built and live from 2026-12-01 (OWNER_DECISIONS 75 and 76). Where the numbers live:

| What | Where |
|---|---|
| Fair, items | `research/lean/fairmodel.py` (ASK_W 0.5, MIN_ASKS 1, ASK_FAR, no smoothing: ALPHA 1, BETA 0), `research/lean/fair.py` (VERSION: bump it when the formula changes, the next refresh draws every line again) |
| Fair, equipment copies | `equip_feed.price`, `research/lean/equip.py` |
| N | the Fair tab's `n4` (fair.py) into the feed (feed.py); equipment: the table's `n4` per group (equip.py) |
| A, C, setup, sale hours | `buy_rule.RULE_A`, `RULE_C`, `ACCOUNTS`, `SALE_HOURS` (a refresh changes these, at the owner's request) |
| Selling | `buy_rule.LIST_AT` 0.99; `store.equip_fair` (no 24 h cut); `store.plan` (slots by profit an hour) |
| Tabs | `review/deviation.html` and `review/equip_deviation.html` bid with the live rule (meta `live_rule`, `rule`) |

## 1. Fair: one formula for every item (the champion)

Scrolls, NX, Etc and equipment all use it. For equipment, "the item" means its identical copies (same stats and slots left).

    fair = 0.5 x S + 0.5 x A           (on log prices)   when 1 or more asks are up, else S
    S = the weighted middle of the last max(6 H, 20) sales, each weighing half as much every H sales back,
        H = the larger of 5 and a tenth of the item's sales in the last 24 h.  3+ sales needed.
    A = the 10th-percentile price of the asks up now (each listing's latest reading in the last 6 h, not gone),
        the copy or listing being priced left out; counted in full within S / 5 .. S x 5, ignored outside
        (owner, 2026-12-01: ".2x to 5x for the fully allowed range"; was held within S / 1.5 .. S x 1.5)

- It replaces the Fair tab's model and the equipment table's.
- Dropped from live: the Fair tab's 15-minute smoothing, its +5% when few asks are up, and its 20% ask weight with 3+ asks needed. From equipment: the demand discount, the cheapest-ask cap, leaving out the seller's other sales and copies, the 10 x ask filter and the unsold-copy cap.
- How good it is, on every sale 11-11 to 12-01 with 3+ sales before it (1.28 million sales; error between the fair just before a sale and the price, weighted by mesos):

| Kind | Live | Champion |
|---|---|---|
| Stat scrolls | 9.98% | 9.96% |
| NX | 6.84% | 6.69% |
| Etc | 6.18% | 6.16% |
| Other items | 20.26% | 20.03% |
| Equipment | 16.91% | 15.90% |
| All | 11.27% | 11.02% |

## 2. Selling

- Every kind lists at 0.99 x fair, rounded down to 3 leading digits then 9s. Equipment lists on its champion fair, and there is no 24 h unsold cut.
- A store holding more than 18 items lists the ones that earn the most per hour on the shelf first.
- Two accounts: both stores stay open. The account holding fewer items makes each buy trip (its store closes about 79 s) and sells what it buys.

## 3. Buying

Buy a lot of u units at price p each when

    u x (0.80 x fair x N / (N + A) - p) >= C

- fair: the champion fair. A new NX item's fair is cut as today: half at first sight, recovering with a 12 h half-life.
- N: the item's sales (equipment: its identical copies', the copy itself left out), each weighing half as much every 4 days.
- A and C per kind, nothing else. No S-curve, no least fair. The item checks stay: the buy list, 10+ known sales, NX tradable, our mesos.

| Kind | A | C, one account | C, two accounts |
|---|---|---|---|
| Stat scrolls | 30 | 6,000 | 4,000 |
| NX | 4 | 2,000 | 250 |
| Etc | 0 | 4,000 | 1,000 |
| Equipment | 5 | 8,000 | 4,000 |

What it does in the replay (11-11 to 11-27, 16.2 days; still unsold 3 days after counts as lost at cost):

| | Trips a day | Gained | A day | Still unsold |
|---|---|---|---|---|
| One account | 45 | +45.16M | 2.79M | 0.18M |
| Two accounts | 84 | +51.36M | 3.17M | 0.11M |
| Live today | 55 | +33.58M | 2.08M | 0.57M |

C differs by setup because it prices store room. One account's C set gives two accounts exactly what it gives one, so the second account would add nothing. Two accounts' set overflows one store (12.3M unsold).

## 4. The refresh (about 15 minutes, in order)

The fair formula and N's 4-day half-life are fixed; a refresh doesn't refit them. A change in one step means rerunning the steps after it.

| Step | What | How it is decided | Check that it worked |
|---|---|---|---|
| 1 | Pull the data | Every sale and reading to now (`deploy/fetch_central.py --delta`, the lean refresh), then every offer at or under 0.80 x fair on the champion fair, each judged by what it later resold for (the next day's sales; equipment, its next 5 identical sales; none = lost) (`lean_offers.py`; equipment `events.py`, `pass_unified.py`, `rows_unified.py`) | Latest scan minutes old; about 12k scroll, 1k NX, 120 Etc and 40k equipment offers |
| 2 | Fit A at the 25th percentile | Per kind, the N / (N + A) curve fitted to what 3 offers in 4 at least bring back, lot by lot, by mesos, all the data (`a_from_data.py`) | Both halves of the period give a similar A |
| 3 | Refit the 50/50 sale time | Per kind, hours to sell by N: the market's curve (single units at 0.97-0.99 of fair at their shop's first reading, sold or not) and ours (our lots' store-open hours), averaged 50/50 on the log scale, by mesos (`market_tts.py`, `tts_blend.py`) | Curves fall with N; our sales priced near 0.99 x fair |
| 4 | Fit C per setup | Replay the store(s) over the offers with those sale times; each kind's C scored beside the others' picks, rounds until they hold; the fewest buy trips that keep 95% of the most gained (`ac_rounds.py`) | Rounds settle; little unsold; bag peak under about 70 |

Scripts are in `research/equip_scrolled/assess_2026-11-30_scurve/`. Since the build the Fair tab's lines are the champion fair, so `lean_offers.py` reads them as they are (no UNIFIED setting); the equipment rows still come from `pass_unified.py`, which prices each copy with `unified.py` (the same formula). Settings: MM_SELL=0.99, EQ_ROWS=rows_now.pkl, WIN_ALL=1, TAIL_DAYS=3, SPEED_DAYS=99 (all data), JUDGE_EARLY=1.

## 5. What to know

- Fair, A and C are measured and replayed on the same days: nothing is held out.
- Etc's A of 0 rests on 119 offers. Scrolls' A moves between the halves of the period (40, then 2.5).
- The 95% line sits on a flat top: nearby C sets gain within about 1M of each other.
- Sale time has no price in it. It holds as long as we list under fair.
- A fair is judged on the buy side too, not only on its error at sales. The first champion (last 20 sales) scored well but put a 1,000-mesos scroll at 408,000 for an hour after a burst of fat-finger sales.

Detail: `PROPOSAL.md` (section 0 onward), `REPORT.md`, `research/fairprice/unified/README.md`.

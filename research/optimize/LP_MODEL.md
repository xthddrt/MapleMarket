# The linear programme (or_lp.py): exactly what is solved and where each number comes from

Owner request, 2026-10-16. Solver: HiGHS through `scipy.optimize.linprog(method='highs')`. Steady state: every
quantity is a rate per hour, or a stock held on average. Everything below is adjustable (see BACKTEST_PROPOSAL.md
section 0).

## Sets

- **I:** the traded items (stat scrolls and NX) that have sales in the hours used, minus the held items `HOLD_IDS`
  (owner rule: never sold). About 210 items.
- **C:** deal classes, c = (item i, price/fair bin of width 0.025, up to CAP = 0.80). About 1,500–5,000 classes.
- **R:** list prices as a share of fair (location included): 0.600, 0.625, ..., 1.200 (25 points).
- **J:** held-item assets: the owner's 9 held NX items (`trade_items.HOLD_IDS`).

## Decision variables

| Symbol | Meaning | Bounds |
|---|---|---|
| B | scrapers (a time average of the 3 accounts) | 0..3 |
| S | shops | 0..3 |
| q_c | units per hour bought from deal class c | 0..D_c |
| y_ir | listings of item i kept at list price r x fair | ≥ 0 |
| H_j | mesos held in held item j | 0..cap_j |
| Cash | mesos kept as mesos | ≥ cash_min (300k) |

## Objective (maximise, mesos per hour)

```
  sum_i sum_r  y_ir * lam_i(r) * r * F_i * (1 - FEE)      sales revenue
- sum_c        q_c * p_c                                  deal purchases
+ sum_j        H_j * ret_j                                held items' expected net return
- Cash * pi                                               inflation on idle mesos
```

## Constraints

| # | Constraint | Meaning |
|---|---|---|
| 1 | B + S ≤ 3 | each account either scrapes or shops |
| 2 | q_c ≤ T_c · V; V ≤ the scraper curve of B (3 linear pieces) | deals seen grow with scrapers, less with each one |
| 3 | q_c ≤ T_c · V(3) (as a bound) | no more than 3 scrapers see |
| 4 | sum_{c in i} q_c = sum_r y_ir · lam_i(r), for every i | each item: units bought = units sold (steady state) |
| 5 | sum_{i,r} y_ir ≤ 18 · OPEN · S | store slots (18 per store, open OPEN of the time) |
| 6 | sum_{r' ≥ r} y_ir' · lam_i(r') ≤ Dem_i(r), for every i, r | we sell no more than the market's buyers at or above our price |
| 7 | sum_{i,r} y_ir · hold_i(r) · cost_i + WORK_H · sum_c q_c p_c + sum_j H_j + Cash = M | the budget: trading stock + mesos in transit + held items + cash = total mesos (two ≤ rows) |
| 8 | H_j ≤ cap_j = min(days_cap · vol_j, share_cap · M) (as a bound) | liquidity and concentration limits per held item |

## Parameters: what each is and where it comes from

All come from the market data in `central/research.db` under the new fair. Nothing comes from our own buy or sell
records.

| Parameter | Value / formula | Data |
|---|---|---|
| F_i | the item's median fair over the hours used | fair_simple (OWNER_DECISIONS 26), fair 1 s before each sale (`bt_prep.py`) |
| p_c | (bin mid) x F_i | the deal class's price/fair bin |
| T_c | the class's units first seen per hour (qty at the first sighting of each listing lineage at each price, up to 0.80 x fair) | **quotes**, not sales (deals mode `quotes`, `bt_sightings.py`): a deal is a listing our scrapers saw, whether or not anyone bought it later. 4,349 cheap sightings in 8.9 days |
| V(B) | the share of that pool B scrapers see: concave, through 0.56 / 0.98 / 1.24 at B = 1 / 2 / 3 (1 = the data's 2.09 machines on average) | the scraper curve, measured: cheap sightings per scan by machines scraping (0.0228 / 0.0198 / 0.0168) x 687 scans per machine-hour = 15.7 / 27.2 / 34.7 cheap sightings an hour |
| lam_i(r) | exp(a + b(r-1) + cL + d(r-1)L), L = log10(F_i / 50k); units sold per listing-hour at price r x fair | `bt_liq.py --mode corrected`: all sales / (quote exposure + each first-sight listing's expected unseen hours). NX: a −2.80, b −6.81, c −1.12, d −2.45; scrolls: a −2.48, b −4.59, c −0.34, d −2.82 |
| Dem_i(r) | the item's units sold per hour at price/fair ≥ r | all sales of the item |
| hold_i(r) | units a listing holds: NX 1; scroll stack = max(1, lam · STACK_H), STACK_H = 12 h | assumption (known weakness: faster selling holds more) |
| cost_i | F_i x the item's deal-weighted price/fair | the deal classes |
| FEE | 0.03 | the store's fee |
| OPEN | 0.90 | owner: stores can be open about 90% |
| WORK_H | 2 h | mesos tied up between a buy and its listing (assumption) |
| CAP | 0.80 | owner rule (deal classes above it are not offered) |
| pi | the market's mesos-volume-weighted log price drift over the last 3 days: 0.056%/h | fair grid of all traded items (over all 8.9 days it was 0.85%/h; it has flattened) |
| ret_j | pi + 0.5 x (item drift − market drift, last 3 days) + delta − round-trip cost; cost = (1 − 0.90 x 0.97 / 1.00) / 720 h = 0.018%/h | fair grid; delta = the owner's extra growth bet (default 0); bought at 1.00 x fair, sold after 720 h at 0.90 x fair less the fee |
| vol_j | the item's mesos traded per day | all sales |
| days_cap, share_cap | 2 days of volume; 25% of M per item | assumptions (diversification and exit) |

## What the solution gives

- The best B and S; the units to buy from each deal class (which gives a buy cut-off per item); the list price each
  item is kept at.
- The shadow prices (HiGHS duals): a slot-hour, an account-hour, a mesos (the budget row), and mu_i, the value of one
  more unit of item i.
- **The buy rule:** buy item i when price ≤ mu_i / (1 + pi_M x WORK_H).
- **The wealth split:** how much of M goes to trading stock, to each held item, and to cash.

## How the data enters, in one line each

- **Deals:** every listing our scrapers first saw at a price at or under 0.80 x fair is a deal, the share V(B) of them for B scrapers (measured).
- **Selling:** how fast listings at each price/fair sold in the whole market (all sales over listing-hours, the unseen
  hours of first-sight listings corrected).
- **Demand:** no more than the market's buyers at or above our price.
- **Inflation and held items:** price drifts on the fair grid.
- **Liquidity:** mesos volume per item.

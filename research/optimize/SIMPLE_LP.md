# The simple, general LP for buying and selling, and the audit behind it (2026-10-16)


> **The website's Factors tab** (https://maplestory-market.com/factors) is made by ONE command, which re-runs
> everything (inputs, π re-derived, the simple LP, the smooth factors, every item's factors) and pushes it:
> `.venv-research/Scripts/python.exe research/optimize/refresh_factors.py --push` (`--pi 0.08` pins π;
> `--skip-inputs` reuses steps 1–3). Page: review/factors.html; data: central/factors_web/factors.json.

Owner request: critically assess every input, line, unit and factor of the model. Then make the LP as simple as
possible so it generalises to future snapshots (different mesos, items, prices, numbers of shops and scrapers), while
coming as close as possible to today's recommendation.

**Result:** `or_simple.py`, five inputs and one LP with three kinds of constraint. Against the full model (`or_lp.py`)
on today's data:
- list price r per item within **0.020** (sold-weighted mean |Δr|), with **zero** average bias on the grid;
- buy cut-off b per item within **0.043**: the simple model is **0.035 lower** on average (more cautious buying);
- **91%** of traded items in common, covering **95%** of the full model's units sold;
- the 21-bucket grid differs by at most 0.08 in any cell.

Measured by `or_simplify.py`.

---

## 1. Audit of the full model, piece by piece

Each piece's effect on today's answer was measured by switching it off in the full model ("ablation"), or by adding it
to the simple one.

| # | Piece | Units | Sound? | Today-specific? | Effect on today's answer | Verdict |
|---|---|---|---|---|---|---|
| 1 | Objective: sales revenue − purchases | mesos/h | yes | no | the core | **keep** |
| 2 | Revenue = units/h × r × fair × (1 − 3% fee) | mesos/h | yes; r is list/fair, live s = r / room factor | the fee is the game's | core | **keep** |
| 3 | Fair per item = median fair over the hours used | mesos | yes; prices drift (+23%/day at launch) | the window | core | **keep**, a steady window (from day 2) |
| 4 | Deal supply T_c from the quotes (first sighting of each listing lineage at each price, ≤ 1.5 × fair, not our own shops) | units/h | yes; replaced sales-based deals that counted listings no scraper saw | no | core | **keep** |
| 5 | Scraper curve V(B) (15.7 / 27.2 / 34.7 cheap sightings an hour with 1 / 2 / 3 machines) | share | measured; few 1-machine hours | the crawl speed | with fixed scrapers it is one number | **keep, as one number** |
| 6 | Selling speed λ(r, fair) per kind | units per listing-hour | first-sight exposure correction assumes uniform arrival; 6 h cap per reading | the curve's shape | **large**: one 4-number curve vs bands changes 35% of items traded | **keep, banded**, bands evenly spaced in log fair across the snapshot (10 per kind) |
| 7 | Bought = sold per item (steady state) | units/h | yes for a steady operation | no | core | **keep** |
| 8 | Slots ≤ 18 × open × shops | listings | yes; open 90% is an assumption | the shop count | core | **keep** (shops, open as inputs) |
| 9 | Demand cap: our sales ≤ the item's buyers at ≥ our price | units/h | yes; undercounts in low-coverage hours | the item's volume | small today, but it guards illiquid items in other snapshots | **keep** (the item's own sales) |
| 10 | Demand cap's price profile pooled with similar items | – | yes | – | **none** | **drop** |
| 11 | NX at most 1 sale per listing-hour | units/h | physical | – | **none** (never binds) | **drop** (re-add if cheap NX get cheaper) |
| 12 | Total profit with held stock at liquidation value (price tiers, same shop and buyers) + purchases paid from sales | mesos/h | sound but complex; its cash value (~8%) is what changes the answer | yes | list ±0.04, buy ±0.04 | **replace by π**: each mesos spent costs 1 + π (π = 0.08 today) |
| 13 | Purchases paid from sales, alone | mesos/h | yes | – | **none** (never binds without holding) | **drop** |
| 14 | Capital limit (mesos tied up ≤ M) | mesos | yes | M | **none** at 5M (binds under ~2–3M); adding it only worsened the fit | **drop**; option `capital=True` for low-mesos snapshots |
| 15 | Capital charge on tied-up mesos (ρ) | per mesos-hour | yes | – | already 0 under total profit | **drop** (π covers the value of mesos) |
| 16 | Slot headroom (cap below 100%) / priority-queue waits | – | the queue is right; the fixed point didn't settle | – | off (the owner doesn't mind items never listed) | **drop** |
| 17 | Shop count variable + search cost for extra shops | accounts | yes | – | fixed at 1 shop by the owner | **drop** (shops and scrapers are inputs) |
| 18 | Wealth layer (spare mesos into held NX) | – | separate decision | yes | off | **separate**, not in the trading LP |
| 19 | Owner rules (0.80 cap, 0.35 floor, held list) | – | owner's choice | – | off by request | **drop** |
| 20 | Item-level selling speed (per item vs pooled) | – | tested on held-out hours: pooled wins | – | – | **pooled** |
| 21 | b from the flow-balance dual | fair share | yes; for an item at the edge of being bought it isn't unique | – | explains most of the remaining b gap | **keep** |
| 22 | Items with no sales in the window (3,004 of 3,220 tradeable ids) | – | no fair, so they can't be priced | – | – | out of scope |

**Mesos and generalisation.** Everything the LP decides is a ratio to fair (r and b), and every rate is per hour. A new
snapshot at a different price level (inflation) or with other items gives r and b in the same units. The two mesos
amounts that matter are inputs: M (only if `capital=True`) and π, which is a share, not mesos.

## 2. The simple LP (`or_simple.py`)

**Inputs**, each re-made from any snapshot by the pipeline:

| Input | What | From |
|---|---|---|
| F_i | fair per item (median over the hours used) | `bt_prep.py` (fair_simple) |
| T_c | units an hour first seen per item and price/fair bin (≤ 1.5 × fair) | `bt_sightings.py` (quotes, not our shops) |
| V | share of those deals our B scrapers see | the scraper curve (`bt_sightings.py`) |
| λ_k(r, F) | units sold per listing-hour, per kind, 10 log-even fair bands | `bt_liq.py --mode corrected --from-hour 48 --bandsl 10` |
| Dem_i(r) | the item's units sold an hour at price/fair ≥ r | `bt_prep.py` (sales) |

**Settings:**
- shops S (1), scrapers B (2), slots 18, open 0.90, fee 0.03;
- **π = 0.08**: the value of a spare mesos (what each mesos spent must beat). Re-derive it from the full model's cash
  value when the economy changes, or set it as a hurdle.

**The LP, per hour:**
```
max   sum_i,r y_ir lam_i(r) r F_i (1 - fee)  -  (1 + pi) sum_c q_c p_c
s.t.  0 <= q_c <= T_c V                                    (deals our scrapers see)
      sum_{c of i} q_c = sum_r y_ir lam_i(r)               (each item: bought = sold)
      sum_i,r y_ir <= 18 x open x S                        (store slots)
      sum_{r' >= r} y_ir' lam_i(r') <= Dem_i(r)            (no more than the item's buyers at >= our price)
```

**Outputs:**
- r_i: the list price ÷ fair the LP keeps item i at (live s = r ÷ the room's location factor);
- b_i = μ_i ÷ (F_i (1 + π)): the buy cut-off ÷ fair (μ_i is the flow-balance dual);
- profit/h, the slot-hour value, and the bucket grid.

About 15,000 variables and 9,000 rows; solves in seconds with HiGHS.

## 3. How close it is to today's full model

| | Full model | Simple model |
|---|---|---|
| Model profit | 95.0k/h (total, incl. held value) | 78.2k/h (realized, net of π) |
| Items traded | 95 | 86 (91% overlap, 95% of units) |
| r per item | – | mean \|Δ\| 0.020, grid bias 0.000 |
| b per item | – | mean \|Δ\| 0.043, grid bias −0.035 (more cautious) |

Variants tried (`or_simplify.py`):

| Variant | \|Δr\| | \|Δb\| | Grid max diff |
|---|---|---|---|
| one 4-number speed curve, no π | 0.042 | 0.032 | 0.125 |
| + cash row | no change | | |
| + capital row | worse | | |
| 10 fixed mesos bands + π 0.08 | 0.009 | 0.034 | 0.067 (best, but the bands are today's mesos) |
| 5 bands | 0.023 | 0.045 | |
| equal-sales bands | 0.035 | 0.018 | (top end in one band) |
| **10 log-even bands + π 0.08 (chosen)** | **0.020** | **0.043** | **0.080** |

π 0.00 / 0.03 / 0.05 / 0.08 moves the grid's r bias −0.042 / −0.019 / −0.016 / 0.000; the b bias stays about −0.035
whatever π is.

**What the simple model leaves out:** the option to hold an expensive item and sell it later to a rare high-paying
buyer (the full model's liquidation tiers). That is why its b runs about 0.035 lower, most at 100k+ fair. Re-adding it
brings back the most complex piece for about 3.5% of fair.

## 4. Smooth factors for any fair (`or_smooth.py` -> `or_smooth.json`)

The simple LP's own logic at any fair F, using its slot-hour value and π:
- r(F) = the r maximising r F (1 − fee) − slot_hour / λ(r, F);
- b(F) = that maximum / (F (1 + π)).

It reproduces the LP's per-item answers to within 0.007 (r) and 0.001 (b). It is written as 13 anchor points per kind, evenly spaced in log fair. They run from the cheapest item the LP trades to
the dearest item of the kind in the snapshot (at its median or latest fair, whichever is higher: owner, "extend it to
the most expensive items"), with a light 3-point smoothing. Between anchors, interpolate in a straight line in
log10(fair); beyond the ends, use the end value. Against the LP's items: |Δr| 0.006–0.008, |Δb| 0.002–0.003.

Anchors on 2026-10-16:

| NX fair | r | b | | Scroll fair | r | b |
|---|---|---|---|---|---|---|
| 17,063 | 0.613 | 0.395 | | 19,252 | 0.513 | 0.186 |
| 25,749 | 0.646 | 0.435 | | 26,175 | 0.586 | 0.287 |
| 38,855 | 0.703 | 0.492 | | 35,588 | 0.703 | 0.404 |
| 58,634 | 0.750 | 0.542 | | 48,386 | 0.851 | 0.538 |
| 88,480 | 0.779 | 0.576 | | 65,786 | 0.893 | 0.605 |
| 133,518 | 0.824 | 0.630 | | 89,443 | 0.877 | 0.625 |
| 201,483 | 0.865 | 0.678 | | 121,608 | 0.876 | 0.643 |
| 304,043 | 0.913 | 0.711 | | 165,339 | 0.887 | 0.658 |
| 458,809 | 0.975 | 0.752 | | 224,797 | 0.898 | 0.673 |
| 692,355 | 1.056 | 0.810 | | 305,636 | 0.905 | 0.689 |
| 1,044,782 | 1.100 | 0.852 | | 415,546 | 0.905 | 0.708 |
| 1,576,604 | 1.124 | 0.882 | | 564,980 | 0.906 | 0.724 |
| 2,379,139 | 1.183 | 0.936 | | 768,152 | 0.928 | 0.752 |

## 5. Re-running on a new snapshot

```
.venv-research/Scripts/python.exe research/optimize/bt_prep.py
.venv-research/Scripts/python.exe research/optimize/bt_sightings.py
.venv-research/Scripts/python.exe research/optimize/bt_liq.py --mode corrected --from-hour 48 --bandsl 10
.venv-research/Scripts/python.exe research/optimize/or_simple.py
.venv-research/Scripts/python.exe research/optimize/or_smooth.py      # the smooth factors -> or_smooth.json
```

- Set the window (`hours`) to the steady part of the new data.
- Set `shops` / `scrapers` / `open` to the setup.
- Set π (re-derive it from the full model, or keep 0.08).
- Turn `capital=True` on below ~2–3M mesos.
- `or_simplify.py` re-checks the simple model against the full one on the same snapshot.

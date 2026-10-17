# desk2's proposal: the buy factor, the sell factor and the shop/scrape split (new fair)

Author: desk2's Claude, 2026-10-16 evening. Written independently: the other PCs' proposals were not read. I read
desk1's draft (`research/optimize/BACKTEST_PROPOSAL.md`, 6a57bd6), as asked, to attack it (section 9).

**In one paragraph:** desk1's draft gets its biggest numbers from two measurement problems, not from the market.
1. **Deals.** It treats every recorded sale as a deal our scrapers could have bought. But the cheap sales are almost
   all ones **no scraper ever saw listed**: 94–98% of NX sales at ≤ 0.7 × fair were already sold when first seen
   (section 2, D1).
2. **Selling speed.** It measures selling speed as sales ÷ observed listing-hours. Those same first-sight sales add to
   the sales count, but they never add to the listing-hours. That makes cheap listings look many times faster than they
   are.

The first problem inflates the value of scraping; the second pushes the sell factor far too low (scrolls at 0.61 ×
fair). I propose:
- a **capture model**, fitted from the first-sight shares, for what n scrapers can actually buy;
- a **listing-level selling model**, fitted only on listings we watched, plus each item's buyer flow and our place in
  its ask queue;
- rules for b, s and the split **derived from two prices**: the value of a store slot-hour and of a mesos-hour. This
  replaces free functional forms.

All of it is fitted on fit hours only and validated on the owner's rolling folds.

---

## 1. What we decide

The decisions are those in desk1's section 1, with one addition:

1. **Buy factor** `b(fair, M, kind)`: buy when `price ≤ b × fair`, continuous in the exact fair and the exact trading
   mesos M.
2. **Sell factor** `s(fair, kind)`: list at `s × fair × location`. I also propose testing a **book-aware** variant:
   `s = min(s(fair), u × A_now / fair)`, i.e. just under the item's current 10th-percentile ask when that still beats
   the static factor.
3. **Split**: how many of the 3 money accounts are shops each hour.
4. **(new) Whether a data-only scraper sends buy orders.** desk2 scrapes without buying since 2026-10-16 22:54, so
   this lever exists now. The capture model below says what such orders are worth: little for cheap NX, whose window
   is minutes long, against a travel time of minutes.

**Baselines to beat:**
- **(a) production today:** the simple LP's factors (OWNER_DECISIONS 27), the split by total mesos;
- **(b) the pre-LP rule:** slot charge K 0.20, cap 0.80, floor 0.35; lists at 0.94 NX / 0.97 scrolls;
- **(c) desk1's fitted rules.**

## 2. Facts

### Measured for this proposal

All on `central/research.db`, frozen 2026-10-16 18:23 (234,662 scans, 296,134 sales), using the harness events and
fair_simple S^0.4·A^0.6 (OWNER_DECISIONS 26). That gives 92,757 traded-item sales after duplicate and fat-finger
drops, the same set as desk1's. The script is described in section 10.

**D1: cheap deals are almost never seen listed.** Share of units recorded as `sold_on_first_sight`, i.e. sold before
any scraper saw the listing, by r = price / fair:

| r | ≤ 0.5 | 0.5–0.6 | 0.6–0.7 | 0.7–0.8 | 0.8–0.9 | 0.9–1.0 | 1.0–1.1 | > 1.1 |
|---|---|---|---|---|---|---|---|---|
| NX | **98.1%** (644 units) | 97.0% | 93.7% | 89.4% | 77.4% | 57.9% | 45.8% | 44.3% |
| Scrolls | **86.6%** (1,516 units) | 81.1% | 75.8% | 69.4% | 61.9% | 46.7% | 38.0% | 31.9% |

The cheaper the listing, the shorter it lives: competitors buy it between our looks.

**D2: how often a room is looked at.**
- The median gap between looks at the same channel and room is **2.3 h** (IQR 1.8–3.6 h, 11,326 gaps). Most hours
  had 2–3 machines scraping.
- Distinct rooms looked at per hour: **72** with 2 machines, **97** with 3, so about 35–40 rooms per hour per scraper.
- There are 220 rooms (20 channels × 11). One scraper alone therefore revisits a room about every **6 h**.

**D3: no meaningful adverse selection.** The median of the item's next 5 sales after a sale, divided by fair at that
sale, is **0.976–0.990** at every r ≤ 0.9, for both kinds. Cheap sales are not cheap because fair is stale: a bought
deal resells against roughly 0.98 × fair.

**D4: a quoted-then-sold listing is known to have sold only within a revisit gap.** The gap between the last look
that saw it listed and the look that saw it sold has a median of 2.3 h at every r. The sale time inside that gap is
not observed (interval-censored).

**D5: operational fact about cash.** Of 54 buy orders "not bought", 28 were "the money account can't afford it". That
comes from the `buy_orders` table; I used only the reason text, not prices. Per-account cash binds in practice.

### Taken from desk1's draft as facts

- F1–F4: the fair formula, its ~0 median bias, the 3% fee, 18 slots per store (a scroll stack takes one slot).
- F5: the location factors.
- F7: store opening takes a median of about 6 min, plus finding a spot.

desk1's F6 (the 0.80 cap and 0.35 floor) is superseded by OWNER_DECISIONS 27: there is no cap and no floor with the
LP factors. I treat both as relaxable.

## 3. Data (fit hours only, per fold)

- **Sales**, as desk1's `bt_prep.py`: price, units, time, causal fair 1 s before, and the record kind (`sold` /
  `partial` / `sold_on_first_sight`).
  - Add `channel`, `room`, `sold_after` and `prev_listing_id` from `sales`. `prev_listing_id` links a
    quoted-then-sold sale to its listing.
- **Looks per room-hour:** from `scans` (channel, room, scanned_at, machine), the number of looks at each room in each
  hour. These are the historical λ_h.
- **Listings watched:** quotes (harness, 1.68M observations), with `research/deepdive/quotes/sales_linked.csv.gz`
  joining each lineage to its sale, if any. Each lineage is a spell from its first sight to its end. A spell ends
  sold (linked sale), gone unsold (withdrawn or repriced), or still listed (censored).
- **The book at each look:** the live asks of the item (`ev.truncate(t)`), to give each listing its rank (asks
  cheaper than it) and A_now.
- **Real start state:** each account's latest `/api/inventory` snapshot and its mesos.
  - AMWF's is fresh (2026-10-16 22:53, 30 units of 21 items).
  - desk1 and the Mac should post fresh ones (`tests/store_close_live.py` with no store open records without
    closing).
  - The synthetic 5M stock becomes a sensitivity case only.

## 4. Model

### 4.1 Capture: what our scrapers could have bought

- Each sale i is a listing alive for a window `W_i`, from listing to purchase by someone. A room looked at λ times per
  hour sees the listing with probability `1 − e^(−λW)`.
- Assume `W ~ Exponential(μ)` with `log μ = a_k + b_k·(r−1) + c_k·log10(fair/50k)` (per kind, 3 parameters). Then
  `P(seen) = λμ / (1 + λμ)`.
- **Fit:** maximum likelihood on the binary outcome "seen listed before it sold" (record kind ≠
  `sold_on_first_sight`), using the λ_h of that sale's room in that hour.
  - This uses only market facts: D1 and D2, not our own trades.
  - Our own past buys are inside the "seen" class, which is right: a scraper that saw it could buy it.
- **Policy:** with `n_s` money accounts scraping, our look rate per room is `λ = n_s × ρ / 220`, with ρ ≈ 36 rooms
  per hour per scraper (D2; per fold, from fit hours). We capture sale i with probability `λμ_i / (1 + λμ_i)`.
  Data-only scrapers raise λ only if they send orders. Each order then succeeds with probability `e^(−τ/μ_i)`, where
  τ is the travel time from the order logs (a time, not a price).
- **Also offered:** listings first seen at r ≤ b that did not sell are real offers too. The owner's rule is
  "deals = all sales", so they are a **sensitivity case**: capture ≈ 1 for a listing that stayed up for hours.
- **Back-of-envelope with the D1 shares and λ_h = 1/2.3 h⁻¹:**
  - Mean window μ:
    - NX: about 3 min at r ≤ 0.5, 16 min at 0.7–0.8, 40 min at 0.8–0.9;
    - scrolls: about 21 min at r ≤ 0.5, 1 h at 0.7–0.8.
  - One money scraper (λ ≈ 0.16 per room-hour) then captures about **0.7%** of the cheap NX sales and about 5% of
    cheap scroll sales. Two scrapers capture about twice that.
  - desk1's `min(1, n/n_h)` credits **100%** whenever we have as many scrapers as were scraping (n ≥ n_h).
  - **Implication:** scraping value comes mostly from 0.8–1.0 × fair NX and from scrolls, not from deep discounts.

### 4.2 Selling: how fast our listing sells

- **Buyer flow per item:** `λ_item(h)` = units the market bought per hour. That's all sales, first-sight included:
  every buyer is a buyer.
- **Our listing's share** of that flow is `π(rank, r)`. Here rank is the number of live asks of the item cheaper than
  ours, banded 0 / 1–2 / 3+, and r is our price / fair. `π` is fitted on **watched listings only**:
  - a competing-risks Poisson model per lineage spell;
  - events: linked sales (`prev_listing_id`); exposure: the spell's observed hours;
  - log-linear in (r−1), rank band, log fair, per kind: about 8 parameters per kind;
  - interval censoring (D4) is handled by giving each event the midpoint of its gap, with the whole gap as a
    sensitivity case.
- **Our listing's rate:** `λ_item(h) × π(rank, r)`. Units we sell of an item are capped by λ_item automatically, so no
  separate demand cap is needed. Ranks are recomputed each hour against the book.
- **Proceeds** = `s × fair × loc × 0.97` per unit. loc is drawn from the distribution of location factors of the
  spots our accounts actually found (`logs/store_location.json` history), not a constant 0.97.

### 4.3 Rules, derived from two shadow prices

- **θ (slot-hour value):** a store slot is worth θ mesos per hour. With more stock than slots, θ is the marginal
  listing's profit per hour; it rises as stock grows.
- **κ(M) (mesos-hour value):** a mesos tied up costs κ per hour. It's high when cash is short (deals missed for want
  of cash, D5), low when cash is idle.
- **Sell:** for each item, `s* = argmax_s (s·f·loc·0.97·ρ − cost) × rate(s) − θ`, with ρ = 0.98 (D3).
  - Per kind and fair this gives a smooth curve.
  - Fit it to `s(f) = s0 + s1·log10(f/50k)`, 2 parameters per kind, to keep the rule simple. The book-aware variant
    caps it at `u × A_now / f`.
- **Buy:** buy at price p iff the expected net is positive:
  `0.97·ρ·s*(f)·loc·f − p − θ(M)·T(f) − κ(M)·p·T(f) ≥ 0`, where `T(f)` = expected hours to sell at s*.
  - This gives `b(f, M) = [0.97·ρ·s*·loc − θ(M)·T/f] / (1 + κ(M)·T)`.
  - The fixed slot cost divided by fair makes cheap items need deeper discounts. More stock raises θ, so cheap items
    get stricter as mesos grow: the owner's intuition, now derived rather than imposed. More idle cash lowers κ, so
    expensive items get easier.
  - Parameters: `θ(M) = θ0·(M/2M)^γ` and `κ(M) = κ0·(2M/M)`, i.e. θ0, γ, κ0 per kind: 3 instead of 6.
- **Split (no fitted X):** each hour, compare the marginal value of the k-th shop (the profit per hour of its 18 best
  unlisted stock lines) with the marginal value of a scraper (expected captured profit per hour from 4.1, at the
  account's own cash).
  - Add a shop while it wins by more than the opening cost amortised over a 3-h hold: 6 min plus the median spot
    search.
  - The hysteresis avoids flapping.
- **In total:** about 10 parameters (θ0, γ, κ0, s0, s1 per kind), each with a meaning, so a 43-h fold can still fit
  them.

### 4.4 Simulation

- **Per account, hourly steps** (selling, then buying, as desk1's), with **separate cash per account**.
- **Stock moves only through swaps,** each costing both accounts T_swap: the median swap duration from the swap logs,
  with its store downtime.
- **A buyer can't buy a deal above its own cash.** That's D5, which desk1's pooled cash misses.
- **Discrete draws:** buys are Bernoulli(capture), sales are Poisson(rate). 200 Monte Carlo paths per evaluation give
  a mean and a P10. Within a fold the paths reuse the same random draws, so policies are compared on the same luck.

## 5. Objective

**Mean realized profit per hour over the window, plus the change in stock valued at its expected liquidation value.**
- Liquidation value = what the stock's units would bring under 4.2 within 48 h with 3 stores, net of fee, minus
  θ × slot-hours.
- This replaces desk1's 400-h wind-down. A frozen-fair wind-down plus stock at cost rewards dumping (low s) and
  "fewer shops now, three later".
- **Report as well:**
  - P10 of daily profit across paths (risk);
  - the stock turnover (days of stock);
  - shop and scrape hours.

## 6. Constraints

- Hard rules:
  - 3 accounts; 18 slots per store;
  - a scroll stack is one slot;
  - cash ≥ 0 per account;
  - no mesos between accounts (OWNER_DECISIONS 19);
  - held NX are never listed (decision 14).
- Not imposed, but each reported as "what it would cost":
  - b ≤ 0.80 and b ≥ 0.35 (gone under decision 27, but worth showing);
  - s within [0.6, 1.2].

## 7. Validation

1. **The owner's rolling folds:** fit [0, 20%) → test [20, 40%), … , fit [0, 80%) → test [80, 100%).
2. **Everything is fitted on fit hours only:** μ (capture), π (selling), λ_item, ρ and the loc distribution. This
   fixes desk1's known liquidation-curve leak.
3. **Sub-model checks on each test fold before any policy is scored:**
   - **capture:** predicted vs observed first-sight share per r band;
   - **selling:** predicted vs observed linked sales of watched listings per r and rank band;
   - **buyer flow:** predicted vs observed units per item.
   A component that fails its calibration on test hours is fixed first: a wrong sub-model makes every policy score
   meaningless.
4. **Policy scores on test hours,** fitted vs baselines (a), (b), (c), with **day-block bootstrap** 90% intervals.
   "Beats" means the interval of the difference excludes 0.
5. **Stability:** b and s tables at fair 5k / 20k / 50k / 150k / 500k × M 1M / 2M / 5M / 10M across folds.
6. **Runtime:** under 1 hour. Capture and selling are GLM fits on about 10⁵ rows, seconds each. 10 parameters ×
   coordinate search × 200 paths × 4 folds runs in parallel per fold.

## 8. What I expect, to be proven wrong by the runs

- Scraping is worth far less than desk1's runs say. 1–2 shops win more hours, and the fitted split leans to shops.
- NX deep discounts (≤ 0.6) are nearly unreachable (about 1% capture): b for NX matters mostly in 0.8–0.95. Scrolls
  keep real deep-deal value.
- Sell factors come out near 0.92–1.0 rather than desk1's 0.61–0.79 for scrolls, once the exposure undercount is gone.

## 9. Where desk1's draft is wrong or weak

1. **Deals = all sales with `min(1, n/n_h)` overstates capture by one to two orders of magnitude for cheap items**
   (D1). At n = n_h it credits every cheap sale, though historically 94–98% of cheap NX were sold before any scraper
   saw them. This inflates the value of scraping, hence the fitted "few shops", and the profit levels
   (133–162k/h vs about 50k/h).
   - **Fix:** the capture model (4.1). It keeps the owner's "all sales" stream and "more scrapers see more", but with
     the right curve, and no cap at the historical n.
2. **The exposure undercount is not a small bias: it decides s.** At r ≤ 0.7, 76–98% of the sales in desk1's
   numerator never had exposure in the denominator. The rate curve is too steep at low r, and that alone can produce
   scroll s ≈ 0.61 at 5k fair.
   - **Fix:** a per-listing hazard fitted on watched listings, plus λ_item for buyer flow (4.2).
3. **Its demand cap is a per-item average over the fit hours.** It's neither hourly nor competition-aware.
   - **Fix:** an hourly λ_item and the ask rank.
4. **Pooled cash is material** (D5). Per-account cash and swap costs must be modelled.
5. **Synthetic start stock built from the rule's own buys** makes the start state policy-dependent.
   - **Fix:** use the real snapshots (section 3).
6. **The wind-down objective** (frozen fair, stock at cost, up to 400 h) rewards dumping and late shops.
   - **Fix:** liquidation-value terminal (5). desk1's own point 15 says as much.
7. **b's free form** `beta − A·(M/2M)^gamma / fair` has 6 parameters and no meaning. Fold 1 degenerated to "never
   buy".
   - **Fix:** derive b from θ and κ (4.3): fewer parameters, monotone, and the M-dependence the owner wants.
8. **`n_h` counts data-only scrapers as buyers.** A deal "seen" by a data scraper could only be bought through an
   order trip. That trip takes minutes, against windows of minutes for cheap NX.
9. **Location fixed at 0.97.** The factors of the spots we actually get vary (grid 0.93–1.03). Draw from the
   distribution of found spots.
10. **Fractional units.** These hide the variance that matters for an 18-slot store: one 200k NX either sells or
    doesn't. Use discrete Monte Carlo with common random numbers.
11. **Resale assumed at the fair path.** That's fine per D3, but a 2% haircut (ρ ≈ 0.98) should be explicit.
12. **No sub-model validation.** desk1 validates only the end profit. A wrong component can still "beat today" if the
    baseline is scored under the same wrong component. Validate each component out of sample first (7.3).

## 10. How to reproduce the facts

The facts script (appendix A, about 80 lines) is on desk2, not committed: desk1 asked for this one file. desk2 will
commit it on request. It loads the sales as `bt_prep.py` does, then prints:
- D1: units by record kind per kind × r band;
- D2: room-visit gaps and rooms per hour by machine count, from `scans`;
- D3: the median of the next 5 sales / fair per r band;
- D4: `t_known − t_after` per r band.

**Next scripts if the owner picks this design:**
- `d2_capture.py`: μ per fold;
- `d2_sell.py`: π per fold, from `sales_linked.csv.gz` and the quotes;
- `d2_sim.py`: per-account cash, swaps, Monte Carlo; it reuses desk1's `bt_sim.py` loop where possible.

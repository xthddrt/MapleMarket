# Research proposal: the buy factor, the sell factor and the scraper/shop split under the new fair

Status: draft for adversarial review (owner, 2026-10-16). Code: `research/optimize/bt_prep.py`, `bt_liq.py`,
`bt_sim.py`, `bt_opt.py`. Everything here is meant to be attacked: the facts, the data, the objective, the
constraints and the model. Section 9 lists the weaknesses already known.

---

## 0. Everything here is adjustable

The owner's instruction (2026-10-16): **the model of choice and the constraints are all adjustable.** Nothing in
sections 4–7 is fixed. A reviewer may replace any part of it with something better and argue why:

- the decision rules' functional forms (b, s, the split rule) and how many parameters they have;
- the deal model (which sales count as deals, the visibility of n scrapers);
- the liquidation model (the rate curve, its form, the demand cap, competition);
- the objective (profit per hour with a wind-down, or something else) and the scoring of leftover stock;
- the constraints that are modelling choices: OPEN, SETUP_H, the location factor, the slot rules, pooled cash, the
  s bounds, hourly steps;
- the start state, the validation scheme and the search method.

Only the facts in section 2 are meant to be facts; they can be challenged with data. The owner rules (F6:
b in [0.35, 0.80]; F7: no mesos between accounts) stand unless the owner changes them, but a proposal may show what
relaxing one would be worth.

## 1. What we are trying to decide

Three money accounts (AMWF on desk2, Thrifty on desk1, Brahma on the Mac) trade the traded items: **NX equipment**
(single pieces, one store slot each) and **stat scrolls** (stackable; one stack takes one store slot). In any given
hour, each account does exactly one of two things:

- **Scrape and buy.** It crawls Free Market rooms and buys offers priced under our buy limit.
- **Shop and sell.** It keeps a store of **18 slots** open and sells our stock.

We want three decision rules that maximise long-run profit per hour:

1. **Buy factor** `b(fair, M, kind)`: buy an offer when `price <= b x fair`. It is a continuous function of the exact
   fair price, the exact trading mesos `M` (cash + stock at cost), and the kind (NX or scroll). The owner asked for
   exact values, not bands.
2. **Sell factor** `s(fair, kind)`: list at `s x fair x location factor`. It is continuous in the exact fair price,
   per kind.
3. **Role split**: each hour, how many of the 3 accounts are shops (0–3), from our cash and stock.

The rules interact. More scrapers find more deals, while more shops sell faster. A lower `b` means fewer, better
deals. A lower `s` sells faster at a lower margin. So they are fitted jointly.

## 2. Facts (measured or settled; each can be challenged)

| # | Fact | Source |
|---|---|---|
| F1 | Fair for traded items = fair_simple: raw = S^0.4 x A^0.6 (S = unit-weighted median of the last 20 sales; A = 10th percentile of live asks, each listing's latest reading < 6 h old); with < 3 asks, S x 1.05; smoothed with level+trend every 15 min (alpha 0.10, beta 0.05); causal. | OWNER_DECISIONS 26; `research/fairprice/fair_simple.py` |
| F2 | Under F1, the median bias against the next sale is about 0 (scrolls −0.2%, NX 0.0%); mean log bias is scrolls −2.6%, NX −0.8%; mean abs error is scrolls 27.2%, NX 14.4%. | `research/scrolls/wf_fairvariants.py` |
| F3 | Our store's fee is 3%: revenue = list price x 0.97. | `mesos_filter_params.json` (`fee`) |
| F4 | A store has 18 slots. A scroll stack (any size) takes 1 slot; each NX piece takes 1 slot. The bot lists the top 18 by value. | store.py |
| F5 | The location factor (room price premium or discount) averages about 0.97. Grid range about 0.93–1.03. | `research/location/store_location_factors.json` |
| F6 | Owner rules on buying: never above 0.80 x fair (CAP); always buy at or under 0.35 x fair (ALWAYS_BUY, 65% off). | OWNER_DECISIONS 25; buy_rule.py |
| F7 | Accounts never trade mesos to each other. A store opening takes a median of about 6 min, plus finding a spot. | OWNER_DECISIONS 19; store-opening logs |
| F8 | Machines scraping per hour while the data was collected (from `scans.machine`): 1 machine 40 h, 2 machines 74 h, 3 machines 57 h. Hours with no scan count as 1. | research.db `scans` |
| F9 | Market selling speed falls steeply with price/fair (Section 4.2). For NX, each 10% cheaper sells about 2.3x faster. Cheap NX sells faster per listing than expensive NX. | `bt_liq.py` on research.db |

**Deliberately not used** (owner, 2026-10-16): our own buy and sell records, for any calibration. They reflect the
old (higher) fair and the old rules. The earlier elasticities (e.g. "NX 2x faster at 6% off") are not used either:
they were measured against the old fair.

## 3. Data

- **Snapshot:** `central/research.db`, refreshed 2026-10-16 ~18:13. Hours on a fixed UTC grid: JD 2461321.667 →
  2461330.542, 214 hours (8.9 days).
- **Sales** (`bt_prep.py` → `bt_inputs.pkl`): every recorded sale of a traded item, of all kinds (`sold`, `partial`,
  `sold_on_first_sight`), from the harness events (`research/fairprice/harness/data.py`).
  - Duplicates dropped; fat-finger sales dropped (> 10x off the running median of earlier sales).
  - 92,757 sales: NX 58,230 sales, 60,231 units, 106 items; scrolls 34,527 sales, 38,990 units, 110 items.
  - Each sale carries price per unit, units (where the quantity is assumed, a lower bound of one bundle), time, and
    fair 1 s before the sale (F1, causal).
  - The median price/fair is 1.000 (NX) and 0.998 (scrolls).
- **Quotes** (`bt_liq.py`): every observation of a live listing of a traded item (harness `quotes`; 1.68M rows in
  all). Each counts from its scan time to its next look (`valid_until`), at most 6 h, at the fair of that hour.
- **Fair grid:** each item's fair on the hourly grid (causal).
- **Scraping machines per hour:** distinct `scans.machine` per hour (F8).

## 4. Model

### 4.1 Deals (the buying side)

- **The deal stream.** Every recorded sale is an offer we could have bought at its price. This includes listings that
  sold on first sight and listings that were quoted and later sold (owner's instruction).
- **Visibility.** The sales of hour h were seen by the n_h machines scraping then. Our n scrapers see a share
  `min(1, n / n_h)` of hour h's deals: more scrapers, more deals seen.
  - Sensitivity variant: overlapping scrapers, share = `(1 - (1-v)^n) / (1 - (1-v)^n_h)` with v = 0.5.
- **Buying.** In time order within the hour, we buy `share x units` (expected, fractional units) of each deal with
  `price <= b(fair, M, kind) x fair`, while cash lasts. `M` = cash + stock at cost, at the start of the hour.

### 4.2 Liquidation (the selling side)

- **Selling rate per listing**, from the whole market:
  `rate(r, fair) = units sold at price/fair r / listing-hours on the book at price/fair r`.
  - Numerator: all sales (first sight included). Denominator: quote exposure.
  - Fitted per kind (Poisson, exposure-weighted, bins of r 0.5–1.6 by 0.025 and log10 fair by 0.1):
    `log rate = a + b(r-1) + c L + d (r-1) L`, with `L = log10(fair / 50k)`.
  - NX: a −2.617, b −8.39, c −1.49, d −1.90 (58,368 units / 1.17M listing-hours).
  - Scrolls: a −2.240, b −5.86, c −0.34, d −3.56 (34,666 units / 0.50M listing-hours).
  - Example, NX at fair 20k: 0.61 / 0.28 / 0.19 / 0.13 / 0.06 units per listing-hour at r 0.80 / 0.90 / 0.95 /
    1.00 / 1.10.
  - Checked against raw binned rates (fair under 25k, 25–100k, 100k+): good in the bulk; the fit understates speed at
    low r for 25–100k scrolls and 0–25k NX.
- **Our store.** It lists the top 18 x (number of shops) slots by value, each at `P = s(fair, kind) x fair x 0.97`.
  Each listing sells `rate(P / fair, fair) x open store-hours` units, at most what it holds.
- **Demand cap.** Of each item, we sell at most the market's average hourly units bought at price/fair ≥ ours, from
  the fit hours. We can't sell more than all the buyers willing to pay our price.
- **Store uptime.** 70% of a store's hours are open and selling (OPEN; measured 56% with swaps and buy-order trips).
  A store opened this hour loses 0.2 h (SETUP_H).
- **Revenue** = P x 0.97.

### 4.3 The decision rules (11 parameters, fitted)

- **Buy:** `b = clip(beta_k - A_k x (M / 2M)^gamma_k / fair, 0.35, 0.80)`, for k = NX or scroll (6 parameters).
  - The fixed charge divided by fair makes cheap items need deeper discounts; the mesos term lets that charge grow or
    shrink with exact M.
- **Sell:** `s = clip(s0_k + s1_k x log10(fair / 50k), 0.6, 1.2)` (4 parameters).
- **Split:** `shops = clip(round(stock at cost / X), 0, 3)`; the rest scrape (1 parameter).
- **Baseline ("today"):**
  - buy with `buy_rule.is_buy` (slot charge, K 0.20, cap 0.80, the 0.35 floor);
  - list at 0.94 (NX) / 0.97 (scroll) x fair x location;
  - shop count by total mesos (≥ 1.35M: 0; ≥ 450k: 1; ≥ 150k: 2; else 3).

### 4.4 Simulation

Hourly steps: the role split, then selling, then buying (deals in time order).

**Start state:** 5M net worth: 3% cash, and 97% stock made of the deals today's rule buys in the fit hours, at their
real prices, scaled to 4.85M. This is synthetic, because the server's inventory snapshots were stale.

## 5. Objective

Maximise **realized profit per hour**, scored over the window plus a **wind-down**:
- **Wind-down:** after the window, all 3 accounts keep stores and nothing is bought, until < 2% of the start's stock
  cost is left, or 400 h pass. Fair is frozen at the window's last hour.
- **Score** = (revenue − cost of the units sold) / (window hours + wind-down hours). Stock left after the wind-down
  counts at cost, so it adds nothing.
- **Why:** liquidation takes time. A rule that buys more than it can sell must pay for the hours it takes to turn
  that stock back into mesos (the owner's cash-flow point). Without the wind-down, the score rewards hoarding (if
  stock is marked at fair) or dumping the starting stock (if stock is marked at cost).

## 6. Constraints

- 3 accounts; each hour each is a scraper or a shop (whole accounts; no partial hours except the setup loss).
- 18 slots per store; a scroll stack is one slot; each NX piece is one slot.
- Cash ≥ 0; no mesos moved between accounts (the model pools cash: see Section 9).
- `0.35 <= b <= 0.80` (owner rules F6). `0.6 <= s <= 1.2`.
- Our sales of an item ≤ the market's buyers at or above our price (the demand cap).

## 7. Fitting and validation

- **Rolling validation (owner):** fit on hours [0, 20%) and test on [20%, 40%); then [0, 40%) → [40%, 60%); then
  [0, 60%) → [60%, 80%); then [0, 80%) → [80%, 100%).
- **What is fitted per fold:** the start stock and the demand cap come from the fit hours. The liquidation curve
  (Section 4.2) is fitted on all hours (a known leak: Section 9).
- **Search:** 1,500 random draws in the parameter box, then coordinate steps that shrink until no step improves.
- **Report per fold:** profit/h, units bought and sold, shop and scrape hours, wind-down hours, for today's rules and
  the fitted rules, on the fit and test hours; and the fitted b and s tables at fair 5k / 20k / 50k / 150k / 500k ×
  M 1M / 5M / 10M.
- **What we want to see:** fitted beats today on every test fold, and b, s and X are similar across folds.

## 8. Results so far

**Run 1 (no demand cap; superseded):** fitted beat today on all 4 test folds. Profit/h on test hours, fitted vs today:
138k vs 75k, 149k vs 56k, 138k vs 45k, 142k vs 53k. The fitted rules were fairly stable across folds:

- **NX buy:**
  - 0.35 (the floor) up to about 20k fair, 0.40–0.68 at 50k, 0.72–0.75 at 150k, 0.80 at 500k;
  - mostly flat in M.
- **NX sell:** about 1.06–1.14 x fair at 5–20k, about 1.0 at 50k, about 0.92–0.97 at 150k, 0.83–0.92 at 500k.
- **Scroll buy:** 0.35 at 5k fair, 0.35–0.52 at 20k, 0.53–0.70 at 50k, 0.64–0.80 at 150k.
- **Scroll sell:** 0.62–0.75 x fair at 5k, rising to 0.83–0.93 at 500k.
- **Shops:** fewer than today (stock per shop X about 7.5–9.4M in 3 of 4 folds). Today's rules hoarded stock and
  hit the 400-h wind-down limit.

The very low scroll sell factor prompted the demand cap.

**Run 2 (with the demand cap), profit/h on the test hours, fitted vs today:**

| Fold | Fit → test hours | Fitted | Today | Fitted: bought / sold units, shop / scrape h, wind-down h |
|---|---|---|---|---|
| 1 | 0–43 → 43–85 | 52k | 58k | 0 / 295, 126 / 0, 143 (degenerate: never buys; 43 fit hours too few) |
| 2 | 0–85 → 85–128 | 155k | 54k | 450 / 675, 54 / 75, 93 |
| 3 | 0–128 → 128–170 | 162k | 45k | 306 / 497, 42 / 84, 55 |
| 4 | 0–170 → 170–213 | 133k | 48k | 180 / 358, 43 / 86, 49 |

Today's rules hit the 400-h wind-down limit, or nearly, in most folds: they buy more than they can sell.

**Fitted rules, folds 2–4** (fold 1 left out):

| | fair 5k | 20k | 50k | 150k | 500k |
|---|---|---|---|---|---|
| Scroll sell s | 0.61–0.65 | 0.71–0.74 | 0.78–0.79 | 0.85–0.86 | 0.93–0.94 |
| NX sell s | 0.86–0.98 | 0.88–0.95 | 0.87–0.94 | 0.85–0.91 | 0.84–0.93 |
| Scroll buy b at M = 5M | 0.35 | 0.35–0.37 | 0.53–0.59 | 0.62–0.69 | 0.65–0.72 |
| NX buy b at M = 5M | 0.35 | 0.51–0.60 | 0.58–0.71 | 0.61–0.79 | 0.62–0.80 |

- **Effect of mesos:** mild. More mesos means slightly stricter b for cheap items (e.g. scroll b at 50k fair:
  0.59–0.70 at 1M, 0.47–0.49 at 10M).
- **Shops:** stock per shop X is 6.7–7.0M, so 0 shops under ~3.5M of stock and 1 shop from 3.5M to 10.5M. Shop hours
  are about 1/3 of account-hours, and the wind-down's 3 stores do the final selling (Section 9, point 15).
- **Stability:** the scroll sell factor is very stable across folds. NX sell is about 0.9. NX buy at high fair is the
  least stable.

## 9. Known weaknesses (attack these first)

1. **Deals = all sales.** A sale at price p means someone bought it, possibly a competitor faster than us; we assume
   we'd have got `n / n_h` of them. Sales at quantity-assumed rows understate units.
2. **Visibility** `min(1, n / n_h)` is linear and capped at what was observed. A 3-scraper setup can't see more than
   the historical crawlers did, which biases against more scrapers. The overlap variant is untested so far.
3. **Liquidation leak.** The rate curve is fitted on all hours, including the test fold.
4. **Exposure undercount.** Listings that sold before anyone saw them are in the numerator (sales) but not in the
   denominator (quote exposure). This inflates rates for cheap listings, the ones that sell fast.
5. **Our listings take the market's per-listing rate.** No competition effect beyond the demand cap. The cap is
   per-item average demand over the fit hours, not hour by hour.
6. **Constant location factor** 0.97, and **constant OPEN** (0.70) and **SETUP_H** (0.2). Swaps, top-18 trades,
   buy-order trips and 12-hour restarts are not modelled individually.
7. **Pooled cash.** In reality each account holds its own mesos and they are never traded; a buyer with no cash can't
   use a shop's cash except via swaps.
8. **Fractional expected units** instead of discrete buys and sales: no variance.
9. **The wind-down objective** assumes the hours saved are worth the average profit rate (a renewal argument). The
   wind-down freezes fair at the last hour and has no new deals.
10. **Synthetic start stock**, built from the deals today's rule would buy. The real inventory mix may differ.
11. **Functional forms:** b's form (beta − A·(M/2M)^gamma / fair), s linear in log fair, and the split by stock/X.
    Optimal rules may not have these shapes.
12. **Data length:** 8.9 days, one market regime; fold 1 fits on only 43 hours.
13. **Hourly granularity;** within an hour, selling happens before buying.
14. **Price drift / adverse selection** is only partly captured: deals are judged at fair 1 s before; sales use each
   hour's fair, so drift after the buy shows up only through the fair path.
15. **The split may lean on the wind-down:** the fitted rules keep few shops in the window and let the wind-down's
    3 stores do the final selling; with a longer window this would matter less.
16. **Fold 1 is degenerate** (it never buys): 43 fit hours are too few to fit 11 numbers.

## 10. How to reproduce

```
.venv-research/Scripts/python.exe research/optimize/bt_prep.py         # sales + fair grid -> bt_inputs.pkl
.venv-research/Scripts/python.exe research/optimize/bt_liq.py          # liquidation curve -> bt_liq.json
.venv-research/Scripts/python.exe research/optimize/bt_opt.py --fold 1 # ... 2, 3, 4 (parallel); --overlap 0.5; --cash 0.8
```

# Market-maker backtest: spec (v1, 2026-10-10)

Research only. Read-only on the frozen snapshot `central/research.db` (sqlite URI `?mode=ro`).
Python: `.venv/bin/python` (numpy, pandas, scipy). Code and outputs live in `research/backtest/`.
Always compare times as julian days (`julianday()` / floats), never ISO text.

- `T_END = 2461324.2639930556` (2026-10-10 18:20:09 UTC, the last scan of the snapshot).
- `T_START = T_END - 0.5`: the test window (last 12 h). Decisions (buys, listings) happen only inside it.
  Fair prices may use every piece of data known before the decision time, including data from before T_START.

Evidence behind each choice: `research/deepdive/findings.json` (six analyst lenses). Reusable code:
`research/deepdive/quotes/quote_book.py` (quote observations, `book_at`, `link_sales`, `displaced_sales`;
cached table `quote_events.pkl`), `research/deepdive/item_identity/{item_key,eligibility,load}.py`
(equipment stat-bucket key, rechargeables, running fat-finger flags), `research/deepdive/sales_evidence/`
(SOFS time bounds). Reuse them where they fit; re-check anything you reuse.

## 1. Data per item (the owner asked for this explicitly)

For every item key, a time history of:
- **sales**: t_known = julianday(seen_at), window [sold_after, seen_at], kind, price_each, quantity
  (+ quantity_assumed flag), channel, room;
- **quotes**: each observation of an unsold listing row at a usable scan: t, price_each, bundle_size,
  quantity, channel, room, quote_id (= session_id:position), lineage_id;
- **f(t)**: fair price and std at each decision time.

Save as `outputs/history_sales.csv.gz`, `outputs/history_quotes.csv.gz`, `outputs/history_fair.csv.gz`
(no seller names in any output).

## 2. Units, item key, eligibility

- price_each = price / bundle_size as a float (never SQLite integer division). Trading is in whole bundles.
- Item key: game item_id. Regular (non-NX) equipment with stats gets a stat bucket:
  `item_id|sign(main_delta)` (attack for weapons, magic attack for wands/staffs, total delta for shields,
  STR+DEX+INT+LUK+attack otherwise; see item_identity/item_key.py).
- Universe **"fungible" (main result)**: categories Etc, Use, Setup, Cash, and NX equipment (is_cash = 1).
  **"equip" (separate line)**: regular equipment by stat bucket. Excluded: rechargeable stars/bullets
  (item_id // 10000 in {207, 233}), Pet, equipment without stats or scrolled.
- A quote is tradable at t only if its key has >= K sales known before t (default K = 10; sensitivity K = 5).
  Never select items by what happens inside the test window.
- Drop sales 46676 and 46677 (double count from a misread seller name). Placeholder quotes
  (price per bundle >= 10,000,000) never enter any statistic and are never lifted.

## 3. Fair price f(key, t) -> (fair, sigma), log10 space, data known strictly before t

- Sales known at t: julianday(seen_at) < t. All kinds (sold, partial, sold_on_first_sight); one observation
  per sale (not quantity-weighted); minus running fat-finger flags (more than 10x off the running median of
  the key's earlier sales, computed without look-ahead).
- S = median log10(price_each) of the key's last 20 such sales.
- Q = 20th percentile of log10(price_each) over the as-of book at t: each shop's latest usable reading
  with scan time < t, not superseded by t (`valid_until > t`), at most 3 h old, unsold rows, the key only,
  minus quotes we lifted (their lineage). Use Q only when the book has >= 3 quotes.
- fair_log = 0.6 S + 0.4 Q (else S).
- sigma_log = std of log10 prices of all earlier sales of the key, trimmed to within 3x of their median
  (|x - median| <= log10(3)), floored at 0.03, times sqrt(1 + 1/n).
- Bands are multiplicative: `fair * 10**(k * sigma_log)`.
- Evidence: out of sample this blend beats the last-20 median (19.2% vs 20.1% median abs error) and the
  mean of all sales (27.3%); trimmed sd_log covers 72% at +-1 and 93% at +-2.

**Owner's literal variant (comparison only):** fair = arithmetic mean of all earlier sale price_each, std =
their standard deviation (mesos), buy at fair - a*std, ask = min(fair + b*std, market-wide lowest offer),
fills market-wide with no queue (rule A). Run it so the owner can see what the literal version gives.

## 4. Buying

- A quote can be bought only at the instant the scraper reads it: at a usable scan's scanned_at t inside the
  test window, an observation with `liftable = 1`, not a placeholder.
- Buy if price_each <= fair * 10**(-a * sigma_log) AND the planned ask (section 5, computed at t) after the
  3% fee is above the price: `0.97 * ask > price_each`.
- Buy every bundle of that row. Each quote lineage is bought at most once; afterwards it is removed from
  every later book (Q, channel minimum, queue ahead) and its later recorded sales are "displaced"
  (`quote_book.displaced_sales`): removed from the fill tape, never anyone's demand for our units.
- No capital or inventory cap in the base case (it measures potential); report the most capital tied up per
  item at once. Sensitivity: an inventory cap of 100,000 mesos at cost per key.
- "Snipes": buys at price_each < 0.25 * fair. Real (verified readings) but lottery-like; P&L is reported with
  and without them.

## 5. Selling

- Units bought in channel c are resold in channel c (where the trader already is; no hindsight choice of a
  home channel). Listed at t_list = t_buy + 30 min (listing delay).
- Ask = max(floor, min(fair * 10**(b * sigma_log), channel_min - 1)), where channel_min = the lowest
  price_each among other sellers' quotes of the key in channel c in the as-of book at that time (minus our
  lifted lineages; ignore it if the channel book is empty), and floor = price_each paid / 0.97 + 1 meso
  (never sell at a loss after the fee). Asks are per item; round up to whole mesos per bundle of 1.
- Repricing: every 120 min after t_list the ask is recomputed with the then-current f, sigma and channel book
  (still never below the floor).
- Fee: 3% of proceeds (shown in every shop window of this game). Sensitivity 0% and 5%.

## 6. Fill model (default C2_chan: channel price-time queue)

- Tape: sold and partial sales (exact quantities) of the key in channel c by other sellers, minus displaced
  sales. A sale belongs to the listing epoch containing its window midpoint (sold_after + seen_at) / 2;
  it can fill us only if midpoint >= t_list and its price_each >= our ask in that epoch.
- Queue ahead: at each epoch start (listing or reprice), Q_ahead = items of other sellers' quotes of the key
  in channel c at price_each <= our ask in the as-of book (minus lifted lineages). Tape sales that
  qualify go first to Q_ahead, then to us. Each tape sale's quantity is used once across all our lots of
  that key/channel (FIFO across our lots). Credit proceeds at the sale's seen_at.
- Evidence: on 34,868 real listing intervals, C2_chan predicted 0.91x the items actually sold for
  cheapest-in-channel listings; market-wide with no queue (rule A) predicted 3-4.5x (upper bound only).

Sensitivity variants of the fill model: A_any (any channel, no queue), C2_any (market-wide queue),
C2_chan x 0.5 (half of each qualifying fill), certain timing (sold_after >= epoch start instead of the
midpoint), and C2_chan plus bounded sold_on_first_sight sales (window <= 3 h, quantity as recorded).

## 7. End of window and P&L

- realized = sum over sold units of (0.97 * ask - price paid).
- Inventory left at T_END: report units, cost, and a conservative mark = 0.97 * fair(T_END) * 10**(-sigma_log)
  per unit (a quick sale one sigma below fair, after the fee).
- net = realized + (conservative mark - cost) of what is left. Report realized, net and leftover cost.
- Per item also: buys, units bought, units sold, sell-through, P&L without its largest single trade,
  P&L without snipes, number of distinct tape sales that filled us, most capital at once.

## 8. Runs and outputs

- Default parameters: a = 1.0, b = 0.5, K = 10, fee 3%, delay 30 min, reprice 120 min, fill C2_chan.
  These are fixed before looking at results. Also a grid a in {0.5, 1, 1.5, 2} x b in {0, 0.5, 1, 1.5}
  (default fill rule), the fill variants, fee 0/5%, K = 5, the inventory cap, a buy cut-off 3 h before
  T_END, and a start 6 h into the window (when every room had been seen once).
- Outputs in `research/backtest/outputs/`: `items_default.csv` (one row per key, every column of section 7
  plus name, category, universe), `trades_default.csv` (every buy and every fill), `grid.csv` and
  `variants.csv` (totals per run: fungible and equip separately; realized, net, buys, items traded),
  the history files of section 1, and `run_log.txt`.
- Known limits to state in the report: one shop per channel is implied (no 12-slot store limit per
  character); observed sales undercount true demand (relists clear sold rows); half the rooms were first
  seen up to 6 h into the window; fills are known only to within one revisit (~2.6 h).

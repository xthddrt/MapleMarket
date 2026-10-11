# Market-maker backtest: spec v2 changes (owner decisions, 2026-10-10)

Everything in SPEC.md stands except what this file changes.

## Owner decisions
1. "Selling is not based on channel or room. There is a higher likelihood in lower channels and lower
   rooms that you will have it seen, but just assume players can check all channels and rooms."
2. A buyer can act the moment the scraper sees a quote (lift at scan time: unchanged).
3. Equipment is in scope (fair price by stat bucket now; enhancement-based value comes later).
4. Fair price and std must be smooth and stable: they should not jump as single quotes or sales change.
   Quote and sale time series may both be used. ("Fair is fair, and fair is stable more than not.")

## Changes
- **Section 2 (universe):** regular equipment (stat-bucket keys) joins the main result. Results are still
  broken down by category (Etc, Use, Setup, Cash/NX, Equip), but the headline total includes equipment.
- **Section 3 (fair price):** replaced by `research/fairprice/fair_v2.py` (`FairModel.predict(key, t)`),
  chosen by the smooth-fair-price study (`research/fairprice/FAIR_V2.md`). The SPEC.md blend becomes a
  comparison variant ("v1 fair"), alongside the owner's literal mean/std variant.
- **Section 5 (selling):** resale location doesn't matter. `channel_min` becomes `market_min`: the lowest
  price_each among other sellers' quotes of the key in the market-wide as-of book (minus our lifted
  lineages, placeholders excluded). Ask = max(floor, min(fair * 10**(b * sigma), market_min - 1)).
- **Section 6 (fills):** default fill rule becomes **C2_any**, a market-wide price-time queue. Tape = sold and
  partial sales of the key in any channel/room; queue ahead = items of other sellers' quotes in the
  market-wide as-of book at price_each <= our ask. This is the consistent reading of "players can check all
  channels": a buyer who paid p >= our ask would have bought from the cheapest offers first, ours included.
  Variants: A_any (market-wide, no queue: upper bound), C2_any x 0.5, certain timing, + bounded
  sold_on_first_sight. C2_chan stays as a sensitivity run only (what the data says buyers really do).
- **Section 8:** default run = fair_v2, C2_any, equipment included. The grid and variants are as before, plus
  fair variants (v1 blend, owner literal).

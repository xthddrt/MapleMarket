# Owner decisions for the 3-account trader (2026-10-10, final for this round)

1. **Fully automated**: the accounts buy, open and price the shop, and hand items over on their own. The owner
   runs the game server (a private server they own); this is an automation research project, so no third-party
   terms-of-service constraint applies.
2. **Movement**: only the shop-hosting account may walk inside a Free Market room (to reach its store spot).
   Scraping/buying keeps the "never move the character inside a Free Market room" rule.
3. **Hardware**: one account (one game client) per machine: two Windows desktops (desk1, desk2) and one Mac. All
   game-control code must run on macOS as well as Windows (screen capture, window lookup, input, scaling), so the
   scraper's Windows-only parts need a platform layer.
4. **Cash flow**: not a constraint. When a scraper runs out of mesos it collects all items from the other two
   accounts (including the shop host) and becomes the shop host; the old host (holding sale mesos) goes scraping.
   Mesos are never traded between accounts (each meso trade loses 3%). Only ROI matters.
5. **Pricing (the owner is happy with it; do not change without asking)**:
   - fair price and sigma: `research/fairprice/fair_v3.py` (sale-surprise clip c = 1.25 sigma, chosen by
     next-sale accuracy over 0.75 / 1 / 1.25 / 1.5 / 2 / 3 / none);
   - **buy** any offer at or below **fair x 10^(-1.0 x sigma)** (b = 1.0 for stackables, NX pieces and equipment)
     **and at least 25% below fair** (2026-10-11; briefly 20%: the buy limit is the lower of the two; `strategy.MIN_EDGE`);
   - **sell** at **fair** (never below cost / 0.97), repriced to the current fair about **every hour** as fair moves
     (2026-10-11: "i would realistically have a 1 hour period or so of adjusting it"; was every 2 h);
   - stock limit (2026-10-11): no mesos cap; of any item, stacks and pieces alike, at most **max(1, 10%** of the
     item's average units sold per 12 h**)** held (`research/optimize/cap_test_volume.py`: no cap / 10% / 20%, with
     and without the floor of 1; was 1 of a piece and 10% for a stack). The live buyer counts what it bought in the
     last 12 h until the store's stock is tracked;
   - items: the Scalp list (ranked by NET per store slot-hour);
   - no item is bought before **10 of its sales** are known (2026-10-11; the backtest's K, now in the live buyer too);
   - equipment pieces (2026-10-11): also **>= 50% ROI before fees** (price <= copy fair / 1.5), on top of the rest;
     stackables and NX pieces as before (`strategy.MIN_ROI_KIND`);
   - live buy filter (2026-10-11): an offer is bought only if its item's NET over the last 24 h (the backtest, hourly,
     `research/optimize/export_item_stats.py`, in the feed) + this trade's expected gain >= **30,000** and this trade's
     ROI >= **25%** (`strategy.BUY_FILTER_NET` / `BUY_FILTER_ROI`);
   - score (2026-10-11): **NET** = what sold (after the fee) minus its cost + (conservative mark - cost) for units
     still held, gains included ("net is the most important metric ... it will sell more often than not at fair");
     the pass rule, the ranking and the store use it, and the Scalp and Backtest tabs sort by it. Was J (unsold
     stock counted only against an item).
   The constants live in one place: `research/optimize/strategy.py`.
6. **Missing UI steps**: the owner will provide screenshots of how each missing function works in the game
   (buy dialog, store opening, trade window, ...); build those steps from the screenshots.
7. **Store**: 18 slots (Pink / Fall Store Permit; Regular is 12); a stack takes one slot.

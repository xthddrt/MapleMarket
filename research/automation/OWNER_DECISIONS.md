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
   - **buy** any offer at or below **fair x 10^(-1.0 x sigma)** (b = 1.0 for stackables, NX pieces and equipment);
   - **sell** at **fair** (never below cost / 0.97), repriced every 2 h as fair moves;
   - no limits (2026-10-11, owner: "no cap on how many we can buy"): no mesos cap and no units cap; every offer at
     or below the buy limit is bought whole, stacks and pieces alike (was: at most 1 of the same piece, and a stack up
     to 10% of the item's average units sold per 12 h);
   - items: the Scalp list (ranked by realized profit per store slot-hour).
   The constants live in one place: `research/optimize/strategy.py`.
6. **Missing UI steps**: the owner will provide screenshots of how each missing function works in the game
   (buy dialog, store opening, trade window, ...); build those steps from the screenshots.
7. **Store**: 18 slots (Pink / Fall Store Permit; Regular is 12); a stack takes one slot.

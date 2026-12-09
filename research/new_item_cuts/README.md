# New-item cuts (2026-12-09)

The buy trigger decides a new item by its fair less a cut that fades with the hours since the item's first sale
(`buy_rule.NEW_CUTS`, `buy_rule.trigger_fair`; equipment in `buyer.on_page`). Owner, 2026-12-09: "can you refit to
real data better, it doesnt have to end in just 3 days the cuts ... 5days if needed", "ok lets implement median fits
for all items", then "no i want a nice fit for all, for equipments too so it can increment by the hour".

**Data.** Items first sold in the first 38 h of the Tuesday launches of 11-18, 11-25 and 12-02 (`all.py`), kept only
if the server never saw them listed or sold before the launch (`server_check.py` on central.db, `status.json`):
150 NX crate pieces, 46 equipment, 19 scrolls, 5 Use, 11 Etc. Each sale's fair and the fair a day later come from the
server's Fair tab history (`fair_web/hist/*.jsonl`) and feed (`feed_web/items.json`), fetched 12-09 ~10:45 CST into
this folder; the NX crates' pieces in `nx_boxes.json`, the launch check in `status.json` (data: not committed).

**Fit** (`fit2.py`; equipment `equip3.py`, the eased scrolls and Etc `ease.py`). For each item, the median of (fair a day later / fair at the sale - 1) in each step of hours since
its first sale (0-2, 2-4, 4-8, 8-12, 12-18, 18-24, 24-36, 36-48, 48-72, 72-96, 96-120, 120-168 h); for each group the
median item per step. Every group: `a x 0.5^(h/h1) + b x 0.5^(h/h2) x (1 - (h/120)^k)`, 0 from 120 h, nearest
those medians (weighted by items); the slow part of equipment, scrolls and Etc eases to 0 by 5 days (k), so no cut
steps: worked out at each check, after the first 6 h it moves under 3 points an hour.

| Group | Cut | Off at 0 / 6 / 12 / 24 / 48 / 96 h | Miss on the medians (old NX cut -> fit) |
|---|---|---|---|
| NX | 20% halving every 2 h + 16% halving every 16 h | 36 / 15 / 10 / 6 / 2 / 0% | 11.8 -> 0.5 points |
| Scroll | 56% / 3 h + 13% x (1 - (h/120)^2) | 69 / 27 / 16 / 13 / 11 / 5% | 7.5 -> 3.7 |
| Use | 3% / 12 h + 22% / 16 h | 25 / 19 / 15 / 9 / 3 / 0% | 10.8 -> 2.6 |
| Etc | 17% / 5 h + 10% / 120 h x (1 - (h/120)^2) | 27 / 17 / 12 / 9 / 6 / 2% | 10.5 -> 1.9 |
| Equipment | 51% / 1.75 h + 11% x (1 - (h/120)^8) | 62 / 16 / 11 / 11 / 11 / 9% | 11.0 -> 4.5 |

Replay (each item's first 7 days, sales as offers, bought at the kind's S-curve on the cut fair from the 11th sale,
sold a day later at that fair less 3%): NX +114.1M against +105.4M with the old 50%/12 h cut; equipment +24.1M with 27
losing buys against +25.7M and 69 with no cut (in steps, each step's median: +24.0M, 26; not taken: "increment by
the hour"); scrolls +4.6M (the old cut +4.8M); Use +5.4M; Etc -0.2M (all its
losses one item, Rotten Mushmom Cap). Looked at and not taken: the line with no losing buy, and the smooth line with
the best score (gains - losses - unsold - 500 a buy).

Limits: in-sample (fit and replay on the same three launches); the equipment replay waited for 10 sales of the item,
not the live rule's 2 identical copies; "new" live is an item first sold after the data's first 3 days
(`buy_rule.first_seen_new`), launch or not.

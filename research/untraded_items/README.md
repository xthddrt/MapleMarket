# Every item we don't buy: is there a trade we're missing? (2026-12-05)

The owner's question: "figure out if there are any items that are tradable which i am not that i should be ... in the
last 7 days ... in all the items that we do not currently trade, all the sales or quotes we saw, what were the ones
with the largest expect profit if we bought it ... group it by total expected profit with the condition it is 20%
discount at a minimum vs fair at time of sale and atleast 15k of profit for the entire slot." Then: "i wanted you to
check all items we currently don't trade. so mystery pallates equipments etc. everything i want to see everything."

Window: 2026-11-28 15:21 to 2026-12-05 15:21 CST. Every item the server's Fair tab prices: 1,838
(918 equipment, 580 on the buy list, the rest not bought by item).

## Answer

Everything we don't buy adds up to 87.3M of expected profit over the 7 days by the owner's test. What the
rules already buy, by the same test, is 469.6M. Only 41.5M of the 87.3M was ever
seen on offer by a scraper before it sold; the rest sold before any scraper saw it, so no order could have gone for it.

Three places hold nearly all of it:

1. **Time-limited items (52.1M)**, which we never buy (OWNER_DECISIONS 34). Almost all
   of it is three items. Black Friday Mystery Fashion Crate (24.6M) was a one-week event whose price rose from 110k to
   200k. Item Megaphone (19.3M) and Safety Charm (3.5M) sell about 25% cheaper per unit in packs of 10 or more than as
   singles, and the fair follows the singles. Mystery Palette Exchange Coupon: 1.4M.
2. **Equipment copies under the 60k floor (22.4M)**. Liquid
   mid-value equipment the rules skip because a copy's fair is under 60,000 (equip_feed.MIN_FAIR; owner, 2026-11-28:
   under it a trip made about 32k and the copy took about 13 h to sell). Pansy Earrings (6.1M; 2,297 sales in the week
   at about 55k) and Blue Sauna Robe (3.1M) lead. Only 1.8M of it was seen on
   offer first.
3. **Etc, Use and Setup items not on the list (10.6M)**. One-off
   pricing mistakes (Black Crystal Ore at 333 for a fair of 3,020; potions at 1 to 30 mesos) that sold before a scraper
   saw them. No item passes 1.1M.

The NX items untradable after a trade (Selective 5-slot Coupon, SP Reset Scroll: 1.4M) can't
be sold on at all, and the thin equipment the rules exclude adds 0.7M.

**Untradable after a trade (owner's follow-up, 2026-12-05: "remove all items that are untradable after trade").** The
game's tooltip says "Untradable after transaction" on Item Megaphone, Safety Charm, Super Megaphone, Mystery Fashion
Crate, Mystery Hair Coupon, the Signature coupons, Water of Life, Selective 5-slot Coupon, SP Reset Scroll and the Auto
Move Skills (nx_trade.py's labels; the Fair tab's tag "untradable after a trade"): bought once, they can't be sold on, so
none of them is a trade, and the packs-against-singles idea above doesn't work. 28.7M of the total is in these items.
Black Friday Mystery Fashion Crate hasn't been read yet; its sibling Mystery Fashion Crate is untradable after a trade.
`work/top100_tradable.md`: the top 100 without them.

## By reason

| Why it isn't bought | Items with a counted slot | Slots | Sold | Offers not seen sold | **Total** | Resellable in a week | Seen on offer by a scraper |
|---|---|---|---|---|---|---|---|
| time-limited item | 16 | 248 | 20.4M | 31.7M | **52.1M** | 35.8M | 37.5M |
| equipment: copy under the 60k floor | 115 | 888 | 22.4M | 0.0M | **22.4M** | 22.4M | 1.8M |
| not on the list (Etc) | 26 | 114 | 4.8M | 0.3M | **5.0M** | 5.0M | 0.4M |
| not on the list (Use) | 24 | 113 | 3.7M | 0.3M | **4.0M** | 3.8M | 0.5M |
| not on the list (Setup) | 23 | 45 | 0.7M | 0.9M | **1.6M** | 0.6M | 0.9M |
| NX, can't be traded on | 4 | 40 | 0.9M | 0.4M | **1.4M** | 1.4M | 0.4M |
| equipment: thin item (excluded) | 10 | 22 | 0.7M | 0.0M | **0.7M** | 0.6M | 0.0M |
| under the 10k floor (scroll, Etc) | 4 | 6 | 0.1M | 0.0M | **0.1M** | 0.1M | 0.0M |
| **Everything we don't buy** | 222 | 1476 | 53.7M | 33.5M | **87.3M** | 69.7M | 41.5M |
| *Yardstick: what the rules do buy* | 493 | 4869 | 439.1M | 30.5M | *469.6M* | 469.6M | 68.6M |

Not judged: 8,977 sales of equipment copies the equipment model can't price (under 3 identical sales), 2,561.0M mesos of trade, 559 items. A copy with no price can't be called cheap or dear.

## The 40 biggest items we don't buy

| # | Item | Why it isn't bought | Fair now | **Total** | Resellable | Seen on offer | Sold slots (seen first) | Offers | Median discount |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Black Friday Mystery Fashion Crate | time-limited item | 199,686 | **24,551,159** | 24,551,159 | 18,535,906 | 14 (4) | 34 | 25% |
| 2 | Item Megaphone | time-limited item | 56,970 | **19,339,882** | 4,198,520 | 15,301,541 | 31 (13) | 87 | 23% |
| 3 | Pansy Earrings | equipment: copy under the 60k floor | 58,802 | **6,064,713** | 6,064,713 | 393,828 | 224 (13) | 0 | 61% |
| 4 | Safety Charm | time-limited item | 36,657 | **3,493,213** | 2,374,175 | 2,586,072 | 8 (2) | 25 | 25% |
| 5 | Blue Sauna Robe | equipment: copy under the 60k floor | 84,239 | **3,109,279** | 3,109,279 | 57,274 | 104 (3) | 0 | 62% |
| 6 | Mystery Palette Exchange Coupon | time-limited item | 370,152 | **1,427,992** | 1,427,992 | 66,739 | 9 (0) | 1 | 26% |
| 7 | Mystery Fashion Crate | time-limited item | 106,926 | **1,154,703** | 1,154,703 | 178,577 | 2 (0) | 1 | 23% |
| 8 | Brown Guiltian | equipment: copy under the 60k floor | 47,088 | **1,119,117** | 1,119,117 | 36,239 | 41 (2) | 0 | 54% |
| 9 | Black Crystal Ore | not on the list (Etc) | 3,307 | **1,102,989** | 1,102,989 | 125,614 | 9 (0) | 1 | 86% |
| 10 | Dark Shadow | equipment: copy under the 60k floor | 51,250 | **1,082,548** | 1,082,548 | 144,195 | 46 (6) | 0 | 50% |
| 11 | Selective 5-slot Coupon | NX, can't be traded on | 154,564 | **1,060,556** | 1,060,556 | 415,355 | 15 (0) | 20 | 22% |
| 12 | Mystery Hair Coupon | time-limited item | 191,331 | **804,627** | 804,627 | 259,009 | 10 (0) | 6 | 25% |
| 13 | Piece of Ice | not on the list (Etc) | 49,450 | **778,885** | 778,885 | 0 | 5 (0) | 0 | 33% |
| 14 | Dark Cleave | equipment: copy under the 60k floor | 47,545 | **754,292** | 754,292 | 34,062 | 39 (2) | 0 | 50% |
| 15 | Black Sack: Mano | not on the list (Use) | 198,198 | **627,803** | 627,803 | 0 | 9 (0) | 0 | 37% |
| 16 | Meba | equipment: copy under the 60k floor | 7,897 | **584,003** | 584,003 | 67,491 | 19 (2) | 0 | 71% |
| 17 | Super Megaphone | time-limited item | 60,461 | **579,036** | 579,036 | 435,142 | 2 (1) | 2 | 23% |
| 18 | Blue Calas | equipment: copy under the 60k floor | 55,909 | **575,621** | 575,621 | 16,551 | 23 (1) | 0 | 48% |
| 19 | Black Sack: Stumpy | not on the list (Use) | 157,172 | **558,311** | 558,311 | 49,379 | 10 (1) | 0 | 33% |
| 20 | Arwen's Glass Shoe | not on the list (Etc) | 73,939 | **503,978** | 503,978 | 58,968 | 7 (0) | 1 | 57% |
| 21 | White Potion | not on the list (Use) | 309 | **479,525** | 479,525 | 0 | 16 (0) | 0 | 67% |
| 22 | Iron Ore | not on the list (Etc) | 236 | **463,300** | 463,300 | 0 | 20 (0) | 0 | 68% |
| 23 | Emerald Earrings | equipment: copy under the 60k floor | 9,433 | **453,739** | 453,739 | 52,430 | 18 (2) | 0 | 67% |
| 24 | Turkey Egg | not on the list (Use) | 1,927 | **439,727** | 439,727 | 99,276 | 19 (4) | 0 | 42% |
| 25 | Stolen Fence | equipment: copy under the 60k floor | 3,791 | **323,901** | 323,901 | 16,564 | 13 (1) | 0 | 80% |
| 26 | Blue Starlight | equipment: copy under the 60k floor | 17,116 | **313,222** | 313,222 | 44,707 | 15 (2) | 0 | 52% |
| 27 | White Napoleon | equipment: copy under the 60k floor | 38,212 | **289,392** | 289,392 | 0 | 13 (0) | 0 | 52% |
| 28 | Orange Potion | not on the list (Use) | 138 | **278,018** | 278,018 | 0 | 7 (0) | 0 | 90% |
| 29 | Umber Shouldermail Pants | equipment: copy under the 60k floor | 14,282 | **275,040** | 275,040 | 0 | 10 (0) | 0 | 65% |
| 30 | Blue Potion | not on the list (Use) | 209 | **271,615** | 271,615 | 32,376 | 11 (1) | 0 | 45% |
| 31 | Marine Shadow | equipment: copy under the 60k floor | 9,465 | **261,880** | 261,880 | 0 | 8 (0) | 0 | 68% |
| 32 | Adamantium Knuckle | equipment: copy under the 60k floor | 11,868 | **244,103** | 244,103 | 62,093 | 10 (3) | 0 | 62% |
| 33 | SP Reset Scroll | NX, can't be traded on | 239,910 | **241,130** | 241,130 | 0 | 2 (0) | 0 | 57% |
| 34 | Wizard Wand | equipment: copy under the 60k floor | 10,557 | **240,720** | 240,720 | 32,477 | 10 (1) | 0 | 62% |
| 35 | Work Gloves | equipment: copy under the 60k floor | 1,892 | **236,003** | 236,003 | 19,690 | 11 (1) | 0 | 64% |
| 36 | Dark Shadow Pants | equipment: copy under the 60k floor | 66,968 | **235,717** | 235,717 | 0 | 9 (0) | 0 | 45% |
| 37 | Squishy Shoes | equipment: copy under the 60k floor | 27,898 | **234,694** | 234,694 | 66,460 | 12 (4) | 0 | 63% |
| 38 | Mushmom Balloon | not on the list (Setup) | 93,490 | **234,675** | 234,675 | 0 | 1 (0) | 0 | 88% |
| 39 | Garnier | equipment: thin item (excluded) | 4,746 | **233,633** | 233,633 | 0 | 6 (0) | 0 | 89% |
| 40 | Leather | not on the list (Etc) | 78 | **230,393** | 230,393 | 37,952 | 8 (1) | 0 | 46% |

The whole list, every item we don't buy (1,210 rows, with the ones where nothing met the test at 0): `work/everything.csv`.

## Left out: the fair of the time was broken

| Item | Slots | Profit as first counted | Fair now |
|---|---|---|---|
| Arrows for Bows | 84 | 509,705,700 | 4,611 |
| Mushroom Spore | 46 | 378,839,415 | 47 |
| Wooden Scrub Brush | 7 | 1,108,296 | 52,500 |
| Black Snowboard Helmet | 9 | 612,698 | 77,212 |
| Brown Skullcap | 4 | 496,441 | 280 |
| Megaphone | 3 | 489,627 | 9,259 |
| Leaf Garland | 7 | 296,547 | 7,875 |
| Dark Brown Stealer | 1 | 214,390 | 11,602 |

Arrows for Bows is priced by the arrow in most shops and by the stack in others, and its fair line jumps between the two.
Mushroom Spore's line went to 138,316 for a day after one bait sale (its fair is 47 before and after).

## Method

`untraded.py fetch` and `untraded.py report` (this folder; the working files are in `work/`, not in git).

- **Items**: every item the Fair tab prices (`/api/fair/items`), each with its reason it isn't bought (report.py's
  docstring): not on the buy list (`trade_items.buy_ids`), time-limited, NX untradable after a trade (`nx_trade.py`'s
  labels), under a minimum fair (10,000 a stackable, 40,000 an NX piece or star set, 60,000 an equipment copy), or
  equipment the rules exclude (`equip_excluded.json`). What does pass every rule is the yardstick.
- **Sales**: the server's Fair tab series of each item (`/api/fair/item`), so every scraper's sales. A sale's fair is
  the model's fair when it was seen. An equipment copy's fair is the item's fair times the copy's factor (the
  equipment model's: same stats, same slots left). A copy the model doesn't price isn't judged.
- **Slot**: one listing. A listing sold in parts is one slot (same channel, room, price each and bundle, looks under
  24 h apart). An equipment copy is a slot of its own.
- **Offers not seen sold**: from this PC's two scrapers' own scans only (the server serves sales, not quotes), valued at
  the fair line at their first sighting. What the server later saw sold of them is counted as sold. Equipment offers
  aren't valued (the scans don't carry a copy's factor).
- **Expected profit**: `buy_rule.list_profit`, the number a buy order carries: our store's list price (0.975 x fair,
  rounded down) less the 3% fee, less the price.
- **Counted**: slots at least 20% under the fair of the time with 15,000 or more for the whole slot.
- **Left out**: a slot whose item fair of the time is over 3x off the item's own 7-day price, and offers of an item with
  no sale in the window.
- **Resellable in a week**: the total, cut down when the cheap units are more than the units the market bought at 90%
  of fair or more in the 7 days.
- **Seen on offer by a scraper**: sold slots a scraper saw on offer before they sold, plus the offers not seen sold.
  Only these could have had a buy order.

## Limits

- Offers come from two of the fleet's scrapers; sales are complete.
- The equipment model prices a copy only from 3+ identical sales: 8,977 sales of unpriced copies aren't judged.
- One week, which included the Black Friday event.

## Run it again

    MM_CONFIG=~/MapleMarket-9/config.local.json .venv/bin/python research/untraded_items/untraded.py fetch ~/MapleMarket-5/market.db
    MM_CONFIG=~/MapleMarket-9/config.local.json .venv/bin/python research/untraded_items/untraded.py fetch ~/MapleMarket-5/market.db traded
    MM_CONFIG=~/MapleMarket-9/config.local.json .venv/bin/python research/untraded_items/untraded.py fetch ~/MapleMarket-5/market.db equipment
    .venv/bin/python research/untraded_items/untraded.py report

The fetches ask the server for one item at a time, spaced out (about 25 minutes for all 1,838). The report writes
`work/results.json`, `work/results.csv` and `work/everything.csv`.

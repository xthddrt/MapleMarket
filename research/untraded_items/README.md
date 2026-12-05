# Items we don't trade: is there a trade we're missing? (2026-12-05)

The owner's question: "figure out if there are any items that are tradable which i am not that i should be ... in the
last 7 days ... in all the items that we do not currently trade, all the sales or quotes we saw, what were the ones
with the largest expect profit if we bought it ... group it by total expected profit with the condition it is 20%
discount at a minimum vs fair at time of sale and atleast 15k of profit for the entire slot."

## Answer

No untraded item is a real opportunity next to what we already trade.

- The ordinary untraded items (Etc, Use, Setup: 285 priced items) add up to 10.6M of expected profit over the 7 days by
  the owner's test. The same test on the items we already trade gives 240.1M. That is 4%.
- Only 1.8M of that 10.6M was ever seen on offer by a scraper. The rest was first seen already sold, so no buy order
  could have gone for it.
- No single untraded item passes 1.1M a week. The top five: Black Crystal Ore 1.10M, Piece of Ice 0.78M, Black Sack:
  Mano 0.63M, Black Sack: Stumpy 0.56M, Arwen's Glass Shoe 0.50M.
- The one large number is in the time-limited NX items, which we never buy on purpose (OWNER_DECISIONS 34): 52.1M. It is
  not mispricing. Item Megaphone and Safety Charm sell about 25% cheaper per unit in packs of 10 or more than as
  singles, and the fair line follows the singles. Black Friday Mystery Fashion Crate was a one-week event whose price
  rose from 110k to 200k.

## Method

`untraded.py fetch` and `untraded.py report` (this folder; the working files are in `work/`, not in git).

- **Untraded**: an item the Fair tab prices (`/api/fair/items`: every item with sales) that is not on the buy list
  (`trade_items.buy_ids`: stat scrolls, NX, stars and bullets, the 7 Etc items) and is not equipment (bought by its own
  rule, `equip_feed.py`). The time-limited NX items and pets are kept apart.
- **Sales**: the server's Fair tab series of each item (`/api/fair/item`), so every scraper's sales. A sale's fair is
  the model's fair when the sale was seen ("fair then").
- **Slot**: one listing. A listing sold in parts is one slot (same channel, room, price each and bundle, looks under
  24 h apart).
- **Offers not seen sold** (quotes): from this PC's two scrapers' own scans only (the server serves sales, not quotes),
  valued at the fair line at their first sighting. What the server later saw sold of them is counted as sold. A sample
  of the market's quotes, not all of them.
- **Expected profit**: `buy_rule.list_profit`, the number a buy order carries: our store's list price (0.975 x fair,
  rounded down) less the 3% fee, less the price.
- **Counted**: slots at least 20% under the fair of the time with 15,000 or more for the whole slot.
- **Left out**: a slot whose fair of the time is over 3x off the item's own 7-day price (the median price each of its
  sales, by units), and offers of an item with no sale in the window. The fair line was broken then, or nothing shows
  the item sells at it (table at the end).
- **Resellable in a week**: the total, cut down when the cheap units are more than the units the market bought at 90%
  of fair or more in the 7 days.
- **Seen on offer by a scraper**: the sold slots a scraper saw on offer before they sold, plus the offers not seen sold.
  Only these could have had a buy order.
- **Yardstick**: the same test on the 596 items we trade. It includes what we bought ourselves.

## Results

Window: 2026-11-28 15:21 to 2026-12-05 15:21 CST. Items checked: 596 traded, 39 time-limited NX, 75 Use, 80 Setup, 130 Etc.

| Group | Items with a counted slot | Slots | Sold | Offers not seen sold | Total | Resellable in a week | Seen on offer by a scraper |
|---|---|---|---|---|---|---|---|
| Untraded Etc | 26 | 114 | 4.8M | 0.3M | 5.0M | 5.0M | 0.4M |
| Untraded Use | 24 | 113 | 3.7M | 0.3M | 4.0M | 3.8M | 0.5M |
| Untraded Setup | 23 | 45 | 0.7M | 0.9M | 1.6M | 0.6M | 0.9M |
| Time-limited NX (never bought) | 16 | 248 | 20.4M | 31.7M | 52.1M | 35.8M | 37.5M |
| Traded (the yardstick) | 371 | 2588 | 209.1M | 30.9M | 240.1M | 240.1M | 37.3M |
| **Untraded Etc + Use + Setup** | 73 | 272 | 9.2M | 1.4M | **10.6M** | 9.4M | 1.8M |

### Untraded Etc, Use and Setup items, by total expected profit (top 25)

| Item | Group | Fair now | Total | Resellable | Seen on offer | Sold slots (seen first) | Offers | Median discount | Units sold, 7 d |
|---|---|---|---|---|---|---|---|---|---|
| Black Crystal Ore | Etc | 3,307 | 1,102,989 | 1,102,989 | 125,614 | 9 (0) | 1 | 86% | 41,830 |
| Piece of Ice | Etc | 49,450 | 778,885 | 778,885 | 0 | 5 (0) | 0 | 33% | 1,017 |
| Black Sack: Mano | Use | 198,198 | 627,803 | 627,803 | 0 | 9 (0) | 0 | 37% | 196 |
| Black Sack: Stumpy | Use | 157,172 | 558,311 | 558,311 | 49,379 | 10 (1) | 0 | 33% | 244 |
| Arwen's Glass Shoe | Etc | 73,939 | 503,978 | 503,978 | 58,968 | 7 (0) | 1 | 57% | 1,969 |
| White Potion | Use | 309 | 479,525 | 479,525 | 0 | 16 (0) | 0 | 67% | 1,098,674 |
| Iron Ore | Etc | 236 | 463,300 | 463,300 | 0 | 20 (0) | 0 | 68% | 360,190 |
| Turkey Egg | Use | 1,927 | 439,727 | 439,727 | 99,276 | 19 (4) | 0 | 42% | 26,405 |
| Orange Potion | Use | 138 | 278,018 | 278,018 | 0 | 7 (0) | 0 | 90% | 1,729,239 |
| Blue Potion | Use | 209 | 271,615 | 271,615 | 32,376 | 11 (1) | 0 | 45% | 812,702 |
| Mushmom Balloon | Setup | 93,490 | 234,675 | 234,675 | 0 | 1 (0) | 0 | 88% | 7 |
| Leather | Etc | 78 | 230,393 | 230,393 | 37,952 | 8 (1) | 0 | 46% | 498,544 |
| Diamond | Etc | 1,478 | 229,590 | 229,590 | 18,020 | 3 (0) | 1 | 93% | 7,858 |
| Metal Ceiling Light | Setup | 52,532 | 216,706 | 0 | 216,706 | 0 (0) | 6 | 76% | 1 |
| Fairy Wing | Etc | 47,512 | 212,173 | 212,173 | 0 | 6 (0) | 0 | 59% | 720 |
| Dragon Skin | Etc | 229 | 206,571 | 206,571 | 0 | 5 (0) | 0 | 87% | 105,841 |
| Fragment of Magic | Etc | 148 | 192,141 | 192,141 | 0 | 7 (0) | 0 | 61% | 392,572 |
| Painting of Zombie Mushmom | Setup | 113,019 | 182,697 | 52,199 | 146,898 | 1 (0) | 3 | 26% | 4 |
| Nyroth’s Mystery Deco Box | Use | 8,219 | 177,337 | 7,627 | 177,337 | 0 (0) | 4 | 24% | 16 |
| Glowspore Pendant Lights | Setup | 60,191 | 153,987 | 0 | 153,987 | 0 (0) | 6 | 31% | 2 |
| Processed Leather | Etc | 482 | 148,619 | 148,619 | 17,693 | 5 (0) | 1 | 78% | 29,045 |
| Power Elixir | Use | 2,418 | 146,186 | 146,186 | 0 | 7 (0) | 0 | 60% | 4,584 |
| Pure Water | Use | 880 | 136,210 | 136,210 | 0 | 4 (0) | 0 | 89% | 81,702 |
| Cherry Bookshelf | Setup | 2,099 | 133,005 | 11,823 | 0 | 2 (0) | 0 | 52% | 151 |
| Fairy Crystal Ball | Setup | 31,499 | 132,870 | 0 | 82,942 | 1 (0) | 3 | 41% | 1 |

### Time-limited NX items (never bought: OWNER_DECISIONS 34)

| Item | Group | Fair now | Total | Resellable | Seen on offer | Sold slots (seen first) | Offers | Median discount | Units sold, 7 d |
|---|---|---|---|---|---|---|---|---|---|
| Black Friday Mystery Fashion Crate | time-limited NX | 199,686 | 24,551,159 | 24,551,159 | 18,535,906 | 14 (4) | 34 | 25% | 1,592 |
| Item Megaphone | time-limited NX | 56,970 | 19,339,882 | 4,198,520 | 15,301,541 | 31 (13) | 87 | 23% | 1,198 |
| Safety Charm | time-limited NX | 36,657 | 3,493,213 | 2,374,175 | 2,586,072 | 8 (2) | 25 | 25% | 640 |
| Mystery Palette Exchange Coupon | time-limited NX | 370,152 | 1,427,992 | 1,427,992 | 66,739 | 9 (0) | 1 | 26% | 3,975 |
| Mystery Fashion Crate | time-limited NX | 106,926 | 1,154,703 | 1,154,703 | 178,577 | 2 (0) | 1 | 23% | 3,038 |
| Mystery Hair Coupon | time-limited NX | 191,331 | 804,627 | 804,627 | 259,009 | 10 (0) | 6 | 25% | 1,192 |
| Super Megaphone | time-limited NX | 60,461 | 579,036 | 579,036 | 435,142 | 2 (1) | 2 | 23% | 104 |
| Signature Hair Coupon | time-limited NX | 179,175 | 220,245 | 220,245 | 87,488 | 3 (0) | 2 | 31% | 31 |
| Signature Hair Color Coupon | time-limited NX | 184,175 | 129,701 | 129,701 | 0 | 2 (0) | 0 | 44% | 169 |
| Water of Life | time-limited NX | 78,294 | 126,995 | 126,995 | 0 | 3 (0) | 0 | 36% | 1,679 |
| Signature Face Coupon | time-limited NX | 126,058 | 64,283 | 64,283 | 0 | 1 (0) | 0 | 70% | 6 |
| Red Rain Boots | time-limited NX | 42,563 | 62,684 | 62,684 | 0 | 1 (0) | 0 | 34% | 21 |
| Red Loose Sox | time-limited NX | 55,314 | 37,162 | 37,162 | 0 | 1 (0) | 0 | 37% | 20 |
| Black Kitty | time-limited NX | 139,338 | 35,429 | 35,429 | 0 | 1 (0) | 0 | 35% | 143 |
| Mystery Face Coupon | time-limited NX | 128,043 | 28,039 | 28,039 | 0 | 1 (0) | 0 | 26% | 502 |
| Goggled Black Cap | time-limited NX | 22,050 | 20,025 | 20,025 | 0 | 1 (0) | 0 | 81% | 5 |

### Left out: the fair of the time was broken, or nothing shows the item sells at it

| Item | Slots | Profit as first counted | Fair now | Its own 7-day price | Units sold, 7 d |
|---|---|---|---|---|---|
| Arrows for Bows | 84 | 509,705,700 | 4,611 | 0.35 | 309,276 |
| Mushroom Spore | 46 | 378,839,415 | 47 | 45.00 | 4,647 |
| Wooden Scrub Brush | 7 | 1,108,296 | 52,500 | 0.00 | 0 |
| Black Snowboard Helmet | 9 | 612,698 | 77,212 | 75,999.00 | 214 |
| Megaphone | 3 | 489,627 | 9,259 | 1,416.58 | 58 |
| Leaf Garland | 7 | 296,547 | 7,875 | 7,500.00 | 1 |
| Eye Scar | 1 | 120,270 | 179,956 | 230,000.00 | 291 |
| Paper Boat Hat | 2 | 108,100 | 98,708 | 122,222.00 | 262 |
| Cherry Lattice Window | 1 | 27,827 | 3,150 | 999.00 | 17 |

## What the numbers mean

- **Ordinary untraded items.** The counted slots are mostly one-off pricing mistakes: a stack listed at a tenth of its
  price (Black Crystal Ore at 333 for a fair of 3,020; potions at 1 to 30 mesos). Median discounts of 45% to 90% say
  the same. They sold before a scraper saw them: of Black Crystal Ore's 9 sold slots, none was seen on offer first.
- **Liquid cheap items don't help.** White Potion sold 1.1M units in the week and Orange Potion 1.7M, but their counted
  slots total 0.48M and 0.28M. At a fair of 140 to 310 mesos a unit, a slot needs hundreds of units far under fair to
  reach 15,000.
- **Setup items** (chairs, decorations) barely sell: most of their total is offers that stand unsold, and only 0.6M of
  1.6M could be sold on within a week.
- **Item Megaphone and Safety Charm.** Singles sold at a median of 54,999 and 34,400; packs of 10 or more at 41,667 and
  26,208 each. Buying packs and selling singles nets about 10,300 a megaphone and 6,300 a charm after the fee. The
  market bought 253 single megaphones and 175 single charms in the week, so the most this could make is about 2.6M and
  1.1M a week with every single sale ours. Their copies had about 90 days left.
- **Black Friday Mystery Fashion Crate.** 7 days of life a copy, sold mostly in packs of 11. Units sold fell from 418
  a day on 11-29 to 27 on 12-05 while the fair rose from 110k to 200k: the event ended. Not a standing trade.
- **Checked and ruled out: expiry.** The cheap time-limited listings were not closer to their expiry than the others
  (median days left the same: about 7 for the crates, 90 for megaphones and charms, 14 for the coupons).

## Limits

- Quotes come from two of the fleet's scrapers. Offers that stood for a day or more were very likely seen; short-lived
  ones could be missed. Sales are complete (every scraper).
- The fair of an item with few sales is weak. The left-out rule removes the worst cases, not every thin one.
- "Fair then" is the model's value at the moment a sale was seen. A sale far under fair can pull the line a little by
  itself.
- One week, which included the Black Friday event.

## Run it again

    MM_CONFIG=~/MapleMarket-9/config.local.json .venv/bin/python research/untraded_items/untraded.py fetch ~/MapleMarket-5/market.db
    MM_CONFIG=~/MapleMarket-9/config.local.json .venv/bin/python research/untraded_items/untraded.py fetch ~/MapleMarket-5/market.db traded
    .venv/bin/python research/untraded_items/untraded.py report

The fetch asks the server for one item at a time, spaced out (about 10 minutes for all 920). The report writes
`work/results.json` and `work/results.csv`.

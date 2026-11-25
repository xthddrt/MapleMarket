# Sell price: what price sells, and how fast (2026-11-25)

Owner, 2026-11-25: "figure out the most ideal selling price to set to maximize theoretical profits ... start from scratch and first
principles and the existing data we have ... a simple formulation". Nothing here uses the earlier sell rules (location factors,
`LIST_EXTRA`, the store-price tables).

## Result

**List at 2% under fair. No extra discount for an item's type, value or turnover.** In the store since 2026-11-25: `store.sell_price` = `buy_rule.store_price(fair, buy_rule.LIST_AT)`, three leading digits then 9s.

    price = 0.98 x fair, rounded down to a price ending in 9s

Why:

- **There is a cliff at fair.** Under fair, sale speed is almost flat: a price 5% under and a price 30% under sell at about the
  same speed. Above fair it collapses: 1-5% over fair takes about 4 times as long, 5-20% over about 10 times.
- **Right at fair is the edge of the cliff.** Fair is an estimate, so a price at 99-101% of it is above the going price about half
  the time. Rows there take about twice as long as rows 1-5% under.
- **Liquidity sets the speed, the discount doesn't.** How fast an item sells at fair depends on the item (1-2 h for liquid items,
  about 9 h for illiquid ones and for equipment). A discount doesn't change that much, in any class.

Median hours to sell one unit, by price / fair (2.3 million single-unit rows):

| | 0.70-0.90 | 0.90-0.95 | 0.95-0.99 | 0.99-1.01 | 1.01-1.05 | 1.05-1.20 |
|---|---|---|---|---|---|---|
| All but equipment | 0.7 | 1.0 | **1.6** | 3.1 | 12.2 | 30.5 |
| Equipment | 6.1 | 7.0 | **9.5** | 9.7 | 9.7 | 19.6 |
| Stacks (half the units sold) | 0.6 | 0.7 | **0.7** | 1.3 | 3.3 | 17.5 |

By the item's sell-through (the share of its listed rows found sold), at 0.97-0.99 of fair: over 20%: 1.4 h; 10-20%: 2.5 h;
under 10%: 9.1 h.

The price that is worth most depends on what a day of waiting costs (`rho`, as a share of the item's value: what the mesos would
earn if they were free). From `optimum.py`, all single-unit rows, value as a share of fair:

| price / fair | rho 0.05 | rho 0.25 | rho 0.75 | rho 2 |
|---|---|---|---|---|
| 0.90-0.95 | 0.911 | 0.859 | 0.763 | 0.620 |
| 0.95-0.97 | 0.947 | 0.897 | 0.797 | 0.642 |
| **0.97-0.99** | 0.965 | **0.911** | **0.808** | **0.654** |
| 0.99-1.00 | 0.976 | 0.907 | 0.777 | 0.593 |
| 1.00-1.01 | 0.983 | 0.905 | 0.765 | 0.578 |
| 1.01-1.03 | 0.985 | 0.869 | 0.684 | 0.475 |
| 1.05-1.10 | 0.996 | 0.779 | 0.523 | 0.317 |

With mesos as short as on 2026-11-25 (12 orders worth about 900,000 of edge not affordable in one day, on about 60,000 of
mesos), `rho` is well over 0.25, and 0.97-0.99 is best in every class. Only when waiting costs almost nothing (`rho` 0.05 or
less) do prices above fair come out ahead, and that rests on few old stores (see the limits).

Today's rule (the first two digits of fair, then 9s) lands at 0.988 of fair on average, but 61% of our traded items come out
over 0.99 (on the cliff's edge) and 3% under 0.95 (as low as 0.91).

## Method

1. **Data**: every shop row read from the game server's own messages, 2026-11-15 to 11-25: 4.28 million rows in 403,000 stores
   (`extract_server.py`, run on the server; `build.py`). A store is read once, at the first crawl that finds it; rows already
   sold stay in its list, so one reading shows what sold since it opened.
2. **Fair before the row was seen**: the website's fair of the hour before; for equipment the median price of identical copies
   (item, stats, upgrades) sold in stores read at least an hour earlier, 5 or more of them. A row's own sale is never in its fair.
3. **Store age** (`age.py`): shop ids count up within a channel (about 4,000 a day) and start over at a maintenance. A store's
   id against the newest ids at each scraper visit dates its opening to within about an hour. Median age when read: 1.1 h; 99%
   under 7.2 h.
4. **Sale speed** (`shape.py`, `classes.py`, `optimum.py`, `checks.py`): the share of rows sold, by price / fair and store age.
   The median time to sell is where that share crosses one half.

## Limits

- Prices weren't set at random: this compares what sellers chose. A seller's cheap row may differ in ways the data doesn't show.
- Store ages are estimates (about an hour either way), which blurs the first hour.
- Few stores are old when read (5,000 rows from stores over 9 h, of 2.3 million), so anything about waiting a day or more is
  carried on from the 9-19 h rates. That is what the "above fair pays when waiting is free" result rests on.
- Rows far under fair include players moving items between their own characters. They don't affect the 0.9-1.05 range.
- Not checked against our own stores: only 2 of our own sales are on record.

## Run again

    scp research/sell_price/extract_server.py to the server, run it there, copy /tmp/mm_*.csv.gz into research/sell_price/data/
    .venv-research/bin/python research/sell_price/build.py && ... shape.py && ... age.py && ... classes.py && ... optimum.py && ... checks.py

## Is the equipment buy curve in line with scrolls and NX, once turnover is counted? (`equip_vs_rest.py`)

Owner, 2026-11-25: "if we put our mesos into equipment instead of nx or scrolls by the time it turns over the roi is as good as
if we just did mesos and scrolls and kept buying and selling them?"

**Yes under 1M of fair, where the equipment curve is stricter than turnover requires. Over 1M it matches NX but not scrolls.**

Single units at 0.90-1.00 of fair, stores up to 9 h old; a Weibull curve fitted to each row's (age, sold):

| Fair | Median hours to sell: equipment / NX / scroll | Sold by 2-4 h: equipment / NX / scroll |
|---|---|---|
| 40k-100k | 4.3 / 1.6 / 1.2 | 41% / 59% / 68% |
| 100k-300k | 7.6 / 2.0 / 1.2 | 30% / 55% / 70% |
| 300k-1M | 9.7 / 2.9 / 1.3 | 29% / 49% / 68% |
| 1M+ | 8.5 / 4.4 / 0.8 | 23% / 38% / 80% |

The rate a meso earns per day in a deal bought AT each rule's limit (the rate at which price = 0.97 x 0.98 x fair x
E[exp(-rate x time to sell)]), and the equipment price that would earn the other kinds' rate:

| Fair | Limit (share of fair): equipment / NX / scroll | Rate per day at the limit: equipment / NX / scroll | Equipment price matching NX / scroll |
|---|---|---|---|
| 40k-100k | 0.25 / 0.62 / 0.62 | 17.7 / 4.0 / 5.9 | 0.46 / 0.40 |
| 100k-300k | 0.27 / 0.66 / 0.69 | 8.2 / 2.4 / 4.2 | 0.45 / 0.36 |
| 300k-1M | 0.36 / 0.70 / 0.73 | 3.3 / 1.3 / 3.0 | 0.52 / 0.37 |
| 1M+ | 0.63 / 0.72 / 0.74 | 0.9 / 0.7 / 4.1 | 0.68 / 0.32 |

Limits: the rates assume freed mesos go straight into another deal at the limit; equipment over 1M rests on 1,951 rows; an
equipment copy's fair (identical copies sold before) is less sure than an item's; nothing here is from our own stores.

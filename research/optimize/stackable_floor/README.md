# Cheap stackables: a 10k minimum, or a 0.50 floor? (owner, 2026-11-26)

The question: should the buyer skip stackables (stat scrolls) with a low fair, say under 10,000, or instead give them the
non-stackables' floor (0.50 x fair in place of 0.20), on the idea that a cheap lot bought well can be listed whole and
taken by one buyer. Measured on the server's data to 2026-11-26 12:14 (local): 7 days of offers, 14 of sales, the buy
orders, and the buyer PC's log (36.5 h, from 2026-11-25).

The options (the stackable S-curve otherwise as live: ceiling 0.80, half-way 21,000, steepness 0.96):

| Option | Shop visits a day | Units | Mesos spent | Profit at our list | Items | Against live |
|---|---|---|---|---|---|---|
| Live (floor 0.20) | 33 | 37 | 612k | 1,082k | 24 | |
| A: live, fair 10k+ only | 14 | 15 | 589k | 1,008k | 12 | 19 fewer visits, 74k less (3.8k a visit) |
| B: floor 0.50 | 191 | 258 | 1,466k | 1,600k | 54 | 158 more visits, 518k more (3.3k a visit) |
| C: floor 0.50, a visit must bring 5k+ | 42 | 75 | 1,195k | 1,322k | 32 | 9 more visits, 240k more (28k a visit) |
| C2: floor 0.50, a visit must bring 10k+ | 20 | 36 | 1,011k | 1,169k | 21 | 13 fewer visits, 87k more |

7-day averages a day (`options.py`). A visit: every buy in one reading of one shop, one trip for the buyer. Profit at our
list: every unit sold at 0.98 x fair rounded down, the 3% fee taken; expected, not realised. Offers are counted the first
time they were seen; the buyer gets about three in four of them (last day: 22 of 30 stackable orders bought).

What decides it:

- **The lots are single units.** Of the 181 offers B buys in the last day, 153 are one unit and 5 are four or more. The
  market's buyers take one unit at a time too: the median purchase at our list price or more is 1 unit, and 2-5% of
  purchases are 5 or more (`liquidation.py`). The "whole stack to one buyer" case is rare on both sides.
- **A trip closes the store.** The one account buys and sells: each order closes the store, and it stands again a median
  1.7 minutes later (31 orders). It may be in the game 16 h in any 24. The store stood 51% of the log's 36.5 h and sold
  120k an hour while standing, so a trip costs about 3,400 of sales. B's 158 more trips a day are about 4.5 h of that.
- **The market would take it, our store wouldn't.** The market buys about 4,800 units a day of the cheap items B adds, at
  our list price or more; B adds 201 (4%). But at our store a slot holding a scroll under 10k fair sold once per 7.3
  slot-hours (5 sales in 36.6), against 1.7 for a scroll at 10k+ (8 in 13.8): 18 slots standing 12 h a day sell about 30
  cheap lots a day, and B buys about 150. Thin data: 18 sales in all (`store_slots.py`, `store_time.py`).
- **Slots.** B holds 54 different stackable items a day against 24. The store listed 4.6 items on average, so slots are
  free today; under B they fill within a day and the cheap lots, last by mesos back, wait unlisted.
- **Most of the profit is in few visits.** In the last day B's 158 visits bring 2.35m at list; 30 of them bring 2.15m.

Under 10k alone the live rule makes about 19 visits a day for 74k: about what those trips cost in store time. So a flat
10k minimum loses little, and a flat 0.50 floor costs more than it brings; the floor pays only with a minimum per visit
(C, C2), which also keeps the big cheap lot bought well.

The owner's decision, the same day: "for stackables the minimum is 10k. and nonstackables is 40k which is what it already
is" (option A; buy_rule.STACK_MIN_FAIR, OWNER_DECISIONS 57). The floor stays 0.20.

Run again: `pull.py` and `pull_log.py` on the server (read-only; they write under /tmp there), their files copied next to
these scripts, then `options.py`, `by_fair.py`, `liquidation.py`, `store_slots.py`, `store_time.py`. The pulled files hold
seller names: not in git (.gitignore).

## What one trip costs in store time (owner, 2026-11-26: "in time value only")

From the same log (`trip_time.py`; 29 closures for a buy order, 27 with a spot found at once):

| Step | Time |
|---|---|
| Store closed, the trip, the buy, back | 30 s |
| A spot found and the store window up | 29 s median, 36 s mean |
| Listing, each item | 7.8 s |
| Opening | 2.5 s |
| **In all, 4 listings (the median then)** | **102 s median (72-183)** |

So about 70 s + 7.8 s a listing: 1.7 min at 4 listings, 2.5 min at 10, 3.5 min at a full 18. The 2 closures that found no
spot at first were down 3 min. While standing the store sold 120,300 an hour (2,005 a minute; 18 sales, 57,000 an hour
without the two biggest), so a trip's downtime is worth about 3,400 of sales at 4 listings (1,600 without those two) and
about 7,000 at 18. Time only: not the spot given up, nor the 16 h a day the account may be in the game.

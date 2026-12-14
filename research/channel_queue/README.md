# Channels jumping the queue (2026-12-07 night)

Owner: "allow channels to maybe jump the queue ... if you see a large number of shops in middle of opening, you add
it to be re-scraped in say 2min instead of when it hits most stale". Data: since 5 PM Regina 12-07 (6.5 h, 15 scrapers,
skip rule on, every channel passed every 4.2 min), 145 deals worth 15.5M at our list.

## 1. The premise holds (premise.py)

| the room's visit before showed the shop | deals | missed | caught | missed profit |
|---|---|---|---|---|
| listed, not open yet (being set up) | 101 (70%) | 62 (79%) | 39% | 6.9M (87%) |
| not there | 44 | 16 | 64% | 1.0M (13%) |

Same over the last 26.5 h (506 deals): 38% caught in set-up shops, 64% in the others.

## 2. A deal lives about 2 minutes

Set-up shops, caught share by minutes since the visit before (26.5 h): under 2.5 min 100% (10 deals), 3.5-4.5 42%,
4.5-5.5 42%, 5.5-7 32%, 7-10 22%. An exponential life of 2.0 min with the opening anywhere in the gap gives
42 / 36 / 32 / 22. The buyer's 90% success ~15 s after the read says the same. The replay's live rule reproduces the
real 46% caught at 2.0 min (40% at 1.5, 53% at 3.0).

## 3. Why a whole-channel jump does not pay (passes.py)

- 88% of channel passes see a shop newly being set up (median 3 a pass): the count does not single channels out. The
  21% of passes with 5+ hold 36% of the next pass's deals.
- A pass is 92 s for 14 rooms (9 s + 6.2 s a room); the shops in question sit in 3-4 of them, and open anywhere from
  0 to 10 min after the sighting. An early full pass delays every other channel for mostly nothing new.

## 4. Replay (sim.py; L = 2.0 min, 12 draws)

Score: every shop that opened in the window, as if it held a deal: the chance it is still alive at our first read
(steady: thousands of shops). The 145 real deals' profit moves the same way but is noisy (+-3 pts).

| rule | opened shops read in time | real deals' profit seen |
|---|---|---|
| stalest first (live) | 41.8% | 45.5% |
| whole channel again at 2-2.5 min when 5+/8+ set-up shops (the owner's idea) | 42.0-42.4% | 48-50% |
| staleness x (1 + 0.25 x set-up shops) | 43.3% | 49.5% |
| patrol as built, 1 / 2 / 3 scrapers | 43.5 / 44.8 / 45.5% | 45.5 / 50.2 / 45.8% |
| patrol, 4 scrapers, each shop again every 90 s up to 10 min | 47.7% | 51.7% |
| re-look by any scraper: 3+ shops due 1.5 min after their last look, only their rooms; no channel past 6 min | 47.5% | 52.0% |
| yardstick: 17 / 19 / 22 / 30 scrapers, stalest first | 45.5 / 48.9 / 53.2 / 61.7% | |

The re-look is worth about 3 extra scrapers (+6 pts, ~3M mesos a day of deal profit seen). Ranking unchanged at a deal
life of 1.5 and 3.0 min.

## Not modeled / not checked

- A short pass's cost (9 s + 6.2 s a room) comes from full passes; no real short pass was timed.
- The replay's full pass sees every room (the skip rule's effect is only in the pass time).
- Openings are drawn evenly inside what the visits bound. One evening, 145 deals.

## Rebuild

Scratch data (server copies of edge.db / ops.db, data.json) is gone after a cleanup: copy the two tables again
(sqlite .backup, read only), bring central/central.db to now (streamed delta), then build.py, premise.py, passes.py,
sim.py. The local crawls table holds only the last ~26 h.

## 5. The buyer on the 1.5-2.5 min set-up shops (buyer_load.py)

Owner: "if i have my buyer account visit all shops that are 1.5 min to 2.5min from when we saw it being set up, how
busy will it be?" 10,203 shops were first seen being set up in the 6.5 h: 26 a minute over 40 channels.

| walker (8 s a channel change + 6.5 s a room) | busy | channel changes a min | shops reached in time |
|---|---|---|---|
| 1 buyer | 100% | 2.9 | 33% |
| 1 buyer at a person's pace (12 s + 10 s) | 100% | 1.8 | 23% |
| 2 / 3 / 4 buyers | 99 / 99 / 98% | | 60 / 82 / 95% |

In the replay beside the 15 scrapers: 41.8% -> 45.2% of opened shops read in time (44.1% at a person's pace); a 16th
scraper gives 43.8%. Not modeled: orders interrupting it, the 19 h login cap, a real buyer's stop time.

## 6. A full pass skipping the rooms the patrol just entered (sim.run skip_s / clear)

Owner, 2026-12-08: "if by the time a real full scrape comes to that channel/room and its only a short period of time
passed and or when the patrol was in the room they didn't see a store being set up, they can just skip it".
14 stalest + 1 patrol as built, opened shops read in time (12 draws):

| a full pass leaves out a room the patrol entered | read in time | rooms left out |
|---|---|---|
| never (as built) | 43.5% | 0 |
| under 60 / 120 / 180 s before | 43.0 / 41.0 / 40.5% | 0.7 / 3.5 / 4.1% |
| the same, only when no shop was still being set up there | 43.4 / 43.5 / 43.5% | 0.2 / 0.6 / 0.8% |

The patrol's rooms are the busiest ones, entered ~2 min after a full pass and ~2.5 min before the next: left out, they
wait 7 min. With the "none still being set up" condition almost no room qualifies. Not worth building. (The patrol's
visit already reads every shop no PC has read and already feeds the room's skip-rule score: room_seen.)

## 7. The patrol's due window, one patroller (2026-12-08)

Owner: "is it 1.5min to 2.5min? what is the best time period?" As built: a shop is due 90 to 180 s after it was first
seen being set up (PATROL_DUE_S / PATROL_MAX_S). 14 stalest + 1 patrol, opened shops read in time (16 draws; 15 stalest
41.8%): every window from 30-120 s to 150-420 s gives 43.1-43.7% (as built 43.5%). One patroller always has more due
shops than it can reach (about a third), so the window only changes which ones it takes. Leave it.

Live on :10 (linux-F), first 9 patrol stops: 34 s a stop for 4.2 rooms, 2.6 s channel change: the replay's 9 s + 6.2 s
a room (35 s) holds there. (:6 took 42 s for 3.7 rooms: 4.3 s channel changes.)

## 8. Too early or too late at 1.5-2.5 min? (look_time.py, patrol_live.py; 2026-12-08)

Formula, for a look `a` minutes after a shop was first seen being set up (F(a): share open by then; L: deal life, 2 min):
caught at the look = integral_0^a f(u) exp(-(a - u) / L) du; too early = 1 - F(a); too late = F(a) - caught.

| look at | still closed (too early) | opened, deal already sold (too late) | caught at the look | caught in all, with the full passes (4.5 min) |
|---|---|---|---|---|
| 1 min | 85% | 3% | 12% | 41% |
| 1.5 | 75% | 7% | 19% | 46% |
| 2 | 60% | 13% | 27% | 51% |
| 2.5 | 48% | 20% | 32% | 52% |
| 3 | 39% | 28% | 33% | 49% |
| 3.5 | 31% | 37% | 32% | 44% |
| 4 | 28% | 44% | 28% | 38% |

No extra look: 32%. Windows: 1-2 min 46%, 1.5-2.5 51%, 1.5-3 51%, 2-3 51%, 2.5-3.5 49%, 3-4 44% (same order at L = 3).

Live, the patrol's first 25 min (256 shops it came for): at 1.5-2.5 min after the sighting 35% were open and read (none
with anything sold), 53% still being set up, 12% gone; at 2.5-3 min 46% open (none sold). Of the ones still being set
up, the room's next visit 2.6 min later found 43% open (1 of 48 with something sold) and 52% still not open.

## 9. The first night, 06:19-13:05 UTC 12-08 (patrol_check.py, patrol_night.py)

One patrol scraper (:10) vs the 14 others: orders 7 vs 3.8 each, 545k vs 390k expected; bought 6 (328k) vs 49 of 53.
Fleet caught share 50% before and since: the replay's +1.7 pts is too small to see in a night.

Rooms (patrol_night.py on the night's streamed delta): 3,074 patrol room visits, 71% held a shop due (90-150 s), all held
a shop it could come for; newly open shops read a room 0.50 vs 0.29 on normal visits (rooms with none 56% vs 75%).

Its shops by age at the visit: open 30% at 90-105 s, 37% at 105-135 s, 44% at 135-150 s, 48% at 150-165 s; something
already sold in only 1-3% at every age to 180 s; the rest still being set up (64% -> 46%). It comes early, not late:
tightening the window would not help. Orders were read at 113-154 s (one at 396 s, a room entered for another shop).
The lost one (217k Pet Equip Speed Scroll: Intermediate, 55k) was read at 76 s with the item there; the buyer's click
came 18 s later and someone else had bought it.

## 10. The buyer's patrol at half the revisit, first 31 min live (2026-12-13; buyer_patrol_log.py, buyer_patrol_value.py, setup_deals.py)

Owner: "how much more productive is it with this buyer patrol ... how many more shops per hour do we see. and how often
do we get a shop open when it was set up. and if i didn't have the buyer doing patrol but instead put another full
scraper into patrol do you think that is a net positive in terms of more market share?" Decision 203: :8 Counterfeits
the buyer, 1+ shops, look 65-95 s after the first sighting (half the 160 s revisit). 26 scrapers, 15,078 room visits/h.

- The patrol: 126 stops/h, 3.0 rooms a stop, 26 s a stop, busy 92% of the time (always a stop due), 3 cut by an order.
  403 room visits/h (2.7% of the fleet's) read 142 shops/h first (6.0% of the 2,240/h new-shop reads): 2.5x a scraper's
  yield a room. It reads them a median 76 s (quartiles 61-93) before the room's next scraper visit. Pace like a
  scraper's: 6.0 s a room, 13 s a channel change (scrapers 5.0 s, 14 s).
- Set-up shops at the look: 60-100 s after the first sighting 28.5% open, 63% still being set up, 8% gone (scrapers' look
  at 140-200 s: 45.5% open). Gain per set-up shop by the look's age (open-share curve above, next scraper visit at
  160 s): best at 70-80 s, 0.8 at 100 s, 0.6 at 120 s, the same at L = 1.5-3 min: half the revisit is the right time.
- Deals (6 h): set-up shops are 72% of new shops and hold 8.6 deals per 1,000 (1.3k profit a shop) vs 6.0 (0.9k) in
  shops that appeared between visits: the patrol's shops are worth ~1.09x the average new shop.
- Value (opening uniform between two visits, deal life L exponential; 53% seen in time at L = 2 min, live ~59% by count):
  the patrol's 70 shops read first gain 23.5 shop-equivalents in 1,206 new shops = +1.95 pts of deals seen in time
  (1.6-2.2 at L = 1.5-3 min), ~+2.1 with the set-up shops' deal density. One scraper on the full pass: +-1.1 pts (gaps x
  26/27 or 26/25). The buyer's patrol is worth ~2 scrapers, for nothing (the buyer was idle).
- Instead of the buyer's patrol, a scraper on patrol (100% busy, no orders: ~1.13x the buyer's patrol, ~+2.4): one of
  the 26 taken off the full pass +2.4 - 1.1 = +1.3 pts, 0.8 below the buyer's patrol; a new 27th scraper on patrol +2.4,
  0.3 above it. Both together: a 27th scraper on the full pass +1.1 more, as a second patroller ~+1.6-1.8 more (the
  replay's second patroller, section 4, was ~75% of the first).
- Deal flow, last 24 h: 234 orders from reads (29.1M expected, 207 bought) and 148 offers sold before we read them
  (29.6M at our list): 1 pt ~ 0.6M a day of deal profit seen, ~4 deals.

Not modeled / not checked: 31 min of one buyer (70 shops read first, 2 orders, both bought, 223k expected: the model
expects ~0.4); how the patrol moves the buyer's order trips (it starts them from wherever it is); a second patroller's
stops (fewer due shops each) only by the old replay.

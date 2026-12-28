# Free store spots from packets and the game's map (v3 draft, 2026-11-25)

Live from 2026-11-26: room_space.py (the count and the door spot), store.door_places (the pick). The research
scripts: packet_looks.py (the looks) and fm_maps.py (the map file) here; eval/, value/ and traffic/ in v3_draft/.
They ran from a scratch folder; of their output files only `fm_maps.json` is kept (results/).

## Data
- 35,906 looks at rooms 1-20 (2026-11-18 to 11-25, all four PCs' packet recordings): 620,348 store sightings,
  28,886 distinct stores, each with its owner's exact map position and its kind (balloon or booth).
- The game's own map file for rooms 1-20: floors, portals, left and right limits (`fm_maps.json`).

## The rule (holds for 99.96% of sightings; balloons and booths alike)
A store's owner stands on a floor of the map, and
- 120 px or more sideways from every other store within 120 px of height (floors 180 px apart don't matter),
- 70 px or more sideways from every portal or arrow landing,
- 20 px or more inside the map's left and right limits.

## The model (`room_space.py`, 0.06 ms a room)
Free stretches = each floor, less the portals' and edges' parts, less 119 px either side of each store.
A stretch holds 1 + (length - WIDTH) // (120 + WIDTH) stores. Settings: GAP 120, PORTAL 70, EDGE 20, REACH 150,
WIDTH 16 (room each store is given to land in; ours to tune). The caller picks which floors and x count.

## Checks
- Most stores ever seen in a room: 26 and 23; the model says an empty room holds 27 and 24.
- 7,489 pairs of looks at one room 10-120 min apart: the stores that arrived beside the old ones never exceeded
  the model's count to the pixel (0 cases).
- Every stretch of floor is a real place: each has stores in 12-98% of looks, and a free spot in it is taken by
  the next look 19-65% of the time.

## Against the current rule (spot_model v2 on the entrance view)
- No count at all for rooms 12-20 (9 of 20 rooms).
- In rooms 1-11 it sees 36-40% of the spots: 35-39% are on the top floor, 13-25% are off its view's scored part.
- It counts free stretches, not how many stores fit.
- Inside its own view both agree in 88-95% of looks.
- Rooms 7-11, top floor left out of both: the current rule says 0 in 6,455 looks, 1,591 of them have a spot;
  of its 1,070 "2-4" looks, 410 really have 5 or more.
- A room picked as "2-4" still had a spot at its next look (10-150 min later): current 73% of 343, new 80% of 1,186.

## Today (23:37): 800 rooms looked at in the last 4 h
- New model, top floor left out: 0 spots 325 rooms, 1: 128, 2: 60, 3: 49, 4: 42, 5+: 196.
- 2-3 spots: 109 rooms (31 in rooms 7-11, 23 in 1-6, 55 in 12-20). `eval/now_rows.json`.
- Current pick (server table 2-4, rooms 1-11): 65 rooms; by the new model 23 of them have 5+, 5 have 1.

## Rebuild
`packet_looks.py looks.jsonl <each checkout's captures/packets>` (6 min), then eval/eval1..5.py and eval/now.py.

# What a spot is worth, from what sold (2026-11-25, late)

Owner: value by channel, room and place in the room; "closest to the portal", "room 1" expected best. The data says no.

## Measure
205,205 packet-read stores (2026-11-18 to 11-25) joined to their map place by owner and shop number. Each of 2.2M rows:
sold or not, against what rows of its item class, its price (against the item's usual) and the store's age sell.
Lift = rows sold / rows expected; 1.00 = the average spot. The same picture with every row, with market-priced rows
only (0.7-1.4 of the item's usual), with each day's or hour's level taken out, and in stores under 30 min old.

## What it shows
- Distance from the door, sideways: nothing (0.97-1.01 in every band).
- Floor: the door's floor and the ones beside it 1.013, one floor up 1.00, the top floor 0.98.
- Room: 0.95-1.06. Room 1 is 0.95-0.97, rooms 13-19 are 1.01-1.06.
- Channel: 0.86-1.08. Channels 1-9 are 0.86-0.97 (ch 2: 1.01), channels 20-37 are 1.02-1.08.
- Crowding explains most of it: by the stores in the room when read, 10 or fewer 1.13-1.16, 13-16: 1.05-1.07,
  19-22: 0.98-0.99, over 22: 0.97. About 1% a store.
- Stores don't close sooner in the "prime" places (ch 1-5 and room 1 stand a little longer), so nothing is hidden.
- The packet's "users" field is the shop's state (1 being set up, 2 open), not a visitor count: not used.

## The formula (5 numbers; not used: the owner chose the door rule below)
worth = (1.305 - 0.0084 x the channel's usual stores a room - 0.0080 x the stores in the room now) x floor
floor: 1.013 the door's floor and beside it, 1.00 one floor up, 0.98 the top floor.

## Does it hold on days it wasn't fitted on
Fitted on the first 60% of the days, scored on the later 40% (79,162-82,082 stores), fifths predicted -> seen:
- the line on crowding (3 numbers): 0.94->0.94-0.96, 0.96->0.97, 0.99->0.99, 1.02->1.01, 1.07-1.09->1.08-1.09
- channel x room x floor (63 numbers, shrunk): 0.92->0.94, 0.97->0.98, 1.00->0.99, 1.03->1.03, 1.08->1.07
The 3-number line predicts later days as well as the 63 numbers, so it is the one kept.
The whole range is small: the best fifth of spots sells about 8% faster than average, the worst about 6% slower.

## Today (23:52): rooms with 2-4 free spots (top floor left out), by their 2nd best free spot's worth
143 rooms: 0.975 to 1.136, median 1.061. `value/rank_now.json`. The fuller ones (18+ stores): 27, best 1.04-1.06.

## Limits
Observed, not tested: sellers chose their spots. Nothing here is from our own store. A row "sold" is as read at the
store's first reading (median age 1.1 h).

# The shop messages read whole, and traffic (2026-11-26, 00:30)

## What the messages hold
Decoded byte for byte in client-server (`docs/reference/fields/s-shops.md`, parser `traffic/fields_s_shops.py`); all
243,299 store-entered messages of our recordings (2026-11-18 to 11-26) parse with nothing left over.
- The store: its number (counts up per channel: its age), title, state, owner's character, account and name, permit,
  rows it can hold (12 / 18 / 24 by permit).
- The people inside: 4 slots, the owner and up to 3 visitors: character, account, name, job, what they wear (items and
  cash items), pet, the day the character was made.
- Each row: the seller's inventory tab and slot, bundles left (0 = sold out), items a bundle, price, the item (id,
  serial, expiry, every stat, upgrades done and left, a name tag).
- NOT in them: any count of past visitors, any time of a sale, who bought. Only the owner gets a sales log (buyer
  names, no times) and is told of every visitor entering and leaving.
- Not recorded by our proxy today: the member message (someone entering, leaving or talking while we are inside) and
  the shop sign message (a store opening or closing while we are in the room).

## Traffic = the other people inside when our scraper opened the store
Our 4 scraper accounts taken out. 3.55% of visits had someone inside (3.40% one, 0.15% two): 8,998 sightings of 7,455
people; the most seen person 17 times in a week, so no bots carry it. A snapshot is visits an hour x seconds a visit;
it doesn't depend on the store's age. Rough level (2026-11-17/18's counts of people arriving and leaving while we
were inside, our stay 0.4 s): 40-60 visits a store an hour, about 3 s each.
- A person seen again within 2 min: same room 77%, another room of the same channel 22%, another channel 1%.
- By room (1.00 = average; first 60% of days, later 40%): room 1 1.67 (1.80, 1.49), 2-3 1.23, 4-6 0.99, 7-12 0.91,
  13-16 0.90, 17-20 0.88.
- By channel: 1: 1.48, 2: 1.87, 3-5: 1.05, the rest 0.84-1.08.
- Floor: the door's 1.05, one up 0.96, top 0.94. Sideways distance from the door: nothing (1.01, 0.97, 1.01).
- The store itself: 4 rows or fewer 0.59, 9-12 1.00, 19-24 1.77.
- With store size and floor held: room 1 1.54, 2 1.21, 3 1.17, 4 1.06; channel 1 1.36, 2 1.69 (`traffic_factors.json`).
- Held on later days: channel x room, fifths predicted -> seen 0.78->0.89, 0.85->0.95, 0.91->0.88, 1.00->0.97,
  1.44->1.30.

## Traffic against sale speed
They disagree. Room 1 and channels 1-2 get the most people in a store but their rows sell slowest (0.86-0.97).
More people look there; each row is no likelier to sell.

# The pick (owner, 2026-11-26: "a door spot or within the closest 2 shops ... in rooms 1 to 7 ... in best channels")
A door spot: on the door's floor, one of the 2 store places nearest the door on either side (room_space.door_spot,
within DOOR_NEAR = 200 px). Over the 12,588 looks at rooms 1-7: free in 2.6% (room 1 0.3%, 2 0.5%, 3 1.1%, 4 2.9%,
5 3.6%, 6 8.5%, 7 1.3%; channels 1-5 0.3%, 31-40 4.8%), and still free at the room's next look 46% of the time 30-90
min later, 15% at 90-180 min. So the buyer takes door spots counted in the last 60 min, the best channel first
(room_space.CHANNEL_TRAFFIC, the traffic above), then the rooms with 2-4 free spots as before.

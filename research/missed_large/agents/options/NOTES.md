# options: replay of the ways to get more large missed deals without more scrapers

Status log (newest last). Scripts here; data files in /home/bob/missed-large-2026-12-13/agents/options/.

## Plan
1. prep.py: per visit-history day, one compact file (room visits; every new shop instance with its closed sightings,
   last closed sighting, the room's visit before the read, first read, seller's earlier sessions, its deals).
2. calib.py: deal life per size (large 250k+, small) so the replay of the real fleet gives the real share read unsold;
   life models carried: plain short / fitted / long, and 25% / 50% gone at once with the life refitted.
3. replay.py: options S (more scrapers), R (fleet re-look), P (buyer patrol), W (buyer waits at one shop), W2 (buyer
   waits in the busiest room); one table option x life model.

## Done so far
- read ml.py, build.py, a1-a6, the two earlier READMEs (no_order_trades, channel_queue).

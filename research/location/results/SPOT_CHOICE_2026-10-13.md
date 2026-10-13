# Which channels and rooms to try for the store (2026-10-13)

score(channel, room) = S x P x T
- S: the chance a check finds an open spot: the share of that channel-room's complete crawls (all PCs) where some floor
  had a free spot by the store search's rules, every floor included (store.space_chances / floors(), desk1's all-floors
  logic of 2026-10-13), pulled toward the room's rate with 5 crawls' weight. Crawls hold no players, so the top
  floors' balloon rule isn't applied: S is somewhat high there.
- P: the price factor of the spot (research/location/store_location_factors.json: what the store lists at, x fair).
- T: how much faster NX and stat scrolls sell there at that price (conversion_by_location.py, model B: sales per
  listing-day at the same price vs the location-adjusted fair, channel + room, ridge-shrunk). Noisy: the two halves of
  the time agree only weakly (channels 0.14, rooms 0.11).
P x T is the store's mesos per hour there relative to an average spot; S x P x T what a check of the room is worth.
Ranking by S x P alone gives nearly the same order (Spearman 0.98): the open-spot chance decides it.

Files: spot_scores_2026-10-13.csv (all 198), space_chances_2026-10-13.json, conversion_by_location_2026-10-13.txt.

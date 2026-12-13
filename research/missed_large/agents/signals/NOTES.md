# signals: what is known while a shop is still being set up (2026-12-13)

Run every script with the shared runner (run.sh). Data files go to /home/bob/missed-large-2026-12-13/agents/signals/.

## Plan
1. peek.py: shapes (done).
2. feat.py -> feat.json: one row per new shop instance of the two days, everything known at the first closed sighting (done, 16 s).
3. lift.py -> lift.txt: per signal, large-deal / any-deal shops per 1,000, lift, n, each day apart (done).
4. rank.py: best ranking, fitted on one day and scored on the other (both ways); capture at top 1/5/10/25%.
5. waiting.py: (a) lift a waiting buyer needs; (b) habitual sellers (5+ earlier deals) over the month.
6. (if time) price habits from central.db listings (to 12-09 only).

## Numbers so far (set-up seen shops, both days: 77,861; large-deal shops 69 = 0.89 per 1,000; any-deal 467 = 6.0 per 1,000)
- My labels (only deals at the first read, no skipped / thin) give the same 69 / 467 as the lead's; large ep 39.4M, missed 26.0M.
- Day 1 (12-08/09): 35,443 shops, 33 large, 264 any. Day 2 (12-12/13): 42,418, 36 large, 203 any.
- LARGE, strongest groups (n, expected with no signal, lift; day1+day2):
  - seller back after 7+ days: 5.1% of shops, 11 vs 3.5, x3.1 (4+7); 5.7M of the 26.0M large missed
  - seller read on 15+ earlier days (a regular): 33.9% of shops, 7 vs 23.4, x0.3 (4+3)
  - 50+ earlier sessions x0.4 (3 vs 7.8); 1-9 sessions x1.6-1.8 (31 vs 18.4); never seen x1.0 (2 vs 2.0)
  - 2+ sessions in the last 24 h: x0.5 (14 vs 27.7); hour 21-03 CST x1.6 (30 vs 19.2; 14+16)
  - earlier stock (dearest item, items at 1M+): x0.3-1.3, nothing; title: length 11-20 x1.6, else nothing
  - deals before: 1 -> x1.8 (5 vs 2.7); 5+ -> 0 large in 49 shops; a large deal before: 2 vs 0.5 (x4, 2 cases)
  - still closed at the 2nd / 3rd+ sighting: x1.4 / x1.0 (no signal in waiting longer)
- ANY deal: never seen x3.0 (42 of 2,299), 1-2 sessions x2.4, 50+ x0.4; deals before 5+: 15 of 49 shops (31%, x51);
  2-4: x3.4; 5+ deals in the last 3 days: 12 of 24 shops; deals per earlier session 0.5+: 23 of 151 (15%, x25).
- Title words (any deal, both days agree): "items" x3, "equip" x1.9, "scroll" x1.7; down: "sale", "pots", "s", "ores", stat words.

## Next
- rank.py (logistic on binned signals, fit one day / score the other), then waiting.py.

# Build notes: pricing consolidation (branch pricing-consolidation, started 2026-12-14 ~11:30 CST, HOME-2)

Owner, 2026-12-14, on REVIEW_2026-12-14.md: "do A1, do A2, lets just delete the S-curve and have it where min .8 *
list_price as a filter and the min profit. for all items. yes do A3. Do A4. do B. For C just have equipments stars and
bullets are all one grouping. so everything follows that. so min 80k profit, same. One window for the offer rules looks
good, lets do 60min for everything for c4. do everything listed above. and explain c5 what it means is simply so i can
make a decision about it".

## Readings built on (told to the owner; each one number to flip)
- Equipment KEEPS its own bid curve, 0.75 cap and chance. The item curves (scroll, Use, Etc, stars, bullets, NX) go:
  bid = 0.80 x list price, and the minimum profit.
- Stars and bullets join equipment's group for the minimum profit (80,000); their cap stays 0.80.
- C4: the list cut reads 60 minutes (was 30). Equipment's 24 h credible low and its 3-day unsold window stay.
- C5 explained to the owner, not built. C3 not asked for.

## Rules of the build
- On branch pricing-consolidation; NOT merged to main, NOT deployed, no runner restarted until the owner's OK
  (runners pull main at every start).
- Other PCs' scrapers run older code for a while after the deploy: the feed keeps every field old code reads; the
  server judges every order by the new rule.
- Research scripts outside research/lean are archives: not updated (they ran on the code of their day).

## Status
(see the commits on the branch; updated at each stage)

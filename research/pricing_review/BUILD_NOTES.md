# Build notes: pricing consolidation (branch pricing-consolidation, started 2026-12-14 ~11:30 CST, HOME-2)

Owner, 2026-12-14, on REVIEW_2026-12-14.md: "do A1, do A2, lets just delete the S-curve and have it where min .8 *
list_price as a filter and the min profit. for all items. yes do A3. Do A4. do B. For C just have equipments stars and
bullets are all one grouping. so everything follows that. so min 80k profit, same. One window for the offer rules looks
good, lets do 60min for everything for c4. do everything listed above. and explain c5 what it means is simply so i can
make a decision about it".

Then: "yeah lets drop c5 number 2 the odd one out." and "also with the 80k profit rule we are not double the bit if we
drop equipment s-curve. yes or no. again remove all S-curve".

## Readings built on (told to the owner; each one number to flip)
- No S-curve anywhere, equipment's included: every kind's bid = the lower of cap x list price (x chance, equipment) and
  what leaves the kind's minimum profit. Equipment keeps its 0.75 cap and its chance N / (N + 1) (pricing.KINDS).
- Stars and bullets join equipment's group for the minimum profit (80,000); their cap stays 0.80.
- C4: the list cut reads 60 minutes (was 30). Equipment's 24 h credible low and its 3-day unsold window stay.
- C5's rule 2 (under 10 identical sales, never list above the cheapest identical copy) removed. Equipment's list fair
  and bargain line are still settled in turns: taking that out too moved 29 of 27,699 groups' list fairs (median 27%
  lower) and 1 of 447 buys, so it stays (the review said the loop goes only if the prices stay the same).
- The bargain line (pricing.bargain): the curves drew it too. Items 0.80 x list price (their curve's cap, where it
  stood from a fair of 30,000); equipment the higher of our bid and 0.42 x list price x chance (its curve's floor).
  The flat 0.75 for equipment was built first and measured: 2,262 groups' 3-hour price-down 50% higher. Not that.
  Since OWNER_DECISIONS 223 (owner, 12-14 night): cap x list price x chance, every kind; the 0.42 gone.
- C3 not asked for.

## The replay (scratch scripts, not in git; 72 h of every PC's shop reads from /api/rows, 12-11..12-14)
Three sides judge the same 1,085,286 distinct offers on the live feed and equipment table: main's code, main's with
only the equipment curve flat and rule 2 off, and this branch. Results: OWNER_DECISIONS 219.

## Rules of the build
- On branch pricing-consolidation; NOT merged to main, NOT deployed, no runner restarted until the owner's OK
  (runners pull main at every start).
- Other PCs' scrapers run older code for a while after the deploy: the feed keeps every field old code reads; the
  server judges every order by the new rule.
- Research scripts outside research/lean are archives: not updated (they ran on the code of their day).

## Status
(see the commits on the branch; updated at each stage)

## 2026-12-14 evening: main 52b637c merged in (OWNER_DECISIONS 221)
- Main's fair (215, 216) taken whole: the blend is the fair (Fair tab, refresh, misses, sigma), C 20, N halving every
  day, sales H 2-10, 60 / 300 points, the 3x ask cap, premiums 1.06 / 1.04 / 1.10 / 1.09 (fair_formula.PREMIUM; KINDS
  reads it). The refresh is main's: no state rebuild on deploy.
- What we buy on and list at stays this branch's (the owner, same evening): the lower of the two medians
  (fair_formula.fair_min, back; research/lean/feed.step1 for items, equip_feed.price for copies), step 2's blend
  (207, back: low_offers.Store.cheapest), the bid never over the lower (220).
- The chance: pricing.chance, N = sales N + quotes N / 20, N / (N + CHANCE_A); a 0.1 (owner, same night: OWNER_DECISIONS 222, with the equipment cap 0.80). Since 2026-12-15 on the sales in mesos: N x fair / (N x fair + CHANCE_BAR), bar 250,000, every kind (OWNER_DECISIONS 226).
- The branch's decisions 215 and 216 renumbered 217 and 218, then 218 and 219, then 219 and 220 (main took 215 to 218).
- Every kind's bid and bargain line x the chance (OWNER_DECISIONS 224): items from the Fair table's new "chance" column
  (sales_fair), through the feed row (pricing.row_chance). Deploy the refresh with the web app: a feed row without a
  chance (the old refresh's) is priced at chance 1; a table without the column, feed.py takes its N as of now.

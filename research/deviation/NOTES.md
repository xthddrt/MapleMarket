# Deviation research: hand-over notes (desk1, 2026-10-17 evening)

The owner is continuing this on desk2. Everything below is from the 2026-10-17 session on desk1.

## Where things are
- **Website tab:** maplestory-market.com/deviation. Every offer of the items we buy over the last 24 h, by standard
  deviations below fair, with fair, ROI, and the live rule's buy limit and discount. It refreshes every 12 h with the
  pricing feed (`research/optimize/export_deviation.py`; `refresh_scalp.DEVIATION_EVERY_H`; OWNER_DECISIONS 36). Since
  2026-11-19 with the Fair tab instead (`refresh_scalp.py --fair`), on its fair lines; no feed needed.
- **The same table as a private artifact** (18 h, made earlier): https://claude.ai/artifact/3ZT5sge6b4A4q4N9YfKapP
- **The study:** `research/deviation/sigma_study.py` (`--hours`, `--top`). It reprints every table below from fresh
  data.
- **Definitions:**
  - sd below fair = log10(price / fair) / sigma_log10 (the feed's sigma). Negative means below fair.
  - ROI = (0.97 x our list - price) / price, where our list is about 0.92 x fair.
  - ROI after slot also takes off the slot charge (6,000 a scroll unit, 15,000 an NX piece).

## Findings (18 h to 15:22, 40,576 offers; today's fair and sigma used for the whole window)
1. **The live rule and "far below fair" mostly disagree.**
   - Of the offers at least 2 sd below fair, the rule buys 7% (scrolls 8%, NX 1 of 64).
   - At 4 sd or more it buys 21%.
   - The rule's buys themselves sit at a median of 4.1 sd below fair.
2. **Why they disagree:**
   - The rule is margin-based: (0.97 x list - price) must cover the slot charge plus a 10% cushion, with a 0.80 x fair
     cap.
   - On cheap items the slot charge decides (a 6k charge on a 20-30k scroll means paying about 0.55 x fair).
   - On liquid, tight-sigma items, 0.78 x fair is already 2.5-3 sd below fair but doesn't clear the margin. Example: the
     White Label Ring at 150,000, 2.85 sd below fair, missed by 5%; listed unsold by desk2 at 10:02 and sold before
     11:33.
3. **A score that favours big, unusual deals:** profit at the low end of fair's band, 0.97 x (fair one sigma down) -
   price - slot charge.
   - The live rule already buys most of the top of that list: 13 of 16 at a score of 10k+, and 9 of 10 at 20k+.
   - For items like the White Label Ring, the lever is the selling side (we list about 8% under fair) or a slot charge
     by sale speed, not a new buy metric.
4. **The owner's proposed rules:**
   - (a) NX at 4 sd or more below fair: buy, no questions asked.
   - (b) Scrolls at 4 sd or more below fair that we already hold: buy (they stack, so they need no new slot).

   On the 18 h:
   - (a) adds only cheap NX clothes, fair about 20k: Rainbow Knit, White Hooded Vest, Red Trainer Pants, Beret, Butterfly
     Skirt, Toga. None of the big NX deals reached 4 sd: the White Label Ring 2.9, the Starlight Heart Scepter 1.9, the
     White Choco Bunny 2.0.
   - (b) on the scrolls held at about 18:00 (16 kinds) adds about 8 buys: Pet Equip Speed Scroll: Lesser x4, Cape Weapon
     Def. Scroll: Intermediate x2, Earring Evasion Scroll: Greater x2.

## Open questions the owner hadn't settled
- Rule (a): 4 sd as written, or 2.5 sd with a minimum price or score?
- Rule (b): count holdings on the buying account only, or across all three accounts including the store? Stock moves to
  the shop, so all three fits the idea, but it needs the other accounts' latest stock records from the server.
- Which checks stay even under "no questions asked": NX untradable after a transaction, no time-limited items
  (OWNER_DECISIONS 34), 10+ known sales (otherwise misreads like Dollish Pink at 19 sd look like deals), and mesos.
- Rule changes are the owner's call: nothing above is in the buy rule yet.

# One fair formula for every item (2026-12-01)

**The champion of 2026-12-01** for fair pricing (owner, 2026-12-01: "lets save this as the fair pricing current
champion. and refit N, A and C on this unified fair next"). Live from 2026-12-01 (OWNER_DECISIONS 75, 77), taken back on
2026-12-02 (78): "live" and "today" below are of those days. A new candidate had to beat it on `score.py`'s table (every
kind, by mesos) to replace it.

Owner: "i want equipment and nx and scrolls and etc to all have the exact same fair price formula ... see what formulation best gets fair price for all items meso weighted in terms of miss metric. for all our entire quote and sales history ... as good if not slightly better than the formulation that is currently used live".

## The formula (log prices)

    fair = 0.5 x S + 0.5 x A      when 1 or more asks,   else S
    S = the weighted middle of the last max(6 H, 20) sales, each weighing half as much every H sales back,
        H = the larger of 5 and a tenth of the sales in the 24 h before (3+ sales needed)
    A = the 10th percentile of the asks now up (each listing's latest reading in the last 6 h, not gone; the copy or
        listing being priced left out), held within S / 1.5 .. S x 1.5
        (since fair.VERSION 5, 2026-12-01: counted in full within S / 5 .. S x 5, ignored outside; score_far.py)

"Item" is the item for scrolls, NX and Etc, and the identical copies (same stats and slots left) for equipment.

Why this window, not the last 20 sales (the first champion, an hour earlier): on 11-30 a stat scroll that sells at about 1,000 printed 12 sales at 500,000 within minutes; with the last 20 sales the fair stood at 408,000 for about an hour, and offers at 999 read as 0.2% of fair. The miss metric hardly saw it (the 1,000-mesos sales after weigh little), the buy rule would have: on every scroll offer at or under 0.80 x fair, the share of fair that later came back was 0.816 with the last 20 sales, 0.938 with this window (the old Fair tab's 0.933). A busy item's window holds hundreds of sales, so a burst moves nothing; a quiet item's is 30.

## How it was chosen

Every sale with 3+ before it, 11-11 to 12-01 17:18: 1.28 million (95.8B mesos). Miss = log10(fair just before / sale price), mean |miss| weighted by the sale's mesos. Items at the Fair tab's last 15-minute tick before the sale (`items_hook.py`: the live lean build replayed with its fair model hooked; the parts rebuild live's raw fair exactly); equipment at the sale (`equip_points.py`). 194 candidates scored once (`score.py`): S last 20 / half every 5 sales, or the Fair tab's adaptive one; ask weight 0-0.7; 1, 2, 3 or 5 asks needed; asks as read, over 10 x S dropped, or A held within +-50%.

| Kind | Sales | Live today | Last 20 sales, 0.6 ask (best) | Last 20 sales, 0.5 ask | **Champion: H by volume, 0.5 ask** |
|---|---|---|---|---|---|
| Stat scrolls | 288,621 | 9.98% | 9.89% | 9.87% | 9.96% |
| NX | 227,781 | 6.84% | 6.68% | 6.67% | 6.69% |
| Etc (the seven) | 13,805 | 6.18% | 6.15% | 6.13% | 6.16% |
| Other items | 541,294 | 20.26% | 20.03% | 20.08% | 20.03% |
| Equipment copies | 208,421 | 16.91% | 15.77% | 15.85% | 15.90% |
| All, by mesos | | 11.27% | 10.97% | 10.98% | 11.02% |

Both halves of the period: better than live in every kind but stat scrolls in the first half (7.37% against 7.34%).

What live has that this drops: the Fair tab's adaptive half-life and its last max(6 H, 20) sales, the 15-minute level-and-trend smoothing, the +5% for a thin book, 20% on the asks and 3+ asks; equipment's demand discount, its cheapest-ask cap under 10 sales, leaving out the seller's other sales and copies, the 10 x S ask filter. Leaving out only the copy itself is a little better than leaving out the seller (equipment 15.77% against 15.96%). Without the +-50% hold: 11.02%, other items worse than live (20.45%).

Raw: `score_raw.txt`.

## A stalled fair (2026-12-01 evening; not built)

Owner, on Soft Chocolate Fondue Scepter (fair 12.37M, a sale at 19M an hour before, its 16 asks from 17.5M): "i think its fair is stalling ... the fix for this that generalizes to the formula for all items that improves or stays same for all items". Why: S counts sales, not time; an item selling about 2 a day keeps two weeks of sales in its window, and its 3 new sales (12.5M, 13.5M, 19M) weigh 35%, under the half that moves the middle (S 10.1M); every ask is over S x 1.5, so A is held at 15.15M; 0.5 / 0.5 gives 12.37M.

`score_stall.py` on every sale (items_hook.py and equip_points.py with three more S's): mean |miss| by mesos.

| S | Ask hold | All | Scrolls | NX | Etc | Other | Equipment | Halves |
|---|---|---|---|---|---|---|---|---|
| Champion (Sa) | x1.5 | 10.97% | 9.90% | 6.71% | 6.14% | 19.79% | 15.90% | 9.39 / 12.40 |
| Each sale also halving every 4 days of age (St4) | x1.5 | 10.91% | 9.90% | 6.68% | 6.13% | 19.76% | 15.61% | 9.34 / 12.33 |
| St4 | x2 | 10.89% | 9.90% | 6.66% | 6.13% | 19.78% | 15.55% | 9.33 / 12.31 |
| Halving every 2 days (St2) | x2 | 10.92% | 9.90% | 6.63% | 6.13% | 19.93% (worse) | 15.63% | 9.37 / 12.32 |
| Only the last 7 days' sales (Sr7) | x2 | 10.93% | 9.90% | 6.68% | 6.14% | 19.80% | 15.71% | 9.38 / 12.34 |

The buy side (offers at or under 0.80 x fair, the share of fair they later brought back, by mesos): champion scrolls 0.938, NX 0.891, Etc 0.990; St4 with the x1.5 hold 0.938, 0.892, 0.990; any x2 hold drops NX to 0.867 (parked NX asks pull fair up). So: St4, the hold as it is. The scepter: 12.37M -> 12.86M (St4 x2 14.35M; St2 x2 15.66M). Not checked: equipment's buy side under St4.

Owner, then: "i need its fair to accurate represent what fair is and fair is probably somewhere close to 18 to 20mil where the lowest ask is roughly". `score_level.py`, `score_switch.py`, `score_confirm.py`:
- A faster fade alone reaches it (each sale halving every 1 day: the scepter 19.3M) but lets bursts through: stat scroll offers at or under 0.80 x fair bringing back under half of fair went from 0.6% to 4.6% of their mesos. Halving every 2 days with the hold on the last 3 sales: safe, but the scepter only 15.7M.
- The fast fade only where the book left the hold: no better than the champion overall.
- PROPOSED: the 4-day fade, and a confirmed new level: when the newest sale and the 10th-percentile ask agree within 5% while both sit outside the +-50% hold around S, fair = their middle (0.5 newest sale + 0.5 A, logs). Every sale: all 10.91% (champion 10.97%); scrolls 9.90%, NX 6.67% (6.71), Etc 6.13% (6.14), equipment 15.60% (15.90), both halves better; other (untraded) items 19.83% (19.79, worse by 0.04). 418 of 1.28 million sales switched. Buy side as the champion's (scrolls 0.938, NX 0.890, Etc 0.990; under half 0.7% / 1.0% / 0). The scepter: 19.3M. Not checked: equipment's buy side.

Owner, next: "i feel like its slightly over fitted ... what more simple overall formulation ... even less parameters or logic but reach same results?" `score_simple.py` (stall3 parts):
- S by age alone (every sale halving every 0.5 / 1 / 2 days; no sale counts, no window): 11.50% / 12.09% / 13.13% overall, worse in every kind. The count weights tied to each item's daily sales are what fit both busy and thin items.
- The middle of three prices (S, the ask, the newest sale), no hold or blend: 10.98%, NX and other items worse. The middle of (the champion's blend with the 4-day fade, the ask, the newest sale), in place of the confirmation rule: 10.89% (scrolls 9.93%, worse), but the buy side lets bursts through: stat scroll offers bringing back under half of fair 6.0% of their mesos (0.6% the champion's).
- So nothing simpler holds. Against over-fitting: the proposal is better in both halves of the period, in every traded kind, switches on 418 of 1.28 million sales, the buy side unchanged; its tolerance does not matter (5% to 30%: 10.91% each), its fade works at 2 or 4 days.

Owner, next: "can you see if the additional logic can be generalizable ... the within 5% of 10% ask and new sale i feel like is such a tight band its really a one off rule". `score_general.py`, then the buy side for each:

| The new-level rule | All | Other items | Sales switched | Scroll offers bringing back under half of fair (champion 0.6%) |
|---|---|---|---|---|
| newest sale and ask within 5%, both past the hold | 10.91% | 19.83% | 418 | 0.7% |
| within 10% | 10.91% | 19.86% | 593 | 3.7% |
| within 20% | 10.91% | 19.87% | 959 | 5.3% |
| within 50% | 10.91% | 19.90% | 1,455 | 6.1% |
| both past the hold the same way, no tolerance | 10.92% | 19.98% | 1,844 | 7.7% |
| within 5% anywhere (no past-the-hold condition) | 10.98% | 19.85% | 421,378 | - |

Accuracy at sales is the same at any tolerance; the buy side is not. On thin scrolls a fat-finger sale and a mispriced listing often land within 10-50% of each other; a real new level shows as a sale AT the book's price. So the 5% is what "the newest sale was made at the asks' price" means, not a fit to one item: kept.

Owner, next: "show me then all the items in the pricing history that this specific rule triggered for and corrected its fair price. give me the plots of the before this rule and after this rule". On the 4-day-fade fair, the rule changed 135 items' lines (61 other stackables, 39 NX, 35 stat scrolls) and 250 equipment sales (122 items). Judged at the sales that came while it was on: the fair moved closer to them for 24 items and farther for 58 (82 had such a sale); equipment closer for 106 sales and farther for 144 (mean miss 49.1% -> 54.0%). By mesos over every sale it is a wash (the traded kinds within 0.01 point, other items 19.76% -> 19.83%): it helps a few dear sales like the scepter's and hurts more cheap ones. The plots: claude.ai/artifact/TqmNspeyh7VbeG1ZDKMKPg (scratch data rule_hits.json).

Owner, next: "is there no other formulation that is strictly an improvement". score_hold.py (score_hold_raw.txt), item by item on the 520 traded items with sales: no change is better on every item. Even the 4-day fade alone, better in every kind and both halves, is closer than the champion for 321 items and farther for 198 (equipment sales 16,479 / 15,059). Loosening the ask's upper hold (x2 .. none) is a hair better by mesos in every kind but a coin flip item by item against the fade alone (x2: 129 closer / 116 farther; equipment sales 3,404 / 4,830 farther): it helps the dear sales and hurts more cheap ones, like the new-level rule. The scepter: 12.37M champion, 12.86M fade, 14.35M any wider hold. Recommendation: the fade alone, nothing else.

Owner, next: "if the sales data is very stale and you only have asks it is weighted more towards the 10% ask price. would that both fix this item pricing and is a general improvement?". score_stale.py (score_stale_raw.txt; equip_points.py now also writes age / gap / wage): on the fade, a staleness s sets the ask's weight 0.5 + 0.5 s and loosens its hold to 1.5^(1/(1-s)). By mesos the forms by days are a hair better than the fade in every kind (half 1 d: 10.87% vs 10.91%; scepter 18.3M before its 19M sale), but item by item they lose: 219 traded items closer / 301 farther (half 4 d 254 / 266, by usual gaps 140 / 380, by the sales' weighted age 193 / 327), equipment sales 76.5k closer / 100k farther. Most items sell slowly as a rule and their asks sit above where they sell, so leaning on asks when sales are old overprices more items than it fixes. And by the newest sale's age the scepter falls back to 13.1M right after the 19M sale (the sale makes it fresh again). Not a general improvement; the fade alone stays the recommendation.

Owner, next: "the +-50% from fair ask, why did we include it in the first place. which items benefitted the most". Added in f17eb12 (2026-11-30) for Gloves Accuracy Scroll: Intermediate (2040809, a stat scroll we trade): listings at 1.3-1.7M (12 x its ~120k sales) took its fair to 190-207k for days with the ask at 20% weight and 3+ asks; held, 115-139k; 10.90% -> 10.88% then. On today's fair (hold_benefit.py, hold_benefit_raw.txt) it touches few sales (scrolls 0.45%, NX 0.3%, equipment 4.6%); sale by sale it moves the fair closer more often than farther (scrolls 885 / 427, equipment 5,682 / 3,858, other stackables 1,907 / 882; NX even 337 / 346), but by mesos the traded kinds are a hair better without it (scrolls 9.88 vs 9.90, NX 6.69 vs 6.71, equipment 15.83 vs 15.90): it holds back a few dear real moves (the Fondue Scepter) and stops many cheap mispriced listings. By mesos its biggest "winner" is Mushroom Spore (junk: sales logged at 150-275k for a ~50 meso item, not traded); the scroll that prompted it looks hurt by mesos only because 4 of its 36 logged sales are those 1.66-1.75M listings disappearing.

Owner, next: the gloves scroll's book was bimodal (real 100-190k, scam 1.2-2.0M "for gloves attack 60%"), the scepter's one block moving up to ~2 x its sales; "i feel like there is a better formulation to capture the filter. assess". score_far.py (score_far_raw.txt; items_hook.py / equip_points.py now also keep the asks within 3 x / 5 x S, stall4 rebuilt) against today's hold:
- far asks dropped before the 10th percentile (over 3 x, outside 3 x / 5 x either way): worse; dropping asks shifts the percentile on tens of thousands of ordinary sales (scrolls 9.93%).
- the 10th-percentile ask counted in full within S / K .. S x K, ignored outside (K 2.5 / 3 / 5): gloves Nov 26-30 110k (today 135k, its sales ~103k), scepter 14.0M (today 12.3M); all 10.95-10.97% vs 10.97%, NX and equipment a hair better by mesos, scrolls a hair worse (9.91%); sale by sale more farther than closer (x5: scrolls 471 / 841, NX 409 / 511, equipment 3,912 / 5,628), traded items 122 / 137. Asks 1.5-5 x over the sales are more often overpriced listings than real moves: the hold catches those.
- today's hold kept, a far ask (outside 3 x / 5 x) ignored instead of held: gloves 110k, scepter unchanged; scrolls and equipment a hair worse by mesos (a far ask still says something about the price).
The scepter can't reach 19M by any ask filter: 0.5 x S + 0.5 x the 19.6M ask with S at 10M is 14M. Today's hold stays.
- (owner: "asks counted in full .1x to 10x") the 10th-percentile ask in full within S / 10 .. S x 10, ignored outside: all 10.95% vs 10.97%; scrolls 9.91% (worse), NX 6.69%, equipment 15.82%, Other 19.78% (better); sale by sale more farther than closer (scrolls 453 / 859, NX 399 / 521, equipment 3,878 / 5,662), traded items 119 / 140; gloves 115k middle but up to 344k (scam asks at ~9.5 x get in), scepter 14.0M.

Owner, 2026-12-02 (Brahma bought a Brown Skullcap at 15k on a 250k fair; its 100-300k sales were mesos transfers, its asks 150-450): "should we cap fairs at ... 10 percentile ... ask for all items. would that both fix this issue and be a good fair price fit for all items still?". score_cap.py (score_cap_raw.txt, stall4 parts): today's fair capped at the 10th-percentile ask changes 49% of sales' fairs; all 10.95% -> 11.11% (bias -3.7 -> -4.3%), scrolls 9.91 -> 10.05%, NX 6.68 -> 6.75%, Etc 6.14 -> 6.34%, other 19.78 -> 20.71%, equipment better 15.84 -> 15.67%; sale by sale more farther than closer in every kind (equipment 38k / 43k); traded items 215 / 298. The Skullcap 250k -> 742. Sales often clear above the 10th-percentile ask (buyers don't all find the cheapest shop), so the cap pulls most fairs under where things sell. The +-50% hold with the same cap: the same picture.
- (owner: "Yes, equipment only") score_cap_equip.py (score_cap_equip_raw.txt): equipment capped at the 10th-percentile ask changes 39% of its sales, closer 38.3k / farther 43.4k; by mesos 15.84 -> 15.67% (both halves better, bias +0.3 -> -1.1%): better for dear copies (1M-10M 9.39 -> 8.67%, 666 / 244), worse for 10k-100k ones (23.12 -> 23.69%, 18.3k / 25.8k); items 174 closer / 437 farther of 705. Only where the ask is under S / 5 (fair = that ask): 0.01% of sales, 5 closer / 16 farther, 15.84 -> 15.88%. The Skullcap 742 either way. Its 100-300k sales are real sold rows (game data), likely mesos transfers: one seller's identical copies sold together (junhuo 4 x 250k, NewSurgePP 2 x 100k).

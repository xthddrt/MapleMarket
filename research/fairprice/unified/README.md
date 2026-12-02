# One fair formula for every item (2026-12-01)

**THE CURRENT CHAMPION** for fair pricing (owner, 2026-12-01: "lets save this as the fair pricing current champion. and refit N, A and C on this unified fair next"). Not built into live yet: the Fair tab and the equipment table still run the old fairs. A new candidate must beat it on `score.py`'s table (every kind, by mesos) to replace it.

Owner: "i want equipment and nx and scrolls and etc to all have the exact same fair price formula ... see what formulation best gets fair price for all items meso weighted in terms of miss metric. for all our entire quote and sales history ... as good if not slightly better than the formulation that is currently used live".

## The formula (log prices)

    fair = 0.5 x S + 0.5 x A      when 1 or more asks,   else S
    S = the weighted middle of the last max(6 H, 20) sales, each weighing half as much every H sales back,
        H = the larger of 5 and a tenth of the sales in the 24 h before (3+ sales needed)
    A = the 10th percentile of the asks now up (each listing's latest reading in the last 6 h, not gone; the copy or
        listing being priced left out), held within S / 1.5 .. S x 1.5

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

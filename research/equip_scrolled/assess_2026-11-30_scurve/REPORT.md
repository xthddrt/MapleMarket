# Equipment buy S-curve, checked on all history (2026-11-30)

Owner: "can you check equipment discount rate s curve with all the data. as well as if it makes sense its so much lower
than all the other S-curves for the same 2% lowest. and can you see what are all the items that we would have bought if we
saw it as a quote and sale and all the ones close that we didn't and assess if we are modeling this suboptimally".

Nothing live was changed. Data: central database to 2026-11-30 22:04, the server's equipment state of 21:23 (245,877
equipment sales since 11-10, 1.13M listed copies since 11-15). Replay: every listing and price cut read from 11-15 to
11-28 (13.1 days; the last 2 days need their later sales to be judged). Profit "at our list" = 0.97 x the lower of our
list price and 0.98 x the middle of the next 5 identical sales, less the price paid. Run: `assess.py` (its printout:
`report_raw.txt`).

## a. The refit

| | floor | top | half-way | steepness | share at base 100k | 300k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|
| live | 0.300 | 0.844 | 419,784 | 4.93 | 0.30 | 0.39 | 0.68 | 0.80 |
| refit, all days (35,642 sales) | 0.303 | 0.963 | 504,073 | 4.06 | 0.30 | 0.37 | 0.63 | 0.80 |
| refit, first half of the days | 0.342 | 0.903 | 447,689 | 17.1 | 0.34 | 0.34 | 0.80 | 0.80 |
| refit, second half | 0.265 | 0.996 | 808,807 | 1.62 | 0.29 | 0.39 | 0.50 | 0.69 |

The refit is the live curve. The floor (about 0.3 x base up to ~300k) holds in both halves; where it climbs to 0.80
(base 400k to 2M) is unsteady, few sales there: the cheapest 2% sits at 0.79 then 0.58 of base (400-800k), 0.93 then 0.70
(800k-2M). No reason to change the numbers.

## b. Why equipment is lower

It is real. Equipment sells on its fair in the middle (1.01) but far wider around it:

| our list fair | sales | cheapest 2% of mesos sold under | cheapest 10% under |
|---|---|---|---|
| 60-100k | 12,709 | 0.24 x fair | 0.63 |
| 100-200k | 9,094 | 0.15 | 0.63 |
| 200-400k | 6,454 | 0.30 | 0.75 |
| 400-800k | 4,709 | 0.29 | 0.80 |
| 800k-2M | 1,757 | 0.56 | 0.87 |
| 2M+ | 919 | 0.84 | 0.96 |

Scrolls, NX and Etc at the same prices: their cheapest 2% is at 0.74-0.80 of fair (their curves).

Not an artefact:
- The chance N / (N + 2) is not counted twice: thin groups sell at 1.1-1.3 x their base, above the curve. A curve on the
  price level with the chance outside it buys the same (-0.4M).
- Not the offers: 99% of the fit's lots are sales; fitted on sales alone the curve is the same.
- Not a bad fair: after an offer under half its base, the next identical sales came at 0.97 of our list fair; none lost.

But the same "2%" means different things: for scrolls and NX it lands at the 0.80 cap, for equipment at 0.30 x base, far
inside what pays. And the base already carries equipment's own cuts (the chance, the cheapest unsold copy).

## c. What the live rule buys, and the near misses

| | count | paid | profit at our list | losing | never resold |
|---|---|---|---|---|---|
| offers read, at or under the bid (`bought.csv`) | 59 | 5.16M | +12.83M | 0 | 1 (0.18M) |
| offers read, up to 25% over the bid (`near_misses.csv`) | 44 | 22.85M | +4.32M | 5 (0.55M) | 2 (0.05M) |
| - of them where the S is under 0.80 | 28 | 6.33M | +2.70M | 3 (0.33M) | 2 (0.05M) |
| - of them at the 0.80 cap | 16 | 16.52M | +1.63M | 2 (0.22M) | 0 |
| sales seen at or under the bid (`sales_seen.csv`, 15.2 days) | 573 | 33.44M | +107.82M | 12 (0.05M) | 6 (0.20M) |
| sales seen up to 25% over, S under 0.80 | 173 | 21.38M | +20.06M | 4 (0.03M) | 1 (0.02M) |
| sales seen up to 25% over, at the cap | 56 | 68.33M | +9.06M | 8 (0.92M) | 0 |

- 57 of the 59 offers were read once and gone by the next visit; only 2 of the 573 cheap sales were read while still on
  offer. The deep bargains go before we read the shop: speed limits us there, not the bid.
- Good buys we leave: the 28 near misses under the cap (Serpent's Tongue 399,999 +657k, Steel Slain 499,999 +480k, two
  Blue Arten 289,000 +234k each, Dark Pilfer 38,888 +129k).
- Rightly left: the 16 at the cap (Olympus, Sai, Steel Slain at 0.9-1.0 of base: thin gain, the losers are here).
- Weak buys, none losing: Emerald Earrings 9,499 (next sales 10,000), Aqua Brace 22,222 (next 24,888), Cromi 178,000
  (no later identical sale).
- Our real buys since the rule went live (11-28 evening): 23, paid 1.68M, 21 sold for +5.57M (middle 3.2 h, none at a
  loss), 2 unsold (22k).

Bought, the 15 biggest (all 59 in `bought.csv`; "sales n" counts up to 60):

| when | item | stats | sales n | recent N | list fair | cheapest unsold | base | price | bid | profit at our list |
|---|---|---|---|---|---|---|---|---|---|---|
| 11-18 19:04 | Steel Slain | WATK42 s0 | 5 | 3.6 | 2,749,630 | 2,555,555 | 1,635,873 | 425,000 | 1,308,699 | 2,184,299 |
| 11-27 06:43 | Steel Slain | WATK34 s7 | 60 | 42.3 | 1,792,826 | 1,699,999 | 1,623,269 | 399,999 | 1,298,615 | 1,216,021 |
| 11-21 21:31 | Steel Slain | WATK34 s7 | 60 | 47.2 | 2,268,123 | 1,799,999 | 1,726,782 | 1,000,000 | 1,381,425 | 1,153,399 |
| 11-21 22:22 | Work Gloves | CR2 WDEF6 s5 | 60 | 54.2 | 650,326 | 350,000 | 337,544 | 1,499 | 148,032 | 568,860 |
| 11-22 02:51 | Black Napoleon | ACC4 LUK4 WDEF24 s5 | 4 | 2.4 | 781,295 | 899,999 | 426,644 | 188,888 | 248,786 | 553,161 |
| 11-18 19:00 | Work Gloves | CR2 WDEF7 s5 | 17 | 10.6 | 471,882 | 99,999 | 84,175 | 4,500 | 25,277 | 443,639 |
| 11-19 21:54 | Rower | WATK75 s7 | 12 | 8.2 | 586,125 | 500,000 | 401,981 | 158,888 | 218,387 | 397,891 |
| 11-28 00:37 | Sai | WATK68 s7 | 60 | 37.0 | 535,614 | 519,999 | 493,353 | 59,999 | 333,131 | 386,782 |
| 11-16 20:15 | Work Gloves | CR2 WDEF7 s5 | 15 | 12.3 | 460,232 | 444,999 | 382,695 | 99,999 | 195,643 | 337,470 |
| 11-28 07:07 | The Nine Dragons | WATK74 s7 | 57 | 17.4 | 736,256 | 744,444 | 660,351 | 400,000 | 522,841 | 299,369 |
| 11-26 20:19 | Serpent's Tongue | WATK71 s7 | 36 | 14.5 | 462,145 | 439,999 | 386,542 | 150,000 | 200,087 | 288,439 |
| 11-27 06:56 | Brown Sonata | LUK5 WDEF39 s7 | 29 | 8.2 | 435,240 | 700,000 | 349,547 | 155,555 | 159,774 | 257,664 |
| 11-26 02:47 | Dark Cleave | CR7 LUK4 WDEF18 s0 | 39 | 24.7 | 315,271 | 290,000 | 268,312 | 51,999 | 94,990 | 246,760 |
| 11-20 15:45 | Olympus | WATK70 s7 | 32 | 25.8 | 775,560 | 749,999 | 696,006 | 500,000 | 556,804 | 236,715 |
| 11-25 03:34 | Crescent Polearm | WATK72 s0 | 60 | 28.7 | 325,959 | 290,000 | 271,122 | 59,999 | 96,675 | 223,279 |

Near misses where the S is under 0.80 (all 44 in `near_misses.csv`):

| when | item | stats | sales n | recent N | list fair | cheapest unsold | base | price | bid | profit at our list |
|---|---|---|---|---|---|---|---|---|---|---|
| 11-25 20:18 | Serpent's Tongue | WATK79 s0 | 4 | 2.2 | 1,118,133 | 999,999 | 520,934 | 399,999 | 367,174 | 657,300 |
| 11-27 10:37 | Steel Slain | WATK34 s5 | 7 | 3.0 | 1,033,333 | 1,499,999 | 620,939 | 499,999 | 481,514 | 479,700 |
| 11-18 23:48 | Blue Arten | CR2 INT4 MATK8 MDEF10 WDEF8 s0 | 14 | 8.6 | 575,224 | 555,555 | 451,130 | 289,000 | 279,737 | 233,829 |
| 11-18 23:48 | Blue Arten | CR2 INT4 MATK8 MDEF10 WDEF8 s0 | 14 | 8.6 | 575,224 | 555,555 | 451,130 | 289,000 | 279,737 | 233,829 |
| 11-19 16:22 | Shinkita | WATK76 s0 | 11 | 8.6 | 728,699 | 749,999 | 591,379 | 500,000 | 449,229 | 192,579 |
| 11-26 22:29 | Work Gloves | CR2 WDEF7 s5 | 57 | 22.3 | 674,252 | 599,999 | 550,696 | 500,000 | 402,747 | 140,199 |
| 11-19 01:15 | Dark Pilfer | LUK5 WDEF35 s7 | 8 | 5.1 | 176,700 | 190,000 | 126,622 | 38,888 | 38,185 | 128,921 |
| 11-21 14:44 | Olympus | WATK70 s7 | 53 | 41.1 | 499,469 | 488,888 | 466,215 | 349,999 | 298,902 | 124,330 |
| 11-21 13:03 | Blue Calas | INT10 MDEF77 WDEF69 s10 | 6 | 4.5 | 158,885 | 169,999 | 109,786 | 39,999 | 33,027 | 87,920 |
| 11-22 14:38 | Aqua Brace | CR3 DEX4 WDEF18 s5 | 7 | 5.5 | 115,788 | 149,999 | 84,876 | 27,000 | 25,489 | 82,609 |
| 11-26 21:00 | Shinkita | WATK75 s0 | 47 | 23.6 | 672,683 | 599,999 | 553,136 | 500,000 | 405,604 | 79,866 |
| 11-27 08:20 | Olympus | WATK72 s7 | 60 | 41.1 | 558,998 | 544,444 | 519,178 | 450,000 | 365,036 | 72,829 |
| 11-27 08:20 | Olympus | WATK72 s7 | 60 | 41.1 | 558,998 | 544,444 | 519,178 | 450,000 | 365,036 | 72,829 |
| 11-22 01:13 | Dark Moon Shoes | EVA4 INT1 LUK3 MDEF12 SPD5 WDEF11 s0 | 13 | 7.9 | 118,199 | 89,999 | 71,837 | 24,000 | 21,565 | 71,060 |
| 11-28 10:04 | Bronze Crusader Helm | ACC5 DEX6 WDEF54 s7 | 16 | 5.7 | 86,401 | 155,555 | 64,002 | 21,999 | 19,210 | 60,062 |
| 11-21 10:43 | Brown Guiltian | INT4 MDEF20 WDEF20 s7 | 9 | 4.6 | 78,130 | 80,000 | 54,541 | 19,999 | 16,369 | 54,205 |
| 11-26 10:22 | Squishy Shoes | DEX2 INT1 LUK1 MDEF7 STR1 WDEF18 s5 | 60 | 22.1 | 76,458 | 69,999 | 64,201 | 20,000 | 19,270 | 51,294 |
| 11-17 10:46 | Black Napoleon | ACC4 LUK3 WDEF23 s5 | 51 | 42.9 | 79,377 | 75,000 | 71,661 | 25,000 | 21,512 | 50,368 |
| 11-24 01:18 | Brown Guiltian | INT4 MDEF23 WDEF20 s7 | 59 | 34.7 | 75,137 | 77,777 | 71,040 | 25,000 | 21,325 | 43,443 |
| 11-23 21:55 | Adamantium Knuckle | ACC1 CR3 DEX4 WDEF27 s5 | 44 | 28.0 | 74,800 | 30,000 | 27,997 | 10,000 | 8,402 | 32,248 |
| 11-26 11:54 | Marine Shadow Pants | DEX5 WDEF36 s7 | 25 | 10.3 | 70,304 | 79,999 | 58,854 | 19,999 | 17,664 | 27,531 |
| 11-24 01:48 | White Napoleon | ACC4 SPD4 WDEF22 s5 | 37 | 17.6 | 153,533 | 200,000 | 137,844 | 49,999 | 41,675 | 26,048 |
| 11-19 06:13 | Blue Avenger | DEX7 MP5 WDEF83 s10 | 13 | 9.9 | 60,252 | 74,999 | 50,102 | 18,500 | 15,036 | 17,623 |
| 11-19 00:31 | Olympus | WATK68 s7 | 13 | 8.9 | 1,059,259 | 799,999 | 653,248 | 599,999 | 515,524 | -30,590 |
| 11-26 21:21 | Lion's Fang | WATK74 s7 | 37 | 22.2 | 623,132 | 600,000 | 550,325 | 500,000 | 402,312 | -130,323 |
| 11-19 19:06 | Olympus | WATK69 s7 | 16 | 10.6 | 1,046,947 | 749,999 | 630,756 | 611,111 | 491,980 | -164,329 |
| 11-27 02:13 | Umber Shouldermail | STR6 WDEF79 s7 | 5 | 3.0 | 101,109 | 119,999 | 60,998 | 20,000 | 18,308 | - |
| 11-27 20:15 | Black Green-Lined Shoes | DEX5 EVA4 WDEF20 s5 | 4 | 2.2 | 164,429 | 200,000 | 86,394 | 31,000 | 25,946 | - |

## d. The shortlist, on the same replay

| rule | buys | paid | net (profit less never resold) | losing | never resold | halves |
|---|---|---|---|---|---|---|
| live | 59 | 5.16M | +12.65M | 0 | 1 (0.18M) | +7.81 / +4.84M |
| refit (same shape) | 58 | 5.00M | +12.39M | 0 | 1 (0.18M) | +7.81 / +4.58M |
| fitted on sales only | 64 | 5.29M | +12.96M | 0 | 2 (0.20M) | +8.01 / +4.95M |
| S on the price level, chance outside | 56 | 4.15M | +12.24M | 0 | 1 (0.18M) | +7.41 / +4.84M |
| **no S: bid = 0.80 x base** | 253 | 17.78M | **+21.66M** | 10 (0.20M) | 12 (0.48M) | +11.83 / +9.83M |
| half-step: the 5% curve (0.63 x base under 200k, 0.80 over) | 155 | 12.09M | +18.47M | 3 (0.08M) | 7 (0.31M) | +10.68 / +7.79M |

The shape is not the problem (the first three tie with live); the depth is. What the live rule leaves, by price / base
where the S is under 0.80: up to 0.4: 19 offers +0.99M; 0.4-0.5: 20, +0.98M; 0.5-0.6: 24, +1.03M; 0.6-0.7: 42, +2.50M;
0.7-0.8: 89, +3.51M (10 losing, 0.20M). Over 0.80 it thins out (0.8-0.9: 135 offers, 14.0M paid, +3.89M, 17 losing,
9 never resold): the 0.80 cap stays.

**Recommendation: for equipment drop the S and bid 0.80 x base** (base unchanged: min(our list fair, cheapest unsold) x
N / (N + 2)). +9.0M in 13.1 days over today's rule (+71%), in both halves, with no fitted number left.

What it costs: about 4x the equipment buys (19 a day against 4.5), the extra ones smaller (middle +36k each, paid 0.44 of
list fair). The thin ones are slow: N under 4: 40 buys, +1.8M, 10 never resold, the next identical sale about a day
away; N 8+: 115 buys, +5.4M, none stuck, 2.3 h. If the store's slots are the limit, the 5% curve is the half-step.

Not covered: the replay takes every offer read (others are quicker on the best), the store's slots and relisting work are
not counted, and offers priced over 0.8 x the sales' value are not in it.

## e. The curve with no losing buy and no never-resold buy (owner, 2026-12-01)

Owner: "whatever S curve you buy with must have zero losers and zero never resolds. so find the fit that gets me that
while maximizing total profit". Script `fit_zero.py`, printout `zero_fit_raw.txt`. Same replay and judge as above; the
253 copies offered at or under 0.80 x base hold 10 losing and 12 never-resold ones.

| rule | buys | paid | net | losing | never resold |
|---|---|---|---|---|---|
| live curve | 59 | 5.16M | +12.65M | 0 | 1 |
| best curve alone | 21 | 2.09M | +7.60M | 0 | 0 |
| N at least 4, curve 0.6805 / 1.3971 / 776,422 / 3.936 | 134 | 8.96M | +14.59M | 0 | 0 |
| N at least 6, curve 0.7130 / 0.8558 / 462,208 / 31.85 | 128 | 9.03M | +13.62M | 0 | 0 |
| N at least 8, curve 0.7118 / 0.8429 / 429,608 / 23.29 | 112 | 8.44M | +12.75M | 0 | 0 |

- The curve alone cannot do it: one never-resold buy (Cromi 178,000, base 1.02M, N 3.6) sits at 0.17 x base, so a rising
  curve must stay under 0.17 up to 1M.
- Never resold is a thin-group matter, not a price matter: all 12 have N under 6, 11 of them under 4. 8 of the 12 were
  bought in the replay's last two days and had 2-3 days to resell.
- The losing buys all sit at 0.71-0.80 x base, so with the thin groups out the curve is about 0.71 x base up to 400k
  and 0.80 from 470k.
- Held-out days: the first half's fit kept the second half at zero for N at least 6 and let one never-resold through for
  N at least 4; the second half's fit let 2 losing buys through in the first half for both. Zero in the replay is not a
  promise of zero on new days.

### A buy condition for each N (owner, 2026-12-01: "why choose a N at all ... why not have a different buy condition for each different N")

`fit_zero.py <scratch> byN`, printout `zero_byN_raw.txt`. The N of section e was picked from 4, 6 and 8, not fitted.

Never resold by the group's recent sales N (copies offered at or under 0.80 x base): N under 2: 4 of 10; 2-3: 4 of 18;
3-4: 3 of 20; 4-6: 1 of 28; 6-8: 0 of 21; 8 and up: 0 of 156. They sit at every price from 0.17 to 0.79 x base, so no
price curve separates them; only N does.

| rule | buys | net | losing | never resold |
|---|---|---|---|---|
| a flat share per band of N, thinner never looser (under 4: 0.17, 4-6: 0.68, 6 up: 0.71) | 145 | +14.69M | 0 | 0 |
| one formula: min(0.80, S(base)) x base x 1 / (1 + (A / N)^k), six numbers fitted | 143 | +14.92M | 0 | 0 |

The formula's fit: S 0.7131 / 0.9819 / 470,785 / 57.5 (0.71 to 400k, 0.80 from 480k), A 4.184, k 10.61; the factor is
0.03 at N 3, 0.38 at 4, 0.87 at 5, 0.98 at 6, 1.00 from 8. So a condition per N turns into a cut between N 4 and 5 by
itself. Where the cut sits rests on three items (Cromi N 3.6, Olympus N 5.5, Blue Avenger N 4.8): fitted on the first
half alone it lands at N 2 and lets 6 never-resold buys through in the second half.

### The simplest rule with no bad buy (owner, 2026-12-01: "just give me the most simple formulation possible that has no unsold and no loss trades that maximizes profit")

`fit_zero.py <scratch> simple`, printout `zero_simple_raw.txt`. The owner turned the fitted N factor down ("the
formulation already has N and now you are adding another layer of complexity above it").

| rule | numbers | buys | net | losing | never resold |
|---|---|---|---|---|---|
| live: min(0.80, S(base)) x base, 3+ identical sales | 5 | 59 | +12.65M | 0 | 1 |
| **0.68 x base, only if N at least 4** | 2 | 130 | +14.02M | 0 | 0 |
| 0.71 x base, only if N at least 6 | 2 | 124 | +13.10M | 0 | 0 |
| s x fair, only if N at least n (no N / (N + 2)): best 0.57, N 5.75 | 2 | 108 | +12.42M | 0 | 0 |
| the live N term alone, A refitted: s x fair x N / (N + A), best A 23, s 0.80 | 2 | 55 | +7.25M | 0 | 0 |
| the live formula, all five numbers refitted, best A 12 | 5 | 44 | +10.02M | 0 | 0 |

The N already in the formula cannot do it alone: N / (N + A) is too gentle, so an A large enough to stop the N 3.6 buy
also halves the bid at N 12. The S-curve adds little once the thin groups are out (+0.5M, from 3 buys over 400k).
The best cut is anything from 3.6 to 4 (3.75: +14.28M); 4 is the round number above the Cromi.

### A price for every group (owner, 2026-12-01: "for these items there should be a price at which i buy them. at the minimum i should be willing to buy them for like 30% of fair or so")

`fit_zero.py <scratch> every 4`, printout `zero_every_raw.txt`. The owner turned the cut on N down: of the ten
highest-value groups only three have N of 4 or more.

The cut came from a label, not from the market. Thin groups (N under 4) that did resell took up to 4 days (90% within
73 h), and 8 of the 12 never-resold buys had under 4 days before the data ended (the Cromi 2.7). So a buy is judged only
if the data runs 4 days past it: 181 copies in 10.8 days, 4 never resold (Wizard Wand 9,999, Dark Pilfer 35,000, Blue
Calas 49,999, Olympus 30,000) and 10 losing.

fair = min(our list fair, the cheapest unsold copy).

| rule | buys | paid | net | losing | never resold |
|---|---|---|---|---|---|
| live: min(0.80, S(base)) x base, base = fair x N / (N + 2) | 38 | 3.61M | +9.18M | 0 | 0 |
| 0.68 x base, only N at least 4 | 92 | 5.49M | +9.42M | 0 | 0 |
| 0.48 x base, every N | 58 | 2.35M | +8.90M | 0 | 0 |
| **0.80 x fair x N / (N + 5), every N** | 98 | 6.26M | +12.32M | 0 | 0 |

The last one is the live formula with the S-curve gone and the 2 made 5 (the search's best: s 0.798, A 4.75, +12.44M).
Share of fair bid: N 1: 0.13, N 3: 0.30, N 6: 0.44, N 15: 0.60, N 30: 0.69. In the last 4 days (not judged) it buys 46:
43 resold since (+5.09M), 3 not yet (Cromi 178,000, Umber Shouldermail 20,000, Black Green-Lined Shoes 31,000).
Halves: the first half's fit (0.779, 3.5) let 1 never-resold buy through in the second; the second half's fit kept the
first at zero. On high-value groups it bids under live (live is 0.80 x N / (N + 2) of fair over a 700k base).

### A cost per buy trip (owner, 2026-12-01: "i like it but the thing is i do want more of a discount for cheaper items than for more expensive items. as there is inherently a cost to each buy trip. so factor that in")

`fit_zero.py <scratch> trip`, printout `zero_trip_raw.txt`. bid = 0.80 x fair x N / (N + A) - C, C the cost of a trip in
mesos; for each C the best A with no losing and no never-resold buy, on the same 10.8 judged days.

| trip cost C | A | buys | paid | net | net after C per buy | middle profit a buy |
|---|---|---|---|---|---|---|
| 0 | 5 | 98 | 6.26M | +12.32M | +12.32M | 57k |
| 5,000 | 3.75 | 97 | 7.09M | +12.85M | +12.36M | 62k |
| **10,000** | 3.5 | 86 | 6.72M | +12.51M | +11.65M | 69k |
| 20,000 | 2.75 | 65 | 5.41M | +11.46M | +10.16M | 87k |
| 30,000 | 2.25 | 55 | 4.90M | +10.81M | +9.16M | 91k |
| 50,000 | 2 | 29 | 4.03M | +9.04M | +7.59M | 204k |

The cost takes the tiny buys out (the 9,999 Wizard Wand that held A at 5), so A comes down and everything bigger is bid
higher. With C 10,000 and A 3.5 the bid as a share of fair, at fair 60k / 150k / 500k / 3M: N 3: 20 / 30 / 35 / 37%;
N 6: 34 / 44 / 49 / 50%; N 15: 48 / 58 / 63 / 65% (live: N 3: 18 / 18 / 23 / 48%; N 15: 26 / 27 / 53 / 71%).
The other one-number form, x fair / (fair + K), does no better (K 10,000: +12.81M; K 50,000: +11.65M) and has no meaning
in mesos. The buy log holds no trip times, so C is the owner's number; the replay's net is flat from 0 to 10,000 and
falls after.

### The listing cost: how long equipment at fair takes to sell (owner, 2026-12-01: "the opportunity cost of an item is not just the trip buy cost but also list cost. so see how long it takes for an item to sell at fair and add that into your simple formulation as a value")

`time_to_sell.py <scratch>`, printout `time_to_sell_raw.txt`. Copies first read listed within 10% of their fair (3+
identical sales) and seen sold at no less than 0.9 x that price; hours from the first reading to the sale seen (an
upper bound: one look at a shop to the next).

| fair | sold | middle | three quarters within | 90% within |
|---|---|---|---|---|
| 20-60k | 3,092 | 9.9 h | 22.4 h | 45.5 h |
| 60-100k | 610 | 9.8 h | 22.2 h | 38.0 h |
| 100-200k | 619 | 8.8 h | 22.1 h | 45.8 h |
| 200-400k | 471 | 10.5 h | 23.1 h | 44.6 h |
| 400-800k | 514 | 11.6 h | 24.2 h | 47.5 h |
| 800k-2M | 224 | 8.6 h | 20.8 h | 36.7 h |
| 2M and up | 182 | 8.8 h | 17.8 h | 39.5 h |

No trend with the price. By the group's identical sales so far (fair 60k+): 3-5: 14.9 / 32.7 / 78.0 h; 5-10: 10.8 /
27.3 / 53.0; 10-20: 9.3 / 20.7 / 37.3; 20 and up: 9.7 / 21.1 / 38.4. The replay's own buys wait 11-15 h on average for
the next identical sale at every fair (middle 2-5 h). Only 5-9% of the listings at fair are ever seen sold at that
price, the same at every price; the rest leave unseen.

So the listing cost is one slot for about half a day whatever the price: a fixed amount per buy, like the trip.
bid = 0.80 x fair x N / (N + A) - C, C = trip + listing. The slot's value: the store is full (18 of 18, 2026-12-01
03:58) and the buyer's log shows about 9.7M of expected profit a day (11-28 to 11-30), 540k a slot-day at the average
(22k an hour: an upper bound); the weakest rows listed are scrolls at 17-40k, what a freed slot would hold now.

With the live N term kept (A 2), on the 10.8 judged days (live: 38 buys, +9.18M):

| C | buys | paid | net | losing | never resold | net after C a buy |
|---|---|---|---|---|---|---|
| 30,000 | 60 | 5.47M | +11.19M | 1 | 0 | +9.39M |
| **35,000** | 44 | 4.69M | +10.27M | 0 | 0 | +8.73M |
| 40,000 | 39 | 4.38M | +9.84M | 0 | 0 | +8.28M |
| 50,000 | 29 | 4.03M | +9.04M | 0 | 0 | +7.59M |
| 100,000 | 12 | 2.18M | +6.38M | 0 | 0 | +5.18M |

bid = 0.80 x fair x N / (N + 2) - 35,000 is the live rule with its S-curve replaced by one flat cost: clean from
35,000 up, the same bids as live on expensive groups (less 35,000), nothing bid where 0.80 x base is under the cost.

### Does the flat-cost rule carry over to scrolls, NX and Etc? (owner, 2026-12-01: "can you see if this generalizes to all items we trade and not just equipments. does this fit better for everything?")

Standing equipment proposal: bid = 0.80 x fair x N / (N + 3.5) - 10,000. Checked without the deviation replay (its load
needs 4-6 GB; swap was full and the app had been OOM-killed at 03:20), so this is shape and our own buys only.

The live curves as a flat cost a unit, (0.80 - share) x fair:

| kind (live curve) | 10k | 20k | 30k | 50k | 100k | 200k | 300k | 500k | one cost that tracks it best |
|---|---|---|---|---|---|---|---|---|---|
| stat scrolls (0.28 / 0.81 / 10,900 / 1.62) | 2.7k | 2.7k | 2.3k | 1.6k | 0.4k | 0 | 0 | 0 | 2,600 (share off by 0.014) |
| Etc (0.6812 / 0.8061 / 28,698 / 2.992) | 1.1k | 1.7k | 1.6k | 0.7k | 0 | 0 | 0 | 0 | 1,400 (off by 0.011) |
| NX (0.74 / 0.88 / 587,300 / 2.44) | | | | 3.0k | 5.8k | 10.1k | 11.2k | 1.8k | 4,100 (off by 0.020) |

So the scroll and Etc curves, fitted on the cheapest 2%, already are 0.80 x fair less a flat cost; NX's is nearly a
flat share (0.74), its implied cost rising with the price to 300k.

Our real buys (buyer's log, 2026-11-25 to 12-01: 514 lots in 439 trips, expected profit at our list), under a flat cost
taken off 0.80 x fair x units:

| kind | lots | middle expected profit a lot | cost 5,000 keeps | cost 10,000 keeps | cost 20,000 keeps |
|---|---|---|---|---|---|
| stat scrolls | 302 | 18k | 71% of lots, 94% of profit | 49%, 86% | 26%, 74% |
| NX | 126 | 39k | 97%, 100% | 83%, 97% | 50%, 89% |
| equipment | 71 | 120k | 97%, 100% | 97%, 100% | 94%, 100% |
| Etc | 13 | 11k | 38%, 53% | 8%, 15% | 0%, 0% |
| every trip | 439 | 34k a trip | 81% of trips, 98% | 64%, 95% | 45%, 89% |

Only what a flat cost would drop from the live buys; what it would add, and the N term on these kinds (their fair needs
10+ sales, N not in the log), need the replay of the offers (scurve_share_compare.replay on the deviation lots).
research/optimize/stackable_floor/README.md (2026-11-26) measured a trip at 1.7 minutes of closed store, about 3,400 of
sales then.

### The losing-buy judge, checked on real buys and fixed (2026-12-01)

Owner: "there wasn't any real losing buys. then why did your table early show live s-curve have losing buys??? the
losing buy logic must be faulty. investigate and fix it."

- Real record (`real_losers.py`, the buyer's buys.jsonl against store_sales.jsonl and npc_sales.jsonl): 544 buys from
  11-25 to 12-01, none lost money (the one NPC sale under cost was a manual decision, left out). They sold in 1.2 h
  (middle; 90% within 9.6 h) at 0.977 of fair before the fee.
- The judge's fault: it priced the resale at the middle of the item's next 5 sales. Right after a dumped lot those are the
  dump itself, so a good buy looked like a loss by the fee. On 221 real buys it put 14 lots 10%+ under what they sold for
  and called 1 a loss.
- The fix (`flat_cost_all_kinds.py`): a unit resells at 0.97 x 0.98 x the lower of fair and the middle of the item's sales
  in the next 24 h (at least its next 5). On the real buys: within 2% of what each got, none called a loss.
- The fix does not clear the live curve in the replay, it finds more: 163 losing buys of 925 (lost 3.1M). They are real
  price falls in two stretches the real buyer never traded: 11-18 to 11-20, the market-wide fall in the data's first week
  (106), and 11-25, NX sets on the day they came out (51, every one on an item in its first day). The replay's judged
  window ends 11-26 07:06; real buying began 11-25 00:41 and made 18 buys in the overlap, none in the new sets. On the
  other days live has 6 losing buys of 280.

### A and B per kind (owner, 2026-12-01: "per each category you can choose a and b ... that maximizes profit while having no losing trades")

bid for a lot = 0.80 x fair x N / (N + A) - B, fitted per kind on all 14.7 judged days with the fixed judge
(`fit_ab.py`, `fit_ab_raw.txt`); no losing and no never-resold buy in any row:

| Kind | A | B | Buys | Paid | Net | Live S-curve there |
|---|---|---|---|---|---|---|
| Stat scrolls | 25 | 750 | 1,692 | 17.68M | +14.91M | 563 buys, +11.55M, 81 losing (1.29M) |
| NX | 3.5 | 12,500 | 79 | 9.22M | +5.91M | 333 buys, +6.59M, 82 losing (1.81M) |
| Etc (seven) | 0 | 0 | 50 | 3.94M | +0.85M | 29 buys, +0.77M, 0 losing |
| Equipment | 3.5 | 10,000 | 86 | 6.72M | +12.51M | 38 buys, +9.18M, 0 losing (its own replay, 10.8 days, not rerun) |

Held out (one half's pair on the other half): scrolls 120 losing buys worth 0.02M one way, none the other; NX 1 and
none. Scrolls' pair makes three times live's buys; at a real 5,000 a buy A 20, B 3,000 (344 buys, +11.43M) nets more.
Lots are the light run's (quote ids, repeats dropped by a 24 h rule), Etc on 50 offers only.

### A and B per kind on all data, measured then solved (2026-12-01, supersedes the table above)

Owner: "i want it to be fitted over all data ... a good thorough search backed by a logical intuitive reasoning (so don
just search all pairs and overfit that way)". `fit_ab.py`, printout `fit_ab_raw.txt`.

- **Data:** the fair export brought up to 12-01 03:17 (a scratch copy of the 11-30 lean state, refreshed: 158 s,
  629 MB). An item selling 5+ times a day is judged with one day after the offer, any other with four: scrolls 12,574
  lots (11-11 to 11-30), NX 833, Etc 89; equipment its own rows, 182 lots with 4+ days after (11-16 to 11-26).
- **A missing live rule put in:** the trigger cuts a new NX item's fair (half at first sight, halving every 12 h,
  buy_rule.new_nx_share, owner 2026-11-25). The replay of the live curve had left it out: its 51 release-day losing
  buys on 11-25 are gone with it. The proposal bids on the same cut fair.
- **A, measured:** the share of lots that lose at a flat 0.80 x fair falls with N in every kind (scrolls 41-70% under
  8 sales, 15-17% at 64-256, 0.3% over 512; NX 20% at 8-16, 0% over 512; equipment 16% at 2-4, 0% over 16), after the
  first week too (scrolls from 11-21: 17%, 7%, 2%, 3%, 0.3%). The low end (5%) of resale / fair follows
  0.87 x N / (N + 37) for scrolls, 0.90 x N / (N + 3.2) for NX, N / (N + 7.5) for equipment.
- **B, solved:** for each A the smallest B with no bad buy is the largest margin among the bad lots, + 1: one best B per
  A, so the search is a line over 100 values of A. The pick is the middle of the stretch within 5% of the line's top.
- **Held out:** each day left out, the pick made on the others.

| Kind | A | B | Buys (a day) | Paid | Net | Live S-curve | Stretch within 5% | Held out |
|---|---|---|---|---|---|---|---|---|
| Stat scrolls | 40 | 500 | 2,971 (160) | 31.09M | +29.13M | 819 (44), +25.33M, 81 losing (1.29M) | A 18-82 | 6 losing of 3,429, under 0.01M |
| NX | 4.5 | 100 | 457 (25) | 25.68M | +17.27M | 284 (16), +16.34M, 7 losing (0.32M) | A 2.2-8.7 | 4 losing of 495, 0.01M |
| Etc (seven) | 0.5 | 0 | 85 (6) | 5.19M | +1.35M | 52 (4), +1.18M, 0 losing | A 0-1.2 | 0 losing (no bad lot in the data) |
| Equipment | 4 | 1,500 | 103 (10) | 7.38M | +12.77M | 38 (4), +8.98M, 0 losing | A 3.4-4.5 | 2 losing (0.02M), 1 never resold of 111 |

Scrolls' gain is from 3.6 times live's buys, 2,343 of them netting under 5,000 each; at live's pace (B 2,000: 762 buys,
+23.74M) it earns less than live with no losing buy. From 11-21 on alone the live scroll curve has no losing buy either
(418 buys, +18.04M; the pair there 2,072 buys, +20.42M). Equipment's narrow stretch: A 5, B 0 is the next safer pair
(99 buys, +12.11M).

### The floor on B, and A and B above it (2026-12-01, the standing proposal)

Owner: "for C value, there is a floor. the floor is cost of the trip to go buy it and the cost of listing it and holding
a slot up ... first estimate what is the true floor opportunity cost. and use that as a limit when you look for optimal
a, C pairs for each category of items".

**The floor** (`floor_cost.py`, `floor_cost_raw.txt`; the buyer's logs, 551 real buys over 6.3 days):

- A buy takes the store down 79 s on average (54 s middle), and the store sells next to nothing in its first 2 minutes
  after opening again (0.3 and 1.6 sales an hour in a session's first and second minute, 7-9 from then on): a trip
  stops all 18 slots for 3.3 minutes, 1.0 slot-hour.
- A bought lot then holds one slot until sold: scrolls 2.4 h on average, NX 3.4 h, equipment 7.0 h.
- A slot-hour costs something only while the store is full and another lot waits: 18 or more lots were held 29% of the
  time (14.4 on average). What waits is the weakest of what we hold: the weakest quarter of our lots earns 7,100 an
  hour held. So a slot-hour costs 0.29 x 7,100 = 2,080.
- Floor = trip 2,070 + slot: scrolls and Etc 7,100, NX 9,200, equipment 16,700. Used: 7,000 / 9,000 / 17,000.
  (The owner's slot charges of 2026-10-17, the same idea: scroll 6,000, NX piece 15,000.)

**A and B with B never under the floor** (`fit_ab.py ... floor`, `fit_ab_floor_raw.txt`; the method of the section
above, and of the stretch within 5% of the best the A nearest the measured one):

| Kind | A | B | Buys (a day) | Paid | Net | After the floor a buy | Live S-curve: buys, net, after the floor |
|---|---|---|---|---|---|---|---|
| Stat scrolls | 24 | 7,000 | 241 (13) | 15.10M | +21.10M | +19.41M | 819 (44), +25.33M with 81 losing, +19.60M |
| NX | 3 | 9,000 | 154 (9) | 13.86M | +14.34M | +12.95M | 284 (16), +16.34M with 7 losing, +13.78M |
| Etc (seven) | 0 | 7,000 | 13 (1) | 2.39M | +0.76M | +0.67M | 52 (4), +1.18M, +0.81M |
| Equipment | 3.5 | 17,000 | 65 (6) | 5.36M | +11.15M | +10.04M | 38 (4), +8.98M, +8.34M |

No losing and no never-resold buy in any proposed row. Stretch within 5% of the best: scrolls A 7-24, NX 0.9-4.2,
equipment 2.2-3.6. Held out a day at a time: NX 0 losing of 153; equipment 2 losing (0.02M) of 70; scrolls 12 losing
(0.73M) of 274, on the day prices fell when that day is the one left out (live there: 81 losing, 1.29M). Etc has 89
lots and no bad one: nothing to fit A on.

### Last 7 days, live against the proposal (2026-12-01)

Owner: "what is total profit of last 7 days of each based on buys expected on the quotes that were really seen".
`last7.py`, `last7_raw.txt`: every offer first seen from 11-24 03:17 to 12-01 03:17 (equipment: its rows' last 7 days,
to 11-28), the buys each rule makes, profit expected at our list price (0.97 x 0.98 x fair - price).

| Kind | Live buys | Live paid | Live expected | Proposed buys | Proposed paid | Proposed expected |
|---|---|---|---|---|---|---|
| Stat scrolls | 402 | 34.69M | +25.34M | 193 | 12.03M | +19.60M |
| NX | 184 | 17.60M | +15.06M | 128 | 12.41M | +13.56M |
| Etc (seven) | 47 | 8.28M | +2.04M | 16 | 6.70M | +1.62M |
| Equipment | 30 | 1.89M | +6.85M | 45 | 2.73M | +8.36M |
| Total | 663 | 62.46M | +49.29M | 382 | 33.87M | +43.14M |

After the floor cost of every buy: live +43.98M, proposed +39.76M. Resale so far: live 3 losing scroll buys, proposed
none. (The real record of the same days: 551 buys, 40.1M paid, about 49M expected.)

### Two accounts taking turns: the floor, and A and C above it (2026-12-01, the standing proposal)

Owner: "say there is actually two accounts ... one buy all the buy order for a while then one store set up and the other
swap. what will be the C cost for buy trips and store listing cost then for floor. re-assess. and quanitfy".

**The floor** (`two_accounts.py`, `two_accounts_raw.txt`: the 553 real buys replayed at their real times, each lot
needing the selling time it really took, the store standing 16 h in 24; the accounts swap when the buyer's bag would fill
4+ more of the 18 slots than the seller's stock does, a swap taking 5 minutes):

- **The trip: about 35 mesos.** No store closes for it. It costs the buyer's time only: 5.5 orders an hour x a 20 s
  trip is a 3% chance another order waits half a trip, against 7.7% of orders lost to others now over about a minute.
- **The swap: about 260 a buy.** 12.8 swaps a day (a turn of 1.9 h), each stopping 18 slots for 5 minutes, shared by a
  turn's buys.
- **The slot.** The seller has 18+ lots 16.7% of the time (one account now: 29%; one always-standing store with no
  swap: 19.7%), so a slot-hour costs 0.167 x 7,100 = 1,190 (now 2,060): scrolls and Etc 2,860, NX 4,050, equipment 8,330.
- **Floor: scrolls and Etc 3,150, NX 4,340, equipment 8,620** (one account: 7,000 / 9,060 / 16,480). Used: 3,000 /
  4,500 / 8,500. Swapping at 2, 6 or 9 slots instead of 4 moves the full share between 14% and 20%.
- Not in the floor: a lot waits in the buyer's bag until its account is the store, so buy to sale takes 4.7 h on average
  against 3.1 h on one always-standing store.

**A and C with C never under that floor** (`fit_ab.py ... floor:3000,3000,4500,8500`, `fit_ab_floor2_raw.txt`), all
judged data; no losing and no never-resold buy in any proposed row:

| Kind | A | C | Buys (a day) | Paid | Net | After the floor a buy | Live: buys, paid, net, after the floor |
|---|---|---|---|---|---|---|---|
| Stat scrolls | 32 | 3,000 | 528 (28) | 19.36M | +23.45M | +21.87M | 819 (44), 49.48M, +25.33M with 81 losing, +22.87M |
| NX | 3 | 4,500 | 227 (13) | 18.69M | +15.78M | +14.76M | 284 (16), 29.11M, +16.34M with 7 losing, +15.06M |
| Etc (seven) | 0.3 | 3,000 | 29 (2) | 3.27M | +0.98M | +0.89M | 52 (4), 4.31M, +1.18M, +1.02M |
| Equipment | 4 | 8,500 | 83 (8) | 6.22M | +12.01M | +11.31M | 38 (4), 3.61M, +8.98M, +8.66M |

Held out a day at a time: NX 0 losing of 224, equipment 2 (0.02M) of 89, scrolls 22 (0.79M) of 588 (the day prices fell,
left out; live 81 and 1.29M).

**Last 7 days** (`last7.py ... "32,3000;3,4500;0.3,3000;4,8500"`, `last7_two_accounts_raw.txt`), expected at our list:

| Kind | Live buys | Live paid | Live expected | Proposed buys | Proposed paid | Proposed expected |
|---|---|---|---|---|---|---|
| Stat scrolls | 402 | 34.69M | +25.34M | 358 | 15.42M | +21.29M |
| NX | 184 | 17.60M | +15.06M | 178 | 17.31M | +15.01M |
| Etc (seven) | 47 | 8.28M | +2.04M | 32 | 7.31M | +1.82M |
| Equipment | 30 | 1.89M | +6.85M | 58 | 3.21M | +9.01M |
| Total | 663 | 62.46M | +49.29M | 626 | 43.25M | +47.12M |

After the floor a buy: live +46.86M, proposed +44.66M.

### Two accounts, each its own store, no hand-over: the floor, and A and C above it (2026-12-01, the standing proposal)

Owner: "no there won't be any swaps. each account will only list and sell what they buy. so re-assess the floor c in that
case. assuming both accounts has full meso buy all all the buy orders". (Supersedes the turn-taking section above.)

**The model** (`two_stores.py`, `two_stores_raw.txt`): both accounts keep a store; an order goes to the account holding
fewer lots; that store is down 3.3 minutes (the trip and its restart), the other stands. The replay (the 553 real buys at
their real times, each lot needing the selling time it really took) is set so one account gives today's store: 30% of
the time 18+ lots (really 29%), 15.2 lots held (14.4).

**The cost is the same one, a slot-hour while the account's 18 slots are full** (0 while it has room: the sale comes
minutes later), now on half the lots and half the trips each:

| Buys a day | An account holds 18+ lots | Floor: scrolls and Etc | NX | Equipment |
|---|---|---|---|---|
| 88 (today's) | 0.4% | 100 | 140 | 250 |
| 131 (x 1.5) | 13.3% | 3,200 | 4,140 | 7,530 |
| 175 (x 2) | 30.4% | 7,330 | 9,490 | 17,280 |

At today's buys the floor is next to nothing, but a rule fitted at no floor makes three times live's buys, which fills
both stores (52%). The floor is where the two meet: a rule fitted at it makes the buys that give it. That is at about
7% full, 1.1 to 1.25 times live's buys: **scrolls and Etc 2,000, NX 2,500, equipment 4,500** (the 8% point, rounded).

**A and C with C never under that floor** (`fit_ab.py ... floor:2000,2000,2500,4500`, `fit_ab_floor3_raw.txt`), all
judged data; no losing and no never-resold buy in any proposed row:

| Kind | A | C | Buys (a day) | Paid | Net | Live: buys, paid, net |
|---|---|---|---|---|---|---|
| Stat scrolls | 32 | 2,000 | 845 (46) | 22.74M | +25.03M | 819 (44), 49.48M, +25.33M with 81 losing |
| NX | 3 | 2,500 | 276 (15) | 21.72M | +16.57M | 284 (16), 29.11M, +16.34M with 7 losing |
| Etc (seven) | 0.4 | 2,000 | 40 (3) | 3.64M | +1.07M | 52 (4), 4.31M, +1.18M |
| Equipment | 4 | 4,500 | 97 (9) | 7.09M | +12.58M | 38 (4), 3.61M, +8.98M |
| Total | | | 1,258 | 55.19M | +55.25M | 1,193, 86.51M, +51.83M |

Held out a day at a time: NX 0 losing of 272, equipment 2 (0.02M) of 99, scrolls 23 (0.79M) of 912 (the day prices fell,
left out; live 81 and 1.29M).

**Last 7 days** (`last7.py ... "32,2000;3,2500;0.4,2000;4,4500"`, `last7_two_stores_raw.txt`), expected at our list:

| Kind | Live buys | Live paid | Live expected | Proposed buys | Proposed paid | Proposed expected |
|---|---|---|---|---|---|---|
| Stat scrolls | 402 | 34.69M | +25.34M | 505 | 17.20M | +22.18M |
| NX | 184 | 17.60M | +15.06M | 213 | 20.12M | +15.79M |
| Etc (seven) | 47 | 8.28M | +2.04M | 40 | 7.52M | +1.89M |
| Equipment | 30 | 1.89M | +6.85M | 69 | 3.66M | +9.75M |
| Total | 663 | 62.46M | +49.29M | 827 | 48.51M | +49.61M |

### Our own sale speed against the expected one, and the list price by kind (2026-12-01)

Owner: "assess given all our actual sales data vs buy data the timeline between selling an item and the fair price we
list it at and see if we are selling faster or slower than what we expected"; "what should the ideal sell price be set
at per category? is it still a blanket 2% for all and what are we doing for equipments? should it be paramterized with
N value as well? again the aim is to maximize profits".

**Our speed** (`our_sell_speed.py`, `our_sell_speed_raw.txt`: 552 bought lots, 11-25 to 12-01, matched to the store's
sales; hours from the buy to the lot's last unit sold). Expected: research/sell_price/README.md, the study behind the
2% rule (market rows 11-15 to 11-25: a single unit at 0.95-0.99 of fair, middle hours).

| Kind | Sold | Got / fair | Our hours: middle (store standing), three quarters, 90% | Expected middle | Ours / expected | Sold in 24 h |
|---|---|---|---|---|---|---|
| Stat scrolls | 323 | 0.978 | 1.1 (0.8), 2.7, 5.9 | 1.6 | 0.66 | 100% |
| NX | 124 | 0.978 | 1.4 (1.1), 3.5, 8.7 | 1.6 | 0.88 | 99% |
| Equipment | 67 | 0.973 | 2.7 (2.3), 7.6, 20.4 | 9.5 | 0.29 | 94% |

The dearer the item the further ahead: at a fair of 300k+ scrolls take 0.7 h (expected 1.3), NX 0.6 h (2.9), equipment
1.9 h (9.7). The price got is the same against the fair at the sale as at the buy (0.978): fair did not move under us.

**Equipment by N** (identical sales when bought, found by item, seller and price in the lean state): N 16+: 37 sold,
middle 2.4 h, all within 24 h, 11% priced down under 0.9 of fair; N 6-15: 9 sold, 2.9 h, 11%; N 3-5: 6 sold and 3
unsold (oldest 5.3 days), got 0.90 of fair (middle), half priced down, 67% within 24 h. Not found: 15 sold, 8.1 h.
Today's rule: 2% under the copy's fair (with under 10 identical sales the lower of that and the cheapest identical
copy listed), and after 24 h unsold the lowest of fair and the cheapest identical offer (store.py UNSOLD_H).

**The price that earns most** (`best_list_price.py`): value of listing at r x fair = 0.97 x r x fair - (a slot-hour's
cost) x (hours to sell at r), our hours at 0.98 scaled by the market's shape (0.95-0.99: 1.6 h, 0.99-1.01: 3.1 h,
1.01-1.05: 12.2 h; equipment 9.5 / 9.7 / 9.7 h). The 2% rule was set on 2026-11-25 with about 60,000 mesos, when a day
of waiting cost a large share of an item's value; now it costs a slot-hour (2,060 with one account, about 500 with two
accounts and a store each).

| | Scrolls | NX | Equipment (N 6+) |
|---|---|---|---|
| One account | 0.98 under 300k; at fair 300k-1M; +3% over 1M | 0.98 under 1M; at fair from 1M; +3% from 3M | +3% from a fair of 50k |
| Two accounts | 0.98 under 100k; at fair 100k-300k; +3% from 300k | 0.98 under 100k; at fair 100k-1M; +3% from 1M | +3% from a fair of 20k |

On the 515 lots sold in these 6.3 days that would have added about 1.44M with one account (scrolls 0.22M, NX 0.42M,
equipment 0.80M), 2.41M with two (0.74M, 0.86M, 0.82M): 3% and 5% of the 45.4M realised.

Limits: we have only ever listed at 0.98, so everything above it is the market's shape, not ours (rows sellers chose;
few old stores); over +5% the old data is thin and is not used. Equipment's flat curve up to +5% may be the copy's
fair being unsure rather than buyers not minding. N 3-5 rests on 9 lots (the 2026-11-28 market study found the same:
fair x (1 - 0.14 / sqrt(1 + sales in 3 d))). A test settles it: 3 days with equipment of N 6+ and items over 300k
listed at +3%, their hours to sell against these.

### Listing at fair, no discount: the floor and A and C again (2026-12-01, the standing proposal)

Owner: "retest everything assuming we list right at fair rounded down to 3 digits and 999s no discount anymore on any
of the items. what the ideal a,c pair is for all categories over all the items data history assuming 2 accounts both who
buy and sell their own store just like the last one". Everything below is run with `MM_SELL=1`.

**What changes**
- The judge: a unit resells at 0.97 x the store's price of min(fair, the middle of the next 24 h of sales), that price
  rounded down to 3 leading digits then 9s as `buy_rule.store_price` does (0.998 of fair on average), not 0.98 of it.
  Live's buys are judged the same way.
- The hours: a lot is held 1.94 times as long (scrolls, NX, Etc) and 1.02 times (equipment), as the market's rows
  right at fair against 1-5% under (research/sell_price: 3.1 h against 1.6; equipment 9.7 against 9.5).
- The floor (`two_stores.py`, `two_stores_at_fair_raw.txt`): with lots held longer the two stores are fuller: at
  today's 88 buys a day an account has 18+ lots 9.9% of the time (0.4% at 2% under); the weakest quarter of our lots
  earns 3,880 a lot-hour (7,100). The rule's own buys and the floor meet at about 11% full:
  **scrolls and Etc 2,500, NX 3,000, equipment 3,500** (at 2% under: 2,000 / 2,500 / 4,500).

**A and C** (`fit_ab.py ... floor:2500,2500,3000,3500`, `fit_ab_at_fair_raw.txt`), all judged data, no losing and no
never-resold buy in any proposed row:

| Kind | A | C | Buys (a day) | Paid | Net | Live: buys, paid, net |
|---|---|---|---|---|---|---|
| Stat scrolls | 19 | 2,500 | 761 (41) | 23.39M | +25.92M | 819 (44), 49.48M, +26.73M with 77 losing |
| NX | 3 | 3,000 | 261 (14) | 20.90M | +17.09M | 284 (16), 29.11M, +17.20M with 6 losing |
| Etc (seven) | 0.4 | 2,500 | 36 (2) | 3.47M | +1.12M | 52 (4), 4.31M, +1.28M |
| Equipment | 4 | 3,500 | 99 (9) | 7.17M | +13.29M | 38 (4), 3.61M, +9.43M |
| Total | | | 1,157 | 54.93M | +57.42M | 1,193, 86.51M, +54.64M |

Stretch within 5% of the best: scrolls A 8.7-19, NX 0.9-5.6, equipment 3.2-4.2. Held out a day at a time: NX 0 losing
of 257, equipment 2 (0.02M) of 100, scrolls 20 (0.73M) of 804 (the day prices fell, left out; live 77 and 1.17M).

**Last 7 days** (`last7.py ... "19,2500;3,3000;0.4,2500;4,3500"`, `last7_at_fair_raw.txt`), expected at our list:

| Kind | Live buys | Live paid | Live expected | Proposed buys | Proposed paid | Proposed expected |
|---|---|---|---|---|---|---|
| Stat scrolls | 402 | 34.69M | +26.46M | 467 | 18.76M | +23.31M |
| NX | 184 | 17.60M | +15.69M | 203 | 19.48M | +16.26M |
| Etc (seven) | 47 | 8.28M | +2.23M | 37 | 7.42M | +2.03M |
| Equipment | 30 | 1.89M | +7.03M | 70 | 3.75M | +10.07M |
| Total | 663 | 62.46M | +51.40M | 777 | 49.41M | +51.67M |

Listing at fair by itself adds about 2.1M to either rule in those 7 days (live: +49.29M at 2% under, +51.40M at fair),
if every lot still sells, at about twice the hours for scrolls, NX and Etc. That is the market's shape: we have never
listed at fair ourselves.

### Sale speed by discount in 0.5-1% steps, current data (2026-12-01): the "2x at fair" was too coarse

Owner: "lets assess what is the optimal discount percentage first before we do anything. so you are saying with scrolls
and nx and ETC that 2% discount is HUGE in terms of speed of sale. almost 2x faster is that correct?"

Not for scrolls or Etc. The 2x came from the 2026-11-25 study's band 0.99-1.01, which mixes prices just under fair (fast)
with prices just over it (slow). `speed_by_price.py` (`speed_by_price_raw.txt`): 2.06 million single-unit rows of the
traded items, 11-11 to 12-01, each the first time its shop was read: the share already sold, by price / fair; hours
pinned to the study's 1.6 h at 0.95-0.99.

| price / fair | Scrolls: sold at first sight, middle hours | NX | Etc |
|---|---|---|---|
| 0.96-0.97 | 48.4%, 1.4 | 41.6%, 1.5 | 46.0%, 1.7 |
| 0.97-0.98 (today's 2% under) | 43.2%, 1.8 | 39.4%, 1.7 | 45.4%, 1.8 |
| 0.98-0.99 | 42.0%, 1.9 | 37.5%, 1.8 | 48.5%, 1.6 |
| 0.990-0.995 | 42.4%, 1.8 | 33.2%, 2.2 | 42.7%, 2.0 |
| 0.995-1.000 (fair rounded down) | 40.8%, 1.9 | 28.9%, 2.7 | 46.5%, 1.7 |
| 1.000-1.005 | 35.7%, 2.4 | 21.9%, 3.9 | 37.7%, 2.4 |
| 1.005-1.010 | 29.8%, 3.2 | 21.2%, 4.1 | 33.5%, 2.9 |
| 1.01-1.02 | 26.7%, 3.7 | 19.0%, 4.7 | 36.3%, 2.6 |
| 1.02-1.04 | 21.6%, 4.9 | 15.5%, 5.9 | 28.7%, 3.6 |

- Scrolls and Etc: no real cost in speed down to no discount (1.8 h at 2% under, 1.9 h just under fair); the fall
  starts right over fair. NX: 1% under is as fast as 2% (1.8 h), just under fair is 1.6 times slower (2.7 h).
- The same within items (each item against its own speed at 0.95-0.99) gives the same picture.
- The price worth most per lot, 0.97 x r x fair less the hours at a slot-hour's cost (two accounts, 500): scrolls and
  Etc just under fair from a fair of 20k; NX 1% under up to about 100k, just under fair around 100-300k; dear items
  (scrolls and Etc 50-100k+, NX 300k+) come out 2-4% OVER fair, which no row of ours has tested. One account (2,060):
  everything one step lower.
- So the 1.94x used for scrolls, NX and Etc in "Listing at fair" above is too slow for scrolls and Etc (about 1.1x) and
  about right for NX (1.6x): its floor is on the high side for scrolls. Not rerun yet.

### Dear items: hours to sell by price / fair (2026-12-01)

Owner: "you are saying most expensive items should actually be slightly above fair. can you show me the stats of hours
to sell for different price/fair for the most dear items". `speed_dear.py`, `speed_dear_raw.txt`: speed_by_price.py's
rows split by the fair at the row's moment. Middle hours to sell one unit (share already sold at first sight):

| price / fair | Scrolls, Etc 100-300k | Scrolls, Etc 300k-1M | NX 100-300k | NX 300k-1M | NX 1M+ |
|---|---|---|---|---|---|
| 0.90-0.95 | 1.2 (53.9%) | 1.2 (52.7%) | 1.3 (44.8%) | 1.2 (48.4%) | 2.0 (35.3%) |
| 0.95-0.98 | 1.6 (45.3%) | 1.6 (45.4%) | 1.8 (38.3%) | 1.7 (39.4%) | 2.5 (30.2%) |
| 0.98-1.00 | 2.1 (38.8%) | 2.2 (38.4%) | 2.3 (32.0%) | 2.4 (31.3%) | 3.6 (23.1%) |
| 1.00-1.01 | 3.1 (30.0%) | 3.7 (26.9%) | 4.2 (20.5%) | 4.7 (18.9%) | 8.0 (12.0%) |
| 1.01-1.02 | 3.8 (26.0%) | 4.8 (22.0%) | 5.3 (17.1%) | 6.0 (15.3%) | 7.2 (13.1%) |
| 1.02-1.04 | 5.1 (21.0%) | 7.7 (14.9%) | 6.5 (14.4%) | 8.9 (11.0%) | 10.6 (9.4%) |
| 1.04-1.08 | 8.2 (14.2%) | 14.0 (8.8%) | 10.9 (9.1%) | 16.8 (6.1%) | 17.8 (5.8%) |
| 1.08-1.15 | 14.6 (8.5%) | 28.4 (4.5%) | 20.6 (5.0%) | 42.5 (2.5%) | 52.7 (2.0%) |
| 1.15-1.30 | 30.9 (4.2%) | 56.4 (2.3%) | 50.1 (2.1%) | 92.2 (1.2%) | 153 (0.7%) |

Rows: 120,117 / 100,061 / 281,567 / 131,865 / 35,998. Scrolls over 1M are 2 items only (left out). Under 100k the fall
is gentler: scrolls 1.5 h at 0.95-0.98, 3.6 h at 1.02-1.04, 6.8 h at 1.08-1.15.

- Dear items slow down MORE over fair than cheap ones: at 2-4% over, a 300k-1M item takes 8-9 h, about 5 times its
  hours at 2-5% under; at 4-8% over 14-17 h; at 8-15% over one to two days.
- Each 1% more costs more hours the higher it goes. For a 500k scroll, the mesos gained per extra hour of waiting: to
  just under fair about 20,000; to 0-1% over 4,900; to 2-4% over 3,000; to 4-8% over 2,400; to 8-15% over 1,900. A
  slot-hour costs about 500 (two accounts) to 2,060 (one account), so on paper up to 4-8% over still pays and 8-15%
  is marginal.
- Limits: the hours over fair come from small shares sold by the first reading and assume the row sells in the end;
  rows that sell over our fair are partly the ones where our fair ran low; a fall in price while waiting is not
  counted; equipment is not in this data.

### Etc and equipment: hours to sell by price / fair (2026-12-01)

Owner: "and what about table for etc and equips". `speed_etc_raw.txt` (the seven Etc items, speed_by_price.py's
measure) and `speed_equip.py` / `speed_equip_raw.txt` (the lean state's e_copy and e_sale).

**Etc** (31,832 single-unit rows; middle hours, share already sold at first sight):

| price / fair | All seven | Fair 30-100k | Fair 100k+ |
|---|---|---|---|
| 0.90-0.95 | 1.3 (54%) | 1.1 (57%) | 1.7 (47%) |
| 0.95-0.98 | 1.7 (47%) | 1.5 (50%) | 2.1 (41%) |
| 0.98-1.00 | 1.7 (46%) | 1.5 (50%) | 2.5 (37%) |
| 1.00-1.01 | 2.6 (36%) | 2.4 (38%) | 2.9 (34%) |
| 1.01-1.02 | 2.6 (36%) | 2.3 (39%) | 3.3 (31%) |
| 1.02-1.04 | 3.6 (29%) | 3.5 (30%) | 4.5 (25%) |
| 1.04-1.08 | 5.4 (21%) | 5.3 (22%) | 4.4 (25%) |
| 1.08-1.15 | 8.6 (15%) | 8.9 (14%) | 7.8 (16%) |
| 1.15-1.30 | 15.1 (9%) | 16.7 (8%) | 13.4 (10%) |

**Equipment** (551,944 listings with 3+ identical sales, 11-17 to 11-27; a listing = one seller's copy; the share
already sold when its shop was first read, and the middle hours that share means with the first reading 1.7 h in):

| price / fair | All (N 3+) | N 16+ | N 6-15 | N 3-5 | Fair 300k-1M | Fair 1M+ |
|---|---|---|---|---|---|---|
| 0.80-0.90 | 2.1 (36%) | 1.7 (41%) | 3.1 (28%) | 4.0 (23%) | 1.6 (42%) | 3.4 (26%) |
| 0.90-0.95 | 2.5 (32%) | 2.1 (36%) | 4.5 (21%) | 5.2 (19%) | 2.2 (35%) | 2.8 (30%) |
| 0.95-0.98 | 2.9 (29%) | 2.5 (32%) | 6.0 (17%) | 6.4 (16%) | 2.8 (30%) | 4.4 (21%) |
| 0.98-1.00 | 3.3 (26%) | 2.8 (30%) | 5.3 (18%) | 5.8 (17%) | 3.1 (28%) | 7.6 (13%) |
| 1.00-1.02 | 3.9 (23%) | 3.5 (25%) | 6.0 (17%) | 5.9 (17%) | 3.9 (23%) | 7.5 (14%) |
| 1.02-1.04 | 4.9 (20%) | 4.3 (22%) | 9.2 (11%) | 10.6 (10%) | 5.9 (17%) | 7.1 (14%) |
| 1.04-1.08 | 6.0 (16%) | 5.4 (18%) | 10.0 (11%) | 10.4 (10%) | 7.4 (14%) | 10.4 (10%) |
| 1.08-1.15 | 8.1 (13%) | 7.1 (14%) | 12.8 (8%) | 13.9 (8%) | 9.5 (11%) | 13.9 (8%) |
| 1.15-1.30 | 11.5 (9%) | 10.0 (11%) | 18.1 (6%) | 17.5 (6%) | 15.2 (7%) | 24.4 (5%) |

- Etc is like scrolls: no cost in speed down to no discount (1.7 h at 2-5% under and just under fair), 2.6 h right
  over fair, 3.6 h at 2-4% over.
- Equipment falls off gently: just under fair is 12% slower than 2-5% under, 2-4% over 40% slower (NX and dear scrolls:
  75-80% slower there). N matters more than the price: N 16+ is sold twice as often by the first reading as N under
  16 (32% against 16-17% at 0.95-0.98), and for N under 16 the price makes no difference between 0.95 and 1.02.
- Equipment's hours are not comparable with the other kinds' (a copy is counted once; scrolls and NX rows once a shop
  session). And few equipment listings are seen sold after their first reading (0.95-0.98: 29% by then, 31% three days
  later, partly because a reopened shop no longer shows its sold rows): what sells, sells early; the share is the
  evidence, the hours its reading.

### List price 1% under fair; the floor and A and C for one account and for two (2026-12-01, the standing proposal)

Owner: "lets update our selling logic it is now 1% discount rounded down 3 digits + 999s"; the formulation "should be
two ways to calculate it. one is when we only have 1 account ... relist after each buy and you have to close shop each
time to go buy and per slot opportunity cost of selling ... the second ... two accounts who function as buyer an seller.
so they functionally remove the cost of buy trips and store setup time as cost. but the per slot listing cost is still
real and the same ... re-assess the calculation you did or approach and data used to make sure it is correct".

**The list price**: buy_rule.LIST_AT 0.99, commit 5a17632 on branch `list-at-1pct` (a scratch worktree from
origin/main; OWNER_DECISIONS 74; the tests' numbers moved to 1%). Not pushed.

**Re-checked before refitting**
- The lots (`exact_lots.py`): rebuilt from central.db with the seller's identity (2.09 million unsold single rows,
  87,468 sellers), 14,302 lots at or under 0.80 x fair against lean_offers.py's 14,467; 99.5% of the exact lots are in
  mine within 15 minutes and 98.1% of mine are exact lots (99.3% within a day). Sound to 1-2%.
- Corrected: equipment's resale took the list discount twice (the rows' list price already had it): equipment nets were
  about 2% low. Corrected: the list price is now rounded exactly as the store rounds (checked against
  buy_rule.store_price). Corrected earlier today: "twice as slow at fair" (measured per kind since).
- The judge (resale at the store's price of min(fair, the next 24 h of sales' middle)): checked on 221 real buys at
  2% under; at 1% under it cannot be checked until we sell there. Rows at 0.98-0.99 sell as fast as at 0.97-0.98.
- The new-NX cut of the live trigger is in both the live replay and the proposal.

**The floor at 1% under** (`floor_two_cases.py`, MM_SELL=0.99): lots held 5-9% longer, the store full 31% of the time
(29% now), the weakest quarter of our lots earns 6,640 a lot-hour: a slot-hour costs 2,037, a trip (18 slots stopped
3.3 minutes) 2,016.

| | Scrolls, Etc | NX | Equipment |
|---|---|---|---|
| Hours a lot holds its slot | 2.5 | 3.7 | 7.6 |
| The slot | 5,125 | 7,501 | 15,564 |
| ONE ACCOUNT: trip + slot | 7,142 | 9,517 | 17,581 |
| TWO ACCOUNTS: the slot only | 5,125 | 7,501 | 15,564 |

**A and C** (`fit_ab.py ... floor:...` with MM_SELL=0.99; `fit_ab_1pct_one_raw.txt`, `fit_ab_1pct_two_raw.txt`), all
judged data, no losing and no never-resold buy in any proposed row. Live there: scrolls 819 buys, 49.48M paid,
+25.94M (79 losing); NX 284, 29.11M, +16.72M (6 losing); Etc 52, 4.31M, +1.23M; equipment 38, 3.61M, +9.34M; total
+53.23M on 86.51M.

| Kind | ONE ACCOUNT: A, C | Buys | Paid | Net | TWO ACCOUNTS: A, C | Buys | Paid | Net |
|---|---|---|---|---|---|---|---|---|
| Stat scrolls | 22, 7,000 | 246 | 15.54M | +21.55M | 15, 5,000 | 350 | 17.91M | +22.78M |
| NX | 3, 9,500 | 150 | 13.50M | +14.46M | 3, 7,500 | 174 | 14.97M | +14.98M |
| Etc (seven) | 0, 7,000 | 13 | 2.39M | +0.79M | 0.25, 5,000 | 18 | 2.56M | +0.86M |
| Equipment | 3.5, 17,500 | 62 | 5.27M | +11.50M | 4, 15,500 | 63 | 4.77M | +11.09M |
| Total | | 471 | 36.70M | +48.30M | | 605 | 40.21M | +49.71M |

After the floor cost of every buy: one account +43.98M against live's +43.78M; two accounts +45.60M against +46.16M.
Last 7 days, expected at the 1% list (`last7_1pct_*_raw.txt`): live +50.25M (663 buys, 62.46M paid); one account
+43.90M (383 buys, 34.10M); two accounts +45.62M (464 buys, 39.49M). Held out a day at a time: NX 0 losing; equipment
2 (0.02M); scrolls 11-14 (0.7M), on the day prices fell when it is the day left out.

### One A per kind, C by what is actually sold: the store replayed with its 18 slots (2026-12-01, the standing proposal)

Owner: "i want it refit where A is the same for all situations and C can vary across the one account vs two account
scenarios ... i feel like C might be too high ... if you actually remove C value in terms of a floor, what the ideal max
profit outcome would be and on average at any one point in time how many inventory in each account will have? and can
you quantify for me what exactly are you formulating to maximize for each value of C? because what i care about is max
profit considering realistic turnover".

**What was maximized, and what is now.** Until here: the profit of every lot BOUGHT (each counted as sold at once, 0.97 x
the store's price of min(fair, the next 24 h of sales' middle) less the price paid), with no losing buy, and C held over a
floor (a slot-hour's cost x the slot-hours a lot uses) that stood in for turnover. That floor priced a slot-hour at about
2,040. Now (`turnover.py`, `turnover_raw.txt`, MM_SELL=0.99): the profit of the lots SOLD. Every lot bought in the window
all four kinds share (11-16 to 11-27, 10.8 days) enters a replay of the store: 18 slots, each lot listed until it has had
the selling time one of our real lots of its kind needed, the rest waiting (the most profit an hour first), counted when
sold within 3 days of the window's end. One A per kind in both cases (fit_ab.py's pick with no floor): scrolls 36.8, NX
3.15, Etc 0.48, equipment 4.52. C per kind = the larger of the smallest C with no losing buy there (501 / 1,176 / 0 / 375)
and L x the slot-hours the lot uses, L (what a slot-hour is charged) the one number moved.

**Two accounts** (one buys, one is the store, each sells only what it bought):

| Slot-hour charged | C: scrolls, NX, Etc, equipment | Buys a day | Paid | Profit SOLD | Lots held, each account (peak) | Store full | Hours buy to sale |
|---|---|---|---|---|---|---|---|
| live S-curves | | 74 | 55.10M | +29.00M | 7 and 7 (61) | 5% | 4.3 |
| 0 (no floor) | 501, 1,176, 0, 375 | 226 | 42.88M | +37.23M | 121 and 171 (583) | 70% | 32.3 |
| 250 | 633, 1,176, 633, 1,837 | 192 | 40.66M | +35.38M | 58 and 63 (320) | 49% | 15.4 |
| 350 | 886, 1,289, 886, 2,571 | 150 | 37.38M | +35.27M | 25 and 28 (149) | 33% | 8.4 |
| 500 | 1,265, 1,841, 1,265, 3,673 | 111 | 33.57M | +33.64M | 11 and 11 (82) | 14% | 4.7 |
| 750 | 1,898, 2,762, 1,898, 5,510 | 70 | 29.14M | +31.74M | 7 and 6 (28) | 1% | 4.5 |
| 1,000 | 2,530, 3,683, 2,530, 7,347 | 52 | 26.34M | +30.50M | 5 and 5 (20) | 0% | 4.5 |
| 2,000 (the floor used before) | 5,060, 7,365, 5,060, 14,693 | 27 | 18.37M | +26.88M | 3 and 3 (11) | 0% | 5.8 |

**One account** (every buy stops the store 3.3 minutes):

| Slot-hour charged | C: scrolls, NX, Etc, equipment | Buys a day | Paid | Profit SOLD | Lots held (peak) | Store full | Hours buy to sale |
|---|---|---|---|---|---|---|---|
| live S-curves | | 74 | 55.10M | +29.29M | 23 (129) | 25% | 7.4 |
| 0 (no floor) | 501, 1,176, 0, 375 | 226 | 42.88M | +36.67M, 532 lots left | 716 (1,325) | 72% | 82.1 |
| 250 | 880, 1,176, 880, 2,084 | 152 | 38.15M | +35.55M | 273 (630) | 72% | 44.1 |
| 350 | 1,232, 1,635, 1,232, 2,918 | 115 | 33.86M | +33.81M | 96 (330) | 47% | 20.1 |
| 500 | 1,760, 2,336, 1,760, 4,168 | 78 | 30.52M | +32.42M | 16 (90) | 22% | 5.1 |
| 750 | 2,640, 3,505, 2,640, 6,252 | 51 | 26.78M | +30.81M | 6 (32) | 2% | 2.7 |
| 1,000 | 3,520, 4,673, 3,520, 8,337 | 38 | 24.24M | +29.44M | 4 (18) | 0% | 2.5 |
| 2,000 (the floor used before) | 7,040, 9,345, 7,040, 16,673 | 22 | 16.67M | +26.01M | 2 (11) | 0% | 2.6 |

- The floor used before was far too high: at a slot-hour of 2,000 the store stands nearly empty (2-3 lots) and gives
  up 10M of 37M. In this replay the profit sold keeps rising as C falls, in both cases: almost every lot sells in the
  end, so a low C costs waiting and stock, not profit.
- With no floor two accounts sell +37.23M (3.44M a day; live +29.00M) but hold 121 and 171 lots on average (peak 583),
  a lot waiting 32 h. A slot-hour of 350 keeps 95% of that (+35.27M) with 25 and 28 lots (peak 149); 500 keeps 90%
  (+33.64M) with 11 and 11 (peak 82), about today's stock.
- The same C needs more stock with one account (a slot-hour of 500: 16 lots, peak 90; live there 23, peak 129).
- Not in the replay: a fall in price while a lot waits (the judged price is the next 24 h's; long waits are the
  risky ones); the bag's size; the 16 h in 24 an account may be online (the store's speed is set to today's fullness
  instead). Each lot takes a slot of its own (lots of one scroll would share one): on the careful side.

### The live S-curves' operating point with one account, and the formula's equivalent (2026-12-01)

Owner: "what is the slot hour charge we have for live right now with 1 account? i feel like its at a decent spot for 1
account roughly what live S-curve is. so i want to know the equivalent for the N+a - c formulation is."
`turnover.py` with TURN_MODES=one and a finer charge (`turnover_live_match_raw.txt`):

| | Buys a day | Paid | Profit sold | Lots held (peak) | Store full | Hours buy to sale |
|---|---|---|---|---|---|---|
| Live S-curves | 74 | 55.10M | +29.29M | 23 (129) | 25% | 7.4 |
| Slot-hour 450: C 1,584 / 2,103 / 1,584 / 3,751 | 88 | 31.40M | +32.80M | 27 (117) | 29% | 7.4 |
| Slot-hour 500: C 1,760 / 2,336 / 1,760 / 4,168 | 78 | 30.52M | +32.42M | 16 (90) | 22% | 5.1 |
| Slot-hour 525: C 1,848 / 2,453 / 1,848 / 4,377 | 73 | 29.74M | +32.14M | 16 (111) | 19% | 5.2 |

Live stands where a slot-hour charge of about 450-525 puts the formula: 450 by the stock held, the store's fullness and
the wait; 525 by the number of buys. Equivalent: A 37 / 3.2 / 0.5 / 4.5 (scrolls / NX / Etc / equipment) with C about
1,600 / 2,100 / 1,600 / 3,750. Same stock as live, 12% more profit sold, 43% fewer mesos paid, no losing buy (live: 85
in the full replay). The stock figures wobble between neighbouring charges (random sale times): read them to +/-5 lots.

### The same slot-hour charge for two accounts as for one? (2026-12-01)

Owner: "should per slot hour be the same when there is two accounts vs 1? assuming at 1 account per slot hour of 500 is a
good amount". `turnover.py` with TURN_MODES=two and a finer charge (`turnover_two_match_raw.txt`):

| | C: scrolls, NX, Etc, equipment | Buys a day | Profit sold | Lots held (peak) | Store full | Hours buy to sale |
|---|---|---|---|---|---|---|
| One account, 500 | 1,760 / 2,336 / 1,760 / 4,168 | 78 | +32.42M | 16 (90) | 22% | 5.1 |
| Two accounts, 500 | 1,265 / 1,841 / 1,265 / 3,673 | 111 | +33.64M | 11 and 11 (82) | 14% | 4.7 |
| Two accounts, 450 | 1,139 / 1,657 / 1,139 / 3,306 | 122 | +33.96M | 18 and 17 (119) | 25% | 6.9 |
| Two accounts, 425 | 1,075 / 1,565 / 1,075 / 3,122 | 128 | +34.06M | 16 and 14 (106) | 22% | 5.7 |

Nearly the same: about 425-450 with two accounts gives the store the fullness and each account the stock that one
account has at 500 (the store is never stopped for a trip, so the same slot is a little less scarce). The larger change
is in C itself: with two accounts the trip's slot-hour is not charged, so C is 30% lower for scrolls and Etc, 20% for
NX and 10% for equipment at the same charge.

### Two accounts: the slots in use, and why the charge should be lower there (2026-12-01)

Owner: "for 2 accounts ... lots held should be always 18 or higher for the selling account right because otherwise you
are just now selling as many items as you can be. so shouldn't per slot cost be lower to reflect that?" Right: a slot
costs something only while the store is full. `turnover.py` now also counts the slots in use (`turnover_slots_raw.txt`).

Two accounts:

| Slot-hour charged | C: scrolls, NX, Etc, equipment | Buys a day | Profit (all sold) | Slots in use of 18 | All 18 in use | Lots held, each account (peak) | Hours buy to sale |
|---|---|---|---|---|---|---|---|
| 500 | 1,265, 1,841, 1,265, 3,673 | 111 | +33.69M | 8.7 | 16% | 11 and 11 (82) | 4.7 |
| 425 | 1,075, 1,565, 1,075, 3,122 | 128 | +34.12M | 9.6 | 24% | 16 and 14 (106) | 5.7 |
| 350 | 886, 1,289, 886, 2,571 | 150 | +35.27M | 10.7 | 34% | 25 and 28 (149) | 8.4 |
| 300 | 759, 1,176, 759, 2,204 | 170 | +36.01M | 12.3 | 45% | 42 and 46 (213) | 12.6 |
| 250 | 633, 1,176, 633, 1,837 | 192 | +36.48M | 13.3 | 51% | 58 and 63 (320) | 15.4 |
| 200 and under (no floor) | 501, 1,176, 0, 375 | 226 | +37.24M | 14.1 | 71% | 121 and 171 (583) | 32.3 |

- At 425-500 the two-account store uses about half its slots. The charge that matched one account's fullness was the
  wrong target for two accounts.
- The store cannot be full all the time: with no charge at all it uses 14 of 18 slots on average and all 18 for 71% of
  the time, because in quiet hours there are not enough offers that pass the no-losing-buy line (226 a day, against
  about 345 a day the 18 slots could sell). Under about 200 the charge no longer changes anything: C sits at the
  smallest value with no losing buy.
- 250 gets 98% of the most (+36.48M of +37.24M) with about 60 lots an account and a 15 h wait; no charge gets the rest
  with 120-170 lots an account (peak near 580) and a 32 h wait.
- One account at 500 also uses only 8.5 of 18 slots; there the stock grows much faster as the charge falls (273 lots
  at 250), because every buy stops the store.

### Corrected: lots of one stackable item share a slot (2026-12-01; supersedes the stock figures of the four sections above)

Owner: "121 and 171 (583) are you factoring in that the same stackable items like scrolls only use 1 slot?" No: every lot
had a slot of its own. `turnover.py` now puts every lot of one scroll or Etc item in one slot, in the bag and in the
store, each lot selling at its own pace (`turnover_stacked_raw.txt`); an NX piece or an equipment copy still takes a
slot each. The live curves' buys come out at 11 lots held with one account (the buyer's log: 14.4 at 88 buys a day
against the replay's 74), so the replay sits where the real store does.

Two accounts:

| Slot-hour charged | C: scrolls, NX, Etc, equipment | Buys a day | Profit sold | Slots held, each account (lots; peak slots) | Slots in use of 18 | All 18 in use | Hours buy to sale |
|---|---|---|---|---|---|---|---|
| live S-curves | | 74 | +29.23M | 5 and 5 (6 and 6; 24) | | | 3.9 |
| 0 (no charge) | 501, 1,176, 0, 375 | 226 | +37.23M | 15 and 14 (24 and 24; 59) | 11.9 | 31% | 5.3 |
| 250 | 633, 1,176, 633, 1,837 | 192 | +35.38M | 12 and 12 (17 and 17; 52) | 10.5 | 19% | 4.5 |
| 350 | 886, 1,289, 886, 2,571 | 150 | +35.26M | 10 and 9 (13 and 12; 46) | 9.2 | 12% | 4.1 |
| 500 | 1,265, 1,841, 1,265, 3,673 | 111 | +32.58M | 8 and 8 (10 and 9; 39) | 7.6 | 5% | 4.0 |

One account:

| Slot-hour charged | C: scrolls, NX, Etc, equipment | Buys a day | Profit sold | Slots held (lots; peak slots) | Slots in use of 18 | All 18 in use | Hours buy to sale |
|---|---|---|---|---|---|---|---|
| live S-curves | | 74 | +29.29M | 8 (11; 49) | | 12% | 3.6 |
| 0 (no charge) | 501, 1,176, 0, 375 | 226 | +37.24M | 56 (231; 133) | 14.2 | 71% | 24.7 |
| 250 | 880, 1,176, 880, 2,084 | 152 | +35.55M | 23 (65; 81) | 11.1 | 39% | 10.3 |
| 350 | 1,232, 1,635, 1,232, 2,918 | 115 | +33.81M | 15 (27; 62) | 9.5 | 29% | 5.7 |
| 500 | 1,760, 2,336, 1,760, 4,168 | 78 | +32.42M | 9 (10; 38) | 7.9 | 9% | 3.0 |

- Two accounts need no slot charge at all: with C at the smallest value with no losing buy (501 / 1,176 / 0 / 375)
  each account holds about 15 slots (24 lots), a lot waits 5 h, and the store still uses only 12 of its 18 slots on
  average: there are not enough offers that pass the no-losing-buy line to fill it. +37.23M sold, 27% over live.
- One account does need one, because every buy stops the store: no charge leaves 56 slots (231 lots) held and a day's
  wait. Live's own stock (8 slots) is matched at about 500; 350 holds 15 slots with a 5.7 h wait for +33.81M.
- The earlier readings (live at about 450; two accounts at 425-450 or 250; 120-170 lots an account) are replaced by
  these.

### Why a C is left with two accounts and no slot charge (2026-12-01)

Owner: "so in the two account scenario why is there still any C value if there is no slot hour charge?" What is left is
not a cost. It is the smallest cut that leaves no losing buy at that A (the owner's rule: zero losers, zero never
resold): the largest margin among the lots that would lose, + 1. All judged data, list price 1% under fair:

| Kind | A | C | What sets C | With that C | Same A, C 0 | No C and still no loser |
|---|---|---|---|---|---|---|
| Stat scrolls | 36.8 | 501 | a Shoes Jump Scroll: Lesser, 11-19, at 4,999 against a fair of 7,742: would lose 111 | 3,066 buys, +30.23M | 8,026 buys, +34.20M, 52 losing buys, 4,764 lost in all | A 94: 5,585 buys, +28.06M |
| NX | 3.15 | 1,176 | a Chocolate Label Ring, 11-19, at 150,000 against 197,451: would lose 3,531 | 330 buys, +17.53M | 625 buys, +18.32M, 4 losing, 4,077 lost | A 16.6: 468 buys, +14.97M |
| Equipment | 4.52 | 375 | a Wizard Wand, 11-21, at 9,999 against 40,000, 2 identical sales: never resold | 105 buys, +13.36M | 106 buys, +13.35M, 1 never resold | A 4.85: 99 buys, +12.62M |
| Etc | 0.48 | 0 | no lot of the seven would lose | 85 buys, +1.41M | the same | the same |

Dropping C at the same A adds 4.8M (62.5M to 67.3M) for 56 losing buys that lose 8,841 mesos together and one unsold
9,999 copy; but it adds 4,960 scroll buys that net about 800 each. Keeping zero losers without any C needs a larger A
and earns less (57.1M).

### Two accounts, most profit, the stock held between 18 and 50 slots (2026-12-01, the standing proposal)

Owner: "assume you don't care about losing buys but just maximum profit. and A and C are both fully adjustable. for the 2
account situation. the only thing you have to analyze is the inventory and slots management. so you want atleast 18 on
the selling account ... as long as you don't have over 50 or something ... for peak slots. and make sure that slot
selling logic is properly calibrated ... based on average_daily_volume ... 1/4 to 1/2 of average daily volume ... a
simple parameterization".

**The selling model** (`slots_sim.py`): while an item is in the store our units of it sell at PHI x the item's daily
volume (the units the market sold lately, each sale weighing half as much every 4 days), whatever the size of our stack.
One slot per item in the store (every unit of a scroll or Etc item together; one NX copy or equipment copy at a time); in
the bag a slot per stackable item and a slot per piece. Measured on our own sales (one account, the store up about half
the time), units a day against the item's daily volume, per lot: scrolls and Etc quarter 0.05, middle 0.13, three
quarters 0.34 (323 lots); NX 0.12, 0.33, 0.75 (125); equipment, against its identical sales, 1.2, 3.0, 13 (52). So an NX
item sells 2.5 times and an equipment copy 23 times as large a share of its volume as a scroll: kept in every run. Run at
0.14 (ours, for a store that never closes for a trip), 0.25 and 0.5 of a scroll's volume.

**A fixed A and C cannot hold the stock between 18 and 50**: offers come in bursts, so a pair that stays under 50 on the
busiest day leaves the store half empty on the others (12.8 of 18 slots in use at our speed), and buying everything
keeps it full but piles up hundreds of slots.

**The cut following the stock** (`slots_dyn.py`, `slots_dyn_raw.txt`):

    a lot is bought when  units x (0.80 x fair x N / (N + A) - price)  >=  C x f(slots the buying account holds)
    f = 0 under 18 slots, (slots - 17) / (50 - slots) from 18 to 49 (about 1 at 34), nothing new at 50

More units of a scroll or Etc item the account already holds take no slot and pay no C; no item is stocked past 2 days of
what the store sells of it. A and C per kind searched (A 0-80, C 0-8,000, a kind at a time, twice round) for the most
profit SOLD, 10.8 days, the 1% list price:

| Our share of a scroll's volume | Rule | A / C: scrolls, NX, Etc, equipment | Buys a day (scrolls, NX, Etc, equipment) | Paid | Profit sold (a day) | Seller has 18+ items | Slots in use of 18 | Slots held, each account | Peak |
|---|---|---|---|---|---|---|---|---|---|
| 0.14 (ours) | live S-curves | | 74 (53, 15, 3, 4) | 55.10M | +29.60M (2.73M), 11.87M left | 68% | 15.2 | 21 and 33 | 60 |
| | fixed, under 50 | 10/4,000; 2/0; 0/0; 5/0 | 73 (24, 35, 5, 9) | 38.84M | +33.30M (3.08M) | 43% | 12.8 | 20 and 20 | 49 |
| | following the stock | 20/4,000; 2/2,000; 0/500; 2/0 | 298 (262, 15, 4, 17) | 46.96M | +38.67M (3.57M) | 88% | 17.4 | 32 and 28 | 48 |
| 0.25 | live S-curves | | 74 | 55.10M | +29.60M, 3.03M left | 38% | 12.3 | 20 and 13 | 45 |
| | fixed, under 50 | 10/2,000; 5/0; 0/0; 5/0 | 113 (70, 29, 5, 9) | 40.72M | +34.87M (3.22M) | 32% | 10.5 | 13 and 14 | 47 |
| | following the stock | 10/2,000; 2/1,000; 0/500; 2/500 | 415 (376, 19, 4, 16) | 56.90M | +41.21M (3.81M) | 85% | 17.1 | 30 and 28 | 48 |
| 0.5 | live S-curves | | 74 | 55.10M | +29.30M, 0.61M left | 17% | 9.0 | 8 and 11 | 32 |
| | fixed, under 50 | 10/500; 2/2,000; 0/0; 5/0 | 305 (275, 15, 5, 9) | 53.27M | +39.19M (3.62M) | 43% | 12.6 | 16 and 19 | 50 |
| | following the stock | 20/0; 2/500; 0/500; 2/0 | 615 (573, 22, 4, 16) | 66.32M | +44.58M (4.12M) | 80% | 15.8 | 28 and 29 | 50 |

Limits: units sell at a steady PHI x volume (no luck, no price moves while waiting); equipment's speed is one multiple
of its identical sales for every copy; losing buys are inside the profit, not counted apart; most of the extra buys are
more units of scrolls already held (a buy every 5 minutes at our speed); the accounts change over on a simple rule (the
buyer's best 18 items 25% ahead, 30 minutes apart).

### Back to basics: a fixed A and C, 0.25 of daily volume, the slots by tab (2026-12-01)

Owner: "dont add too much complexity lets get back to the basics ... N/N+a - C. assume a and C can be zero. if you have
two accounts and stackables stack up to the max limit per slot, and you sell at a rate of 0.25 daily volume then what
would be the total slots used in each category. so equip, etc, use, decorations tab. and what would be the use at peak
per account ... assuming you are trying to maximize profits". `tabs_basic.py`, `tabs_basic_raw.txt` (MM_SELL=0.99, 10.8
days, 9,889 offers at or under 0.80 x fair). An item in the store sells 0.25 of its daily volume (an equipment copy 3.0
x its identical sales a day, what our own copies sold at); 18 store slots, one per item; a stackable stacked to its limit
(scrolls and Etc 100, Mushmom Spore 200); two accounts, each selling what it bought. Earned = profit of the units sold
within 3 days of the window's end, less what was paid for the units still unsold.

| | A 0, C 0 (everything under 0.80 x fair) | The most earned | Live S-curves |
|---|---|---|---|
| A / C: scrolls, NX, Etc, equipment | 0/0 each | 20/1,000; 2/0; 0/2,000; 2/500 | |
| Buys a day (scrolls, NX, Etc, equipment) | 913 (845, 47, 5, 17) | 187 (135, 35, 2, 16) | 74 (53, 15, 3, 4) |
| Paid | 118.61M | 51.84M | 55.10M |
| Profit sold, unsold stock | +44.13M, 44.53M | +40.65M, 0.21M | +29.28M, 5.22M |
| Earned (a day) | -0.41M | +40.45M (3.74M) | +24.06M (2.22M) |
| Store slots in use of 18 | 18.0 | 15.9 | 15.3 |

Bag slots for one account, average | peak:

| Tab | A 0, C 0 | The most earned | Live S-curves |
|---|---|---|---|
| Equip | 8.4, 17 | 7.3, 18 | 0.9, 5 |
| Use (scrolls, stars) | 84.7, 137 | 25.2, 74 | 12.8, 28 |
| Etc | 0.9, 3 | 0.3, 2 | 0.4, 3 |
| Deco (NX) | 51.9, 82 | 21.4, 35 | 10.7, 24 |
| Cash | 1.2, 3 | 0.5, 4 | 0.2, 2 |
| All | 147, 222 | 55, 120 | 25, 56 |
| Both accounts together at the peak | 405 | 194 | 97 |

A 0 and C 0 buys 913 lots a day and cannot sell them: 44.5M of stock is left. The peaks are the burst days (11-18 to
11-20). The stock-following rule of the section above is what would hold the peak under 50.

### C never under 100 a slot-hour: the best set, against everything bought and sold (2026-12-01)

Owner: "assume we use 100 per slot hour as a minimum and any A C value other wise, what would the optimal set be fore the
4 kinds. and total profit. vs the theoretical assuming total profit no A no C and everything sells"; "what would the
number peak slot per tab be for that per each account again assuming 2 accounts". `tabs_basic.py` with TAB_L=100
(`tabs_basic_L100_raw.txt`): C at least 100 x the hours a lot of the kind holds its slot (scrolls 250, NX 370, Etc 250,
equipment 750), A 0-80 and C up to 8,000 searched a kind at a time, twice round.

| Kind | A | C | Buys a day | Paid | Profit if sold |
|---|---|---|---|---|---|
| Stat scrolls | 10 | 1,000 | 157 | 22.94M | +16.44M |
| NX | 2 | 370 | 22 | 16.58M | +7.84M |
| Etc (seven) | 1 | 750 | 4 | 3.55M | +0.87M |
| Equipment | 2 | 1,000 | 15 | 12.9M | +16.4M |
| All | | | 198 | 56M | +41.5M; sold +41.4M, 0.9M of stock unsold, earned +40.5M (3.75M a day) |

(The search put equipment at A 1, C 3,000, within 0.2M of A 2, C 1,000; the equipment rows only hold offers under
0.80 x fair x N / (N + 2), so A under 2 is not fully tested.)
Theoretical, no A and no C and every unit sold: 913 buys a day, 118.61M paid, +49.01M. The set keeps 85% of it on 47%
of the mesos; with no A and no C the store cannot sell what is bought (44.5M of stock left).

Bag slots for one account, two accounts, average | peak: equip 8 | 15; use 25 | 51; etc 1 | 3; deco 19 | 35; cash 1 | 3;
all tabs together 54 | 101 (the tabs peak at different moments); both accounts together 172 at the peak.

### A least fair on top of the formula: what each cutoff costs and brings (2026-12-01)

Owner: "this is as if we don't have the S part of the S curve. and no price limit minimum on the items we buy ... what
different minimum fair cutoffs is most capital efficient and slot efficent. i imagine with 2 accounts, the minimum can
be lower for the categories vs what we have live. but how much lower at what benefit". `min_fair.py`, `min_fair_raw.txt`:
tabs_basic.py's replay (two accounts, 0.25 of daily volume, 10.8 days), A and C of the 100-a-slot-hour set (scrolls
10 / 1,000, NX 2 / 370, Etc 1 / 750, equipment 2 / 1,000), one kind's least fair moved at a time.

Stat scrolls (live's least fair 10,000):

| Least fair | Scroll buys a day | Paid for scrolls | Scroll profit if sold | All kinds earned | Stock held on average | Bag slots an account: average, peak |
|---|---|---|---|---|---|---|
| 30,000 | 21 | 13.32M | +11.12M | +36.17M | 2.57M | 23, 52 |
| 20,000 | 32 | 15.58M | +12.21M | +37.23M | 2.85M | 26, 62 |
| 15,000 | 44 | 17.79M | +13.10M | +38.18M | 3.40M | 29, 63 |
| 10,000 (live) | 58 | 19.44M | +13.73M | +38.57M | 4.02M | 33, 80 |
| 7,500 | 86 | 20.92M | +14.67M | +39.39M | 4.70M | 40, 79 |
| 5,000 | 106 | 21.60M | +15.23M | +39.72M | 5.06M | 43, 79 |
| 3,000 | 140 | 22.59M | +16.06M | +40.58M | 5.57M | 46, 95 |
| 2,000 | 153 | 22.86M | +16.36M | +40.35M | 5.74M | 48, 96 |
| none | 157 | 22.94M | +16.44M | +40.47M | 5.76M | 51, 101 |

- Scrolls: from 10,000 down to 3,000 adds 2.0M in 10.8 days (5% of everything, 17% of the scrolls' own profit) for 82
  more buys a day, 3.2M more paid, 1.6M more stock held, 14 more bag slots an account on average and 15 at the peak.
  Under 3,000 nothing more is earned and only slots are used. The lots added return 0.6-0.85 per meso paid, like the
  rest, but each meso of stock turns over more slowly (0.89 earned a day per meso of stock at 10,000, 0.67 at 3,000).
  5,000 is the half step: +1.15M, 10 more slots on average, the peak unchanged.
- NX (live 40,000) and Etc (live 10,000): nothing changes below live's cutoff: no offer under it passes the formula
  (NX +7.80M at 40,000 and +7.84M with none; Etc +0.87M either way). Raising NX's to 60,000 loses 0.26M, to 80,000 1.8M.
- Equipment (live 60,000 of list fair): the rows hold nothing under 60,000, so a lower cutoff cannot be tried here.
  Every step up loses much (80,000: 1.8M; 100,000: 3.0M; 200,000: 6.2M); equipment returns 1.3 per meso paid and
  60-100k a day per bag slot, the best of the four: a lower equipment cutoff is the one most worth testing, with the
  rows rebuilt without the 60,000 gate.

### Equipment under 60,000: the rows rebuilt without the gate (2026-12-01)

Owner: "why does equipments can't be tested... you should have access to all the data we have across the entire
database". The data was there; my extract (rows_zero.pkl) kept only copies with a list fair of 60,000+ under
0.80 x fair x N / (N + 2). Rebuilt from the same replay (agree/pass_h4.pkl, 62,782 rows) as `rows_all.pkl`: every copy
with 3+ identical sales listed at or under 0.80 x fair, any list fair: 3,765 copies, 2,841 with 4+ days after (956
under 10k of list fair, 656 at 10-20k, 446 at 20-40k, 232 at 40-60k, 556 at 60k+; never resold 4-8% in every band).
Runs with EQ_ROWS=rows_all.pkl; a copy never seen resold now counts as its price lost.

Equipment at A 2, C 1,000, the least list fair moved (the other kinds as fitted, no least fair), 10.8 days:

| Least list fair | Equipment buys a day | Paid | Equipment profit if sold | Per meso paid | All kinds: sold, unsold stock, earned | Equip tab slots an account: average, peak | All tabs: average, peak |
|---|---|---|---|---|---|---|---|
| 100,000 | 8.0 | 9.98M | +13.35M | 1.34 | +38.59M, 0.24M, +38.35M | 4, 10 | 45, 87 |
| 80,000 | 11.2 | 11.31M | +14.80M | 1.31 | +40.05M, 0.18M, +39.87M | 5, 14 | 48, 88 |
| 60,000 (live) | 14.9 | 12.48M | +16.02M | 1.28 | +41.11M, 0.67M, +40.44M | 7, 15 | 53, 103 |
| 40,000 | 20.7 | 13.77M | +17.31M | 1.26 | +42.53M, 1.01M, +41.52M | 12, 26 | 59, 113 |
| 30,000 | 24.2 | 14.33M | +17.92M | 1.25 | +42.91M, 2.25M, +40.66M | 14, 31 | 64, 119 |
| 20,000 | 28.1 | 14.77M | +18.37M | 1.24 | +42.93M, 3.17M, +39.76M | 16, 29 | 65, 110 |
| 10,000 | 36.3 | 15.35M | +19.02M | 1.24 | +43.90M, 2.68M, +41.23M | 24, 50 | 75, 133 |
| 5,000 | 39.8 | 15.45M | +19.21M | 1.24 | +43.92M, 3.03M, +40.89M | 31, 58 | 82, 139 |
| none | 41.0 | 15.46M | +19.25M | 1.25 | +43.84M, 3.08M, +40.76M | 33, 62 | 85, 143 |

- 60,000 to 40,000: +1.4M sold and +1.1M earned in 10.8 days (3%) for 6 more buys a day, 1.3M more paid and 5 more
  equip slots an account on average (peak 15 to 26). Under 40,000 the profit sold creeps up another 1.4M by 10,000, but
  2-3M of cheap copies are still unsold 3 days after and the equip tab doubles to triples (24-33 on average, peak
  50-62): earned does not rise.
- Mesos are not the limit: 1.24-1.34 of profit per meso paid at every cutoff. The slots and the time to sell are.
- With a larger C (4,000) a least fair hardly matters under 30,000: the C already cuts the cheap copies (none: 21 buys
  a day, +40.80M earned, equip tab 12 on average, 22 at the peak).
- "Earned" moves by about 0.5-1M between neighbouring rows for no reason but which dear lots are still unsold at the
  end: read steps smaller than that as noise. The scrolls' step in this run: 10,000 to 3,000 is +1.7M (2.0M before).

## The consolidated proposal (2026-12-01)

See `PROPOSAL.md`: list at 0.99 x fair; bid u x (0.80 x fair x N/(N+A) - p) >= C; A / C fitted per kind on the last 14
days by `refit_proposal.py` (a slot-hour worth 500 with one account, 100 with two; the leanest pair within 2% of the most
earned). One account: scrolls 8 / 2,000, NX 2 / 2,345, Etc 1 / 1,745, equipment 2 / 8,000: +37.75M against live +26.03M.
Two accounts: 10 / 1,500, 8 / 750, 0 / 500, 1 / 4,000: +42.28M against live +26.39M. Raw: `refit_proposal_raw.txt`.

## Checks of the consolidated proposal (owner's three questions, 2026-12-01)

`sell_rate_check.py` (raw: `sell_rate_check_raw.txt`), `oos_check.py` (raw: `oos_week1_raw.txt`, `oos_week2_raw.txt`).

- Least fair: none in the rule. Scrolls bought down to 999 fair; 46% (one account) / 52% (two) of scroll buys are under
  10,000 and bring 9% / 12% of the scroll profit (+1.37M / +1.91M). NX: 1-3 buys under 40,000. Etc: none under 10,000.
  Equipment under 60,000: 29 buys, 20%, +0.63M (one); 136 buys, 39%, +2.06M (two).
- Sale speed, our real lots (323 scroll, 125 NX, 52 equipment; every lot 1 unit at the middle, 7 at most): open-store
  hours buy to sold, middle: scrolls 0.84 (replay 0.43), NX 1.12 (1.30), equipment 2.21 (2.31). Share of daily volume a
  day while open: scrolls 0.17, NX 0.41, equipment 3.7 (the replay: 0.25, 0.25, 3.0). Hours hardly follow units / volume
  (slope 0.20, 0.39, 0.08; the replay assumes 1): by volume third, scrolls 1.19 / 0.67 / 0.91 h, NX 2.61 / 0.74 / 0.69 h.
- The store was open 53% of the time (store_closed.jsonl, 11-25 to 12-01); the replay keeps it open but for the trips.
- The proposed pairs at the measured speeds: one account +37.75M, slots 45 | 119; two +42.04M, 42 | 96. One account with
  the store open 53%: +37.72M, 57 | 129 (live +24.78M, 39 | 95). Gained does not move; slots do.
- C floor: only one account's NX (2,345) and Etc (1,745) sit on it. NX 750 and Etc 500 instead: +38.51M (+0.76M), slots
  63 | 165 against 48 | 131.
- Week on week (7-day fits): first week's own pairs 8/4,000, 1/2,345, 1/4,000, 1/6,000 (one) and 40/1,500, 2/500, 3/250,
  0/12,000 (two); second week's 15/1,745, 1/2,345, 0/6,000, 1/4,245 and 10/1,000, 3/1,000, 0/1,000, 2/1,000. On the second
  week: own +24.82M / +26.19M; the first week's pairs +22.59M / +22.18M; the 14-day pairs +22.03M / +24.72M; live +15.51M
  / +15.34M. The gain over live holds on days the fit did not see; the pairs themselves are not stable.

## Second version of the proposal: sale speed from our own lots, no C floor, trips in the objective (2026-12-01)

Owner: "the store replay and c floor should just be fitted to real lot sales time"; "if c floor isn't relevant just don't
even fit it"; "expected profit is one but number of buy trips is the other"; "score it by mesos profit and number of runs
per A, C choice and then combine the end metrics". Scripts: `speed_fit.py`, `refit_proposal.py` (rewritten: 1 minute),
`tabs_basic.sim` (SPEED mode; a kind on live's rule with par None). Raw: `speed_fit_raw.txt`, `refit_trips_raw.txt`,
`ac_table_1.csv`, `ac_table_2.csv`; the first objective tried: `refit_trips_power_raw.txt`.

- Sale speed (323 scroll, 125 NX, 52 equipment lots of ours, nearly all 1 unit). Three shapes per kind: a share of
  volume (what the replay had), a flat time, a wait then a share. Every one is off by x2.3-3.0 on a single lot (waiting
  is random); the wait-then-share shape has the means right by volume third. Fitted: hours = T0 + 24 x units / (s x
  daily volume), s 1 for scrolls and NX (capped at the market's whole volume), 4 for equipment (identical sales), T0 set
  so the replay of our real lots takes as long as they did: one account (wall clock) 1.48 / 1.69 / 1.64 h, two accounts
  (open-store hours) 0.77 / 1.26 / 0.96 h. Replay | real mean hours: 2.22 | 2.37, 3.27 | 3.39, 5.74 | 5.94.
- The 3.3-minute trip stop was too much: with it the replay held real lots twice as long as they took. One account's
  closures are now inside its wall-clock T0, and no trip stops the store in SPEED mode.
- Objectives tried: gained / trips^(1/K) cuts to a handful of trips (K 4: 29 a day, K 2: 8 a day), because 8% of the
  trips bring 73% of the gain. Profit "if sold" per pair, summed over kinds: wrong under about L 4,000 (thin copies sit
  unsold; the kinds share 18 slots). Kept: every pair scored once in the store with the other kinds on live's rules,
  then for each L the pick with the most gained - L x trips, replayed together; the choice is the fewest trips that
  keep 95% of the most gained.
- One account: most 41.59M at 70 trips a day. Keep 95%: 54 trips, +39.79M, pairs 8/5,000, 1/1,000, 0/4,000, 0/16,000,
  slots 32 | 81. Keep 90%: 40 trips, +37.70M, 8/8,000, 1/5,000, 0/4,000, 0/16,000, slots 17 | 57. Live 58, +29.65M.
- Two accounts: most 44.43M at 180 trips. Keep 95%: 109 trips, +42.38M, 8/2,000, 0/250, 0/1,500, 1/5,000, slots 40 | 121
  an account. Keep 90%: 62 trips, +40.48M, 8/4,000, 1/750, 0/4,000, 1/5,000, slots 18 | 81. Live 58, +29.39M.
- The second account adds little: 2.6M for twice the trips at 95%.

## Third version: sale times by N; equipment's A back to 3 (2026-12-01)

Owner: "the equipments is incorrect. with A being zero. we literarily had done research indicating to not be mispriced on
low indentical sales history to have it at a=2 or more ... you are grouping all N values in one ... probably true for
all items and N values". Scripts: `by_n_check.py`, `speed_fit.py` (per N), `tabs_basic.wait`, `refit_proposal.py`
(A_MIN: equipment 2). Raw: `by_n_check_raw.txt`, `speed_fit_raw.txt`, `refit_trips_raw.txt`; before this change:
`refit_trips_lumped_raw.txt`; by N without the floor: `refit_trips_byN_free_raw.txt`.

- What was wrong: one sale speed per kind, fitted on the lots of ours that SOLD. For equipment those are thick-N copies
  (3 h), their N taken from e_copy.ns (a count capped at 20, not the rule's decayed N), so every copy sold in
  1.6 h + 35 h / N and none stayed unsold. No real equipment buy of ours has a thin N.
- The market's next identical sale, by the rule's N (rows_all.pkl, a copy once): N 0-1 20% within 24 h, 41% within 72 h;
  1-2 28%, 57%; 2-3 43%, 73%; 3-6 59%, 87%; 6-12 81%, 98%; 12-25 94%, 100%; 25+ 100%, 100%.
- Now: an equipment copy sells when the market next buys an identical copy (its own next_h; one account x 1.48), never
  when none was seen. Scrolls and NX: a lot waits a x N^-b hours (one account 10.1 x N^-0.28, 12.5 x N^-0.33; two
  accounts 4.2 x N^-0.24, 11.4 x N^-0.39), a set so the replay of our real lots matches their mean (2.37 | 2.37 h,
  3.39 | 3.39 h); by N quarter real | formula, scrolls 3.89 | 4.05, 1.60 | 1.69, 1.86 | 1.51, 2.11 | 1.19.
- Equipment offers at A 0, C 16,000: 283 copies, 34.8M spent, +19.2M judged; N under 3: 90 copies, 12.0M, +3.4M, 33
  losers, 17 never resold. At A 3, C 3,000: 210 copies, 9.6M, +15.4M, 2 losers, 8 copies with N under 3.
- Our real buys by N: scrolls N under 50: 23 buys, of the 8 older ones 38% sold in the store, 50% to the NPC, 12% held;
  sold lots' mean open-store hours 3.69 (N under 50), 2.09, 1.83, 1.21 (N 500+). NX: 4.98, 3.09, 3.26, 1.87.
- Refit: one account, keep 95%: 54 trips a day, spent 42.68M, +36.57M, pairs 8/4,000, 1/750, 0/4,000, 3/3,000, slots
  26 | 82; keep 90%: 40 trips, +34.75M, 8/8,000, 1/2,000, 0/4,000, 3/3,000, slots 16 | 52. Two accounts, keep 95%: 60
  trips, 44.66M, +37.31M, 8/4,000, 1/500, 0/1,500, 3/2,000, slots 15 | 55; keep 90%: 44 trips, +35.32M, 8/8,000,
  1/2,000, 0/2,000, 3/2,000. Live 58 trips, +29.65M / +29.53M. The floor A 2 on equipment only binds for the 90% picks.

## Fourth version: the market's own later sales, our ratio to it by kind and N (2026-12-01)

Owner's answers: no floor on equipment's A ("we will see what is recommended"); two accounts = one buys while the other
sells, taking turns, each selling its own; hours online not a limit; our sale speed = the market's at the same kind and N
times our measured ratio to it; within 5% of the most profit, the fewest buy trips. Scripts: `speed_fit.py` (rewritten),
`tabs_basic.sim` (WAIT, TRIP_OPEN), `refit_proposal.py` (44 s), `half_life_check.py`. Raw: `speed_fit_raw.txt`,
`refit_trips_raw.txt`, `half_life_check_raw.txt`; the version before (sale times a x N^-b, equipment's A floored at 2):
`refit_trips_byN_floor2_raw.txt`.

- r = our store-open hours to sell / the market's hours to sell as many units from the same moment (equipment: to the
  next identical sale): scrolls N under 150 0.43, 150-500 2.36, 500-1,000 3.21, 1,000+ 7.29; NX under 100 0.91, 100-300
  5.61, 300-600 4.50, 600+ 2.58; equipment N under 6 0.55, 6-25 0.35, 25+ 1.11. Not one ratio for all: our time has a
  floor of about an hour whatever the item, the market's shrinks with N. For equipment we do sell in half the market's
  time or less up to N 25.
- A count of the market's units sold while we held a lot (first try) overstates: one market sale is often many units.
- Replay: a lot waits r x the market's real hours after its own offer; an item's lots one after the other; each kind's r
  moved together until our real lots replay to their real mean (factors 0.74, 0.90, 0.93).
- Refit, no floors: both scenarios pick scrolls 8/4,000, NX 1/750, Etc 0/4,000, equipment 1/3,000 at 95%: 68 trips a
  day, spent 53.60M, +41.34M (one account, slots 24 | 74) and +41.21M (two, 15 | 44 an account). At 90%: 8/6,000,
  1/1,000, 0/4,000, 1/5,000: 53 trips, +39.51M / +39.07M. Live 58 trips, +29.65M. Most: 43.41M at 117 trips a day (one).
- Equipment by A at L 8,000 (one account): A 0 / 16,000 +18.43M, A 1 / 3,000 +20.15M, A 2 / 1,500 +18.73M, A 3 / 1,500
  +16.47M. A 1 buys 56 copies with N under 3 of 407 (+2.2M, 17 losers); A 2 26 of 380 (5 losers).
- Half-life of N (rank correlation with the hours to the market's next sale; 1, 2, 4, 8, 16 days): scrolls -0.51 to
  -0.42, NX -0.75 to -0.71, equipment -0.63 to -0.53, Etc -0.15. Shorter is slightly better; 4 kept.

## Fifth version: the market's speed is a listing's, not the item's flow (2026-12-01)

Owner: "why is estiamted hours to sell for the market so low for scrolls 500+ for n and nx 300+ ... are we properly
accounting for the stores that have quotes at fair prices and not sold when we checked". He was right. Scripts:
`speed_by_n.py` (writes `market_listing_hours.json`), `speed_fit.py`, `refit_proposal.py` (54 s). Raw:
`speed_by_n_raw.txt`, `speed_fit_raw.txt`, `refit_trips_raw.txt`; the flow version: `refit_trips_flow_raw.txt`.

- What was wrong: the fourth version's "market hours" were the gap from our buy to the next sale of that item by any
  store (0.16 h for scrolls at N 1,000+): the item's flow, which shrinks with the number of stores selling it and counts
  no store that sat unsold. Our ratio to it (2 to 7 for thick items) only said how many stores share that flow.
- A listing's wait (speed_by_price.py's method by N: single-unit rows at 0.97-1.00 of fair at their shop's first
  reading, already sold or not; one first-reading age per kind, 1.94 h scrolls, 1.57 h NX, 2.11 h Etc): middle hours
  scrolls 2.24 (N under 150), 2.28, 1.80, 1.61 (1,000+), all 1.87; NX 3.54, 2.13, 1.64, 1.82, all 2.08; Etc 2.23, 2.54,
  1.44, 1.25. Ours (middle, store open): scrolls 2.54, 0.79, 0.61, 0.83, all 0.83; NX 2.89, 1.92, 0.74, 0.65, all 1.14.
  Ours / the market's: scrolls 1.13, 0.35, 0.34, 0.51, all 0.44; NX 0.82, 0.90, 0.45, 0.36, all 0.54. About half, as the
  owner expected, except at thin N (few lots of ours).
- Replay: a lot waits r x the listing's mean hours for its kind and N (+ the market's real time for a stack's further
  units); equipment unchanged (r x the hours to the next identical sale). Real lots replay to 1.45 | 1.38, 2.30 | 2.28,
  3.99 | 3.96 h.
- Refit, one account (two: the same pairs, within 0.1M): most 43.72M at 110 trips a day; 83 trips +42.24M (97%:
  8/3,000, 0/500, 0/1,500, 1/5,000, slots 41 | 106); 69 trips +41.16M (94%: 8/4,000, 0/500, 0/1,500, 1/5,000); 63 trips
  +40.70M (8/4,000, 1/500, 0/1,500, 1/5,000); 53 trips +39.51M (90%: 8/6,000, 1/1,000, 0/4,000, 1/5,000). Live 58 trips,
  +29.65M. The gained curve hardly moved from the flow version (68 trips +41.34M there); the 95% pick did, because the
  line falls between two neighbouring picks.
- Equipment by A (L 8,000): 0 / 24,000 +17.24M; 1 / 5,000 +19.26M; 2 / 1,500 +18.73M; 3 / 1,500 +16.47M.

## Hours to sell at about fair, every kind and N group (2026-12-01)

Owner: "show me all the categories and all the n value groups for this hours to sell at about fair". `speed_by_n.py`
(now with fine N groups and equipment), raw: `speed_by_n_raw.txt` ("ALL N GROUPS", "EQUIPMENT"). The fit's own groups and
`market_listing_hours.json` are unchanged.

- Scrolls, a listing's middle hours by N (0-25 ... 2,500+): 1.62, 2.00, 2.53, 2.32, 2.48, 2.19, 2.06, 1.59, 1.60, 1.87,
  1.28; ours 3.31 (6 lots), 5.26 (1), 2.36 (10), 1.98 (5), 1.18 (14), 0.79 (33), 1.07 (11), 0.56 (41), 0.83 (86), 0.99
  (24), 0.76 (43). All: 1.87 against 0.83.
- NX (0-25 ... 1,500+): 4.07, 4.25, 2.91, 2.21, 2.05, 1.72, 1.54, 1.54, 1.57, 2.24; ours 4.98 (2), 2.73 (6), 3.28 (8),
  1.38 (8), 2.32 (12), 0.63 (24), 1.24 (18), 0.64 (29), 1.15 (7), none. All: 2.08 against 1.14.
- Etc (0-150, 150-500, 500-1,000, 1,000-1,500): 2.23, 2.54, 1.44, 1.25; all 1.70; no lots of ours.
- Equipment, 26,329 listings at 0.97-1.00 of their group's fair, by the rule's N (1-2, 2-3, 3-6, 6-12, 12-25, 25-50,
  50+): sold by the first reading 14.6%, 16.8%, 18.0%, 17.8%, 22.1%, 27.1%, 34.7%; within 3 days 16.7%, 18.8%, 20.3%,
  20.0%, 24.2%, 29.9%, 38.2% (all 29.4%): most never sell, so no middle. Hours to the market's next identical sale:
  51.7, 31.3, 17.6, 8.2, 4.1, 1.9, 0.3. Ours (middle, store open): 4.70 (1 lot), 1.48 (4), 4.17 (9), 0.50 (8), 2.47
  (10), 1.79 (8), 1.20 (7); all 1.97 on 48 lots.
- A market listing's wait hardly changes with N for scrolls (1.3 to 2.5 h); thin NX is slower (4 h under N 50). We are
  at about half the market from N 150 (scrolls) and N 300 (NX) up; under that, no faster than the market, on few lots.

## Today's data (to 12-01 14:28), hours to sell for the last 14 days (2026-12-01 afternoon)

Owner: "pull all the data including the most up to date ones from just today. and rerun that fit ... run it for the last
2 weeks ... i haven't had a buyer/seller running 24/7 it only runs for 10 - 14 hours per night. so that needs to reflect
the time to sell properly". Pulled: `deploy/fetch_central.py --delta` (the whole copy: the last one was 32 h old; the
server answered after), `research/lean/refresh.py` on the scratch state (53 s, `lean_refresh_2026-12-01_pm.log`),
`lean_offers.py` to `<9d3dfa2a scratch>/lean3` (514,311 sales, 15,080 offers). Raw: `speed_by_n_raw.txt`,
`speed_fit_raw.txt`, `refit_trips_raw.txt`; the runs on the data to 03:17: `speed_by_n_to_1201_0317_raw.txt`,
`refit_trips_to_1201_0317_raw.txt`, `market_listing_hours_to_1201_0317.json`.

- Our time to sell is right for a store that runs part of the day: only hours inside a logged open stretch
  (store_closed.jsonl) count. The log has the store open 12.8, 13.8, 13.3, 14.4, 10.6, 9.4 h on the nights of 11-25 to
  11-30; 474 of 497 sale rows fall inside an open stretch (485 within 5 minutes, 494 within 30); the stretch after a
  run's last logged close is 0.8 h against 76.4 h logged (1%). Left open: our hours are all night hours, the market's
  round the clock.
- Our sale price over the fair at the buy (middle): scrolls 0.978, NX 0.978, equipment 0.973. The market's band is now
  0.97-0.99, rows of the last 14 days (11-17 14:28 to 12-01 14:28).
- Scrolls, a listing's middle hours by N (0-25 ... 2,500+): 5.74, 4.86, 4.21, 3.06, 2.90, 2.14, 1.81, 1.39, 1.42, 1.48,
  1.18, all 1.81; ours 3.31 (6 lots), 5.26 (1), 2.33 (12), 1.81 (7), 1.40 (15), 1.11 (38), 1.08 (12), 0.61 (58), 0.83
  (99), 0.99 (25), 0.73 (50), all 0.84 on 323: ours / the market's 0.44 to 0.67 in every group, 0.46 overall.
- NX (0-25 ... 1,500+): 5.51, 4.97, 3.16, 2.00, 1.74, 1.20, 1.14, 1.22, 1.45, 1.83, all 1.76; ours 2.83 (3), 2.73 (6),
  3.03 (12), 1.38 (8), 2.32 (12), 0.66 (26), 1.24 (20), 0.64 (29), 1.15 (9), all 1.12 on 125: 0.52 to 1.34, 0.64 overall.
- Etc (150-500, 500-1,000, 1,000-1,500): 2.77, 1.18, 1.14, all 1.64.
- Equipment, 16,625 listings (N 1-2, 2-3, 3-6, 6-12, 12-25, 25-50, 50+): sold by the first reading 11.3%, 12.1%, 13.1%,
  15.5%, 19.9%, 26.1%, 33.6%; within 3 days 13.2%, 13.8%, 15.0%, 17.9%, 22.1%, 29.1%, 37.1%; hours to the group's next
  identical sale 33.1, 22.8, 15.2, 7.8, 4.1, 1.9, 0.3; ours 4.70 (1), 1.48 (4), 4.17 (9), 0.50 (10), 2.60 (13), 1.79
  (10), 1.81 (8), all 2.01 on 56.
- A/C refit on these speeds; the lots' window is still 11-13 to 11-27 (4 days to play out; equipment rows end 11-30).
  One account: most 44.02M at 113 trips a day; 85 trips +42.55M (8/3,000, 0/500, 0/1,500, 1/4,000, slots 40 | 100); 71
  trips +41.47M; 56 trips +39.91M (8/5,000, 1/1,000, 0/4,000, 1/5,000). Two accounts: 89 trips +43.09M (equipment
  1/3,000); 60 trips +40.37M. Live 58 trips, +29.65M.

## Sixth version: the market's time to sell from first-reading sales and each shop's age bound (2026-12-01)

Owner: "i don't know if hours til next identical sale is a good measure of time to sell ... come up with a better
estimator from market data ... sold at first reading and sodl within 3 days ... generalizable to all categories and n
values ... the data of how many scrapers we had going and channel staleness leading up to the re-read which gives you an
estimate of how long the shop has been open. so with that value and first read sell rate". Scripts: `market_tts.py`
(writes `market_time_to_sell.json`), `speed_fit.py` (one r per kind), `refit_proposal.py`. Raw: `market_tts_raw.txt`,
`speed_fit_raw.txt`, `refit_trips_raw.txt`; the bucket-ratio run before: `refit_trips_listing_buckets_raw.txt`.

- "Sold within 3 days" is no measure: 96% of equipment copies seen unsold are read once only (12,369 copies, 514 seen
  sold later). Only the first reading is solid.
- The estimator: rows at 0.97-0.99 of fair at their shop's first reading (last 14 days), sold or not; the shop opened at
  an unknown moment of the gap since the room's previous completed crawl (central.db crawls; 10 minutes to 12 h kept;
  middle 2.8-2.9 h); sale time Weibull, scale exp(a) x N^-b, shape k, by maximum likelihood per kind. Found sold by gap,
  seen | fitted, scrolls: 18% | 21% (10-30 min), 35% | 29%, 37% | 37%, 46% | 45% (2-4 h), 52% | 54%, 53% | 61% (8-12 h);
  equipment 8% | 9%, 16% | 15%, 21% | 21%, 28% | 27%, 32% | 34%, 36% | 42%. The sale rate falls with age (shape 0.40 to
  0.51): the rows that sell go early.
- Middle hours to sell: scrolls 163.9 x N^-0.718 (30,876 rows), NX 49.7 x N^-0.531 (53,495), Etc 36,025 x N^-1.655
  (1,488 rows, N 150-1,500, the scrolls' shape), equipment 34.0 x N^-0.432 (19,042). Gaps to 6 h only: 152.0 x N^-0.713,
  35.6 x N^-0.489, 36,556 x N^-1.655, 26.9 x N^-0.400.
- Each N group alone (middle hours): scrolls 17.6 (N 0-25), 13.7, 9.1, 5.4, 4.2, 2.3, 2.1, 1.0, 0.8, 1.05, 0.47
  (2,500+), all 1.62; NX 42.1, 26.9, 10.5, 3.3, 2.6, 1.0, 0.88, 0.87, 1.46, 2.16, all 2.39; Etc 3.68, 0.56, 0.27;
  equipment 37.6 (N 1-2), 36.6, 26.6, 17.5, 10.1, 5.7, 3.0 (50+), all 5.9. Against research/sell_price (store ages from
  shop ids, 11-15 to 11-25): scrolls 1.2, NX 1.6 to 4.4, equipment 4.3 to 9.7: the same range.
- Equipment against the hours to the next identical sale (33.1, 22.8, 15.2, 7.8, 4.1, 1.9, 0.3): a LISTING waits longer
  at every N. For our own copies the replay now waits 0.30 x the market's (8 h at N 1.5, 5 h at N 4, 1 h at N 100)
  where it had 0.4-1.0 x the next identical sale (17 h, 8 h, 0.3 h).
- Ours / the market's, the middle of each lot's ratio: scrolls 0.64, NX 0.44, equipment 0.20; by N group scrolls 0.25,
  0.43, 0.50, 0.92; NX 0.40, 0.71, 0.39, 0.44; equipment 0.07, 0.18, 0.53. One r per kind is used (owner: "assume that
  we will have similar experience with all our items vs the market in that ratio").
- Refit, one account: most 44.60M at 116 trips a day; 89 trips +43.16M (8/3,000, 0/500, 0/1,500, 1/3,000, slots
  55 | 138); 81 trips +42.29M (94.8%: 8/3,000, 1/1,500, 0/1,500, 1/3,000, slots 30 | 104); 58 trips +40.20M (8/4,000,
  1/1,500, 0/1,500, 0/16,000). Two accounts: 78 trips +41.76M (8/3,000, 1/750, 0/250, 1/5,000); 54 trips +39.59M.
  Live 58 trips, +29.50M / +28.87M.

## Our own lots completed: every store-sold equipment lot, and the lots not sold (2026-12-01)

Owner: "i want to make sure for our sales data it is based on total all time across all shop listings we had for that
item ... a steel slain that was listed over a few days. that is properly included". `speed_fit.lots`, `eq_group`.

- A lot's hours run from the buy to its last unit sold, summed over every stretch the store was open in between. The
  Steel Slain: bought 11-26 08:36 for 499,999 (fair 1,299,999), sold 11-29 05:27 for 549,990 after the fee: 68.9 h on
  the clock, 39.7 h with the store open, over 4 nights. It was in the sample.
- Found on the way: 11 equipment lots sold in the store were NOT in the sample (their copy was not matched to an
  identical-sales group: seller's name or price differed), some of the slowest among them (Blue Calas 33.9 h over 3
  nights, Cromi 13.8 h, Pansy Earrings 9.4 h). Fixed (the item's copy at that price, else the group nearest the fair
  bought on): equipment 67 sold lots (was 56), middle 2.31 h (was 2.01), mean 4.57 h (was 3.84); N under 6: 22 lots,
  middle 4.46 h (was 1.63 on 15 lots).
- Lots not sold in the store (still held, or given to the NPC) now count in the kind's ratio as longer than any:
  scrolls 4 of 343 buys, NX 9 of 135 (three held 22 to 48 h), equipment 8 of 75 (one held 31 h). 16 scroll buys and 1
  NX buy sold after the data's end are in neither.
- Ours / the market's, one per kind: scrolls 0.65, NX 0.48, equipment 0.26 (were 0.64, 0.44, 0.20).
- Refit, one account: most 44.55M at 116 trips a day; 82 trips +42.50M (95%: 8/3,000, 1/1,000, 0/1,500, 1/3,000, slots
  35 | 116); 68 trips +41.42M; 59 trips +40.30M (8/4,000, 1/1,000, 0/4,000, 0/16,000). Two accounts: 79 trips +40.80M;
  58 trips +38.72M.

## Our Etc sales told apart from the scrolls (2026-12-01)

Owner: "we did sell etc already. how come its not reflected. do you have our most up to date sales data?" The buyer's
logs are current to its last run (last buy 12-01 08:49:58, last store sale 08:52:49; one buyer folder, MapleMarket-4).
The Etc lots were there but logged with kind "stackable", so the sample had them among the scrolls. Now told apart by
the item (`trade_items.is_etc`, `speed_fit.KINDS`).

- Etc since 11-30 22:10: 20 buys (One-Handed Weapon Crafting Catalyst 8, Two-Handed 8 (9 units), Scroll Crafting
  Catalyst 2, Ancient Scroll 2 (4 units)), 20 units sold in 12 sale rows. In the sample: 18 lots sold (N 820 to 1,230;
  middle 0.57 h, mean 1.51 h: twelve within 45 minutes, six in 2.4 to 5.4 h), 2 not sold yet.
- Ours / the market's: Etc 1.53 (the market's formula gives 0.3 to 0.5 h at that N); scrolls 0.66 on 305 lots (were
  0.65 on 323 with the Etc lots in).
- Refit, one account: most 43.93M; 80 trips a day +42.08M (8/3,000, 1/500, 0/1,000, 1/4,000, slots 39 | 122). Two
  accounts: 80 trips +41.51M (8/3,000, 1/750, 1/250, 1/4,000).

## Meso-weighted fits: the market's curve and our own (2026-12-01)

Owner: "i want to make sure the market formula fit is meso weighted ... the curve is fit on all market sales data meso
weighted. can we also do a fit of our own sales data with meso weighted fit." It was NOT weighted before (every row the
same). `market_tts.py` (fit(w=), fit_ours), raw: `market_tts_raw.txt`; the unweighted run: `market_tts_unweighted_raw.txt`,
`market_time_to_sell_unweighted.json`; plot data: `tts_plot.json`.

- The market, each row weighted by its price (middle hours to sell; unweighted in brackets): scrolls 369 x N^-0.889
  (164 x N^-0.718); NX 231 x N^-0.802 (50 x N^-0.531); Etc 635 x N^-1.053 (36,025 x N^-1.655); equipment 55.2 x
  N^-0.595 (34.0 x N^-0.432). Shapes 0.49 to 0.52. Dear rows sit in thin items and sell slower, so the weighted curves
  are steeper.
- Ours, each lot weighted by its mesos at fair, Weibull with the lots not sold counted as "longer than held": scrolls
  6.99 x N^-0.317 (305 sold, 2 not; 39.2M); NX 0.24 x N^+0.195 (125, 9; 32.0M: flat to slightly rising, 0.5 h at N 50,
  0.9 h at N 1,000); Etc 1,570 x N^-1.053 (18, 2; 0.9M; the slope held at the market's: our lots span N 820 to 1,230
  only); equipment 7.26 x N^-0.417 (67, 8; 19.7M).
- Ours / the market's by N (formulas): scrolls 0.07 (N 0-25), 0.22 (50-100), 0.56 (250-500), 0.90 (750-1,000), 1.08
  (1,000-1,500), 1.80 (2,500+); NX 0.04 (25-50), 0.25 (200-300), 0.72 (600-900), 1.19 (900-1,500); equipment 0.14 (N
  1-2), 0.17 (3-6), 0.22 (12-25), 0.33 (50+); Etc 2.47. One ratio per kind does not hold for scrolls and NX: our time
  falls far more gently with N than the market's. For equipment it is 0.14 to 0.33.
- The replay still runs on one ratio per kind x the (now meso-weighted) market curve: scrolls 0.97 (0.38 after the
  replay match), NX 0.53 (0.57), Etc 1.34 (1.75), equipment 0.22 (0.24). Refit on it, one account: most 44.60M; 105
  trips a day +43.47M (8/2,000, 1/250, 0/1,500, 1/4,000, slots 58 | 140); two accounts 97 trips +42.32M. Open: use
  our own curves in the replay instead.

## Combining the market's sale time with ours: backtest and proposal (2026-12-01)

Owner: "is there some sort of average between the market's implied estimated sales time and ours ... run a quick backtest
to see what leads to the most consistent or accurate sales time estimate ... you can directly use the meso weighted
data point for our sales data and markets sales data to find your best fit". `tts_blend.py` (raw `tts_blend_raw.txt`;
writes `sale_time.json`, `tts_blend_curves.json`); `speed_fit.py` reads it with TTS_FILE=sale_time.json.

- Seven ways to estimate OUR middle hours, all meso-weighted: the market's curve; the market's slope with our level;
  ours alone; the two curves averaged on the log scale with 25%, 50%, 75% on ours; one slope fitted to both data sets
  at once (each counting the same) with our level.
- Backtest: each night of ours left out in turn (scrolls 7 nights, NX 5, equipment 7), fitted without it, scored on
  its lots. Mean over the three kinds: log-likelihood | a lot's hours typically off by | bias either way:
  market -2.017 | x4.66 | x3.64; market slope -1.841 | x3.28 | x1.43; ours -1.773 | x2.98 | x1.41; blend 25%
  -1.903 | x3.90 | x2.87; blend 50% -1.816 | x3.40 | x2.26; blend 75% -1.766 | x3.15 | x1.78; joint slope -1.775 |
  x2.99 | x1.41. By kind (log-likelihood): scrolls joint -1.193, ours -1.196, blend 75% -1.197, market -1.355; NX
  blend 75% -1.467, ours -1.476, joint -1.486, market -1.658; equipment market slope -2.597, blend 75% -2.633, joint
  -2.645, ours -2.646, market -3.036.
- Read: the market's LEVEL hurts (its times are 2 to 15 times ours at thin N, so any average with it overstates our
  time: the 50/50 average is off by x3.40 against x2.98 and biased x2.26); the market's SLOPE is harmless and helps
  where we have few lots (equipment). Blend 75%, ours and joint tie on log-likelihood (0.009 apart, far inside the
  night-to-night noise); ours and joint are better on error and bias.
- Proposed: joint slope (our level, one slope from both data sets): scrolls 8.66 x N^-0.350; NX 1.29 x N^-0.100 (our
  own slope alone was +0.195, upward); Etc 1,570 x N^-1.053 (our lots span too little N: the market's slope, our
  level); equipment 7.82 x N^-0.450.
- A/C refit on it (replay matched to our real lots: 1.40 | 1.42, 2.19 | 2.21, 1.44 | 1.51, 4.54 | 4.57 h), one
  account: most 45.70M at 130 trips a day; 91 trips +43.98M (8/3,000, 0/500, 0/1,500, 0/10,000, slots 52 | 144, 94.32M
  spent); 77 trips +42.90M; 61 trips +41.22M (8/6,000, 1/1,000, 0/4,000, 0/10,000). Two accounts: 124 trips +45.37M
  (8/2,000, 0/250, 0/0, 1/2,000); 65 trips +41.42M. Equipment's A is 0 again with C 10,000: by A (a trip must earn
  5,000): A 0 / 10,000 +20.86M at 30.5 a day; A 1 / 1,500 +21.47M at 42.4; A 2 / 500 +19.97M at 41.7; A 3 / 500 +17.35M.

## The 50/50 sale-time estimate, tested out of our own range, and the A/C fit on it (2026-12-01)

Owner: "this is not suppose to be a fit for the best this dataset of estimated sales time. which for our sales data is
very limited and localized to just this one period with these one sets of items"; then "the most reasonable fit is the
one that is 50/50 of our data and the market. trained on the last 2 weeks of data each refit ... estimate the optimal A
and C". `tts_blend.py` (out-of-range tests, week against week), `speed_fit.ratios` (as_given), raw `tts_blend_raw.txt`,
`refit_trips_raw.txt`; the joint-slope run: `refit_trips_joint_slope_raw.txt`.

- Out of our own range (fitted on part of our lots, scored on the rest; mean over scrolls, NX, equipment and three
  tests: thick N -> thin, thin -> thick, items left out): log-likelihood | typically off by | bias: market -2.023 |
  x4.64 | x3.64; market slope -1.911 | x3.43 | x1.83; ours -1.954 | x3.17 | x1.59; blend 25% -1.887 | x3.80 | x2.78;
  blend 50% -1.798 | x3.37 | x2.12; blend 75% -1.795 | x3.19 | x1.71; joint slope -1.846 | x3.08 | x1.48. Ours alone
  fails worst where it must extrapolate (equipment thick -> thin: -4.763, thin lots took 2.8 times its estimate).
- The market's curve one week against the next (middle hours at a thin, middle, thick N): scrolls 7.5, 2.7, 1.08 then
  2.6, 0.99, 0.42; NX 8.7, 2.8, 1.3 then 4.6, 1.5, 0.7; equipment 126, 31, 7.5 then 13.6, 7.2, 3.9. Crawls a day:
  about 6,000 to 11-25, 13,000 on 11-26, 23,000 on 11-27, 35,000 to 56,000 since; the gap's middle fell from 3.1-3.5 h
  to 0.3 h, and the share found sold at a 2-4 h gap rose from 35% to 68% (scrolls): a shop "first read" after a long
  gap in a densely crawled room is probably older than its gap.
- The estimate (blend 50%): scrolls 50.8 x N^-0.603, NX 7.48 x N^-0.303, Etc 998 x N^-1.053, equipment 20.0 x
  N^-0.506. In the replay (mechanics matched once on our own curve: r 0.90, 2.28, 0.60, 1.40) our real lots take 2.85,
  4.69, 2.44, 11.64 h against 1.42, 2.21, 1.51, 4.57 real.
- A/C fit, one account: most 39.55M; 50 trips a day +37.65M (8/4,000, 1/1,000, 0/4,000, 1/12,000, slots 25 | 90,
  46.04M spent); 36 trips +35.91M (8/8,000, 1/2,000, 0/4,000, 1/12,000). Two accounts: most 38.63M; 67 trips +36.74M
  (8/3,000, 2/250, 3/1,500, 3/4,000, slots 23 | 88 each); 51 trips +35.55M. Live 58 trips, +29.23M / +26.98M.

## One A per kind for both scenarios, unsold stock worth nothing either way (2026-12-01)

Owner: "the fit should be just a single A value for both 1 and 2 Account and varying C values that find the best fit
for 95% of total profit. and i think total profit shouldn't value what has not yet been sold as a loss it should just
be zero not a loss." `refit_proposal.py` (A_FIX, path, choice), `tabs_basic.UNSOLD_LOSS`, slots_sim (a copy never seen
resold: 0 instead of its cost lost); run with UNSOLD_LOSS=0. Raw: `refit_trips_raw.txt`; the run before (A free, unsold
lost at cost): `refit_trips_5050_free_a_raw.txt`; the near-best sets of that run: `ac_check_raw.txt`.

- Before this change (unsold lost at cost, A free), the picks keeping 95%: one account, nine picks from 50 to 99 trips a
  day, all with equipment 1/12,000, scrolls 8, NX 0 or 1, Etc 0; two accounts, three picks (67, 91, 158 trips), all with
  equipment 3/4,000. Moving one kind's A around the choice: equipment A 0/32,000, 1/12,000, 2/6,000, 3/3,000 gain 37.76M,
  37.65M, 37.09M, 36.56M with one account and 35.78M, 34.54M, 35.81M, 36.74M with two: A and C trade off, and the A a
  scenario lands on is inside the noise.
- The A per kind (most gained - L x trips summed over both scenarios, each with its best C): scrolls 8 (A 5-10 within
  0.4M), NX 0 (A 1 -0.2M), Etc 1 (A 0 the same), equipment 0 (A 1 -6.3M, A 2 -9.9M, A 3 -13.9M).
- One account: most 47.22M; keeping 95%: 74 trips a day, 89.26M spent, +45.12M, 8/4,000, 0/1,000, 1/1,500, 0/10,000;
  still unsold at the end 21.54M; bag slots 132 average, 300 at the peak (equip tab 70 | 180). Two accounts: most
  48.93M; 118 trips a day, 108.79M spent, +47.22M, 8/3,000, 0/250, 1/1,500, 0/4,000; unsold 39.69M; slots 143 | 338 an
  account. Live +29.6M with 0.35M / 2.52M unsold.
- With unsold stock worth nothing either way, a lot that never sells costs the fit nothing but its trip: nothing holds
  the stock back (it was the unsold loss that did), so equipment's A falls to 0 and the bag fills far past what an
  account holds. A limit on stock is needed for this definition to give a usable rule.

## One A per kind, unsold stock a loss again (2026-12-01)

Owner: "maybe the issue is unsold should be considered losses. yes lets keep that and refit". Run with UNSOLD_LOSS=1;
raw `refit_trips_raw.txt`; the unsold-as-nothing run: `refit_trips_unsold_zero_raw.txt`.

- A per kind (gained - L x trips summed over both scenarios, against the best): scrolls 8 (A 5 -0.34M, A 10 -0.11M, A 0
  -2.12M); NX 2 (A 1 -0.18M, A 3 -0.41M, A 0 -0.67M); Etc 0 (A 1 the same); equipment 2 (A 1 -0.46M, A 3 -0.47M, A 0
  -1.22M, A 5 -4.16M).
- One account: most 39.45M; keeping 95%: 65 trips a day, 44.94M spent, +37.90M, C 3,000 / 500 / 2,000 / 6,000, nothing
  unsold, slots 30 | 102. Picks keeping 95%: 65 to 119 trips a day, all with equipment 2/6,000.
- Two accounts: most 38.43M; 86 trips a day, 47.37M spent, +37.51M, C 2,000 / 250 / 250 / 16,000, slots 21 | 83 each.
  Three picks keep 95% (86, 113, 158 trips), all with equipment 2/16,000.
- Live 58 trips, +29.23M / +26.98M.

## How two accounts list: both stores open, most profit per hour first (2026-12-01)

Owner: "while both are operational one is doing all the buying, the other is doing the listing ... list the longest to
list items first like equipments ... or you can pitch a listing methology that is simple and intuitive and is profit
maximizing ... for 2 accounts, the C value should intuitively be lower than the one account for all the categories".
`tabs_basic.sim` rewritten (LIST_ORDER, TWO; it reproduces the last run exactly: 37.90M at 65 trips, 37.51M at 86).
Raw: `refit_trips_raw.txt` (TWO=both, LIST_ORDER=value); the in-turns run: `refit_trips_shared_a_turns_raw.txt`.

- A held at scrolls 8, NX 2, Etc 0, equipment 2, C by the 95% rule: setup | order | most | choice (trips a day, gained,
  C scrolls; NX; Etc; equipment) | bag slots average / peak:
  one account | rate (as before) | 39.45M | 65, +37.90M, 3,000; 500; 2,000; 6,000 | 30 / 102
  one account | slowest first | 40.28M | 68, +38.44M, 3,000; 250; 1,500; 5,000 | 51 / 164
  one account | most profit per hour first | 39.80M | 66, +38.25M, 3,000; 500; 2,000; 5,000 | 32 / 106
  one account | oldest first | 40.29M | 71, +38.92M, 3,000; 250; 1,500; 4,000 | 68 / 187
  in turns | rate | 38.43M | 86, +37.51M, 2,000; 250; 250; 16,000 | 21 / 83
  in turns | slowest first | 40.63M | 70, +38.77M, 3,000; 750; 750; 4,000 | 36 / 156
  in turns | most profit per hour | 38.99M | 61, +37.07M, 3,000; 750; 3,000; 8,000 | 15 / 66
  in turns | oldest first | 40.87M | 73, +39.58M, 3,000; 500; 750; 3,000 | 44 / 170
  both open | rate | 45.64M | 120, +43.41M, 2,000; 250; 500; 500 | 30 / 89
  both open | slowest first | 44.87M | 129, +43.91M, 2,000; 250; 500; 250 | 65 / 160
  both open | most profit per hour | 45.57M | 120, +43.41M, 2,000; 250; 500; 500 | 28 / 86
  both open | oldest first | 45.54M | 129, +43.91M, 2,000; 250; 500; 250 | 59 / 151
- Pitched: both stores open; the account holding fewer items makes each trip (79 s closed) and keeps what it buys; a
  store over 18 items lists the most profit per hour on the shelf first.
- Shared-A refit on it: A scrolls 8, NX 1 (A 0 -0.09M), Etc 0, equipment 1 (A 0 -0.02M, A 2 -1.42M, A 3 -4.08M). One
  account: 64 trips a day, 48.71M spent, +38.12M, C 3,000 / 500 / 1,500 / 16,000, slots 28 | 99. Two accounts: 124
  trips, 64.81M, +45.43M, C 2,000 / 250 / 500 / 1,500, slots 39 | 99 each (equip tab 25 | 55). Live +28.98M / +29.65M.

## Both stores open is the fit's selling logic (2026-12-01)

Owner: "yes i like that. for 2 accounts set that up as the logic of selling. now show me what the new fit is for A and C
given that". `refit_proposal.py` now defaults to TWO=both, LIST_ORDER=value and TTS_FILE=sale_time.json; rerun gives
the same fit: A scrolls 8, NX 1, Etc 0, equipment 1; one account C 3,000 / 500 / 1,500 / 16,000 (64 trips a day,
+38.12M); two accounts C 2,000 / 250 / 500 / 1,500 (124 trips, +45.43M). Only the research replay: the runner's own
selling code is not touched.

## How equipment sells in the replay: the fixed wait fixed (2026-12-01)

Owner: "A=1 for equipments seems to be lower than I expect ... we might be over estimating the sales of an equipment";
and "in the 75 situation was that 75 for market or for our data": 75% on OUR data, 25% on the market.
`speed_fit.hours` (SPREAD), `tabs_basic` (EQ_GROUP), `fit_ab.equipment` (grp), `tts_blend.py` (a blend's shape is blended
too). Raw: `refit_trips_raw.txt`; before: `refit_trips_fixed_wait_raw.txt`; equipment on the market's curve alone:
`refit_trips_eq_market_raw.txt` (`sale_time_eq_market.json`).

- As it was: every copy waited the same hours for its N (12 h at N 2, 7 h at N 5, 5 h at N 10) and then sold for sure, at
  the judged price. Nothing was ever left unsold: an overstatement. By the estimate's own spread (shape 0.64) the share
  still unsold after 72 h is 17% at N 1, 11% at N 2, 8% at N 3, 5% at N 5, 3% at N 10, 1% at N 25.
- Several copies of one identical group: 593 copies in 482 groups at A 1 / C 1,500; 2% bought within 24 h after another
  of the group. They now sell one after the other; small.
- Now each lot's wait is one draw from the spread around the middle (all kinds; shapes 0.82, 0.59, 0.74, 0.64).
- Refit: A scrolls 8, NX 0 (A 1 -0.13M), Etc 0, equipment 1 (A 0 -0.67M, A 2 -1.88M, A 3 -4.31M). One account: 58
  trips a day, 58.90M spent, +38.50M, C 4,000 / 1,000 / 1,500 / 10,000, unsold 0.35M, slots 30 | 70. Two accounts: 89
  trips, 69.68M, +42.97M, C 3,000 / 500 / 1,500 / 3,000, unsold 0.34M, slots 18 | 49 each. (Before the fix: 64 trips
  +38.12M and 124 trips +45.43M.) Live +28.68M / +29.65M.
- Equipment on the market's curve alone (55 x N^-0.60, shape 0.52): A still 1 (A 2 -1.38M, A 0 -3.09M, A 3 -2.64M); C
  16,000 (one account, 8.8 copies a day) and 8,000 (two, 16.0 a day); 45 trips a day +35.44M and 101 trips +41.03M.
  A slower sale shows in C, not in A.

## A straight from the data, C fitted after (2026-12-01 night)

Owner: "fundamentally A is not being calculated properly ... simply and intuitively set what A should be for each category with only market data and our trades data. and fair pricing data ... then we estimate what C should be".

`a_from_data.py` (4 s): for every offer at or under 0.80 x fair, the share of fair that came back (later resale capped at fair / fair, 0 if never resold); A = least-squares N / (N + A) on it, meso-weighted. Ceiling held at 1 (the rule has no ceiling; with a fitted ceiling of 0.93-0.99 the A's are 0.75 equipment, 2.5 scrolls, 1.5 NX, 0.5 Etc).
- On the average: scrolls 6, NX 2.5, Etc 2, equipment 1.
- On the low quarter of each N group (3 buys in 4 bring back at least this): scrolls 30, NX 5, equipment 2.5; Etc too few groups.
- Our own lots brought back 0.79-0.98 of fair at every N (live's rule picked them; 3-15 lots a group).

`refit_proposal.py` with `A_GIVEN` (10 s; only C is fitted): average set one account C 3,000 / 2,000 / 1,000 / 10,000, 64 trips, +37.79M; two accounts 2,000 / 500 / 1,000 / 3,000, 108 trips, +42.81M. 3-in-4 set one account 2,000 / 1,000 / 250 / 5,000, 67 trips, +35.43M, nothing unsold; two accounts 1,000 / 250 / 1,000 / 750, 139 trips, +40.34M, nothing unsold. The replay-fitted A's (8, 0, 0, 1) gave +38.50M / +42.97M: the measured average A's cost 0.7M / 0.2M against them.

## A on all the data, average and 25th percentile (2026-12-01 night)

Owner: "do this A fit using all the item quotes and sales data we have in the entirety of all time period. and tell me what the A values are in average and 25 percentile". The scans start 11-11 (40 before), equipment copies 11-15; `a_from_data.py`'s first fit already took every offer in the cache. New: the 25th percentile fitted lot by lot (the quantile's own loss), no N groups.

| Kind | Days | Offers at or under 0.80 x fair | A, average | A, 25th percentile | First half (average, 25th) | Second half |
|---|---|---|---|---|---|---|
| Stat scrolls | 11-11 to 11-30 | 12,790 | 6 | 40 | 8, 40 | 0, 15 |
| NX | 11-12 to 11-30 | 853 | 2.5 | 5 | 2.5, 5 | 3, 5 |
| Etc | 11-15 to 11-30 | 95 | 2 | 4 | 2.5, 6 | 0.25, 0 |
| Equipment | 11-15 to 11-27 | 2,888 | 1 | 2.5 | 0.75, 2.5 | 1, 3 |

Every lot the same weight instead of by mesos: scrolls 6, 30; NX 0.5, 3; Etc 8, 30; equipment 1, 2.

## Why only offers at or under 0.80 x fair (2026-12-01 night)

Owner: "why is it that only offers at or under 0.8x fair are counted. should we use all offer data or no". Two reasons: the rule never bids over 0.80 x fair, and `lean_offers.py`'s extract keeps nothing above it (15,080 offers, the dearest at 0.80). `a_by_depth.py`: within those, A on the average does not move with how deep the offer was: scrolls 6 / 6 / 8, NX 2.5 / 2.5 / 3, equipment 1 / 1 / 1 (under 0.50, 0.50-0.65, 0.65-0.80 of fair). So a cheaper offer is not a worse moment; offers above 0.80 would need a new extract to compare. Raw: `a_by_depth_raw.txt`.

## All the data, the four steps (2026-12-01 evening)

Owner: "literarly all the data we have ... 1. the ideal half life for N ... 2. fit for A per category. give me 50th percentile and 25 percentile values 3. estimates sales time ... 5050 ... 4. using the N, 25th percentile A and the estimated sales time calculate what C should be for 1 and 2 accounts". Results: PROPOSAL.md section 0.

How the data was pulled: `fetch_central.py --delta` (to 12-01 17:18), lean refresh, `lean_offers.py` to lean4; equipment: `events.py`, agree.py's pass without its 48-hour stop (pass_now.py in the scratchpad), rows_now.pkl with nxn (later identical sales seen) and w (the earlier sales' weights). New switches: JUDGE_EARLY=1 (`flat_cost_all_kinds.prepare`, `fit_ab.judged`: an offer counts once 5 later sales are seen), WIN_ALL=1 (`slots_sim.py`: the replay from the data's first day), A_GIVEN (`refit_proposal.py`).

Half-life (`half_life_n.py`): a first try on raw next-day sale counts only measured how many rooms were crawled that day (500 to 40,000); the score is on each item's share of its kind's next-day sales instead.

## A simpler equipment fair (2026-12-01 evening)

Owner: "i want equipment copy fair to be much simpler. im good with sales used, weight, but check what is the best ask blend in weight. and is the 3+ seller list it a good metric". `equip_fair_fit.py` (70 s): fair = (1 - w) x S + w x A on log prices, S = the weighted middle of the last 20 identical sales (halving every 5 sales back), A = the q-th percentile of the identical copies other sellers list (seen in 6 h, not sold) when m or more; nothing else. Scored on all 208,421 identical sales with 3+ before them (11-15 to 12-01), each against the fair known before it, meso-weighted mean |error|.

Sales of 60,000+: sales only 16.37% (bias -2.8%); today's (w 0.5, 10th, 3 asks, demand discount) 15.70% (bias -6.6%); best w 0.6, 10th percentile, 1 ask 14.34% (bias +0.2%). Flat around it: w 0.5-0.8 within 0.1 pt; 1-2 asks within 0.06 pt, 3 asks +0.3, 5 +0.6, 8 +1.0; 5th percentile +0.1, the cheapest ask much worse (+1.5 in the first half), 25th and 50th never near the top. Both halves of the period agree (w 0.6, 1 ask: 12.74% and 15.55%). Raw: `equip_fair_fit_raw.txt`.

## Refit on the champion fair (2026-12-01 evening)

The unified fair with the last 20 sales put a 1,000-mesos scroll at 408,000 for an hour after 12 sales at 500,000 (a fat-finger burst, 11-30): scroll offers at or under 0.80 x fair brought back 0.816 of fair on it against 0.933 on the old fair. With the Fair tab's volume-based window (H = max(5, a tenth of the 24 h's sales), the last max(6 H, 20)) 0.938, and its miss 11.02% against live's 11.27% (every kind better): the champion now. Results in PROPOSAL.md section 0.

## One C for one and two accounts? (2026-12-01 late evening)

Owner: "only equipments get bought more when there is 2 accounts vs 1 account ... investigate why its the same for stat scrolls, nx and etc. and see if logically it should also just be the same for equipments". `ac_one_vs_two.py`: each kind's gained and trips at every C, A held (30, 4, 0, 5): scrolls, NX and Etc identical in both setups (they sell within hours; their buys never fill the store), so C was set by the trip price alone, which came out alike (4,800 and 5,400). Equipment's gained collapses below C 10,000 with one store (36% of the time over its 18 slots; equipment holds a slot ~20 h) and peaks at 4,000 with two; one store of 36 slots peaks at 5,000. But each kind had been scored beside live's rules for the others, whose scroll buys crowd one store. `ac_rounds.py` scores each kind beside the others' own picks until they hold: one account 6,000 / 2,000 / 4,000 / 8,000 (45 trips, +45.16M), two accounts 4,000 / 250 / 1,000 / 4,000 (84 trips, +51.36M); C lower with two in every kind. `ac_cross.py`: one account's set run with two accounts gains exactly the same +45.16M; two accounts' set run with one overflows (12.33M unsold, 316 bag slots). PROPOSAL.md 4b.

## What our equipment sold for against the champion fair (2026-12-01 late evening)

Owner: "what equipments were previously selling for vs the fair we have now? how much of a discount was there on top of the already .98*fair". `our_equip_sales_vs_fair.py`: our 65 equipment buys sold in the store with their group found, the store price (netted / 0.97) against the champion fair of the identical copies at the sale (our stores' copies left out of the asks); 7 left out where the group looks wrong (price over 2x or under 0.5x). 58 sales: price / champion fair 1.022 by mesos, 1.032 middle; price / the fair we bought on 0.913 by mesos, 0.975 middle (the 0.98 list, rounded down). Sold within 24 h (54, middle 2.5 h): 1.045 x champion, 0.952 x the buy fair. After 24 h (4, cut by the unsold rule): 0.740 x champion, 0.538 x the buy fair (Steel Slain bought on 1.30M, sold 567,000 after 69 h). The champion sat at its ask limit (fair = S / 1.22) on 12 of the 58: cheap identical listings up, and our copy still sold about 20% over it. Raw: `our_equip_sales_vs_fair_raw.txt`.

## Does the sale-time estimate fit a 0.99 x fair list price? (2026-12-01 late evening)

Owner: "can you tell me if the estimated sales data accurately reflects the price we actually do sell at like the 0.99*f". The market half: single units at 0.97-0.99 of the champion fair at their first reading (middle about 0.98). Our half: our own lots, all listed 11-25 or later at 0.98 x the old fair; against the champion fair at the sale (`our_price_vs_fair.py`, `our_equip_sales_vs_fair.py`): stat scrolls 0.981 middle (0.983 by mesos, 319 sales), NX 0.977 (0.972, 126), Etc 1.029 (1.014, 19), equipment 1.032 (1.022, 58). 0.99 x fair rounded down to 3 digits then 9s lands at about 0.985 (0.98-0.99). Sale speed is flat from 0.97 to 0.99 of fair and drops right at fair (research/sell_price, OWNER_DECISIONS 74). So within about 1% for scrolls and NX; Etc and equipment sold dearer than the new list price, which makes our half of their estimate a little slow, not fast. The estimate itself has no price in it: it holds only while we list under fair.

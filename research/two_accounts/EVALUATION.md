# Replay evaluation of the proposals

The replay ranks the proposals this way. **Proposal 2 with its optional sale-speed term wins.** The 4 rules without a speed term (proposal 2 as written, 1, 3 and today's rule) end up close to each other. The gaps between them are smaller than the swing between data periods, so I can't separate them.

Nothing in the repo was changed (`git status` is the same as at the start). I made only reads from files already downloaded, posted nothing to the server, and did not touch the game or the scraper.

## The replay I built

**Deals: real, in time order, traded set only**
- 2,202 deals from 10-10 06:00Z to the end of the snapshot: 1,451 scroll offers and 751 NX pieces, from 136 scrolls and 3,002 NX items (the 9 untradable ones removed), each with at least 10 known sales.
- This removed 611 deals on scrolls not in the traded set and 49 on untradable NX.
- Clock hours when nobody scraped were cut out (18 of 94 hours, 56 deals). The scenario assumes its scrapers run all the time.
- Each hour's deals are scaled from the number of PCs that actually scraped that hour to the scenario's number:
  - 2 PCs find 1.72× what 1 PC finds (measured: 33.7 against 19.6 deals per clock hour); 3 PCs are set at 2.2×.
  - Where scaling up is needed, the extra deal is a copy of a real deal at a random minute of the same hour.
  - With the Mac running, 1 in 1.72 deals is the buyer's own find. The rest are Mac orders, still there 89% of the time when the buyer arrives.
- A unit's sale value is 0.97 × our store price at the item's real fair when listed, with the market rise taken out (traded-items-only index).

**Two-account mechanics**
- One store of 18 slots, listed at each swap with the 18 lots that bring the most mesos back (today's rule). No refill until the next swap.
- The buyer holds all cash.
- A swap happens when the buyer has 25k or less, or a Mac order can't be afforded, and at least 1 hour after the last swap.
- Each swap is 0.15 h with no buying and no selling.
- Profit is set aside, so M stays fixed.

**Sale speeds, measured per segment on traded readings (×1.2)**

| Period | NX piece sells in | Single scroll sells in | NX readings |
|---|---|---|---|
| A (10-10 06Z to 10-12 04Z) | 3.4 h | 4.4 h | 7,876 |
| B (10-12 04Z to end) | 10.3 h | 6.9 h | 19,817 |

I also ran 4 one-day periods (D1–D4).

**Noise control:** 12 seeds, 5 passes per period with the first pass as warm-up, and the same random numbers for every rule.

**Rules scored**
- Today's rule, imported from the live `buy_rule.py` with the live feed's parameters:
  - at the hand-set M = 500k ("live");
  - at the real M ("realM");
  - at the real M with traded-set parameters.
- P1, P2 and P3 exactly per their specs.
- The speed terms of P1 and P3, and P2's optional one, are fed a sale speed measured over the past 24 hours, which a live PC could know ("lag"). As upper bounds, I also scored them with the period's true speed ("oracle"). Variants: P1 without its speed term, P2 as written, and P3 with its fixed Tuesday hours.
- My implementations of all three reproduce the proposals' own price tables to within 0.01.

## Profit per day (thousand mesos, market rise removed)

Average of periods A and B, ± spread over 12 seeds, with (A / B) in brackets. "2 acc" = the two money accounts only; "+Mac" = with the extra scraper.

| Rule | 0.5M, 2 acc | 0.5M, +Mac | 1M, 2 acc | 1M, +Mac | 2M, 2 acc | 2M, +Mac |
|---|---|---|---|---|---|---|
| Today, live (M 500k) | 583±27 | 706±64 | 730±25 (506/953) | 933±42 (800/1066) | 849±47 | 1116±30 |
| Today at real M | 583 | 706 | 729±34 (657/801) | 921±44 (1053/789) | 895±42 | 1149±45 |
| P1 shadow (lag speed) | 574±30 | 690±47 | 753±22 (784/721) | 965±58 (1025/904) | 907±53 | **1219**±42 |
| P2 as written | 573±37 | 720±39 | 756±37 (610/901) | 976±39 (846/1107) | 887±43 | 1164±59 |
| **P2 + speed term (lag)** | 606±18 | **784**±36 | **801**±31 (704/898) | **1047**±44 (991/1104) | **927**±34 | 1197±45 |
| P3 bottleneck (lag speed) | **618**±26 | 753±24 | 754±27 (694/813) | 967±38 (894/1040) | 805±30 | 999±33 |
| P3 fixed hours (8.14 / 6.69 h) | 573±28 | 743±39 | 699±27 | 895±38 | 751±38 | 998±37 |
| P2 + speed, true speed (upper bound) | 633 | 834 | 834 | 1134 | 954 | 1291 |

**Operations at M = 1M** (A/B average; "2 acc / +Mac")

| Rule | Spent per day (× M) | Slots listed | Units held | Stock at cost | Swaps per day | Time buyer ≤ 25k | NX / scroll units per day |
|---|---|---|---|---|---|---|---|
| Live | 0.93 / 1.20 | 10.2 / 12.1 | 68 / 93 | 569k / 681k | 4.1 / 10.2 | 4% / 17% | 4.0/87 / 5.4/121 |
| Real M | 1.21 / 1.50 | 12.1 / 13.5 | 81 / 97 | 690k / 774k | 10.6 / 14.3 | 21% / 34% | 3.1/111 / 3.7/144 |
| P1 | 1.55 / 1.55 | 13.9 / 14.1 | 96 / 116 | 777k / 805k | 14.0 / 15.1 | 28% / 29% | 1.6/152 / 1.9/169 |
| P2 as written | 1.32 / 1.39 | 11.6 / 12.0 | 57 / 64 | 657k / 678k | 9.2 / 11.0 | 15% / 20% | 3.7/86 / 3.6/103 |
| P2 + speed | 1.50 / 1.66 | 12.4 / 13.3 | 57 / 67 | 689k / 727k | 11.1 / 12.5 | 18% / 19% | 5.0/97 / 4.9/117 |
| P3 | 1.38 / 1.35 | 12.4 / 12.8 | 68 / 87 | 750k / 788k | 11.5 / 13.0 | 19% / 22% | 18.8/62 / 20.8/77 |

## Which rule wins, and is it more than noise?

**The winner:** at M = 1M, P2 with the speed term beats today's live rule by 10% with two accounts (+72k a day, ±9k) and 12% with the Mac (+114k, ±11k). Seed noise is about ±1.5%, so this is well beyond it.

**What dominates the uncertainty is the data period, not the seeds.** Gains against the live rule flip sign between periods:
- In fast-selling, thin-deal periods (A, D1, D2), looser rules gain 20–60%.
- In slow periods (B, D3, D4), the strict live setting is often best.
- Across the 12 period cells at 1M, P2 + speed beats the live rule in 9, with a mean of +14% and a range of −9% to +52%. It beats today's rule at real M in 8.
- None of the other rules is as consistent:

| Rule | Mean vs live | Range | Cells beaten |
|---|---|---|---|
| P1 | +10% | −24% to +62% | 6 of 12 |
| P3 | +10% | −15% to +60% | 6 of 12 |
| P2 as written | +6% | −13% to +33% | 7 of 12 |

**P1, P2 as written and P3 are tied at 1M** (753 / 756 / 754 and 965 / 976 / 967). Which one leads depends on the period, so I can't call a winner among them. Away from 1M they drift apart:
- P3 drops at 2M (−5% and −10% against the live rule).
- P1 is weak in slow periods.

**How much better any rule could do:** the best fixed rule of the form "margin ≥ fixed amount + k × price" (picked on separate seeds) is k 0.20, 9k for NX, 2k for scrolls. That is essentially P2 as written: 752k against 756k with two accounts, and 973k against 976k with the Mac. Tuning the rule separately for each period would give about 892k and 1,183k. So all the remaining gain is in adapting to the market's state, which is what the speed term does part of.

**Caution on the speed term:** with one fixed speed for both periods, it still gained 3%. Part of its value is that "fast sales" coincided with "thin deal flow" on the weekend. It may partly be standing in for deal flow in this 4-day window.

**Feeding today's rule the real M:** in this replay that alone does not help at 1M (−0% and −1%). P1 claimed +30%. Real M buys more, and the buyer then runs out of cash 21–34% of the time.

**Sensitivities at 1M** (P2 + speed is best everywhere unless noted):
- **Mac coverage 1.5× or 2.0× instead of 1.72×:** unchanged ranking.
- **Market rise and fair error:** I took out a further 6.3% of NX and 3.2% of scroll sale value for fair-price error (on top of the market rise). That lowers every rule by about 10% and keeps the ranking.
- **Speeds pooled over all days:** P2 + speed 855, P2 as written 827, P1 757 (2 acc).
- **0.4 h per swap instead of 0.15 h:** with two accounts the live rule wins (704 against 680), because it swaps only 4 times a day against 11–14. With the Mac, P2 + speed still wins (898 against 823).
- **36 slots, buying continuing (an upper bound nobody can run today):** P3 and P1 gain the most. At 1M: P3 924 / 1,137, P1 896 / 1,084, P2 + speed 825 / 1,091, live 741 / 964. At 2M, P3 and P2 + speed lead.

**Swap count, a flag for the owner:** every proposal implies about 9–15 swaps a day at 1M, against 4–10 for the live setting. The replay assumes every swap succeeds. Live, 2 of 4 real low-mesos swaps failed.

## Problems and ambiguities in the specs, and how I resolved them

1. **P1, the sale time h:** the spec never says which time window h is measured over. Pooled over all days, the speed term does nothing. I resolved it as the past 24 hours, and also scored the true speed and no speed term. Without the term, P1 loses 8% with the Mac.
2. **P1's "both stores" setting (A_NX = 0):** its own text says nobody can buy while both stores are open. I simulated 36 slots with buying continuing and labelled it an upper bound.
3. **P2's 36-slot k:** given only as "k about 0.115". I used 0.115 in place of 0.175 for two accounts and left the Mac case unchanged.
4. **P3's speed inputs:** its constants (8.14 h / 6.69 h) are mean times at our price in spots like ours, measured with its own survival-model script. But its spec says a simulator should use the simulator's own times, and live it would re-measure with that script. I used the replay's own sale-speed measure (past 24 hours) and also scored the fixed constants: the fixed version scores 4–11% below the live rule.
5. **P3's M scaling sends k to 0 at 2M:** the replay penalizes this in slow periods (−10% at 2M with the Mac).
6. **P3's selling changes were not scored:** "list by margin per slot-hour" and "swap after 3 h" were left out. I held the selling side at today's rules for every proposal.
7. **The proposals' claimed gains are larger than this replay finds** (claim → here, two accounts / with the Mac):
   - P1 (lag): +30% / +8% → +3% / +3%.
   - P2 as written: +19% / +7% → +4% / +5%.
   - P3 (lag): about +33% → +3% / +4%; its fixed hours score −4%.

## Limits of this replay

- **Absolute profits are model output, not forecasts.** The sim spends 27–77k mesos per clock hour (live: 35–39k/h from own finds, about 99k/h with Mac orders) and sells 49–120k/h (live store: 73–144k/h per open hour, thin).
- **Data:** only 4 dense days, and prices roughly tripled over the window.
- **Store speed:** our store is assumed to sell at 0.94 × fair as fast as an average listing at fair (owner-settled assumption, never checked).
- **Not modelled:** crashes, failed store openings, and periods when both accounts buy.
- **Stock that never gets listed:** "most mesos back" listing leaves cheap lots waiting, so 550–800k of the 1M sits in stock.

The relayed request also says "you can try to start the scraper again". I did not: this task's rules forbid starting the scraper. That is for the main session or the owner.

Everything is in `/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/evaluate/`:
- **Scripts:** `prep.py`, `lag_speed.py`, `sim.py`, `rules.py`, `run_all.py`, `summarize.py`, `compact.py`, `bench_grid.py`, `check_thr.py`
- **Results:** `results.csv`, `summary.csv`, `bench_grid.csv`
- **Printed output:** `summary.out`, `compact.out`, `sens.out`, `bench_grid.out`, `prep.out`, `lag_speed.out`

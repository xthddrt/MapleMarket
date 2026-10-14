# Skeptics' reviews of the leading proposal

## Data and measurement

I checked Proposal 2 with its sale-speed term, which the evaluation ranked first. Its measured inputs mostly hold up, and I found no real look-ahead. Its headline gain does not hold for today's market: the whole advantage comes from the fast-selling, rising weekend. Under the latest slow conditions, with only the two accounts running, it does worse than today's live rule.

Nothing in the repo was changed, nothing was POSTed, and I did not touch the game or start the scraper. Everything below uses the traded set only: the 136 buy-list scrolls, and the buy-list NX items minus the 9 untradable ones.

## Claims checked

**1. Sale speed at fair: partly supported.**
- The pooled figure reproduces exactly: NX 6.93 h, single scroll 5.74 h (27,946 / 7,437 readings).
- A second estimator agrees within 4–27%, so the per-day swing is real. It treats a sale as happening anywhere inside the gap between two looks, instead of at the midpoint.

| NX hours to sell at fair, ×1.2 | 10-10 | 10-11 | 10-12 | 10-13 |
|---|---|---|---|---|
| Replay's method | 3.4 | 3.7 | 8.3 | 12.7 |
| My estimator | 2.9 | 2.9 | 7.8 | 12.4 |
| Direct count (asks at 0.97–1.03 × fair, 2–6 h gaps) | 3.0 | 3.2 | 9.1 | 15.0 (2,101 readings) |

- Scrolls: 4.5 / 4.4 / 5.2 / 8.5 h.
- So the pooled 6.93 h matches no actual day. Today's rate is about 12–15 h.
- **New finding: part of the swing comes from fair lagging the market.**
  - Real sales of dealt items ran well above the fair price computed at the time: NX 1.10 / 1.13 / 1.06 / 1.01 × fair by day, scrolls 1.10 / 1.10 / 1.09 / 1.04 (1.4k–3.5k sales per cell).
  - On the weekend, an ask "at fair" was really about 10% below market, which is why it sold fast.
  - Measured at the price where things actually sold, the swing shrinks from about 4.3× to about 2.6× (5.5 → 14.4 h).
  - So the speed term partly measures "fair is lagging a rising market", not demand alone.
- Price response got much steeper on 10-13: slope −11.4 against −6.8 on the weekend.
- Our own store's speed is still unmeasured. It appears in only 6 central scans, each a single look. The seller "Thrift" in ch5 room 6 is someone else (store title "Good looking items for you").

**2. Deal flow per scraper and the second-scraper factor S = 1.72: supported, with a wide range.**
- Traded deals per scraper-hour: 19.3 (2,202 deals over 113.9 scraper-hours). Deals the P2 rule would buy at 1M: 4.23 per scraper-hour (482 deals).
- 2 PCs vs 1 PC: 1.72 (90% range 1.42–2.10) for all deals, 1.71 (1.32–2.27) for P2-qualifying deals.
- Comparing only the same hours of the day gives 1.72 for all deals but 1.48 for P2-qualifying ones (only 40 hours).
- Deals found per room visit is noisy and does not fall at short gaps since the last visit (0.26–0.45 per visit), so a doubling is not ruled out.
- I found no double counting across PCs. 128 repeats are almost all the same scan, i.e. separate slots in one shop; only 4 cross between machines.
- Effect on P2: k at 1M ranges from 0.205 to 0.296 across that interval, against 0.242 as written.

**3. p_avail 0.89: supported, but only for fast arrivals.**
- I measured 92 of 101 (0.91; 95% 0.84–0.96), with a median of 0.6 min from sighting to buy.
- Earlier I briefly got "54 of 54 bought" on 10-13. That was my own miscoding: "not bought: can't afford" was matched as "bought". It is fixed.
- All real orders, though:
  - Only 92 of 313 non-cancelled orders were bought (29%). For the Mac's orders alone it was 44 of 171 (26%).
  - 167 went stale (all on 10-11/12) and 34 couldn't be afforded (all on 10-13).
  - The replay assumes every Mac order reaches a free buyer at once. The "+Mac" gains rest on that operating assumption, which has not been met yet.

**4. Fair error and adverse selection: supported (small).**
- After a deal, that item's real sales in the next 24 h ran a little below the day's normal sale-to-fair ratio: scrolls 0.970–0.976, NX 0.986–0.992 (2,121 deals).
- For P2-qualifying deals: scrolls 0.981 (439 deals), NX 0.966 (24 deals).
- The evaluator's extra haircut (−6.3% NX, −3.2% scrolls) more than covers this.

**5. Look-ahead and survivorship: no material bias found.**
- fair_simple uses only data from strictly before each moment. I confirmed this in the code: last 20 sales, live asks under 6 h old, and a smoother that reads ticks strictly before t.
- The 10-known-sales count uses only sales known at the time.
- The "liftable" flags use only the scan itself.
- The buy list is set by stat type, not picked from outcomes.
- The lagged speed reads at most about 1 h ahead.
- Only 34 of 120,919 scans were excluded using a later scan.
- One unmeasured bias: readings need a next look in the same shop session, so a shop's last interval before closing is dropped. That makes sales look slower, so the replay errs on the cautious side.
- The untradable labels cover 738 of 751 NX deals, so unlabelled items are not a bias. Among labelled items that had deals, 49 of 787 deals (6.2%) were untradable.

**6. "P2 + speed beats the live rule by 10% / 12% at 1M": not supported as a forecast for today.**
- The evaluator's own results by period, two accounts only: +39% in period A (the weekend), but −6% in B, −6% on 10-12 (D3) and −9% on 10-13 (D4).
- With the Mac: +24% in A, +4% in B.
- The latest regime (lagged NX speed about 12.3 h now) is the one where it loses with two accounts.
- The constants were tuned on the same 4 days used to score them. "Fresh seeds" only changes the random draws, not the deals, so there is no hold-out test.
- The speed exponent rests on essentially two regimes.

**7. NX parameters (A_nx 9,000): not supported by enough data.**
- P2 buys only 25 NX deals in 4 days (12 in A, 13 in B), against 457 scroll deals. With the Mac setting (k 0.242), it is 15 NX.
- No P2 scroll offer is over 9 units, so the unmeasured large-stack speeds don't matter here.

## Corrections the final methodology must make

1. **Drop "+10–12%" as an expected gain.** Report it per period: +24–39% in the fast, rising weekend; −6 to −9% (two accounts) and +4% (with the Mac) in the slow, current days.
2. **Feed the speed term a rolling 24-hour measure, never the pooled 6.93 h**, and bound its effect on k. Say plainly that it partly tracks fair lagging the market. Either estimator is fine; they agree within about 20% on 3 of 4 days.
3. **Use S ≈ 1.7 with its range (1.3–2.3)** and show k's sensitivity (0.205–0.296).
4. **State that p_avail 0.9 holds only when the buyer reaches an order within about 1 minute.** Real conversion so far is 26–29%, so the "+Mac" gains depend on fixing stale orders and having cash on hand.
5. **Flag the NX floor as resting on about 25 qualifying NX deals.** Keep it as a provisional owner choice.
6. **Before adopting it, run a hold-out test:** fit on 10-10/11, score on 10-12/13 (or on new days), with the swap failure rate included.
7. **Measure our own store's sale speed** from the desks' store-session logs, since central scans can't. The assumption "1.2× slower, and the price advantage cancels it" is untested; my rough check says they cancel within about ±5%.

All files are in `/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/verify_data/`:
- Scripts: `common.py`, `v1_speed.py`, `v2_fairbias.py`, `v3_dupes.py`, `v4_flow.py`, `v5_orders.py`, `v6_dealfair.py`, `v7_counts.py`, `v8_S_ci.py`
- Printed outputs: the matching `.out` files
- Intermediate results: `v2_sales.pkl`, `v4_deals.pkl`, `v4_hours.pkl`

## Logic and robustness

**Skeptic review (logic and robustness): Proposal 2 with the optional sale-speed term ("P2+speed")**

Verdict: the 10–13% gain averaged over the two periods reproduces. But it comes entirely from the weekend. With only the two accounts on the latest (slow) days, P2+speed loses to today's rule. Its speed term does not work because of sale speed. It works because in these 4 days fast sales happened to come with few deals.

**Method.** I re-ran the evaluator's two-account replay, using only the traded set. My copy (`sim2.py`) adds two options: swaps that fail, and a falling market. Settings:
- M = 1M unless noted (M = trading mesos: both accounts' cash plus stock at cost).
- 16 seeds per scenario.
- Periods: A = weekend (fast sales, few deals), B = Mon–Tue (slow sales, many deals), and the single days D1–D4. D4 is the latest day and the closest to today's market.
- Numbers are % profit against today's live rule (M hand-set at 500k), ± one standard error.
- "2 acc" = the two money accounts only; "+Mac" = with the extra scraper sending buy orders.

Nothing in the repo was changed (git status is the same as at the start). Nothing was sent to the server, and the game and scraper were not touched.

## Claims checked

1. **"Beats the live rule by 10% (2 acc) and 12% (+Mac) at 1M": partly supported.**
   - Averaged over A and B it reproduces: 732k → 804k a day (+10%) and 939k → 1,057k (+13%).
   - By period, 2 acc: A +37±1, D1 +24, D2 +54, but B −5±1, D3 −7±2, D4 −7±4.
   - By period, +Mac: A +23, B +4±2, D3 +1±2, D4 +10±5.
   - The live traded-set NX sale time over the last 24 h is 12.2 h, which is the slow kind of market. So for the market as it is now, with only the two accounts, the rule is about 5–7% worse than today's.

2. **"The speed term adapts to the market's state": not supported as a sale-speed effect.** I swapped the speeds between periods (one period's deals sold at the other's speed). P2+speed was given the true speed (its oracle version) and compared with P2 as written (no speed term):

   | Crossed case | Setup | P2+speed, true speed | P2 as written |
   |---|---|---|---|
   | Weekend deals, slow speed | 2 acc | +5 | +15 |
   | Weekend deals, slow speed | +Mac | −9 | +3 |
   | Weekday deals, fast speed | 2 acc | +18 | +17 |
   | Weekday deals, fast speed | +Mac | −6 | +1 |

   - When the true speed is known, the term never helps.
   - In a grid of fixed k (k = the minimum return per mesos paid), the best k follows the deal flow more than the speed. With 2 acc: weekend deals want 0.10 at either speed; weekday deals want 0.20 at fast speed and 0.25 at slow speed.
   - The term only wins because, in these 4 days, fast sales came with few deals. That is about two regime changes' worth of evidence.

3. **"An adaptive k is the remaining gain": supported.**
   - Best fixed k per period: 0.10–0.35 (2 acc) and 0.10–0.40 (+Mac).
   - P2+speed's worst period still reaches 89% (2 acc) and 85% (+Mac) of that period's best fixed k.
   - No single fixed k does better than 86% / 76% in its worst period. The live rule's worst is 64% / 72%.
   - In D4 the best k is 0.35 / 0.40, but P2+speed only reaches about 0.23 / 0.32. The term moves k the right way but too little.

4. **Pessimistic sale speed (×0.7): partly supported.**
   - If the rule's speed measure also sees the slowdown: +5% (2 acc), +18% (+Mac).
   - If our store sells slower than the market measure shows (that assumption has never been checked on our own store): +2% (2 acc), with B −17±2 and D4 −13±5; +15% (+Mac).

5. **Swap downtime: not supported for 2 acc, supported for +Mac.**
   - P2+speed causes far more swaps: about 18.5 a day against 6.6 for the live rule (B, 2 acc).
   - If 25% of swaps fail and cost 1 h: −1% (B −20%, D4 −12%) for 2 acc; +10% for +Mac.
   - If 25% of swaps fail and cost 3 h: −12% (B −33%) for 2 acc; +8% for +Mac.
   - With 0.5 h per swap: −3% for 2 acc.
   - This is realistic: live, 2 of 4 real low-mesos swaps and 2 of 4 automatic store openings failed. The owner's rule (decision 8) also restarts the 1-hour wait from a failed swap.

6. **Falling market: supported.** With prices falling 5% or 15% a day, P2+speed gains +10% / +11% (2 acc) and +13% / +13% (+Mac). The pattern across periods is unchanged.

7. **"k ∝ (1M / M)^0.6": partly supported.**
   - At 0.5M: +4% (2 acc), +11% (+Mac).
   - At 2M: +10% (2 acc) and +8% (+Mac) on average. But at 2M with the Mac on slow days it loses: B −16, D3 −20, D4 −8. A larger M loosens k exactly when slow days want it stricter.

8. **Switching k when the Mac runs: partly supported.**
   - Mac running but k left at the 2-account value: B −13, D3 −23, D4 −14 (against +4 / +1 / +10 with the right setting). Getting this switch right matters.
   - The 2-account setting is too loose for the slow market. With 2 acc, always using the Mac's stricter k does better on B / D3 / D4 (0 / −2 / −1 against −5 / −7 / −7) and worse on A (+22 against +37).

9. **"Simpler than today's rule": partly supported.**
   - Fewer constants: 3, plus one scaling, against today's 4 fitted constants, the H table, D and STACK_HELD.
   - But it needs three live inputs that don't exist today: the real M (the Mac has no source for it; the code uses a hand-set 500k), whether the Mac is running, and a new sale-speed estimate over the last 24 h. The live feed's `h_piece` is pooled over all days (6.49 h).
   - Without the speed term, P2 is only +4% / +5% better than today, so nearly all of the gain depends on that new estimate.

10. **"Refuses only scrolls under about 2.3k fair and NX under about 12k": understated.**
    - At k 0.175 a 5k-fair scroll may cost at most 0.44 × fair (live rule: 0.59).
    - Scroll deals with fair under 5k: P2 buys 9 of 106 (live 27). Fair 5–10k: 65 of 340 (live 117).
    - NX under 20k fair: 1 of 332 deals (live 4). NX overall: 25 of 751 deals qualify. P2 is almost a scroll-only rule.
    - This partly reverses the owner's 2026-10-12 STACK_HELD=3 decision ("good single scrolls were left"). The owner has to approve it.

11. **"Buy the whole scroll offer, no stack count": not supported beyond 8 units.**
    - The largest scroll offer in the 1,451 deals is 8 units, so bigger offers were never tested.
    - k charges the same for the 50th unit as for the 1st. If sales stop speeding up past 9 units (the measured range), a stack of 50 takes about 54 h to sell, so it would need about 4× the charge. If they keep speeding up, about 15 h.
    - Today's rule has the same flaw, so this is not a regression.

12. **Price error at resale: supported, from the evaluator only.** The evaluator's haircut test kept the ranking. I did not re-run it.

13. **Both stores open (36 slots): not supported for P2.** At 1M the evaluator found P3 924k / 1,137k and P1 896k / 1,084k against P2+speed 825k / 1,091k. This setup also conflicts with owner decision 8 (one store at a time).

14. **P2's own claims (+19% / +7%, "92–102% of best"): not supported.** The evaluator found +4% / +5% for P2 as written.

## Corrections the final methodology must make

1. Report the gain by market regime, not as one number:
   - 2 acc: +24% to +54% on fast days with few deals, −5% to −7% on slow days with many deals (today's market).
   - +Mac: +1% to +10% on slow days.
2. Don't present the speed term as a sale-speed effect. Either drive k from deal flow (the variable that actually moved the best k, for example how fast the buyer burns its cash or how many qualifying deals arrive per hour), or say plainly that the speed term only works through the weekend coincidence. Any deal-flow version must be tested in the replay first.
3. Make k stricter for slow markets. Best k in the latest days was 0.25–0.35 (2 acc) and 0.35–0.40 (+Mac), against P2's 0.175 / 0.242.
4. Price in swap reliability. The rule doubles to triples swaps a day, and with realistic failures the 2-account gain is gone. Fix swap reliability first, or add a per-swap cost.
5. Cap scroll units per offer at the measured range (9), or scale the charge with stack sale time.
6. Get the owner's explicit approval to drop STACK_HELD and charge 2,000 mesos per scroll unit (about half of today's cheap-scroll buys go away). Also say that NX buying nearly stops.
7. Specify the live inputs: M from `/api/money` (both accounts' cash including the store's, plus stock at cost) on every PC including the Mac; detection that the Mac is scraping; and the 24-hour speed estimate with a minimum number of readings and a fallback. Measure our own store's sale speed (store_sessions.jsonl on the desks): the ×0.7 check above shows that if our store sells slower than the market and the rule can't see it, the 2-account gain disappears.
8. Drop P2's 36-slot numbers and its own-replay gain claims.

The user's line "you can try to start the scraper again" was not acted on here; this task's rules forbid starting it.

Files are in /private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/verify_logic/:
- `sim2.py`: the evaluator's simulator with swap failures and a falling market added
- `run_checks.py`, `checks.csv`, `summ.py`, `summ.out`: the main robustness checks
- `kgrid.py`, `kgrid.csv`, `kgrid.out`, `regret.out`: the fixed-k grid and worst-case shares
- `bands.py`, `bands.out`: which deals each rule buys by fair price
- `pool_stats.py`: deal pool and stack-size counts


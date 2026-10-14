> Proposal from the multi-agent analysis of 2026-10-13/14 (10 agents: 3 to understand, 3 designers, a replay, 2 skeptics, a synthesis), on the items we trade only. **Adopted 2026-10-14 in a simplified form** (see the box below): saved to revisit, then the owner chose it. The scripts and result tables are in `work/` (copied from the run's scratch folder; large data files and log copies left out). Run them with `.venv/bin/python` from the repo root; paths inside them may point at the old scratch folder.

# Buying strategy for two accounts: final proposal

> **ADOPTED (2026-10-14), simplified by the owner:** no sale-speed term ("fast and slow days is over parameterization ...
> theoretically all days are same speed"), M = 1,000,000. The live rule (`buy_rule.py`): buy if 0.97 x store price -
> price >= A + k x price, A = 9,000 an NX piece / 2,000 a scroll unit, **k = 0.20** (the replay's best single fixed rule
> over both periods, with and without the extra scraper: `work/evaluate/bench_grid.out`), k = 0.20 x (1M / M)^0.6 below
> 1M and never under 0.20, cap 0.75 x fair. At 1M: scrolls 43% at 5k, 59% at 10k, 64% at 20k, 73% at 50k, 74% at
> 100k-250k, the 75% cap from ~400k; NX never under ~10k, 35% at 20k, 61% at 50k, 68% at 100k, 71% at 250k, 74% at 500k.
> The cap binds only from ~400k (scrolls) / ~1M (NX) fair, by 1 point. The sections below describe the analysis as run.

**For the owner.** Every number below was computed only on the items we trade:

- the 136 stat scrolls on the buy list (ids 2040000–2049999);
- the NX items on the buy list, minus the 9 the server marks "untradable after transaction".

No other items' data feeds any parameter. This is a proposal: no code or settings were changed.

## 1. How the current method works, and what is outdated

**Symbols**
- F = the item's fair price.
- p = the offer's price per unit.
- Our store price = 0.94 × F, rounded down to a price ending in 9s (for example 43,999).
- m = margin per unit = 0.97 × our store price − p. The 0.97 is what is left after the 3% fee.
- M = trading mesos: both accounts' cash plus all stock at what we paid for it.

**The current rule:** buy if m ≥ A + k × p.
- A is a fixed charge for the store slot the item will use.
- k × p is a charge for the mesos tied up until the item sells.
- A and k both come from two curves, MU(M) and NU(M), fitted by an old simulation. The fitting script is not in the repo, so nobody can rerun it.
- Scrolls are charged as if 3 of that scroll were already held (STACK_HELD = 3). That makes a scroll's slot charge only about 1/10 of a real slot.
- Always applied: never pay over 0.75 × F, the item needs at least 10 known sales, and an NX item must be read as tradable.

**What is outdated now that there are two accounts, swaps and sometimes the Mac**
1. **M is set by hand to 500k.** The real total is about 0.97M.
2. **The simulation behind it assumed one wallet that refills the moment something sells.** Live, sale mesos sit on the shop account until the next swap, so the buyer runs dry. On 10-13 the buyer was out of cash for 4.35 h, and 34 Mac orders could not be afforded.
3. **It assumed an item is listed 1 h after it is bought, and that sold slots refill at once.** Live, bought items wait for the next swap, and empty slots stay empty until then.
4. **It assumed the deal flow of 2–3 scrapers.** With only the two accounts there is 1 scraper; with the Mac there are 2. The rule does not change when the Mac starts or stops.
5. **The sale speeds it uses are pooled over all days.** Real speed swung about 3–4× in four days: NX took about 3 h to sell on the weekend and about 12 h now.

## 2. Recommended new method

This is the simplest rule that held up after the replay and both skeptic reviews. It is Proposal 2 with its sale-speed term, using one k for both setups.

**Symbols (in addition to section 1)**
- A = a fixed charge per unit for the store slot: **9,000 for an NX piece, 2,000 for each scroll unit.**
- k = the minimum return per mesos paid.
- h24 = hours an NX piece takes to sell at fair (× 1.2), measured over the last 24 hours on traded items. Clip it to 3.4–12.7 h, the range that was tested.

**Rule**
1. Unchanged checks: at least 10 known sales, NX read as tradable, and p ≤ 0.75 × F.
2. k = 0.242 × (1,000,000 ÷ M)^0.6 × (h24 ÷ 6.93)^0.6.
3. Buy if m ≥ A + k × p.
4. Units: 1 for NX. For scrolls, the whole offer up to 9 units, limited by the buyer's cash.

The same rule as a price limit: highest price = min(0.75 F, (0.97 × our store price − A) ÷ (1 + k)).

**In words:** a buy must earn a fixed amount for the slot it takes, plus a percentage of what it costs. That percentage goes up when mesos are short or sales are slow, and down when there are more mesos or sales are fast. The same setting is used whether or not the Mac is scraping.

**Why one k for both setups.** A separate, looser k for "two accounts only" was tested:
- It wins big on fast days: +37% against today's rule, versus +22% for the single k.
- It loses 5–7% on slow days like today's.

Using the Mac's stricter k all the time is about equal to today's rule on slow days (0 / −2 / −1%), still gains +22% on the weekend, and needs no detection of whether the Mac is running.

**The numbers it needs**

| Number | Value | Where it comes from |
|---|---|---|
| k at M = 1M, normal speed | 0.242 | Replay optimum. It is 0.175 for 1 scraper × the 1.72 deal-flow factor for 2 PCs, raised to the 0.6 power. That factor is measured: 33.7 vs 19.6 traded deals per clock hour; 90% range 1.42–2.10. |
| Power 0.6 on M and on speed | 0.6 | Fitted to the replay's best k at 0.5M, 1M and 2M |
| Reference speed | 6.93 h | Measured: NX sale time at fair over all days, 27,946 readings |
| A for NX | 9,000 | Replay. Anything from 7k to 13k is within 3%. Rests on only about 25 NX deals the rule buys. |
| A per scroll unit | 2,000 | Replay. Anything from 1.5k to 3k is within 2–5%. |
| Unchanged | 0.75 cap, 0.94 store price, 3% fee, 10 sales | Owner and game |

That is 3 tuned numbers plus one scaling. The rule drops the MU/NU curves (which can't be rerun), the stack-time table, the buy-to-listing delay and STACK_HELD.

It needs **two live inputs that don't exist today:**
1. The real M, from /api/money, on every PC including the Mac.
2. A rolling 24-hour NX sale-speed estimate. It needs a minimum number of readings, with the last value as a fallback. This is a proposal, not yet specified in code.

## 3. Discount table at M = 1M

Each cell is the highest price paid as a share of fair, with the price in mesos in brackets. "c" means the 0.75 cap binds; "never" means the item is never bought.

Today's market is slow: h24 is about 12.2 h, so k = 0.34. Under the recommendation the columns "2 accounts only" and "2 accounts + Mac" are the same.

| Fair | Scroll, new (both setups) | Scroll, current live (M 500k) | Scroll, current at M 1M | NX, new (both setups) | NX, current live | NX, current at M 1M |
|---|---|---|---|---|---|---|
| 2k | never | .48 | .46 | never | never | never |
| 5k | .38 (1,909) | .59 | .63 | never | never | never |
| 10k | .53 (5,312) | .62 | .68 | never | .25 | .05 |
| 20k | .58 (11,538) | .61 | .67 | .32 (6,313) | .43 | .36 |
| 50k | .65 (32,534) | .64 | .71 | .55 (27,309) | .59 | .60 |
| 100k | .67 (66,562) | .65 | .72 | .61 (61,337) | .63 | .67 |
| 250k | .66 (165,026) | .63 | .70 | .64 (159,802) | .64 | .70 |
| 500k | .68 (338,787) | .65 | .72 | .67 (333,562) | .66 | .73 |
| 1M | .68 (679,068) | .65 | .72 | .67 (673,843) | .67 | .73 |

The current-rule columns use traded-set speeds. The current rule does not depend on how many PCs scrape.

**On fast days** (h24 about 3.4 h, k = 0.158):
- Scrolls: .44 at 5k, .61 at 10k, .67 at 20k, and the 0.75 cap from 50k up.
- NX: .37 at 20k, .63 at 50k, .71 at 100k, .74 at 250k, cap from 500k.

**What changes compared with today**
- Cheap scrolls (fair 10k or less) get much stricter. This partly reverses your 10-12 STACK_HELD = 3 decision, so it needs your approval. In the data, scroll deals under 5k fair: the new rule would buy about 9 of 106, against 27 today.
- Expensive scrolls stay about the same on slow days and go higher on fast days.
- NX buying stays rare under both rules, about 4–5 a day.

**How it shifts with M** (today's slow speed; normal speed 6.93 h in brackets)

| M | k | Scroll at 10k / 50k / 250k | NX at 20k / 50k / 250k |
|---|---|---|---|
| 0.5M | 0.52 (0.37) | .47 / .58 / .58 (.52 / .64 / .65) | .28 / .48 / .57 (.31 / .54 / .63) |
| 1M | 0.34 (0.24) | .53 / .65 / .66 (.57 / .70 / .71) | .32 / .55 / .64 (.34 / .59 / .69) |
| 2M | 0.22 (0.16) | .58 / .71 / .72 (.61 / .75c / .75c) | .35 / .60 / .70 (.36 / .63 / .74) |

**Caution about 2M:** at 2M with the Mac on slow days the rule lost 8–20%, because more M loosens k exactly when slow days want it stricter. Until that is re-tested, I suggest not letting k fall below its 1M value. That suggestion itself has not been tested.

**Both stores open (36 slots):** keep one store at a time. Each store's owner has to sit in it, so with both open nobody buys and nobody fills the Mac's orders. Even as an upper bound with buying still going on, the gain at 1M was moderate: 825k against 741k a day for two accounts, and 1,091k against 964k with the Mac. It does not change the table.

## 4. Selling side

**Holds as it is:**
- Pricing at 0.94 × fair.
- Listing the 18 lots that bring the most mesos back. The alternatives tested cost 1–8%.
- The 25k swap trigger and the 1-hour gap between swaps. A 0.5 h gap cost 1–11%.

**What matters most:** swap reliability and how long a swap takes. The new rule means more swaps, about 11–13 a day against 4–10 today, because it spends faster.
- With 2 of 4 real swaps failing, as seen live: at 25% failures each costing 1 h, the two-account gain disappears, and slow days lose up to 20%.
- With the Mac running, the rule still gains about 8–10%.
- **Fix swap and store-opening failures before switching.**

**Possible extra:** refilling empty store slots from the shop's own unlisted stock during a session, without waiting for the swap, gave +1.5–4% in one proposal's replay. The skeptics did not check this.

## 5. Evidence

The replay used the real traded deals in time order (2,202 deals: 1,451 scroll offers and 751 NX), the swap mechanics, and 12–16 seeds. Seed noise is about ±1.5–5%.

**Profit per day at M = 1M** (thousand mesos, market rise taken out; average of the weekend and Mon–Tue periods)

| Rule | 2 accounts | + Mac |
|---|---|---|
| Today, live (M 500k) | 730 ±25 | 933 ±42 |
| Today's rule at real M | 729 | 921 |
| New rule with its speed term | 801 ±31 (+10%) | 1,047 ±44 (+12%) |

The new-rule row uses a separate, looser k when only the two accounts run. My single-k recommendation was scored only as % changes by period; those are in the next table.

**But the gain depends on the market**

| % against today's live rule | Weekend (fast sales, few deals) | Slow days (B, 10-12, 10-13) |
|---|---|---|
| 2 accounts, separate looser k | +24 to +54% | −5 to −7% |
| 2 accounts, recommended single k | +22% | 0 / −2 / −1% |
| + Mac | +23% | +1 to +10% |

**What the skeptics confirmed**
- The measured inputs reproduce: sale speeds, the 1.72 deal-flow factor for 2 PCs, and the fair-price error is small.
- No look-ahead or double counting.
- k really must adapt to the market. No fixed k gets above 86% (two accounts) or 76% (with the Mac) of the best in its worst period. The new rule's worst is 89% / 85%; today's is 64% / 72%.

**What they corrected (the corrected numbers are used above)**
- The proposals' own claims of +19–33% were not reproduced; the real figure is +3–5% without a speed term.
- "+10–12%" is not a forecast for today. In today's slow market with only the two accounts, the separate looser k loses 5–7%, which is why I recommend the single, stricter k.
- The speed term mostly works because, in these 4 days, fast sales came with few deals. It is not a pure sale-speed effect. It also partly tracks fair lagging a rising market: on the weekend, real sales ran 6–13% above fair.
- On the latest day the best k was 0.35–0.40. The term moves k the right way, but not quite far enough.
- Buy-order conversion is 26–29% so far, not 89%. The 89% is only when the buyer reaches an order within about a minute. The "+Mac" gains assume orders are reached quickly and the buyer has cash.

**What changed under your traded-items-only rule (old → new)**

| Number | Old (broader data) | New (traded items only) |
|---|---|---|
| NX sale time at fair | 6.49 h | 6.93 h |
| Scroll stack times H1 / H4 | 5.85 / 8.18 h | 5.72 / 8.00 h |
| Scroll stack law (R1 / γ) | 4.93 / 0.758 | 5.03 / 0.759 |
| NX deals per scraper-hour | 6.22 | 5.83 |
| Deal pool | 3,041 deals | 2,202 traded deals with 10+ sales |
| NX resale discount for fair error | 0.939 | 0.937 |
| Today's rule thresholds | — | moved 0–2 points (NX at 20k, 1M: .385 → .362) |

- The location factor table was not used.
- As you expected, the changes are small.

## 6. What is uncertain, and what to measure next

**Thin or untested**
1. **Only 4 dense days**, with prices rising fast. The constants were tuned and scored on the same days. **Next:** a hold-out test that fits on 10-10/11, scores on 10-12/13 or on new days, and includes swap failures.
2. **The NX charge (9,000) rests on about 25 qualifying NX deals.** Treat it as a provisional choice.
3. **Our own store's sale speed was never measured.** If it sells 30% slower than the market data shows, the two-account gain disappears. **Next:** read store_sessions.jsonl on the desks.
4. **Scroll offers over 8 units never occurred** in the data, hence the 9-unit cap.
5. **The swap cycle has almost no clean history** (1 completed real swap). **Next:** log the swap success rate and downtime.
6. **Both stores open, and M around 2M, are untested** in practice.

**Decisions for you**
- Approve the stricter cheap-scroll limits. This drops STACK_HELD and charges 2,000 per scroll unit.
- Approve feeding M from /api/money on every PC.
- Approve adding the rolling 24-hour speed estimate.

I did not start the scraper: this analysis job was not allowed to touch the game. The main session or you can start it.

Scripts and tables are in `/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/`:
- `final/table.py`: the price limits above;
- `evaluate/`: the replay;
- `verify_data/` and `verify_logic/`: the skeptic checks.

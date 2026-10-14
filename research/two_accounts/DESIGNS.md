# The three proposals (designers' own claims: see EVALUATION.md and VERIFY.md for what held up)

## Proposal 1: Store-turnover rule: one minimum return k, plus a fixed slot charge for NX pieces

### one paragraph

With two accounts and one store open at a time, the scarce resource at about 1M trading mesos is how fast one 18-slot store turns stock back into mesos. In the replay that is about 75k mesos per hour at cost on typical days, about 55k on slow days and about 100k on fast days. Mesos are not the real limit. The buyer runs short only because about 220k of stock waits for a slot and sale proceeds sit on the shop account until the next swap. The simulation is a stationary replay of the two-account swap system, built only on traded-set data; it is not live data. In it, extra mesos are worth about 1-1.7% per hour, an extra slot about 500-1,150 mesos per hour, and the extra scraper about 12k profit per hour. So the best simple rule buys the best deals up to what the store can sell, and nothing more. It uses the same margin as today (m = 0.97 x our store price - price). Each unit must clear m >= k x price, where k is a minimum return that stands for the cost of tied-up mesos. An NX piece must also clear a fixed 12,000 mesos, because each piece takes a whole slot for about 7 hours; scroll units mostly join stacks and pay no slot charge. k depends on how many deals compete for the one store. It is 0.25 with the two accounts only and 0.375 when the Mac also scrapes. It goes down 0.08 each time M doubles and up 0.10 each time the store's sale time doubles. That is the whole rule. It drops MU/NU curves, H[s], D and STACK_HELD. In the replay it earns about the same as today's rule with M set to the real 1M when only the two accounts run (+2%). With the Mac running it earns +11%. It earns +30% / +8% over the rule as it runs now (M = 500k hard-coded).

### formula

Symbols:
- F = the item's fair price.
- p = the offer's price per unit.
- SP(F) = our store price = buy_rule.store_price(F, 0.94). That is F x 0.94 rounded down to a price ending in 9s, unchanged.
- m = 0.97 x SP(F) - p = the net margin per unit after the 3% fee.
- s = the number of PCs scraping now: 1 = the two money accounts only (the buyer scrapes), 2 = the buyer plus the Mac.
- M = trading mesos = both accounts' cash + all stock at cost.
- h = hours an NX piece takes to sell. It is measured on the traded set only, at fair, times 1.2. Reference value h0 = 6.9 h (all days).
- A = a fixed slot charge in mesos per unit.
- k = the minimum return per mesos paid. It is the shadow price of mesos times how long a mesos stays tied up: k = NU x L, with L about 13 h in the replay.

BUY RULE:
1. p <= 0.75 x F (the owner's cap, unchanged).
2. m >= A + k x p.

Where:
- k = clip(0.25 + 0.125 x (s - 1) - 0.08 x log2(M / 1,000,000) + 0.10 x log2(h / 6.9), 0.15, 0.50).
- A = 12,000 for an NX piece when one store is open at a time. A = 0 for an NX piece if both stores can be open while buying continues. A = 0 for a stat-scroll unit.
- In shadow-price terms, A = MU x h: the value of a slot-hour (about 1.7k when 18 slots are the limit, about 0 with 36 slots) times about 7 h per NX piece.

Same rule as a price limit: highest price = min(0.75 x F, (0.97 x SP(F) - A) / (1 + k)).

Units:
- NX: 1.
- Scroll: the whole offer, limited by the buyer's cash.
- No stack count; holdings are ignored.

Unchanged gates:
- At least 10 known sales.
- An NX item must be read as tradable.

### discount table

Highest price paid, as a fraction of fair (with mesos in brackets), at M = 1M and h = 6.9 h. "never" means never bought. Today's rule is shown at M = 1M with traded-set parameters, and as it runs live (M = 500k, all-item parameters).

| Case | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|
| (a) 2 accounts only, k=0.25: stat scroll (one or both stores) | 0.70 (1,396) | 0.73 (3,646) | 0.73 (7,293) | 0.70 (13,967) | 0.73 (36,471) | 0.73 (72,943) | 0.71 (178,479) | 0.73 (364,719) | 0.73 (729,439) |
| (a) NX, one store (A=12k) | never | never | never | 0.22 (4,367) | 0.54 (26,871) | 0.63 (63,343) | 0.68 (168,879) | 0.71 (355,119) | 0.72 (719,839) |
| (a) NX, both stores open (A=0) | 0.70 (1,396) | 0.73 (3,646) | 0.73 (7,293) | 0.70 (13,967) | 0.73 (36,471) | 0.73 (72,943) | 0.71 (178,479) | 0.73 (364,719) | 0.73 (729,439) |
| (b) 2 accounts + Mac, k=0.375: stat scroll (one or both stores) | 0.63 (1,269) | 0.66 (3,314) | 0.66 (6,630) | 0.63 (12,697) | 0.66 (33,155) | 0.66 (66,312) | 0.65 (162,253) | 0.66 (331,562) | 0.66 (663,126) |
| (b) NX, one store (A=12k) | never | never | never | 0.20 (3,970) | 0.49 (24,428) | 0.58 (57,584) | 0.61 (153,526) | 0.65 (322,835) | 0.65 (654,399) |
| (b) NX, both stores open (A=0) | 0.63 (1,269) | 0.66 (3,314) | 0.66 (6,630) | 0.63 (12,697) | 0.66 (33,155) | 0.66 (66,312) | 0.65 (162,253) | 0.66 (331,562) | 0.66 (663,126) |
| Today's rule, M=1M, traded-set params: scroll | 0.46 | 0.63 | 0.68 | 0.67 | 0.71 | 0.72 | 0.70 | 0.72 | 0.72 |
| Today's rule, M=1M, traded-set params: NX | never | never | 0.05 | 0.36 | 0.60 | 0.67 | 0.70 | 0.73 | 0.73 |
| Today's rule as live (M=500k, all-item params): scroll | 0.48 | 0.59 | 0.62 | 0.60 | 0.64 | 0.64 | 0.63 | 0.65 | 0.65 |
| Today's rule as live: NX | never | never | 0.28 | 0.45 | 0.60 | 0.64 | 0.65 | 0.67 | 0.68 |

- **Dips at 20k and 250k:** these come from rounding the store price down to ...999.
- **Effect of k on other M or speed:** k moves the scroll row by about 4-5 points per 0.1. For example, at M = 0.5M with the Mac, k = 0.455: scrolls about 0.63 and NX at 100k about 0.55.

Replay profit per hour on fresh seeds (proposed vs today's rule with M = 1M vs today's live rule):

| Setup | Proposed | Today, M=1M | Today, live |
|---|---|---|---|
| 2 accounts, base speed | 35.8k | 35.0k | 27.6k |
| 2 accounts + Mac, base speed | 47.7k | 42.8k | 44.1k |
| 2 accounts, slow days | 29.6k | 29.2k | 26.6k |
| 2 accounts + Mac, slow days | 38.2k | 30.2k | 34.8k |
| 2 accounts, fast days | 40.1k | 36.6k | 27.6k |
| 2 accounts + Mac, fast days | 53.5k | 53.8k | 48.0k |
| 36 slots, 2 accounts | 42.3k | 36.1k | — |
| 36 slots, 2 accounts + Mac | 56.3k | 53.4k | — |

### how M and scrapers change it

Which limits bind at M = 1M (replay, traded set):

1. **The store's turnover binds.** One 18-slot store with no refill between swaps sells about 75k mesos per hour at cost at base speed: 16 of 18 slots are listed on average and about 220k of stock waits unlisted. This holds with or without the Mac (69-74k bought per hour at the best rule).
2. **Buyer time and deal finding bind.** The Mac adds about 12k profit per hour (35.8k to 47.7k).
3. **Mesos bind only mildly.** +200k mesos is worth about 1.0% per mesos-hour with 1 scraper and 1.7% with 2. Going from 1M to 2M adds about 7-8k per hour.
4. **Per-item demand does not bind** at this volume.

k is the price that matches the deals we accept to what the store can sell:
- **More scrapers:** more deals compete for the same store, so k rises 0.125 per extra scraper: 0.25 with two accounts only, 0.375 with the Mac.
- **More mesos:** a larger stock buffer lets the store always list its best lines and keeps the buyer funded, so k falls 0.08 per doubling of M.
- **Slower sales:** k rises 0.10 per doubling of the NX sale time.

| M | 2 accounts only: k (profit/h) | 2 accounts + Mac: k (profit/h) |
|---|---|---|
| 0.5M | 0.33 (27.2k) | 0.455 (35.8k) |
| 1M | 0.25 (35.8k) | 0.375 (47.7k) |
| 2M | 0.17 (43.2k) | 0.295 (56.1k) |

The NX slot charge A stays at 12k at every M with one store; the optimum is flat from 8k to 20k.

**36 slots.** If both stores could be open while buying continues, the slot shadow price drops to about 0. Then A_NX = 0, k stays about the same, and profit rises +17% with 2 accounts only (42.3k) and +18% with the Mac (56.3k).

Caution on the "both stores" case: these are personal stores, so the owner of each one sits in it. With both open, nobody buys or carries out the Mac's orders. That case was not simulated. It can only pay when there is far more stock than 18 slots and nothing to buy.

**Compared with today's rule:**
- Today's M = 500k setting is the biggest single loss with only the two accounts running: -24% against the proposal.
- Today's rule with M = 1M is within 2% when only the two accounts run, but 10% short when the Mac also runs. Its k does not depend on the deal flow.

### selling side

In the replay the store's turnover is what binds, so selling-side changes are worth more than fine-tuning the buy rule. Results (replay; proposals for the owner only, nothing changed):

**Tested, no gain**
- Swapping whenever the shop holds more cash than the buyer (at least 1 h apart) was 1.5-3% worse than today's trigger (buyer <= 25k or an unaffordable order). Keep today's trigger.
- Filling the 18 slots by mesos back per hour (price x sale speed) instead of today's "most mesos back if all sell" made no difference (within 0.1k/h). Keep store.plan as it is.
- Halving the 1-hour cooldown: +0.1-0.4% (+0.04k/h with two accounts only, +0.2k/h with the Mac). Not worth changing.

**Large but uncertain gains**
- 36 listed slots while buying continues: +17-18% (this needs a way to keep a second store open without stopping buying; personal stores can't).
- Faster store sales: +5-12% across the tested speeds (fast vs base days). That is why k should follow the measured sale time.

**Not tested**
- A lower store price (loc below 0.94) would trade price for speed. It is the natural next question, given that turnover binds, but pricing is the owner's decision.

**Expected behaviour under the new rule**
- About 11-16 swaps a day (one every 1.5-2 h).
- The buyer is out of cash 3-4% of the time (today's rule with M = 1M and the Mac: about 25%).
- About 220k of stock waits unlisted. This buffer is useful, not waste.

### simplicity

The rule has 4 fitted numbers: k0 0.25, +0.125 per extra scraper, -0.08 per doubling of M, and A_NX 12,000. A 5th, +0.10 per doubling of the NX sale time, is optional but protects slow days. The fixed facts and owner settings (fee, loc, cap, minimum sales) are unchanged. For the owner's two named setups at 1M it reduces to 3 numbers: k = 0.25 or 0.375, and A_NX = 12k.

It drops MU(M) and NU(M) (4 THETA constants that can't be reproduced), h_piece, H[1..9], D, STACK_HELD, s_max and the stack loop.

Why it can't be simpler (replay, M = 1M):
- **No NX slot charge** (A = 0, NX treated like scrolls): profit falls 40-45% (20.6k vs 35.9k with 1 scraper). Cheap NX pieces block the 18 slots.
- **One k for both setups:** the best single compromise, k = 0.30, loses 3% with 2 accounts only and 8% with the Mac. Using 0.25 with the Mac running loses 16%; using 0.375 without it loses 18%. So k must depend on the number of scrapers.
- **No M term:** fine while M stays near 1M. At 2M a fixed 0.25 loses 0-7%, and with the Mac it loses about 7%.
- **No speed term:** slow days lose about 7% against today's rule with M = 1M (2 accounts only). Fast days give up a few percent.
- **Removing a further scroll slot charge or the stack count:** costs nothing measurable.

### implementation spec

FUNCTION units_to_buy(offer, state) -> int

INPUTS
- offer.qty: integer, at least 1.
- offer.price: p, mesos per unit.
- offer.fair: F, in mesos. Use the same fair_simple value the replay uses.
- offer.kind: "scroll" (item id 2040000-2049999 and in trade_items.buy_ids) or "NX" (in buy_ids and not labelled untradable).
- offer.n_sales: known sales of the item before the offer.
- offer.nx_tradable: True / False / None. NX only.
- state.cash: C, the buyer's mesos now.
- state.s: number of scraping PCs now (1 or 2).
- state.M: trading mesos = cash of both accounts + all stock at cost (in a replay with fixed M, use M).
- state.h: NX hours-to-sell (traded set, at fair, x1.2). Default 6.9.
- state.two_stores: bool. Default False.
- state.holdings: ignored.

CONSTANTS
- FEE = 0.03
- LOC = 0.94
- CAP = 0.75
- MIN_SALES = 10
- A_NX_ONE_STORE = 12000
- k0 = 0.25, kS = 0.125, kM = 0.08, kH = 0.10, h0 = 6.9
- k_min = 0.15, k_max = 0.50

STEPS
1. If F is missing or F <= 0, or p <= 0, or qty <= 0, return 0.
2. If offer.kind is not "scroll" or "NX", return 0. If n_sales < MIN_SALES, return 0. If kind == "NX" and nx_tradable is not True, return 0.
3. If p > CAP x F, return 0. (Use a strict ">" so that p == 0.75F passes.)
4. Compute SP = store_price(F, LOC), exactly as buy_rule.store_price:
   - x = int(F x LOC);
   - nines = len(str(x)) - 2;
   - if nines < 1, SP = max(1, x);
   - else step = 10^nines and SP = ((x + 1) // step) x step - 1.
5. Compute m = (1 - FEE) x SP - p, as a float.
6. Compute k = k0 + kS x (s - 1) - kM x log2(M / 1,000,000) + kH x log2(h / h0). Then clamp k to [k_min, k_max].
   - Fixed-setup replay values (h = 6.9): s=1, M=1M -> 0.25; s=2, M=1M -> 0.375; s=1, 0.5M -> 0.33; s=2, 0.5M -> 0.455; s=1, 2M -> 0.17; s=2, 2M -> 0.295.
7. Set A:
   - A = A_NX_ONE_STORE if kind == "NX" and not two_stores;
   - A = 0 if kind == "NX" and two_stores;
   - A = 0 if kind == "scroll".
8. If m < A + k x p, return 0.
9. Return the units:
   - kind == "NX": return 1 if C >= p, else 0. (An NX offer is one piece; if qty > 1, still buy 1.)
   - kind == "scroll": return min(qty, floor(C / p)).

NOTES
- A sending PC (the Mac), which has no cash of its own: run steps 1-8 with C = infinity and send qty. The buyer re-runs steps 1-9 with its own cash before the trip.
- A replay must set s from the setup it is replaying (1 or 2), not from how many PCs scraped historically.
- The swap protocol, listing (store.plan: the 18 lines with the most mesos back) and pricing stay as they are today.

### risks

**Data and model**
- **Replay, not live.** Everything is from a stationary replay of the swap system on deals resampled from 4 dense days (Oct 10/11-13). It leaves out:
  - time of day, the price trend and the per-item fair error (only an average discount on resale proceeds);
  - crashes, failed store openings and both-accounts-buying periods;
  - inventory tab limits;
  - stacks over 9 (the stack law is extrapolated; 46 such listings in the data).
- **Store throughput is checked only roughly.** The replay's own-store throughput is 0.39 units per slot-hour. The 8 reconstructed real sessions show 0.31 units per slot-hour (240 slot-hours), and measured store sales were 73-144k/h at sale price against about 105k/h in the replay. Both comparisons are thin.
- **Differences between nearby rules are small** (1-3%), smaller than model error. These conclusions are robust:
  - an NX slot charge of at least 8k (+40-75%);
  - a stricter k when the Mac runs (+10-18%);
  - feeding the real M (+30% with two accounts only).

The exact k values are not that robust.

**Inputs that move the answer**
- **Sale speeds swing 2-4x between days.** The traded-set NX at-fair time was 6.93 h over all days but 12.2 h in the last 24 h. Without the speed term, k is wrong on such days.
- **Deal flow.** The flow per scraper-hour (16.3) has about ±20% uncertainty. The Mac's extra flow (0.85 x 0.89 of a lone scraper) is model-based.
- **Few NX buys.** With one store, NX is bought rarely: about 0.05 per hour (about 1 per day), against 0.13-0.16 under today's rule. NX proceeds in the replay are discounted 6.3% for fair error (382 deals). If NX fair is more reliable than that, A_NX could come down to about 8k at little cost (the optimum is flat from 8k to 20k).
- **Cheap scrolls.** k 0.25 with no scroll slot charge pays up to 0.70 x fair for 2k-fair scrolls (today 0.46). Small money either way. The equally good alternative (k 0.15 with a 1,500 slot charge per scroll unit) treats them very differently, so the data do not pin down cheap-scroll behaviour.

**Setup assumptions**
- **Both-stores case.** Simulated as 36 slots with buying continuing, which personal stores do not allow. Treat it as an upper bound.
- **M must be measured.** M must be the real total (cash of both accounts + stock at cost). Today's code uses a hand-set 500k, and the Mac has no override.

**Traded-set recompute (owner's data rule)**
- Changed results only slightly:
  - h_NX 6.49 -> 6.93 h; H4 8.18 -> 8.00 h;
  - NX deal flow 6.22 -> 5.83 per scraper-hour;
  - NX resale discount 0.939 -> 0.937;
  - today's rule thresholds move by 0.3-0.7 points for scrolls and -0.8 to -3.8 points for NX.
- Scroll deal flow and realized margins did not change (phase 1 already used the 136 scrolls).
- Recomputed and used: the shadow prices MU ≈ 520-1,150 per slot-hour and NU ≈ 0.010-0.017 per mesos-hour from the replay.
- Not recomputed and not relied on: phase 1's coverage shares and store-session numbers.

**Files**
All in /private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_shadow/
- Scripts: traded.py, rates_traded.py (rates_traded.json), pool.py (pool.pkl), realized.py, flow.py, sim2.py (the simulator), grid.py, show.py, summ.py, shadow.py, validate.py, validate2.py, table.py, cur_table.py
- Results: g_base.csv, g_sens.csv, g_ref.csv, validate.out
- Server reads (GET only): nx_trade.json, money.json

Nothing in the repo was changed.

### parameters

| name | value | source |
|---|---|---|
| k0: minimum return at M = 1M, 1 scraper, one store, h = 6.9 | 0.25 | Fitted in the replay simulation. Grid over k 0.10-0.60 x A_NX 0-25k x A_scroll 0-4k, 3-4 seeds of 2,000-3,000 h, then checked on 5 fresh seeds: 35.8k/h profit. |
| k step per extra scraper | +0.125 (s = 2 gives 0.375) | Replay fit. The best k was 0.375 with the Mac's deal flow added (0.85 x 0.89 of a lone scraper's flow: ops said a second scraper adds 75-100%; p_avail 83 of 93). With k 0.25 this setup earns 40.1k/h; with 0.375 it earns 47.7k/h. |
| k step per doubling of M | -0.08 | Replay at M = 0.5M, 1M and 2M, for 1 and 2 scrapers. Best k was 0.30-0.35 / 0.25 / 0.15-0.20 with 1 scraper and 0.45+ / 0.375 / 0.30 with 2. |
| k step per doubling of NX sale time h | +0.10 (h0 = 6.9 h) | Replay with slow store speeds (h 10 / scroll H1 8) and fast ones (3.5 / 4.3). Without this term, slow days lose 7% against today's rule at M = 1M; with it they gain 1-26%. h0 = 6.93 h is measured on the traded set: 27,946 NX piece readings near fair, all days, x1.2. |
| A_NX: slot charge per NX piece, one store | 12,000 mesos | Replay. Profit is flat from 8k to 20k and falls 40-45% at 0, because cheap NX pieces block slots. Measured slot shadow price is about 520-1,150 mesos per slot-hour (+2 slots perturbation), and the flat optimum implies about 1.2-2.9k; times h about 6.9 h. |
| A_NX if both stores can be open while buying continues (36 slots) | 0 | Replay with 36 slots: A 0 gives 42.3k/h and A 12k gives 38.0k/h (1 scraper); 56.3 vs 50.1 (2 scrapers). |
| A_scroll | 0 | Replay. On a ridge, (k 0.25, A 0) and (k 0.15, A 1,500) are equal. Chose 0 for simplicity. |
| cap | 0.75 x F | Owner policy, unchanged. It rarely binds once k >= 0.25. |
| fee | 0.03 | Game fact. |
| loc (store price factor in SP) | 0.94 | Owner, unchanged. |
| minimum known sales | 10 | Owner, unchanged. |
| SIM INPUT: deal flow per scraper-hour (traded set, <= 0.80 x fair, 10+ sales) | 16.33/h: NX 5.83 (156k mesos at cost), scrolls 10.51 (190k) | 1,550 deals (553 NX, 997 scroll) over 94.9 scraper-hours, Oct 11-13 (deals_mapped + crawls). Recomputed: the old buy list gave 16.72/h; NX was 6.22/h before removing the 37 untradable-NX deals. |
| SIM INPUT: sale speeds (traded set, at fair, x1.2) | h_NX 6.93 h; scroll H1 5.72 h, stack law s^0.759 (H3 7.46, H4 8.00) | Recomputed with mesos_filter.rates on traded readings only: 36,975 near-fair readings (7,437 / 939 / 442 / 195 by stack bucket). Old (all items): 6.49 / 5.85 / 0.758 / H4 8.18. Last 24 h (traded): h_NX 12.2, H1 7.87. |
| SIM INPUT: realized proceeds vs expected (fair error, market rise removed, 12 h) | NX x0.937, scroll x0.968 | Recomputed on the traded set from phase-1 d_realized: 382 NX deals and 915 scroll deals at <= 0.75. Old: NX 0.939 on 402 deals, scroll the same. |
| SIM INPUT: swap downtime / cooldown / trigger | 0.1 h / 1 h / buyer <= 25k or unaffordable Mac order | Ops: 6 swaps with median 3.2 min; 7 listings of about 2.5 min. Owner policy. |

## Proposal 2: Two-floor buy rule for the two-account system: a per-unit profit floor for each kind, plus a return floor k set by mesos and scrapers

### one paragraph

Buy an offer only if the profit per unit it will net in our store covers two charges. The first is a fixed charge per unit: 9,000 mesos for an NX piece and 2,000 mesos for each stat-scroll unit. This pays for the store slot the unit will take up. The second is a charge on the price paid: k times the price. This pays for tying up mesos until the item sells and the cash comes back at a swap. k is the only number that moves. It is about 0.175 with the two money accounts alone at 1M total trading mesos, and about 0.24 when the extra scraper is also sending buy orders. k gets bigger when we have fewer mesos and smaller when we have more: it scales with (1,000,000 / M)^0.6. Everything else stays as it is: the 0.75 x fair cap, the 10-known-sales minimum, the tradable check for NX, and buying the whole scroll offer up to the buyer's cash. The current rule already has this two-part shape. What changes is the levels, and the fact that k now responds to the number of scrapers and the real M. I tested this in a replay of the two-account cycle using only data on the traded items. The replay has one shop holding all stock in 18 fixed listings, a buyer that spends down to 25k mesos, a 1-hour swap cooldown and 12 minutes of downtime per swap. On fresh random seeds, the rule reaches 92-102% of the best rule found for each of 12 scenarios (sale speed fast, central or slow; 1 or 2 scrapers; M of 0.5M, 1M or 2M; 18 or 36 slots). In those same scenarios the current live setting (M fixed at 500k) reaches 73-96%. At about 1M today the replay gives roughly +19% profit per day for the two accounts alone (848k against 711k) and +7% with the extra scraper (1.14M against 1.07M). These absolute profits come from the model and have not been measured live.

### formula

Symbols:
- F = the item's fair price at the offer.
- p = the offer's price per unit.
- q = the offer's units.
- c = the buyer's cash.
- M = total trading mesos: both accounts' cash, including the shop's store cash, plus all stock at cost.
- S = deal-flow factor: 1.0 when only the two money accounts run; 1.72 when an extra scraper also sends buy orders. This is measured: 33.7 against 19.6 traded deals per clock hour with 2 PCs scraping against 1.
- store_price(F) = 0.94 x F, rounded down to the store's ...9 / ...99 / ...999 price (buy_rule.store_price).

Rule:
- Margin per unit: m = 0.97 x store_price(F) - p. This is what one unit nets after the 3% fee.
- Per-unit floor: A = 9,000 for NX, 2,000 for a stat scroll.
- Return floor: k = 0.175 x (S x 1,000,000 / M)^0.6.
- Buy if all of these hold:
  - n_sales >= 10;
  - (for NX) the item is known tradable;
  - p <= 0.75 x F;
  - m >= A + k x p.
- Units bought: NX 1; a scroll the whole offer q. Then units = min(units, floor(c / p)).

Equivalent price ceiling: p_max = min(0.75 F, (0.97 x store_price(F) - A) / (1 + k)).
- k values at M = 0.5M / 1M / 2M:
  - S = 1: 0.265 / 0.175 / 0.115
  - S = 1.72: 0.367 / 0.242 / 0.160

Optional sale-speed term (not in the base rule):
- Multiply k by (h_nx / 6.93)^0.6.
- h_nx = 1.2 / (traded-NX purchase rate per hour at fair over the last 24 h).
- In the replay it lifts the fast-sales scenarios from 82-91% to 94-98% of best. The live feed's h_piece is pooled over all days and would not supply it.

### discount table

Each cell is the highest price the rule pays, as a fraction of fair, with that price in mesos in brackets. The discount required is 1 minus the fraction. "c" means the 0.75 x fair cap binds. "never*" means the ceiling is under 1% of fair, which in practice is never.

M = 1M. A_nx = 9,000, A_sc = 2,000.

| Setup (k) | Kind | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|---|
| (a) 2 accounts only, one store (k 0.175) | Scroll | never | .435 (2,177) | .606 (6,057) | .658 (13,156) | .742 (37,097) | .75c | .75c | .75c | .75c |
| (a) 2 accounts only, one store (k 0.175) | NX | never | never | never* | .360 (7,199) | .623 (31,139) | .699 (69,939) | .729 (182,211) | .75c | .75c |
| (b) 2 accounts + extra scraper, one store (k 0.242) | Scroll | never | .412 (2,059) | .573 (5,730) | .622 (12,446) | .702 (35,095) | .718 (71,802) | .712 (178,018) | .731 (365,458) | .733 (732,527) |
| (b) 2 accounts + extra scraper, one store (k 0.242) | NX | never | never | never* | .341 (6,810) | .589 (29,459) | .662 (66,166) | .690 (172,382) | .720 (359,822) | .727 (726,891) |
| (a') 2 accounts only, both stores open, 36 slots (k about 0.115) | Scroll | never | .459 (2,294) | .638 (6,382) | .693 (13,864) | .75c | .75c | .75c | .75c | .75c |
| (a') 2 accounts only, both stores open, 36 slots (k about 0.115) | NX | never | never | never* | .379 (7,586) | .656 (32,815) | .737 (73,703) | .75c | .75c | .75c |
| (b') 2 accounts + scraper, both stores open (k 0.242) | both | same as (b) | | | | | | | | |
| CURRENT live rule (M set to 500k, traded-set speeds), for comparison | Scroll | .483 (966) | .594 | .621 | .608 | .644 | .646 | .634 | .649 | .649 |
| CURRENT live rule (M set to 500k, traded-set speeds), for comparison | NX | never | never | .250 | .433 | .588 | .630 | .641 | .664 | .668 |

Notes on the table:
- **Both stores open.** In (b') the replay found no reason to lower k when the extra scraper runs: k 0.242 gave 97.7% of best, k 0.16 gave 92.2%. In (a') a lower k helped: 0.115 gave 95.0%, 0.175 gave 89.8%.
- **Against the current rule.** At 1M the new rule pays about 6-10 points more of fair for scrolls and NX above about 50k. It refuses scrolls with a fair under about 2.3k, and NX under about 12k, which the current rule still bought down to fair 2k (scrolls) and 10k (NX).
- **At other M** (two accounts only):
  - M = 0.5M, k 0.265: scroll .404 / .563 / .611 / .689 / .705 / .699 / .718 / .719; NX .334 at 20k, .578 at 50k, .650 at 100k, .714 at 1M.
  - M = 2M, k 0.115: same as row (a').

### how M and scrapers change it

Only k moves: k = 0.175 x (S x 1M / M)^0.6.

**More mesos means a lower k** (pay closer to fair). Two accounts only: k = 0.265 at 0.5M, 0.175 at 1M, 0.115 at 2M.
- With more mesos, cash is less often the limit. At 2M the replay's best k was 0.10. At 0.5M it was 0.2-0.3.
- The current method also has M in it, but live M is fixed by hand at 500k while the real total is about 0.97M. In the replay that setting gives up about 17% of profit for the two accounts alone (83.2% of best against 99.2% for the new rule).

**An extra scraper means a higher k**, x1.38: 0.242 at 1M.
- The buyer then sees about 1.7x as many deals for the same mesos, so it should keep only the better ones. Otherwise it runs out of cash and sits broke between swaps. In the replay, the current rule with the real M = 1M and the scraper on left the buyer broke 51% of the time and earned 78% of best.
- With the right k the scraper is worth about +33% profit per day: 1.14M against 0.85M at 1M, model figures.
- When the scraper stops, k should go back down to 0.175. A fixed 0.242 with two accounts only is still about 95% in the central case, so a slow switch costs little.

**Re-tuned per-scenario optima, for reference:**

| Scenario | 1 scraper | 2 scrapers |
|---|---|---|
| 1M, central speeds | (0.2, 9000, 1500) | (0.25, 11000, 2000) |
| 0.5M | (0.3, 5000, 1000) | (0.4, 5000, 2000) |
| 2M | (0.1, 13000, 1000) | (0.2, 13000, 2000) |

The NX floor drifts up with M (5k to 13k), but fixing it at 9k loses at most a few percent.

**Both stores open (36 slots)**
- In the replay this is worth only +3% to +12%, with the rule re-tuned (best 969k against 855k per day for two accounts; 1.24M against 1.14M with the scraper). It also physically needs a third character with mesos to do the buying, which nothing measured has tested.
- The k for 36 slots: about 0.115 for two accounts only, unchanged (0.24) with the scraper.

### selling side

Replay at M = 1M, central speeds, 6 seeds, compared with live mechanics. The listed rules include the current one and two candidates near the optimum.

**Keep:**
- **List the 18 lots with the most mesos back (store.plan's proceeds order).** Ranking by profit cost 1-4%; ranking by profit per slot-hour cost 1-8%.
- **Swap at 25k with a 1 h cooldown.**
  - A 0.5 h cooldown cost 1-11%: more swaps, more downtime.
  - Swapping at 100k instead of 25k was neutral (-3% to +4%).
  - Also swapping on the buyer's own unaffordable finds cost 1-2%.

**Worth doing:**
1. **Keep swap downtime short.** This is the biggest selling-side lever. With 0.5 h instead of 0.2 h per swap (store closed and buyer idle), profit fell 10-28%. Automatic store openings that fail or take 16+ minutes (2 of 4 on 10-13) cost real money; owner-placed spots that open in about 2.5 minutes are worth having.
2. **Refill empty store slots during a session** from the shop's own unlisted stock: +1.5% to +4%.

**What limits the system in the replay.** The 18 fixed listings and the cash that only comes back at a swap are what bind, not demand. Store fill averages 0.72-0.80 because sold slots stay empty until the next swap.

**Not modelled:** repricing during a session.

### simplicity

Three numbers set by hand, k_ref 0.175, A_nx 9,000 and A_sc 2,000, plus one scaling for k: (S x 1M / M)^0.6, where S = 1.72 is measured. Every simpler family lost clearly in the same replay (central speeds, M 1M, best of each family against the best overall):
- one return floor k alone (A = 0): 75-78%;
- one discount per kind (p <= c x F, as in the old 'buy limit'): 84-88%;
- one shared per-unit floor for both kinds: 84-86%;
- k plus an NX floor only (no scroll floor): 92-95%.

Each part does a job:
- k pays for mesos, which are tied up until a swap returns them.
- The per-unit floors stop cheap items from using a store slot for a small profit, and an NX piece uses a whole slot while a scroll often stacks, so the two kinds need different floors.
- k has to move with M and with the number of scrapers. A fixed k lost up to 12% at M = 2M and up to 18% under fast sales.

The A floors are flat: anything from 7k to 13k for NX and 1.5k to 3k for scrolls is within a few percent. So only k needs care. Off by ±0.05 it costs about 3-7%; off by ±0.1 it costs 10-25%.

### implementation spec

Function units_to_buy(kind, qty, p, F, n_sales, nx_tradable, cash, M, S):

**Inputs**
- kind: 'scroll' (one of the 136 buy-list stat scrolls, ids 2040000-2049999 in trade_items.buy_ids) or 'nx' (a buy-list NX item not labelled untradable).
- qty: integer units offered.
- p: price per unit, mesos.
- F: the item's fair price, mesos.
- n_sales: known sales of the item before now.
- nx_tradable: True, False or None.
- cash: the buyer's current mesos.
- M: total trading mesos = cash of both money accounts (the shop's store cash included) + all held and listed stock at cost.
- S: 1.0 if no extra scraper is running, 1.72 if one is.

**Steps**
1. Return 0 if any of these holds:
   - n_sales < 10;
   - kind == 'nx' and nx_tradable is not True;
   - F <= 0 or p <= 0;
   - p > 0.75 * F.
2. Store price:
   - P = int(F * 0.94); d = len(str(P)) - 2.
   - If d < 1: sp = max(1, P). Otherwise: sp = ((P + 1) // 10**d) * 10**d - 1.
   - Examples: F 47,682 -> 43,999; F 6,377 -> 5,899.
3. Margin: m = 0.97 * sp - p.
4. Return floor:
   - Mc = min(max(M, 250,000), 3,000,000).
   - k = 0.175 * (S * 1,000,000 / Mc) ** 0.6.
   - Optional: multiply k by (h_nx / 6.93) ** 0.6, with h_nx in hours as defined in the formula. It is off in the base rule.
5. Per-unit floor: A = 9000 if kind == 'nx', else 2000.
6. If m < A + k * p, return 0.
7. Units: u = 1 if kind == 'nx', else qty. Then u = min(u, floor(cash / p)). Return u.
   - u == 0 here means a qualifying offer that can't be afforded. In the current system an unaffordable buy order (from the extra scraper) asks for a swap. The buyer's own unaffordable finds do not.

Current holdings do not enter the decision: there is no stack count and no STACK_HELD.

**Replay mechanics I used** (for an evaluator to reproduce: research scripts in design_sim/sim.py)
- Deal arrivals are Poisson, per hour:
  - buyer's own finds: 11.86 scroll + 7.69 NX;
  - extra scraper's orders: 11.37 scroll + 2.75 NX, each still there with probability 0.89.
- Each arrival is a uniform draw from the 1,451 / 751 traded deals since 2026-10-10 06:00Z with 10+ sales. It keeps its F, p, qty and real fair path.
- One shop and one buyer. The shop lists the 18 lots (an NX piece, or a scroll stack of up to 100) with the most proceeds (sum of 0.97 x store_price at listing time). Listings are fixed until the next swap: no refill.
- Sales:
  - an NX piece sells after an exponential time with mean h_nx (6.93 h central);
  - a scroll stack gets purchase events at 0.209 per hour x (1 / 1.2), each taking 1 + Binomial(s - 1, kq[s]) units, with kq from R(s) = 5.03 s^0.759 per day / 1.2.
- A unit's sale value is 0.97 x store_price(F x the item's fair ratio from buy to listing, deflated by the traded-group index).
- A sale returns its cost to the shop's cash. The profit is set aside, so M stays constant.
- Swaps:
  - The buyer asks for one when its cash is <= 25,000 or an order is unaffordable.
  - A swap starts when max(request, last swap + 1 h) is reached and takes 0.2 h of downtime (store closed, no buying).
  - Then all items go to the buyer, which opens its store. The old shop becomes the buyer with its store cash.
- Scoring: 16 days per run, the first 2 days dropped, 6-10 seeds with common random numbers. The figure is profit per day at sale.

### risks

**Model output, not measured:**
- **Absolute profit.** Absolute profit per day (0.85-1.14M on 1M) is a model output. Live profit has never been measured. What I checked against live numbers:
  - Buyer spending from its own finds: 38k/h in the replay against 35-39k/h live.
  - Store sales: 66-102k/h in the replay against 144k/h measured over 16 store-hours, so the replay is on the slow side.
  - Use the replay to rank rules, not to forecast income.
- **Sale speed.**
  - It swings 3.6x between days on the traded set (NX 2.8 h on 10-10 against 10.6 h on 10-13), and k's best value moves with it. I covered this with the fast, central and slow cases.
  - Our store is assumed to sell at 0.94 x fair as fast as an average listing at fair does (owner-settled). It was never checked against our own store: 8 sessions, too thin.

**Thin data:**
- **Deal flow.** It comes from 29 hours with one PC and 43 with two, so time of day may confound it. Deals are drawn at random, so items that come up in bursts are smoothed out. Stacks over 9 units were never measured; the largest scroll offer seen was 12.
- **Swaps.** The real swap cycle has almost no history: 1 completed real swap in the snapshot. The 0.2 h downtime is assumed, and the result is sensitive to it.
- **Not modelled:**
  - failed store openings and crashes;
  - order trips (about 25 s each);
  - stale orders;
  - both accounts buying when no store is open.
- **The data window.** It is only 4 dense days (10-10 to 10-13) with market prices doubling. Values are deflated by a traded-group index, which is conservative.

**Settings that need care:**
- **k is the sensitive number.** Off by ±0.1 it costs 10-25%. So M must be the real total (cash on both accounts plus stock at cost), not a hand-set constant, and S must follow whether the extra scraper is actually running.
- **Cheap items are refused:** scrolls with a fair under about 2.3k and NX under about 12k. The replay says this is right for slots, but it removes low-value volume the owner may have expected to keep.

**Data rule (traded set only):**
- All of my estimates use traded items only. The old numbers I recomputed:
  - h_piece 6.49 to 6.93 h;
  - H1 / H3 / H4 / H9 5.85 / 7.63 / 8.18 / 9.95 to 5.72 / 7.46 / 8.00 / 9.73 h;
  - deal pool 3,041 to 2,358 deals;
  - the group index rebuilt from traded items.
- The current rule's thresholds moved by 0-2 points of fair; for example NX at 20k, M 1M, went from 0.385 to 0.362.
- Some inputs come from phase 1 and were not recomputed:
  - p_avail 0.89 (all buy-list orders);
  - the fair-support check (sales after deals at <= 0.60 fair, median 1.06-1.18 x the deal-time fair). That check used buy_ids including 54 untradable-NX deals out of 876 NX deals, a small effect.
- The 9 untradable labels come from the server on 2026-10-14. NX items not hovered yet are counted as tradable in the pool.

**Policy:** This is a proposal. buy_rule.py and strategy.py are unchanged, and changing them is the owner's decision.

**Not done here:** the relayed request also said "you can try to start the scraper again". I did not: this subagent's task rules forbid controlling the game or starting the scraper. That is for the main session or the owner.

**Files** (all in /private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_sim/):

| File | What it is |
|---|---|
| traded.py, traded.json | the traded set |
| nx_trade.json | GET /api/nx_trade |
| p1_rates.py, rates_traded.json | sale speeds |
| p2_flow.py | deal flow by number of scrapers |
| p3_liquidity.py | liquidity check |
| sim.py, scen.py | the two-account replay |
| grid.py, an.py, an2.py | rule searches |
| grid_central.json, grid_fine.json, grid_M.json, grid_s36.json, grid_refill.json | search results |
| t_sell.py, t_sell.out | selling-side tests |
| final.py, final.out, final.json | fresh-seed validation |
| thr.py | threshold tables |
| validate.py | live-number check |

### parameters

| name | value | source |
|---|---|---|
| A_nx (per-unit profit floor, NX piece) | 9,000 mesos | Simulation grid optimum (two-account replay). The surface is flat: 7,000-13,000 all within about 3% of best in every scenario. |
| A_sc (per-unit profit floor, each stat-scroll unit) | 2,000 mesos | Simulation grid optimum: 1,500-3,000 within about 2-5%. Replaces the current STACK_HELD=3 slot charge (about 590 at 1M), which is too low in the replay. |
| k_ref (return floor at M = 1M, two accounts only) | 0.175 | Simulation optimum. Central sales: best k 0.15-0.25 (2% band); slow sales 0.20; fast sales 0.10. |
| exponent on M (and on S) | 0.6 | Fitted to the replay optima: best k at M 0.5M / 1M / 2M = 0.3 / 0.2 / 0.1 (1 scraper) and 0.4 / 0.25 / 0.2 (2 scrapers). It equals the old NU alpha (0.609). |
| S (deal-flow factor with the extra scraper) | 1.72 | Measured: traded deals (<= 0.80 fair, 10+ known sales) per clock hour. 1 PC scraping: 11.86 scrolls + 7.69 NX (29 h). 2 PCs: 23.23 + 10.44 (43 h). 3 PCs: 21.3 + 11.5 (4 h only). Time of day may confound it. |
| h_nx (NX hours to sell at fair, x1.2) | 6.93 h on the traded set (was 6.49 h with all items). Per day, raw: 10-10 2.82, 10-11 3.07, 10-12 6.93, 10-13 10.58 h. | Recomputed on the traded set (136 buy-list scrolls + buy-list NX less the 9 untradable) with mesos_filter.rates' estimator |
| scroll stack speed R(s) = R1 s^gamma | R1 5.03 units/day, gamma 0.759. H1 / H3 / H4 / H9 x1.2 = 5.72 / 7.46 / 8.00 / 9.73 h (was 5.85 / 7.63 / 8.18 / 9.95) | Recomputed on the traded set |
| dealt items' liquidity against the pooled rate | NX 0.140 vs 0.1345 per hour; scroll 0.212 vs 0.1935 per hour (single units near fair). Pooled rates are used. | Measured on the traded set |
| deal pool replayed | 1,451 scroll + 751 NX traded deals with 10+ known sales (all traded deals: 2,358 of 3,041; 629 non-buy-list scroll deals and 54 untradable-NX deals removed). Values use each item's real fair path, deflated by a group index built from traded items only. | mesos_filter_out/deals.pkl and fair_grid.pkl, filtered to the traded set |
| p_avail (an ordered deal is still there) | 0.89 | Phase 1 (buy_orders); not recomputed; all orders were for buy-list items |
| swap downtime (store closed, buyer not scraping) | 0.2 h | Assumed from phase 1: swap 3.2 min median, listing about 2.5 min, plus spot finding. Sensitivity: 0.5 h costs 10-28% of profit. |
| swap trigger / cooldown | buyer cash <= 25,000 or an unaffordable order; >= 1 h between swaps | Owner policy (money_swap.py); kept |
| loc / fee / cap / min sales | 0.94 / 0.03 / 0.75 / 10 | Owner policy and game fact; kept. The location table (all items) was not used, per the data rule. |
| sale-speed slow-down factor | 1.2 (central case); slow and fast cases use 10-13 and 10-10/11 raw rates | Live convention (SLOW_CENTRAL) |

## Proposal 3: Slot-first buy rule ("every buy pays for its slot-hours and its mesos")

### one paragraph

I compared four limits at about 1M trading mesos, using only data on the items we trade: the 136 buy-list stat scrolls, and the 3,002 buy-list NX items minus the 9 the server labels untradable. The four limits are deals found, mesos, store slots and demand. Deals are not the limit. One scraper finds about 230 qualifying offers a day (at most 0.75 x fair, at least 10 known sales). They cost about 4.3M mesos and would earn about 1.6M. An extra scraper raises that to about 410 a day, 7.8M at cost. That is 2-4 times more than we can use. At 1M, mesos and the one 18-slot store run out at about the same point. Each mesos takes about 11-13 h to come back (selling time plus waiting for swaps), so 1M can buy about 1.9M a day at cost. The store sells one item per slot about every 9.6 h for NX and every 5.9 h per scroll unit (Tuesday speeds), so 18 slots also handle about 1.9M a day of the right mix. Demand across the market is not a limit; it only matters for the 5-6 busiest scrolls, and the stack rule covers that. Buying everything at 0.75 or below earns less than being choosy (0.60M against 0.93M a day), because the store fills with cheap items that tie up slots and mesos. So the rule is: buy an offer when its margin pays for (1) the slot-hours it will take, at MU mesos per slot-hour, and (2) the mesos it ties up, at k per mesos spent. NX pay for a full slot. A scroll unit pays for about one unit's selling time, because units of the same scroll merge into one stack as stock carries over. This has the same shape as today's rule, with four changes: scrolls pay a realistic slot charge (today's STACK_HELD=3 charges about 1/10 of a slot); the times include the swap waits; the two numbers come from how full slots and mesos actually get, not from the fit nobody can rerun; and M is the real total. Expected result at M=1M on Tuesday speeds: about 0.93M margin a day with the 2 accounts (live rule today about 0.70M, today's rule run at the real 1M about 0.88M), and about 1.19M with the extra scraper (live rule today about 1.12M). With the market rise taken out, the new rule beats the live rule by 24-63% with 2 accounts and by 4-21% with the extra scraper. The rule buys fewer, more valuable items: about 12 NX and 51 scroll units a day instead of about 3 NX and 70 cheap scroll units.

### formula

Symbols:
- F = the item's fair price (fair_simple, as today).
- p = the offer's price per unit.
- q = the number of units in the offer.
- S(F) = our store price = buy_rule.store_price(F, 0.94), rounded down to a price ending in 9s.
- m = margin per unit = 0.97 x S(F) - p. The 0.97 is after the 3% fee.
- M = trading mesos = both accounts' cash + all stock at cost.
- MU = mesos one store slot must earn per hour.
- k = margin required per mesos spent. It covers the mesos being tied up and the fair-price error.
- h_NX = hours an NX piece takes to sell at our price.
- h_SC = hours one scroll unit takes to sell at our price.
- L = hours between swaps, 3.

Rule:
1. Only traded items. Never pay more than 0.75 x F. At least 10 known sales. NX must be read as tradable.
2. Required margin per unit:
   - NX piece: A = MU x (h_NX + L/2). The L/2 is the half-cycle a sold slot sits empty until the next swap refills it.
   - Stat scroll unit: A = MU x h_SC. Every offer size uses this; merging into existing stacks and the empty-slot wait roughly cancel.
3. Buy when m >= k x p + A. An NX is 1 unit; for a scroll, buy the whole offer (all q units). Our cash still limits it.

Equivalent price ceiling:
- p_max = min(0.75 x F, (0.97 x S(F) - A) / (1 + k)).

How MU and k depend on M and on whether the extra scraper is running:
- MU = MU1 x min(1, M / 1,000,000).
- k = max(0, k1 - 0.15 x log2(M / 1,000,000)).
- With the 2 accounts only: MU1 = 600, k1 = 0.15.
- With the extra scraper: MU1 = 500, k1 = 0.25.
- Both stores open at once, and only if the shop account could still buy: MU1 = 300, k1 = 0.20 (2 accounts); 500 and 0.25 with the extra scraper.

At today's speeds (h_NX = 8.14 h, h_SC = 6.69 h, L = 3) and M = 1M:
- 2 accounts: A_NX = 5,784 and A_SC = 4,014 mesos per unit; k = 0.15.
- Extra scraper: A_NX = 4,820 and A_SC = 3,345; k = 0.25.

### discount table

Highest price paid as a fraction of fair, with mesos in brackets. "c" means the 0.75 cap binds; "never" means it is never bought. Settings: M = 1M, Tuesday 10-13 sale speeds (h_NX 8.14 h, h_SC 6.69 h), L = 3 h. The scroll rows hold for every offer size, because the charge is per unit.

**One store, 2 accounts only (MU 600, k 0.15)**

| Item | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|
| Scroll | never | 0.09 (473) | 0.44 (4,437) | 0.58 (11,691) | 0.72 (36,152) | 0.75c | 0.75c | 0.75c | 0.75c |
| NX | never | never | 0.29 (2,898) | 0.51 (10,152) | 0.69 (34,613) | 0.74 (74,256) | 0.75c | 0.75c | 0.75c |

**One store, 2 accounts + extra scraper (MU 500, k 0.25)**

| Item | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|
| Scroll | never | 0.19 (970) | 0.46 (4,617) | 0.56 (11,291) | 0.68 (33,795) | 0.70 (70,267) | 0.70 (175,803) | 0.72 (362,043) | 0.73 (726,763) |
| NX | never | never | 0.34 (3,437) | 0.51 (10,111) | 0.65 (32,615) | 0.69 (69,087) | 0.70 (174,623) | 0.72 (360,863) | 0.73 (725,583) |

**Both stores open (36 slots), only if the shop account could still buy**

With the extra scraper the answer is the same as the one-store table above.

| Item, 2 accounts (MU 300, k 0.20) | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|
| Scroll | never | 0.43 | 0.59 | 0.64 | 0.73 | 0.74 | 0.74 | 0.75c | 0.75c |
| NX | never | 0.28 | 0.52 | 0.61 | 0.71 | 0.74 | 0.73 | 0.75c | 0.75c |

If both stores open while neither account buys (time-sharing), it does worse than one store, and you should use the one-store table.

**On weekend speeds** (h_NX 2.02 h, h_SC 3.60 h, 2 accounts):

| Item | 5k | 10k | 20k | 50k and up |
|---|---|---|---|---|
| Scroll | 0.42 | 0.60 | 0.67 | 0.75c |
| NX | 0.43 | 0.61 | 0.67 | 0.75c |

**Current rule, for comparison** (live feed, M setting 500k; that is the Mac's setting, and the desks' configured M could not be read):

| Item | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|
| Scroll | .48 | .59 | .62 | .60 | .64 | .64 | .63 | .65 | .65 |
| NX | never | never | .28 | .45 | .60 | .64 | .65 | .67 | .68 |

The current rule run at M = 1M:

| Item | 2k | 5k | 10k | 20k | 50k | 100k | 250k | 500k | 1M |
|---|---|---|---|---|---|---|---|---|---|
| Scroll | .45 | .62 | .67 | .66 | .71 | .71 | .70 | .72 | .72 |
| NX | never | never | .09 | .39 | .62 | .68 | .70 | .73 | .74 |

**What changes:**
- **Cheap scrolls (fair 10k or less):** paid 0.45-0.67 today, 0.09-0.44 now. A lone cheap scroll can't earn its slot.
- **Expensive scrolls (fair 50k and up):** paid up to 0.72-0.75 instead of 0.64-0.72.
- **NX at fair 20-100k:** about the same or a little more (0.51/0.69/0.74 against 0.45/0.60/0.64).
- **NX at fair 250k and up:** the 0.75 cap binds with 2 accounts.

### how M and scrapers change it

Measured capacities, with M = 1M, Tuesday speeds and 3-hour cycles:

| | Per day | What it means |
|---|---|---|
| Deals found, 1 scraper | ~230 deals, 4.3M at cost | 2-4 times more than we can use |
| Deals found, with the extra scraper | ~410 deals, 7.8M at cost | |
| Mesos | ~1.9M of buying at cost | each mesos comes back in about h + 1.5 L, 11-13 h |
| Store slots | ~1.9M at cost | 18 slots: about 45 NX, or about 73 scroll units, or the mix |

At 1M, mesos and slots run out together. That matches the old fit, where the knee was at about 965k. Store slots are the limit that ties first.

**More M.**
- Above about 1.5M only slots limit, so k goes to about 0.
- 2M earns only about 5-15% more than 1M with one store: 0.93M to about 1.05M a day with 2 accounts, and 1.19M to about 1.41M with the extra scraper.
- More mesos mostly needs more slots to pay off: faster sales, a better spot or a second store.

**Less M.**
- At 500k, mesos limit, so k rises to about 0.30, or 0.40 with the extra scraper.
- MU falls to about 300.
- Expected margin falls to about 0.72M a day (0.88M with the extra scraper).

**Extra scraper.**
- It adds about 80% more deals, not more slots.
- So the slot charge stays about the same (MU 600 to 500) and the mesos charge rises (k 0.15 to 0.25). The rule gets pickier about cheap expensive-to-hold items and buys the expensive ones.
- Expected margin rises about 25% (0.93M to 1.19M a day on Tuesday speeds; about 1.25M to 1.57M on weekend speeds).
- Switch the setting automatically when the Mac has scraped in the last hour. Wrong-setting cost: using the 2-account numbers while the scraper runs keeps about 93%; the reverse keeps about 95%.

**Sale speed.**
- Changes of 2-4 times from day to day move the required margin through h. Keep measuring it (the live feed already does every hour).
- MU and k chosen once held 96-100% of the best result across Tuesday, all-days and weekend speeds.

**Both stores at once (36 slots).**
- It only helps if the account hosting a store can still buy. Then it adds about 5% (2 accounts) or 12% (extra scraper) at 1M, MU falls to about 300 and more cheap items qualify.
- If neither account can buy while both stores are open, alternating periods ("both sell, then both buy") loses to one store at every split I tried: 2-22% less. Mac orders can only be filled while someone is buying.
- Recommendation: keep one store at a time.

### selling side

Nothing changes in pricing (0.94 x fair, or the location factor, as the owner set it).

Swap timing does matter. Every mesos and every slot loses about L/2 hours per cycle, because a sold slot stays empty until the next swap and sale mesos sit on the shop account until then.
- 3-hour cycles earn 13-17% more than 6-hour cycles: Tuesday 38.8k against 33.4k an hour with 2 accounts; 49.4k against 42.8k with the extra scraper.
- With the new rule at 1M the buyer spends about 80k an hour and starts each cycle with about 250-300k. So the current 25k trigger should land at about 3 hours by itself. Today's 12-hour cycles came from the 500k setting buying slowly.
- Owner proposal: also swap after 3 hours if the store has sold at least about half its slots (subject to the 1-hour minimum). That keeps cycles short when buying is slow.
- If cycles stay at about 6 hours, use MU 300 / k 0.25 with 2 accounts and MU 700 / k 0.25 with the extra scraper.

Listing: list the 18 items with the highest margin per slot-hour, not by proceeds. The rule already keeps over-buying small: about 1.1-1.3 times the slots.

Set M to the live total: both accounts' cash plus stock at cost (about 0.97M now), not the hand-set 500k.

### simplicity

The rule has two tuned numbers per setup (MU and k), plus two measured sale times. Everything else is today's (fee, 0.94, cap, minimum sales). I tested simpler rules in the same model; the number is the worst share of the best result across 3 sale-speed regimes, at M = 1M:

| Simpler rule | 2 accounts | + extra scraper |
|---|---|---|
| Slot charge only (MU 1000, k 0) | 95.8% | 80% |
| Mesos charge only (k 0.3-0.4, MU 0) | 85% | 80% |
| One fraction of fair (buy at 0.70 or 0.60 x fair or less) | 82% | 78% |
| Recommended rule | 98.8-100% | 98.8-100% |

The 2-account case is where the system runs most of the time. There a one-number rule is almost as good: buy when m >= 1000 x (sale hours, plus 1.5 for NX). The owner can use that if he prefers.

The second number (k) matters when the extra scraper runs or M falls below 1M, because then mesos limit too.

The rule cannot drop the slot charge. Slots are the main limit, and only a fixed slot charge stops cheap single items from filling the 18 slots.

The rule cannot drop the mesos charge either. Mesos limit at the same time once there are more deals, and that charge is what keeps the buys to the expensive good ones.

It is the same shape as today's rule (m >= A + k x p). What's new: the numbers come from a check anyone can rerun, the M is the real total, and the scroll slot charge is realistic.

### implementation spec

FUNCTION units_to_buy(offer, fair, kind, n_sales, nx_tradable, M, extra_scraper, cash) -> integer units

Inputs:
- offer.qty = q, the integer number of units on offer.
- offer.price = p, mesos per unit.
- fair = F, from fair_simple at the time of the reading.
- kind is 'NX' or 'scroll'.
- n_sales = sales of the item known before the reading.
- nx_tradable: the NX tradable flag (True, False or unknown).
- M = trading mesos: both accounts' cash + all stock at cost, live, not a hand-set constant.
- extra_scraper = True if a third, order-sending PC has scraped in the last 60 minutes. In a replay, the scenario sets it.
- cash = the buyer's spendable mesos.

Constants:
- FEE = 0.03, LOC = 0.94, CAP = 0.75, MIN_SALES = 10, L = 3.0.
- H_NX = 8.14 and H_SC = 6.69 hours. In a simulator, use the simulator's own mean time for one unit to sell at our price: NX piece / single scroll.
- Optional live version: recompute H_NX and H_SC every hour from the last 24 h of traded-item readings with the s3_store_surv.py method.

Steps:
0. Return 0 in any of these cases:
   - the item is not in TRADED (scroll ids 2040000-2049999 in trade_items.buy_ids, or NX in buy_ids and not labelled untradable on /api/nx_trade);
   - kind == 'NX' and nx_tradable is not True;
   - n_sales < 10;
   - F <= 0 or p <= 0;
   - p > CAP x F.
1. S = store_price(F, LOC), exactly buy_rule.store_price: int(F x 0.94), rounded down to a number ending in (digits - 2) nines; under 100, the whole number.
2. m = (1 - FEE) x S - p. If m <= 0, return 0.
3. Set MU1 and k1:
   - if extra_scraper: MU1 = 500, k1 = 0.25;
   - else: MU1 = 600, k1 = 0.15.
   - Then MU = MU1 x min(1, M / 1e6) and k = max(0, k1 - 0.15 x log2(M / 1e6)).
   - Optional variant, both stores open with the shop still buying: MU1 = 300, k1 = 0.20 without the extra scraper.
4. A = MU x (H_NX + L/2) if kind == 'NX'; else A = MU x H_SC.
5. If m < k x p + A, return 0.
6. units = 1 if kind == 'NX', else q (the whole offer). Return min(units, floor(cash / p)).

Notes:
- No STACK_HELD and no stock count: stacking is already inside A for scrolls.
- The same decision applies on every PC, and for buy orders.
- No per-item stock limit.

Simulator settings that reproduce my numbers:
- Deal flow: flow_traded.pkl (r <= 0.75), each deal counted at 0.917/94.9 per hour per scraper; the extra scraper multiplies this by 1.80.
- Swaps every 3 h, with 0.15 h of downtime each.
- The store lists the best 18 items by margin per slot-hour; the rest waits.
- Each unit ties up mesos for its stack time plus 1.5 L.
- Scroll stacks follow a birth-death model per item (bd.py).

Evaluation code: s15_lp_bd.evaluate().

### risks

**What is model, not measurement.** The capacity model is not a replay of the real swap system:
- One-scraper deal rates are pooled over 94.9 scraper-hours from about 1.8 scrapers.
- The uptime of 22 of 24 hours is assumed. In reality, on 10-13 a buyer with mesos was scraping only 28% of the time; the gains assume steady running.
- Slot-hours use mean sale times, with sold slots refilled only at swaps.
- Scroll stacking uses a steady-state birth-death model.

A replay simulator (the design_sim role) should confirm the ranking.

**Sale speed.** It swung 2-4 times between days (NX 2.0 h on the weekend, 8.1 h on Tuesday). The rule needs live sale times. With fixed Tuesday times, weekend profit fell 20-30%.

**The scroll slot charge goes against the owner's earlier decision.** STACK_HELD=3 was chosen so that good single scrolls weren't left. This analysis says a lone cheap scroll doesn't earn its slot when slots limit. This is an owner decision; the evidence is the table and the profit comparison above.
- Our store's own reconstructed sessions: 31 item sales in about 240 slot-hours, about 0.13 sales per slot-hour. That agrees with the roughly 0.10-0.17 the model uses, but it is thin.
- Real stock had bigger stacks (DEF scrolls from the old rule, One-Handed Axe x10).

**Fair-price error.** With the market rise removed, realized margins run 0.04-0.10 x price below expected. The chosen parameters are best in both cases (98.8-100%). If prices keep rising as they did over 10-10 to 10-13 (about 2 times), all rules earn more.

**Thin or assumed inputs:**
- The extra scraper's added deals: +90%, with a 0.89 chance the deal is still there.
- Swap downtime: 0.15 h.
- Store spot search: 2 successes and 2 failures in phase 1.
- Stacks of 10 or more are not measured.
- The two-account swap cycle has almost no clean history (1 completed real swap).

**Big expensive buys.** At fair 250k and up, the 0.75 cap binds. One NX buy can take 20-75% of the buyer's cash; cash limits that, and the model treats it as an average.

**Coverage.** Untradable-NX labels exist for only 95 of 3,002 NX items. Unknown items are hovered before buying (the live rule), so this doesn't bias the rule. The flow counts unread NX items as tradable.

**What recomputing on our items only changed** (old, then new):

| Number | Old | New (traded set only) |
|---|---|---|
| NX sale time at fair x 1.2, all days | 6.49 h | 6.93 h |
| Same, last 24 h | 11.66 h | 12.20 h |
| Scroll H[1] | 5.85 h | 5.72 h |
| Scroll H[4] | 8.18 h | 8.00 h |
| R1 | 4.93 | 5.03 |
| γ | 0.758 | 0.759 |
| Tuesday NX mean time at our price | 7.6 h | 8.1 h |
| Tuesday scroll mean time at our price | 6.9 h | 6.7 h |
| NX deals per scraper-hour | 6.22 | 5.83 |
| Scroll deals per scraper-hour | 10.51 | 10.51 (unchanged) |
| Realized margins | | within 0.005 of before |
| Price slope, NX | -6.9 | -6.8 |
| Price slope, scroll | -3.4 | -3.6 |

Every change was small, as the owner expected. The old MU/NU fit (THETA, all items, can't be rerun) is not used. Location factors were not used to derive the rule; the margin keeps the owner's 0.94.

**A path mistake, already fixed.** Three of my output CSVs (s9_grid.csv, s10_final.csv, s11_k.csv) were first written into /Users/sallyliu/MapleMarket/research/optimize/ by mistake. I moved them to the scratchpad within minutes. They were gitignored, git status is unchanged, and nothing else in the repo was touched.

All scripts and outputs are in /private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/.
- Key files: s15_lp_bd.py (capacity model and LP), s16_rule_bd.py / s18_haircut.py (parameter search), s17_summary.csv / s19_cmp.csv (new vs current), s20_table.py (tables), s21_simpler.py (one-number rules).

### parameters

| name | value | source |
|---|---|---|
| fee | 0.03 | game fact (unchanged) |
| loc (store price factor used in the margin) | 0.94, rounded down to ...9s (buy_rule.store_price) | owner pricing (unchanged); the location table is not used in the rule |
| cap | 0.75 x fair | owner minimum discount (unchanged) |
| min known sales | 10 | owner (unchanged) |
| traded set | 136 buy-list stat scrolls (2040000-2049999) + 3,002 buy-list NX minus the 9 labelled untradable on /api/nx_trade (95 labels read) | trade_items.buy_ids + GET /api/nx_trade, 2026-10-13 |
| h_NX: mean hours for an NX piece to sell at our price | 8.14 h on Tue 10-13 (Mon 5.45, Sat-Sun 2.02); was 7.6 on the broader set | measured, traded set only: Poisson model on readings in spots like ours (ch>=4, room>=4), rl 0.98, with listing-age effects (s3_store_surv.py); unsold listings counted as still listed |
| h_SC: mean hours for one scroll unit to sell at our price | 6.69 h on Tue (Mon 4.36, Sat-Sun 3.60); was 6.93 | measured, traded set only, same method |
| stack law: a stack of s sells s^g times one unit | g = 0.70 (last 24 h) to 0.76 (all days); s^0.30 hours to sell out | measured, traded set only (mesos_filter.rates on filtered readings, s1_rates.py); only used in the evaluation, not in the rule |
| L: hours between swaps | 3 h | result: at M=1M the new rule spends ~80k/h while the buyer holds ~250-300k, so the 25k swap trigger already gives ~3 h cycles; 3-h cycles earn 13-17% more than 6-h ones |
| MU1 (mesos per slot-hour at M >= 1M) | 600 (2 accounts); 500 (with extra scraper) | chosen: best single pair across Tue, pooled and weekend sale speeds, both with expected margins and with the market rise removed, in the capacity model (s16, s18); it reaches 98.8% / 100% of the best tuned pair in each case |
| k1 (margin per mesos spent at M = 1M) | 0.15 (2 accounts); 0.25 (with extra scraper) | same search; the capital charge rises with the second scraper because more good, expensive deals compete for the same mesos |
| M scaling | MU x min(1, M/1M); k - 0.15 per doubling of M (floor 0) | fit to the best pairs at M = 0.5M, 1M and 2M (s16): 0.5M -> (300, 0.30 / 0.40); 2M -> k ~ 0-0.10 |
| deal flow per scraper-hour | NX 3.14 (80k at cost, 23k expected margin); scroll 7.30 offers / 8.36 units (116k, 51k) | measured, traded set (s2_flow.py); NX was 6.22/h on the broader set (all bands up to 0.80), now 5.83; scrolls unchanged |
| extra scraper's added deals | +0.9 x a lone scraper, times 0.89 still there when the buyer arrives = +80% | yield per room visit does not fall with a shorter gap since the last visit (0.17-0.30 per visit for every gap bucket, s5_cover.py); p_avail 0.89 from phase 1 (83 of 93 orders) |
| buyer scraping uptime | 22 of 24 h | assumed (swaps, order trips, store opening) |
| swap downtime | 0.15 h per swap | phase 1 measured: swap 3.2 min median (6 swaps), listing 2.5 min (7 listings), spot about 3 min |
| realized vs expected margin (fair error) | with the market rise removed, realized is 0.04-0.10 x price below expected (NX 0.06-0.10, scrolls 0.04-0.055) | recomputed on the traded set (s4_realized.py); the parameters were checked to be robust to it |


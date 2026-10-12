# Scroll fair price, which scrolls to trade, and NX

**The short version:**
- **Fair price:** fair is above the average recorded scroll sale. You're right that the cause is the weight on asks. The trend is not a cause. But fair is about 3% below the sales we watch happen, and those are the sales our store makes. So the store price doesn't need fixing.
- **Which scrolls:** trade attack, main stat and pet, plus Hat Accuracy Intermediate. Add a light check that each scroll is actively selling. Drop defence, HP/MP, evasion, crit, speed/jump and the rest of accuracy. These are about 3% of scroll turnover, but most of what we've been buying.
- **NX:** keep trading it, but sell it quickly rather than holding it.

Data: central/research.db. Only 10-10 and 10-11 are dense, so there are about 2.4 usable days. Every number below survived an independent recheck; where the first pass was wrong, I use the corrected number.

## A. Fair price

**Against all recorded scroll sales, fair is high.** It sits 7.5–12.6% above the average sale, or 2.5–8% above the median. Your hypothesis about the cause is right: the sales half of fair (the median of the last 20 sales) is unbiased on its own (median 0.0%). The asks half sits 15% (median) above the next sale, and it carries 60% of the weight.

**Against the sales our store can actually make, fair is not too high.** About 64% of recorded scroll sales are rows we found already greyed when we arrived ("sold on first sight"). Most of those are cheap listings bought before anyone could look, and some are dated hours late in a market rising about 1.2% an hour. They are real sales, but a seller who lists and waits doesn't get those prices.

| Kind of scroll sale | Share | Sale vs fair (fair at the middle of the sale window) |
|---|---|---|
| Seen happening (sold or partial) | 35% | **+3.1 to +3.3%** (fair slightly low) |
| Found already sold, shop seen before | 34% | -7.7% mean (median ×0.976); -16.3% if dated when we saw it |
| Found already sold, first visit | 30% | -19.9% (all windows) to -24.9% (windows of 6 h or less) |
| All, at their real shares | 100% | -7.5% to -12.6% mean (median ×0.975 to ×0.921) |

**The trend is not the cause:**
- Fair minus the plain weighted blend is +0.1%. The trend only cancels the smoother's lag.
- Without the trend, fair would sit further below sales we see happen (+6.8% instead of +3.1%).
- The gap is not growing as the rally continues. Sales seen happening went from +1.0% to +4.0% to +8.7% above fair on 10-10, 10-11 and 10-12, so fair is falling slightly behind, not running ahead.

**The earlier "68–71% of fair" reading is a timing effect.** It compares past sales with today's fair. All watched scroll sales against end-of-snapshot fair give 0.688. By day that is 0.558 on 10-10, 0.761 on 10-11 and 0.992 on 10-12. At the moment of sale, the same groups sit at 1.045–1.048 × fair.

**Fair runs highest on cheap scrolls and on defence.** At sighting, median sales sit below fair by:
- tier: under 3k -19.4%, 3–10k -10.5%, 10–30k -9.7%, 30–100k -4.5%, over 100k -3.5%;
- group: defence -16.3%, speed/jump -12.0%, accuracy -11.0%, pet -7.3%, attack -6.2%, main stat -5.9%.

At the moment of sale the groups are within a few points of each other, and only defence stays on the high side.

**Our price does sell:**
- Scroll listings at 0.90–0.96 × fair: 58–74% sold within 24 h by direct count. That is a lower bound, because some sales hide in listings recorded as withdrawn or closed. Corrected for that, about 85–94%.
- Comparing listings of the same scroll, our price band sells 60–70% as fast as one at 0.7–0.8 × fair.
- The median scroll ask is 1.40 × fair, and our price undercuts about 93% of the live book.

**What I'd suggest to desk1:**
1. **Keep the 0.6 ask weight and the trend.** The weight that would match all sales is about 0.1–0.2. At 0.2, watched sales would print 13.2% above fair, and our store would ask about 18% under what those buyers pay. About 0.75 would match watched sales exactly. That is a small gain, and only a rising market has been tested, so I would leave it.
2. **Don't change which sales count, unless the ask weight is refit at the same time.** Counting the already-sold rows is what keeps the sales median honest. Changing either one alone moves the whole fair level.
3. **Fix the cheap and defence scrolls through the trade list (part B), not the model.**
4. **Fix how fair is scored and documented:**
   - The docstring's "-0.9% bias" weights each sale by its own price, which favours sales above fair. Weighted by units × fair it is -9.8%. Report the bias by kind of sale, with each sale counted equally.
   - Three comments are out of date: fair_simple.py:196 says "(S + A) / 2"; strategy.py:92 says "sqrt(median × 25th-percentile ask)"; and `slope` returns NaN although fair has a trend.
5. **Compute the group sigma with each sale counted equally.** The feed has 0.0965 for scrolls against 0.204 that way, so 33% of scroll sales fall below fair × 10^-sigma, not 1 in 6 (NX: 0.073 vs 0.102). The live buy rule in buy_rule.py doesn't use sigma: it uses the 0.75 × fair cap and the store margin. So this only affects the feed's buy_limit field and anything shown on the website.
6. **Keep our own buys and store sales out of the inputs to fair.** This is an open HANDOFF item. They were about 2% of 10-12 scroll sales and will grow.
7. **Add a daily check:** the median of watched scroll sales ÷ fair (each sale counted equally, fair at the middle of the sale window). It ran 1.01–1.09 by day. If it falls below about 0.97 for a day, the trend is overshooting and damping should be looked at. The 0.97 line is my suggestion. In simulation, when a rise stops, fair overshoots by at most +1.6% and the overshoot is gone in 12–24 h.

## B. Which scrolls to trade

**Where the money is.** Dense days averaged 143.9M mesos/day of scroll trading:

| Group | Share of turnover | Mesos per unit at our price | Sales per listing-day at our price |
|---|---|---|---|
| Attack | 44.4% | 40.9k | 1.89 |
| Main stat | 40.8% | 35.5k | 2.28 |
| Accuracy | 6.1% | 7.7k | 2.32 |
| Pet | 5.7% | 17.1k | 2.68 |
| Speed/jump | 1.6% | 15.0k | n/a |
| Defence | 1.0% | 3.2k | 0.96 |
| Crit / evasion / HP-MP | 0.3% / 0.1% / ~0% | HP-MP 2.1k | too few to measure |

- **Thin markets:** HP/MP sells about 22 units/day across 7 scrolls, evasion about 20 and crit about 8. Attack and main stat each sell about 1,500 a day, and accuracy about 1,050.
- **Earnings per store slot (a ranking; the absolute numbers are about 2× too high):**
  - 31 scrolls earn at least 5k mesos per slot-day: 17 attack, 9 main stat, 3 pet, plus Hat Accuracy Intermediate (20k) and Shoes Speed Greater.
  - The best defence scroll earns 1.8k.
  - Claw Attack Intermediate and the four Earring main-stat Intermediates lead.
- **What we bought:** of 40 scroll buys, 18 were defence (median 1,999 mesos), 11 accuracy, 6 attack, 2 main stat, 2 pet and 1 speed/jump.
  - The older slot filter passes any scroll with fair of at least 200 at 25% off.
  - The current rule uses one sale speed for every scroll and only requires 10 sales ever; 24 of the 62 slow scrolls pass that.
  - So a slow, cheap scroll looks as good as a fast, valuable one.

**Suggested rule (your call, since it changes the settled strategy):**

| Part | Rule | Basis |
|---|---|---|
| 1. Group | Attack (including magic attack), main stat (STR/DEX/INT/LUK) and pet, plus Hat Accuracy Intermediate by name | These groups are 92.6% of the mesos demand at our price. Hat Accuracy Intermediate is the only accuracy scroll above 5k per slot-day (367 sales/day). |
| 2. Activity | At least 3 units/day sold at or above our store price over the last 48 h, counting all kinds of sale. This replaces "10 sales ever". | Demand holds from day to day: Spearman 0.91, and all 58 scrolls at 3 or more per day stayed there. It screens out about 7 traded but slow scrolls (Greater weapon, Cape STR, Pet Speed) and illiquid ones such as Gloves Attack Intermediate (4 sales in 4.5 days at about 844k). The feed would need one more number per scroll. |
| 3. Optional | Fair at least about 5k | Fair runs 10–19% high below 10k, and the margin per unit is a few hundred mesos. |

A demand gate in place of the group list is not supported: its test was decided by scrolls nobody lists. Used on top of the list, it is.

**Drop:**
- all defence: Hat, Topwear, Bottomwear, Overall and Shield DEF, plus Cape Weapon and Magic Def;
- HP/MP, evasion and crit;
- Shoes speed/jump;
- accuracy except Hat Accuracy Intermediate.

Chaos scrolls and most Lesser scrolls need no decision: 99 of the 117 scroll kinds without a sale were never listed.

**What dropping them costs:**
- **Market:** defence, HP/MP, evasion and crit are about 1% of scroll mesos demand at our price. Speed/jump adds 1.3%, and the rest of accuracy up to 5.2%. Hat Accuracy Intermediate, which we keep, is the biggest accuracy scroll.
- **Our own buys, rough arithmetic:** at the 0.75 × fair cap and our price of about 0.928 × fair, a unit nets about 0.15 × fair after the fee.
  - A 2–3k defence scroll nets about 400–700 mesos, so all 18 defence buys were worth about 8–13k together, and only if they sold at our price. Defence sells at half the others' speed, and its fair sits about 16% above its market.
  - One Claw Attack Intermediate (about 210k) at the same discount nets about 31k.
- **Slots:** among scrolls earning 5k or more per slot-day, the rule gives up only Shoes Speed Greater.

**How this fits with value holding:**
- In this window every scroll group rose and none behaved like equipment. Equipment and Etc were flat; an earlier -15% reading was an artifact of coverage growing from 8 to 18 channels.
- When a seller relisted a scroll after it sold, the new price was +35–49% higher (about 90% of relists went up). For equipment and Use items it was 0%.

| Group | Sales seen happening, day over day | New listings | Relist after a sale |
|---|---|---|---|
| Attack | +43%, +31% | +33%, +21% | +42% |
| Main stat | +25%, +25% | +25%, +16% | +37.5% |
| Accuracy | +26%, +45% | +33%, +26% | +50% |
| Defence | +50%, +46% (few sales) | +20%, +20% | +50% |
| Pet | +26%, +18% | +13%, +8% | +21% |
| Speed/jump | mixed | 0%, 0% | +29% |

- **Why drop the minor stats:** defence rose too, so the reason is size, fair running high on them, slow sales and low earnings per slot, not that they lose value.
- **Your "most desired stat" idea is not proven or disproven.** Within non-weapon slots, rank correlation +0.21 [-0.15, +0.51] on asks and -0.11 on sales. The mechanism is plausible: a scroll is used up whether it passes or fails, and the data fits it against equipment. But one 2.4-day rally can't separate the stats.
- **Pet goes against the idea:**
  - It is the slowest riser on every measure: against other scrolls, -11 points/day on asks [-19, -1] and -30 on sales [-49, -11].
  - Its index has been flat since the morning of 10-11.
  - Its listed supply grew fastest, +52% a day.
  - It also sells fastest at our price, so trade it but sell it quickly; don't hold it.
- **Tier:** Intermediate is 81% of turnover and rose fastest (+36–42% a day); Lesser rose about 13–25% a day. If we hold anything, hold Intermediate attack and main stat.
- **Holding in general:** 30% a day can't last; compounded over 30 days it is about 2,600×.
  - New gear tiers will come slowly. Fan sources say Orbis, El Nath and 3rd job are not in the initial Grand Launch build, and the level cap is 100.
  - I'd hold at most what the store sells in a day or two. The top scrolls sell about 5–8 units a day per listing at our price.
  - The rule buys the whole offer of a scroll. That's fine with this list, but worth watching.

## C. NX: keep

| Measure | NX |
|---|---|
| Sales seen happening | +44%/day [+40, +48], 81 items, 99% rising; every NX type rose (rings slowest, about +30%/day) |
| Asks | +43 to +45%/day, 100% of items rising |
| Relist after a sale | +36 to +67% (equipment and Use 0%) |
| Fair | Roughly unbiased: +1.3% to -6.0% against all sales |
| At our price | Within a day: 48–76% by direct count, about 89% at a steady rate; 60–70% of the speed of a 0.7–0.8 × fair listing (comparing the same item) |

**The warnings:**
- **Slowing:**
  - Sales seen happening rose +49% then +28% day over day.
  - Ask growth fell by 21 points [-26, -15].
  - New-listing prices rose +67%, then only +12% (10-12 was a partial day).
- **Supply:**
  - Units listed per crawl grew +33% a day, against about 21–22% for scrolls and equipment.
  - Units sold fell about 8% relative to control items from 10-10 to 10-11.
  - Stock on the market is about half a day of sales.
- **Grand Launch on Oct 21** may bring new players who sell NX for mesos.

NX supply can't be farmed and fair works best on it, so keep it. But sell it quickly rather than holding: its rise is slowing fastest and its supply is outgrowing everything else. If new-listing prices go flat or negative for a day, stop holding more than a day's sales.

## D. What's still uncertain, and what to measure next

**Uncertain:**
- **One rally.** Every scroll and NX item rose together. We have never seen a flat or falling market, so we don't know how the trend term behaves then or which groups hold value in a fall.
- **Coverage changed during the snapshot.** Channels went from 8 to 18 on 10-09/10-10, and the gap between visits to a room grew from 1.9 h to 3.2 h by 10-12.
- **Sale timing and sale counts are incomplete.** The 30% of scroll sales found already sold on a first visit have no sale time. Sell-through figures are lower bounds.
- **Small groups.** Pet has 5–6 items, accuracy 5, speed/jump 3, HP/MP 4–7, evasion and crit 1 each.
- **Our own trades are mixed into the market data** (about 2% of 10-12 scroll sales).
- **The game itself.** It matches MapleStory Classic Founder's Access: it opened Oct 6, Grand Launch is Oct 21, and the level cap is 100. A fan site says progress carries over to Grand Launch; Nexon hasn't confirmed it.

**Measure next:**
1. **Our store's own sales:** for each listing, price ÷ fair when listed and hours to sale, per scroll. This is the real answer to both questions; the snapshot has only 49 minutes and 5 units of it.
2. **The daily check from A.7:** watched sales ÷ fair, per group, with each sale counted equally.
3. **Daily price rise per group,** using the relist-after-sale test and day-over-day prices of the same item on fixed channels and rooms, especially across Oct 21.
4. **Pet and NX supply:** units listed per complete crawl against units sold per day.
5. **Per-scroll demand at our price over the last 48 h,** logged daily, so the "3 a day" line can be tuned on more than one day.
6. **After Oct 21,** rerun these scripts on a fresh snapshot.

Scripts (new and read-only; no existing file was changed and nothing was committed), all in `C:\Users\richa\MapleMarket\research\scrolls\`:
- wf_fairbias.py
- wf_semantics.py
- wf_fairwalk.py
- wf_sellprob.py
- wf_appreciation.py
- wf_depth.py
- wf_scrollecon.py
- wf_reviewecon.py
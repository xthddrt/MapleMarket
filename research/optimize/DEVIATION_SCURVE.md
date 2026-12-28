# The Deviation tab's S-curve

**Removed on 2026-12-14** (OWNER_DECISIONS 219): no S-curve, no curve boxes and no Refit button any more. What follows is the
record of how it was.

The owner, 2026-11-19: "this is a very good fit. please add this into the maplemarket repo as the fourth filter for
deviations. get it running and usable. and save the logics and steps of what to do with data to get it refit so i
can refit when i have more data." Then: "for deviations tab i want you to retire the 3 other filter. just keep the
fourth one. and have it active. and have a button i can click for it to refit all those parameters."

## What it is

On the Deviation tab (`review/deviation.html`, **Buy rule: deeper for cheaper items**, the tab's only rule since the
margin rule, the σ trigger and the × fair trigger were retired from it), an offer is a buy when its price is at or under
the bid. Since 2026-11-27, with a floor, top, half-way fair and steepness for each kind (before, one ceiling for both kinds
stood in place of the top and the cap):

    bid ÷ fair = the lower of the cap 0.80 and floor + (top − floor) ÷ (1 + (half-way ÷ fair)^steepness)

| | floor | top | half-way fair | steepness |
|---|---|---|---|---|
| stackable (stat scrolls) | 0.28 | 0.81 | 10,900 | 1.62 |
| non-stackable (NX pieces, stars, bullets) | 0.74 | 0.88 | 587,300 | 2.44 |

**2026-11-27, latest: the cheapest 2% fitted under a 0.80 cap** (owner: "assume that i will never buy an item unless price/fair
is 0.8 or less", then "i like the fit of C: fit with the cap in the fit. at 2%"; OWNER_DECISIONS 62;
`research/optimize/scurve_cap_fit.py`). All four numbers fitted per kind for the capped curve, on every lot of the kind (the
Refit does the same: `fit_bid_scurve.fit_capped`). Three ways compared at 2% and 2.5%: (A) fit freely then cap; (B) drop the
lots over 0.8 then fit, which collapses to bids of 0.01-0.15 (the cheapest 2% of what's left are the deepest bargains: 3
stackable buys in 15.7 days); (C) fit under the cap, the one that fits the rule we run, best on later days for
non-stackables (pinball 83.3 against 88.8 for the curve before). Bid ÷ fair: stackable 0.53 at 10k, 0.75 at 40k, 0.80 from
100k (much as before); non-stackable 0.74 flat to 300k, 0.80 from 500k (was 0.50-0.58 from 40k to 100k). Replay: stackable
532 buys, +14.10M; non-stackable 351, +12.70M (was 135, +9.20M), the same 0.44M lost. The earlier fits below are kept for
the record. Also tried and not taken: floors 0.30 / 0.60 / 0.55 set by hand (steps), and the fully free fit with no cap
(tops of 0.9+, 2-4x the mesos at under half the return).

The 2% fit with the floors and ceiling set (live 07:51-10:3x on 2026-11-27): stackable 0.20 / 0.80 / 9,700 / 1.91,
non-stackable 0.50 / 0.80 / 126,800 / 3.96.

**2026-11-27, later: the cheapest 2%** (owner: "keep same floor and ceiling but instead of the 1.5% fit we will run the 2%
fit"; OWNER_DECISIONS 61): bid ÷ fair stackable 0.51 at 10k, 0.74 at 30k, 0.79 at 100k; non-stackable 0.50 to 30k, 0.58
at 100k, 0.79 at 300k, 0.80 from 1m. The replay's 2% rows below. Tried and not taken the same day: floors 0.30 / 0.60
and a non-stackable 0.55 (the free 1.5% and 2% fits on a 0.55 or 0.60 floor turn into a step at ~200k fair, steepness 14-29,
because the cheapest non-stackables of 100k-200k sell at 0.53-0.60 of fair and the pinball loss is nearly flat between a
step and a smooth curve: steepness 2.5 on 0.55 is 0.1% worse).

**2026-11-27: the cheapest 1.5% of the mesos** (owner: "1.5% both", after "i feel like we have more mesos than inventory
and im not sure if we are too selective"; OWNER_DECISIONS 59; `research/optimize/scurve_share_compare.py`; live from
06:5x to 07:4x: stackable 12,600 / 1.50, non-stackable 147,000 / 2.37). On the data
of 2026-11-11 to 11-27 the 1% refit was the live curve unchanged; 1.5% and 2% were fitted the same way. Replayed over 15.7
days (each offer under the bid bought, judged by the item's next 5 sales at 0.98):

| | buys a day | spend a day | gain | losing buys (mesos) |
|---|---|---|---|---|
| stackable 1% / **1.5%** / 2% | 10.5 / **24.6** / 40.7 | 0.74M / **1.32M** / 1.96M | +9.42M / **+12.16M** / +14.22M | 3 (0.02M) / **7 (0.03M)** / 21 (0.08M) |
| non-stackable 1% / **1.5%** / 2% | 4.1 / **8.3** / 10.2 | 0.61M / **1.79M** / 2.11M | +5.58M / **+8.35M** / +9.20M | 4 (0.02M) / **14 (0.28M)** / 18 (0.44M) |

Bid ÷ fair now: stackable 0.45 at 10k, 0.67 at 30k, 0.77 at 100k, 0.79 at 300k; non-stackable 0.50 to 30k, 0.59 at 100k,
0.75 at 300k, 0.80 from 1m. The tables below are the 1% fit's.

The 1% fit (refit of 2026-11-26 on the data of 2026-11-11 to 11-26: stackable 21,000 / 0.96, non-stackable 318,700 / 1.35,
live in `buy_rule.py` until 2026-11-27; owner: "yes implement
these. make these live new buy rules and update the website with its numbers".) The owner's changes from 11-19: the
ceiling 0.80 (was 0.75), the stackable floor 0.20 (was 0.25), and each kind fitted only right of its divot: stackable
fair 2,500 and over, non-stackable 100,000 and over ("cut it off at the bottom of the divot so all left of it is just not
used as fitting data"; `--min-fair-stackable`, `--min-fair-nonstackable`, the defaults until 2026-11-27). The points left of the
cutoff are still drawn and the curve still buys there: non-stackables under 100k sit near the 0.50 floor, well under
their 1% points (about 0.75 from 10k to 50k), so it buys few of them (0.3% of the 31k-100k band's mesos). It buys 0.93%
of the stackables' mesos and 0.85% of the non-stackables'. Bid ÷ fair at some fair prices:

| fair | 1k | 3k | 10k | 30k | 100k | 300k | 1m | 3m |
|---|---|---|---|---|---|---|---|---|
| stackable | 0.23 | 0.28 | 0.40 | 0.55 | 0.69 | 0.76 | 0.79 | 0.79 |
| non-stackable | 0.50 | 0.50 | 0.50 | 0.51 | 0.55 | 0.64 | 0.75 | 0.79 |

(The fit of 2026-11-19, live until 11-26: ceiling 0.75; stackable 0.25, 20,000, 0.93; non-stackable 0.50, 78,800, 0.67.)

The tab always applies it: its seven boxes open with the website's fitted numbers (`/api/deviation/curve`, else the
fit above, built into the page), the **S-curve bid** and **S-curve buys** columns show each offer's bid and whether it is a
buy, and the summary sets what it buys against the live buyer's (**Live limit**, **Live buys**: `buy_rule.py`, unchanged:
making the S-curve live is a separate decision). Any box can be changed to try it; **Back to the fitted numbers** undoes
that; **Refit from the latest data** fits again (below).

## Why it is shaped like this (the owner's decisions, 2026-11-19)

1. **What it targets**: the cheapest 1% of what trades, by fair price (2% since 2026-11-27, `SHARE`). "Assuming we could have bid on everything that
   was a quote or a sale", the bid that would have bought the cheapest 1%, so buying is spread evenly over the fair
   range instead of piling up where prices swing most.
2. **The data**: every sale plus "the bottom fourth of all quotes below fair" (each item's offers under its fair, the
   cheapest quarter by units), each against the fair price known just before it.
3. **Weighed by mesos**: "the quantity of an offer or sale matters" and "higher fair price quotes and sales [should]
   hinge fit more": each lot weighs its units × fair. And not only the points: "the entire curve is to optimize
   mesoweighed 1% curve minimal deviation" — the curve's two numbers per kind are a 1% quantile fit over every lot,
   weighed by mesos (below).
4. **Only the items we trade**: stat scrolls, NX that stays tradable after a trade ("nx isn't just all its nx"),
   stars and bullets; time-limited NX types included ("we can include it in our data set even though we don't trade it
   yet"). Not: NX read as untradable after a trade (`nx_trade_reads`, as the tab), regular equipment (priced per copy
   by the equipment model), time-limited copies of permanent items (another product than the fair is for). An item
   counts once it has 10 known sales (`buy_rule.MIN_SALES`), as on the tab.
5. **Stackable and non-stackable apart**, by the game's own stack limit ("just directly check game files"); stars and
   bullets non-stackable (one set a slot).
6. **One smooth S per kind, rising with fair**: cheap items need a deeper discount (a slot holds a unit for about as
   long whatever it is worth); not kinked or piecewise ("thats not intuitive nor simple").
7. **The bounds**: "ceiling is same for everyone at 0.75x. and floor is different for stackable vs nonstackable ...
   the floor should be atleast as low as the lowest point on that graph". The lowest 1% points were 0.25 (stackable,
   at ~7k fair) and 0.52 (non-stackable, at ~400k): floors 0.25 and 0.50.

What the data showed on the way (for the next refit): the stackable 1% points are not one S (0.44-0.48 under 2k, a
trough of 0.25-0.35 at 2k-13k, 0.67 at 25k-35k, 0.50-0.56 at 40k-250k, 0.75-0.83 from 300k); cheap NX pieces sit at
0.72-0.77 of fair because sellers rarely go under ~30k mesos (a price floor, not a lack of bargains). A curve fitted to
the points instead of the lots pulled toward the dense, narrow points over 300k; the mesos-weighted quantile fit is the
owner's chosen one. Its buying by fair range (share of each range's mesos, target 1%): stackable 1.6% at 3k-10k (1% of
its mesos), 0.7% at 10k-32k, 1.2-1.3% at 32k-316k, 0.75-0.8% from 316k (the ceiling under the points); non-stackable
0.1-0.4% under 32k, 0.7% at 32k-100k, 1.3% at 100k-316k, 0.7-0.9% from 316k. In all 0.93% (stackable) and 0.95%.

## How it is fitted (`research/optimize/fit_bid_scurve.py`)

1. **Load** the research snapshot (`mm_paths.DB`, normally `central/research.db`) through the fair-price harness: every
   sale and every offer (a listing at one price, first seen) of the items above, each with the Fair tab's fair just
   before it (`fair_simple`), once the item had 10 known sales.
2. **Keep** every sale, and per item the cheapest quarter (by units) of its offers below fair.
3. **Weigh** each lot by units × fair.
4. **Split** stackable / non-stackable (`game_items.stack_limit` > 1; item ids 207xxxx / 233xxxx not).
5. **Fit** (until 2026-11-27; since then all four numbers under the cap, at 2%: `fit_capped`), per kind, with its floor
   and the ceiling fixed: the half-way fair and steepness that minimize the
   mesos-weighted pinball loss at 1% (Nelder-Mead from 28 starts). This is a 1% quantile regression: the curve under
   which, as well as one S can, 1% of each fair range's mesos lies.
6. **Check**: the 1% points (every 0.05 decade of log fair, a Gaussian window widened only where thin, 16-84% range
   by resampling items) and what the curve buys around each and by range. The script warns ("!") if a kind's floor is
   over its lowest point — the owner's rule says lower the floor then.
7. **Print** the line for the page: `const CURVE = {hi: ..., S: {lo, mid, g}, N: {lo, mid, g}};`

## How to refit with more data

On the Linux PC (or any PC with the SSH key for `deploy/fetch_central.py`):

1. `cd ~/MapleMarket && git pull`
2. Once: the research Python (pinned, `research/requirements.txt`, plus matplotlib for the chart):
   `python3 -m venv .venv-research && .venv-research/bin/pip install -r research/requirements.txt matplotlib`
   (on Windows: `.venv-research\Scripts\python`).
3. Refit on the server's data now (about 10 minutes: fetch, freeze, the asks, the fit):

       .venv-research/bin/python research/optimize/fit_bid_scurve.py --fresh --chart central/bid_scurve.png --out central/bid_scurve.json

   `--fresh` runs `deploy/fetch_central.py` (→ `central/central.db`), `research/optimize/refresh_scalp.py --freeze-only
   --source-db central/central.db` (→ `central/research.db`) and `research/deepdive/quotes/quote_book.py --pkl-only --incremental` (only what's new since the last build);
   the fair events cache rebuilds by itself. Without `--fresh` it fits the snapshot already there.
   Another cap: `--ceiling` (0.80 the default); `--floor-stackable` and `--floor-nonstackable` only start the fit since
   2026-11-27.
4. Look: the chart (`central/` is not in git), the "!" floor warnings, the buying by range.
5. Apply: replace the line starting `const CURVE` in `review/deviation.html` with the one the script printed (and the
   numbers in this file's table), commit, push.
6. Put it on the website: `python deploy/push_server.py --host maplestory-market.com` (copies the server's files,
   including `review/deviation.html`, and restarts the service; it ships whatever else is on main too).

## The Refit button

**Refit from the latest data** on the tab does steps 3 and 5 by itself, with the ceiling and floors in the boxes:

1. The page sends the request (and the boxes' ceiling and floors) to the website (`POST /api/deviation/refit`,
   `review_server.ask_refit`), which records it in `/srv/market/data/deviation_curve/refit.json` ("requested"). A
   second click while one waits or runs changes nothing.
2. The refit PC's watcher (`research/optimize/refit_watch.py`) sees it within a minute over SSH, marks it "running",
   runs `fit_bid_scurve.py --fresh` (about 10 minutes; one at a time, never beside a tab refresh: it holds
   `refresh_scalp.py`'s lock), uploads the result as `deviation_curve/curve.json` and marks it "done" (or "failed",
   with the reason). The chart goes to `central/bid_scurve.png` on that PC.
3. The page, watching the state, puts the new numbers in its boxes. They are the website's from then on (anyone opening
   the tab gets them). The website's server can't run the fit itself (2 GB, no swap, no research code).

The watcher must be running on a PC with the server's SSH key and the research Python (on the Linux PC since
2026-11-19):

    cd ~/MapleMarket && setsid nohup .venv-research/bin/python research/optimize/refit_watch.py > logs/refit_watch.out 2>&1 < /dev/null &

(`--once` looks once; `--now` refits without a request; `--local-dir DIR` reads and writes a folder instead of the server,
to test with a local `review_server.py`.) If it isn't running, the page says the request is waiting. Its log:
`research/optimize/refit_watch.log`. It does not start again by itself after the PC restarts.

Notes: the snapshot's caches are pickles of the pandas that built them; a run with another pandas fails reading them
(`NotImplementedError ... StringDtype`): use `.venv-research`, or another `MM_WORK` folder (they rebuild). The fit uses
all the data the server keeps (2026-11-09 onward on 2026-11-19); more days mean steadier points, most of all for the
dearest items (only a few kinds over 1m).

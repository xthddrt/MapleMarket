"""The buy filter as a function of the trading mesos (owner, 2026-10-12): instead of one fixed buy limit and slot filter,
the rule that makes the most profit per day for the mesos we have, with one store's slots, stat-scroll stacking vs NX
pieces, our store's location and the real sale speeds, all measured from the data.

THE RULE (per offer; margin m = 0.97 x LOC x fair - price: what a unit really nets when our store sells it):
    a piece (doesn't stack, e.g. an NX hat):  buy iff  m >= (MU + NU x price) x (D + h_piece)
    a stackable item (stat scroll), our stack of it s0 (store + inventory + bought, not yet sold):
        buy the u units (u <= the offer, s0 + u <= S_MAX) that maximize
            u x m - MU x (H(s0 + u) - H(s0) + D if s0 = 0) - NU x u x price x (D + H(s0 + u)),  when > 0
    and never above CAP x fair (a cushion for fair's own error).
  MU = what an hour of one store slot is worth (mesos per slot-hour), NU = what an hour of one mesos is worth (per
  mesos-hour): the shadow prices of the store's two limits, slots and mesos. Both depend on the trading mesos M (cash +
  stock at cost): MU(M) = MU_HI x M / (M + M_HALF), NU(M) = NU_REF x (1,000,000 / M)^ALPHA (constants fitted below).
  Plenty of mesos: NU ~ 0, only the slots limit (a per-lot profit filter). Little mesos: NU large (a high ROI floor).
  h_piece = hours a piece takes to sell; H(s) = 24 s / R(s), the effective hours a stack of s holds its slot (R(s) =
  units per day a stack of s sells, measured). (H(s) is not the stack's exact sell-out time under the simulation's
  purchase process, which is up to 1.6x longer at s = 9; using the exact one was tested: no gain in profit.)

MEASURED (build): every reading of every listing of the traded items (stat scrolls, NX) and what happened by the next
look, counting only looks in the SAME shop session (a reopened shop shows a sold row as gone, recorded 'withdrawn': it
hides ~half the sales; review 2026-10-12), gaps under 12 h: sold (exposure half the gap), partial (units = qty - next
qty), still listed. Rates at ask = fair from a Poisson fit of purchases (and units) on log(ask / fair), asks 0.85-1.15.
Our store sells at LOC x fair (owner, 2026-10-12: fair - 6%, from the traded items' location premium; was 10%) and is
assumed to sell as fast there as a listing at fair does in an average spot.

FITTED (fit): an event simulation of our store over the real deal flow (each listing's first reading at <= 0.80 x fair,
in time order, still there with P_AVAIL): it buys by a rule within its slots (stacks up to S_MAX) and mesos, sells at
the measured rates (random, common random numbers across rules), at LOC x fair at the sale time deflated by a market
index (prices rose ~20% per 12 h in the snapshot: market drift isn't trading profit). Trading mesos held at M (each
sale returns its cost; profit set aside). Scored from a store already trading (warm start). For each M, the (MU, NU)
with the most profit per day on one set of seeds, scored on fresh seeds; MU(M), NU(M) fitted as smooth curves;
cross-validated on two time segments; compared with the production rule and the owner's tier table.

    MM_WORK=<frozen snapshot> .venv-research/Scripts/python research/optimize/mesos_filter.py build
    .venv-research/Scripts/python research/optimize/mesos_filter.py params [out.json]    (the feed's parameters: the
        sale rates measured on the current snapshot, slowed by SLOW_CENTRAL, with THETA; refresh_scalp.py --feed writes
        central/mesos_filter_params.json about hourly; research/optimize/mesos_filter_params.json is the committed fallback)
"""
import heapq
import json
import math
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(HERE)
for p_ in (R, os.path.join(R, "fairprice"), os.path.join(R, "fairprice", "harness"), os.path.join(R, "deepdive", "quotes"), HERE):
    if p_ not in sys.path:
        sys.path.insert(0, p_)
import mm_paths  # noqa: E402

OUT = mm_paths.work_dir(os.path.join(HERE, "mesos_filter_out"), "mesos_filter")
STACK_BUCKETS = [(1, 1), (2, 2), (3, 4), (5, 9)]       # stack sizes measured (bigger stacks: almost none near fair)
NEAR_FAIR = (0.85, 1.15)
MAX_GAP_H = 12.0

P = dict(
    slots=18,          # one store
    loc=1.0,           # our store sells at LOC x fair (owner, 2026-11-16: 1.0, at fair, no discount; 2026-10-17: 0.92,
    #                    the room factor ~0.97 x the 5% list
    #                    discount; was 0.94: fair - 6% on 2026-10-12, before the room table and the list discount)
    fee=0.03,
    D=1.0,             # hours from the buy to the unit being listed
    s_max=9,           # units of one stackable item held (one slot); sale speed measured up to 9
    cap=0.75,          # never buy above CAP x fair (the current MIN_EDGE)
    p_avail=0.88,      # an ordered offer still there when the money account arrives (live: 23 of 26)
    window_k=0.80,     # deals: each listing's first reading at <= this x fair
    reinvest=False,    # False: trading mesos held at M (a sale returns its cost; profit set aside)
    deflate=True,      # sale value deflated by the market index (drift isn't trading profit)
    min_sales=10,      # the production rule's minimum known sales
)


# ------------------------------------------------------------------ build: deals, readings, fair grid, market index
def build():
    import quote_book
    import fair_simple as FS
    import strategy as ST
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    t_end = mm_paths.last_scan_jd()
    m = FS.FairModel.from_db(t_fit=t_end)
    ev = pd.read_pickle(quote_book.quote_events_path())
    ev = ev[(ev.liftable == 1) & ev.item_id.notna()].copy()
    ev["key"] = ev.item_id.astype(int).astype(str)
    ev = ev[ev.key.isin(m.groups)].sort_values(["lineage_id", "t"], kind="mergesort")
    ev["stackable"] = ev.key.isin(ST.stackable(set(ev.key)))
    ev["grp"] = ev.key.map(m.groups)
    fair = pd.Series(np.nan, index=ev.index)
    for key, g in ev.groupby("key"):
        f, _ = m.predict(key, g.t.values)
        fair.loc[g.index] = 10 ** np.asarray(f)
    ev["fair"] = fair
    ev["r"] = ev.price_each / ev.fair
    ev = ev[ev.r.notna()]
    print(f"readings of traded items: {len(ev):,} ({ev.lineage_id.nunique():,} listings), {time.time() - t0:.0f} s", flush=True)

    # ---- readings for the sale rates: same shop session only, gap < 12 h
    rd = ev[(ev.next_same_session == 1) & ev.next_t.notna()].copy()
    gap = (rd.next_t - rd.t) * 24
    rd = rd[(gap > 0) & (gap < MAX_GAP_H)]
    gap = (rd.next_t - rd.t) * 24
    rd["hours"] = np.where(rd.outcome == "sold", gap / 2, gap)
    rd["units_sold"] = np.where(rd.outcome == "sold", rd.qty_items,
                                np.where(rd.outcome == "partial", (rd.qty_items - rd.next_qty_items).clip(lower=0), 0))
    rd["purchase"] = rd.units_sold > 0
    rd = rd[["key", "grp", "stackable", "lineage_id", "t", "r", "qty_items", "hours", "units_sold", "purchase", "outcome"]]
    rd.to_pickle(os.path.join(OUT, "readings.pkl"))

    # ---- deals: each listing's first reading at <= window_k x fair (one per lineage)
    deals = ev[ev.r <= P["window_k"]].groupby("lineage_id").head(1)
    deals = deals[["key", "item_name", "grp", "stackable", "t", "price_each", "qty_items", "fair", "r", "channel",
                   "room"]].sort_values("t").reset_index(drop=True)
    n_known = np.zeros(len(deals), int)                 # sales of the item known before the deal (all, fat fingers too)
    for key, g in deals.groupby("key"):
        tk = np.sort(m.events.sales_arrays(key)["t_known"].astype(float))
        n_known[g.index.values] = np.searchsorted(tk, g.t.values, side="left")
    deals["n_sales"] = n_known
    deals.to_pickle(os.path.join(OUT, "deals.pkl"))

    # ---- fair and sigma of each dealt item on a 30-minute grid; the market index (fixed basket: the dealt items)
    grid = np.arange(np.floor(ev.t.min() * 48) / 48, t_end + 1 / 48, 1 / 48)
    fg, sg = {}, {}
    for key in deals.key.unique():
        f, s = m.predict(key, grid)
        fg[key], sg[key] = np.asarray(f, float), np.asarray(s, float)
    def index_of(keys):
        L = np.vstack([fg[k] - fg[k][-1] for k in keys])     # log10 fair relative to its value at the end
        with np.errstate(all="ignore"):
            ix = np.nanmean(L, axis=0)
        first = int(np.argmax(np.isfinite(ix)))
        ix[:first] = ix[first]                               # (before any item has a fair: the earliest value)
        return pd.Series(ix).ffill().values
    grp_of = deals.groupby("key").grp.first().to_dict()
    idx = index_of(list(fg))
    # per group (review 2026-10-12: one index over all items removed ~5% per 4 h where the scrolls we buy rose ~0.5%)
    idx_grp = {g: index_of([k for k in fg if grp_of[k] == g]) for g in set(grp_of.values())}
    pd.to_pickle({"grid": grid, "fair": fg, "sigma": sg, "index": idx, "index_grp": idx_grp, "grp_of": grp_of,
                  "t_end": t_end, "t_start": float(ev.t.min()), "sigma_group": m.fit_info["sigma_group"]},
                 os.path.join(OUT, "fair_grid.pkl"))
    print(f"deals: {len(deals):,} ({deals.stackable.sum():,} stackable, {(~deals.stackable).sum():,} pieces); market index "
          f"x{10 ** (idx[-1] - idx[np.searchsorted(grid, t_end - 1)]):.2f} over the last day; {time.time() - t0:.0f} s", flush=True)
    return rd, deals


def _pfit(x, y, h):
    """Poisson rate = exp(a + b x) per hour, exposure h: (a, b) by Newton steps."""
    a, b = math.log(max(y.sum(), 0.5) / h.sum()), 0.0
    X = np.column_stack([np.ones_like(x), x])
    for _ in range(50):
        mu = h * np.exp(a + b * x)
        g = X.T @ (y - mu)
        Hm = (X * mu[:, None]).T @ X + 1e-9 * np.eye(2)
        step = np.linalg.solve(Hm, g)
        a, b = a + step[0], b + step[1]
        if np.abs(step).max() < 1e-8:
            break
    return a, b


def rates(rd, n_boot=200, seed=1):
    """Sale rates at ask = fair (Poisson fit on log r within 0.85-1.15), bootstrap 90% intervals over listings."""
    near = rd[(rd.r >= NEAR_FAIR[0]) & (rd.r <= NEAR_FAIR[1])].copy()
    near["x"] = np.log(near.r)

    def est(d):
        out = {}
        pc = d[~d.stackable]
        a, b = _pfit(pc.x.values, pc.purchase.values.astype(float), pc.hours.values)
        out["piece_rate"], out["piece_slope"] = math.exp(a), b
        st = d[d.stackable]
        for lo, hi in STACK_BUCKETS:
            q = st[(st.qty_items >= lo) & (st.qty_items <= hi)]
            a, _ = _pfit(q.x.values, q.purchase.values.astype(float), q.hours.values)
            au, _ = _pfit(q.x.values, q.units_sold.values.astype(float), q.hours.values)
            out[f"st_rate_{lo}"], out[f"st_udays_{lo}"] = math.exp(a), 24 * math.exp(au)
            out[f"st_size_{lo}"] = float(np.average(q.qty_items, weights=q.hours))
        return out

    base = est(near)
    rng = np.random.default_rng(seed)
    groups = {k: g.index.values for k, g in near.groupby("lineage_id")}
    lids = np.array(list(groups))
    boots = [est(near.loc[np.concatenate([groups[x] for x in rng.choice(lids, len(lids))])]) for _ in range(n_boot)]
    B = pd.DataFrame(boots)
    ci = {k: (float(B[k].quantile(0.05)), float(B[k].quantile(0.95))) for k in B} if n_boot else {}
    w = np.array([near[(near.stackable) & (near.qty_items >= lo) & (near.qty_items <= hi)].hours.sum() for lo, hi in STACK_BUCKETS])

    def rfit(o):
        s = np.array([o[f"st_size_{lo}"] for lo, _ in STACK_BUCKETS])
        u = np.array([o[f"st_udays_{lo}"] for lo, _ in STACK_BUCKETS])
        g, a = np.polyfit(np.log(s), np.log(u), 1, w=np.sqrt(w))
        return float(np.exp(a)), float(g)

    R1, gm = rfit(base)
    fit = {"R1": R1, "gamma": gm, "R1_ci": None, "gamma_ci": None}
    if n_boot:
        rb = np.array([rfit(b) for b in boots])
        fit.update(R1_ci=tuple(np.quantile(rb[:, 0], [0.05, 0.95]).tolist()),
                   gamma_ci=tuple(np.quantile(rb[:, 1], [0.05, 0.95]).tolist()))
    n = {"readings_near_fair": int(len(near)), "listings": int(len(lids)), "piece_readings": int((~near.stackable).sum()),
         "stack_bucket_readings": {f"{lo}-{hi}": int(((near.stackable) & (near.qty_items >= lo) & (near.qty_items <= hi)).sum())
                                   for lo, hi in STACK_BUCKETS}}
    return {"base": base, "ci": ci, "fit": fit, "n": n}


def store_physics(rt):
    """h_piece, R(s) (units/day a stack of s sells; flat beyond 9), H(s) = 24 s / R(s), the stack purchase rate."""
    b = rt["base"]
    h_piece = 1.0 / b["piece_rate"]
    R1, g = rt["fit"]["R1"], rt["fit"]["gamma"]

    def R_(s):
        return R1 * np.minimum(np.asarray(s, float), 9.0) ** g

    def H(s):
        s = np.asarray(s, float)
        return np.where(s > 0, 24.0 * s / R_(np.maximum(s, 1)), 0.0)

    w = list(rt["n"]["stack_bucket_readings"].values())
    st_rate = float(np.average([b[f"st_rate_{lo}"] for lo, _ in STACK_BUCKETS], weights=w))
    return h_piece, R_, H, st_rate


# ------------------------------------------------------------------ the store simulation
class World:
    """The data a simulation runs on: deals, fair over time, the market index, the store's physics."""

    def __init__(self, slow=1.0):
        """slow: sale speeds divided by this (the measured same-session rates are an upper end: review 2026-10-12)."""
        self.deals_all = pd.read_pickle(os.path.join(OUT, "deals.pkl"))
        fgd = pd.read_pickle(os.path.join(OUT, "fair_grid.pkl"))
        self.grid, self.fg, self.sg, self.idx, self.t_end = fgd["grid"], fgd["fair"], fgd["sigma"], fgd["index"], fgd["t_end"]
        self.idx_grp, self.grp_of = fgd.get("index_grp"), fgd.get("grp_of")
        self.rt = json.load(open(os.path.join(OUT, "rates.json")))
        self.h_piece, R0, H0, st0 = store_physics(self.rt)
        self.h_piece *= slow
        self.R = lambda s: R0(s) / slow
        self.H = lambda s: H0(s) * slow
        self.st_rate = st0 / slow
        self.slow = slow
        self.Hs = [float(self.H(s)) for s in range(0, 101)]
        self.kq = [0.0, 0.0] + [min(1.0, max(0.0, (float(self.R(s)) / (24 * self.st_rate) - 1) / (s - 1))) for s in range(2, 101)]
        self.window(None, None)

    def window(self, t0, t1):
        d = self.deals_all
        self.t0 = d.t.min() if t0 is None else t0
        self.t1 = self.t_end if t1 is None else t1
        self.deals = d[(d.t >= self.t0) & (d.t < self.t1)]
        return self

    def _i(self, t):
        return min(max(int(np.searchsorted(self.grid, t, side="right")) - 1, 0), len(self.grid) - 1)

    def fair_at(self, key, t):
        return 10 ** self.fg[key][self._i(t)]

    def sigma_at(self, key, t):
        return self.sg[key][self._i(t)]

    def index_at(self, t, key=None):
        if key is not None and self.idx_grp:
            return self.idx_grp[self.grp_of[key]][self._i(t)]
        return self.idx[self._i(t)]


def simulate(world, rule, M, prm=None, seed=0, segments=None, tail_days=6.0):
    """Run the store with M trading mesos from world.t0 (empty) to world.t1 (no buying after), then let what's held sell.
    segments: [(a, b)] buy-time intervals to score (default: the whole window); returns per segment profit/day (each
    unit's profit counted at its buy time), spend/day, units/day, average mesos tied and slot use, and the inflation
    gain removed by the deflator. Common random numbers: availability and piece sale times keyed by the deal, stack
    purchases by the item, so rules on the same seed see the same world."""
    prm = dict(P, **(prm or {}))
    segments = segments or [(world.t0, world.t1)]
    net = (1 - prm["fee"]) * prm["loc"]
    n_all = len(world.deals_all)
    avail = np.random.default_rng([seed, 7]).random(n_all)
    pexp = np.random.default_rng([seed, 8]).standard_exponential(n_all)
    krng = {}
    cash = [float(M)]
    tied = [0.0]
    slots = [0]
    stacks = {}                      # key -> [units, [(cost, t_buy)]]
    heap, seq = [], [0]
    nseg = len(segments)
    prof = np.zeros(nseg); infl = np.zeros(nseg); spend = np.zeros(nseg); units = np.zeros(nseg)
    tied_area = np.zeros(nseg); slot_area = np.zeros(nseg)
    last = [world.t0]
    blocked = {"cash": 0, "slot": 0, "gone": 0}
    D = prm["D"] / 24.0

    def seg_of(t):
        for i, (a, b) in enumerate(segments):
            if a <= t < b:
                return i
        return -1

    def push(t, kind, key):
        heapq.heappush(heap, (t, seq[0], kind, key))
        seq[0] += 1

    def k_rng(key):
        r = krng.get(key)
        if r is None:
            r = krng[key] = np.random.default_rng([seed, 9, int(key)])
        return r

    def advance(t):
        if t > last[0]:
            for i, (a, b) in enumerate(segments):
                lo, hi = max(a, last[0]), min(b, t)
                if hi > lo:
                    tied_area[i] += tied[0] * (hi - lo)
                    slot_area[i] += slots[0] * (hi - lo)
            last[0] = t

    def sell(key, cost, t_buy, te):
        v = net * world.fair_at(key, te)
        dfl = 10 ** (world.index_at(t_buy, key) - world.index_at(te, key)) if prm["deflate"] else 1.0
        price = v * dfl
        cash[0] += price if prm["reinvest"] else cost
        tied[0] -= cost
        i = seg_of(t_buy)
        if i >= 0:
            prof[i] += price - cost
            infl[i] += v - price

    def run_until(t):
        while heap and heap[0][0] <= t:
            te, _, kind, key = heapq.heappop(heap)
            advance(te)
            if kind == "piece":
                k_, cost, tb = key
                sell(k_, cost, tb, te)
                slots[0] -= 1
                continue
            stk = stacks.get(key)
            if not stk or stk[0] <= 0:
                continue
            s = stk[0]
            rr = k_rng(key)
            take = 1 + (int(rr.binomial(s - 1, world.kq[min(s, 100)])) if s > 1 else 0)
            for _ in range(take):
                cost, tb = stk[1].pop(0)
                sell(key, cost, tb, te)
            stk[0] -= take
            if stk[0] > 0:
                push(te + rr.exponential(1 / world.st_rate) / 24, "stack", key)
            else:
                slots[0] -= 1
                del stacks[key]

    for d in world.deals.itertuples():
        run_until(d.t)
        advance(d.t)
        if avail[d.Index] > prm["p_avail"]:
            blocked["gone"] += 1
            continue
        F = world.fair_at(d.key, d.t)
        p = float(d.price_each)
        c = cash[0]
        Mnow = c + tied[0]
        if d.stackable:
            s0 = stacks[d.key][0] if d.key in stacks else 0
            want = rule(world, d, F, p, s0, Mnow, c, prm)
            u = int(min(want, d.qty_items, math.floor(c / p)))
            if u <= 0:
                if want > 0:
                    blocked["cash"] += 1
                continue
            if s0 == 0:
                if slots[0] >= prm["slots"]:
                    blocked["slot"] += 1
                    continue
                slots[0] += 1
                stacks[d.key] = [0, []]
                push(d.t + D + k_rng(d.key).exponential(1 / world.st_rate) / 24, "stack", d.key)
            stk = stacks[d.key]
            stk[0] += u
            stk[1].extend([(p, d.t)] * u)
        else:
            if rule(world, d, F, p, 0, Mnow, c, prm) <= 0:
                continue
            if p > c:
                blocked["cash"] += 1
                continue
            if slots[0] >= prm["slots"]:
                blocked["slot"] += 1
                continue
            u = 1
            slots[0] += 1
            push(d.t + D + pexp[d.Index] * world.h_piece / 24, "piece", (d.key, p, d.t))
        cash[0] -= u * p
        tied[0] += u * p
        i = seg_of(d.t)
        if i >= 0:
            spend[i] += u * p
            units[i] += u
    run_until(world.t1)
    advance(world.t1)
    run_until(world.t1 + tail_days)
    out = []
    for i, (a, b) in enumerate(segments):
        days = b - a
        out.append({"profit_day": prof[i] / days, "inflation_day": infl[i] / days, "spend_day": spend[i] / days,
                    "units_day": units[i] / days, "avg_tied": tied_area[i] / days,
                    "slot_util": slot_area[i] / days / prm["slots"]})
    return out if len(out) > 1 else dict(out[0], blocked=blocked)


# ------------------------------------------------------------------ the rules
def rule_production(world, d, F, p, s0, M, cash, prm):
    """The rule live now (buyer.on_page + the feed): >= 10 known sales; p <= min(F x 10^-sigma, 0.75 F);
    (F - p) x slot units >= 5,000 (a stackable's slot: its stack limit, 100 for scrolls); the whole offer."""
    if d.n_sales < prm["min_sales"]:
        return 0
    sig = world.sigma_at(d.key, d.t)
    if not np.isfinite(F) or not p <= min(F * 10 ** -sig, 0.75 * F):
        return 0
    if (F - p) * (100 if d.stackable else 1) < 5000:
        return 0
    return int(d.qty_items) if d.stackable else 1


TIERS = [(0.26e6, 0.55, 2500, 3000, 350), (0.4e6, 0.60, 3700, 4500, 530), (0.5e6, 0.65, 4700, 5700, 660),
         (0.7e6, 0.70, 5600, 6800, 800)]        # the owner's table: (mesos, buy limit, NX, scroll 1st unit, extra unit)


def tier_params(M):
    xs = np.log([t[0] for t in TIERS])
    x = np.clip(np.log(max(M, 1.0)), xs[0], xs[-1])
    return [float(np.interp(x, xs, [t[i] for t in TIERS])) for i in range(1, 5)]


def rule_tiers(world, d, F, p, s0, M, cash, prm):
    k, t_nx, t_first, t_extra = tier_params(M)
    if not np.isfinite(F) or p > k * F:
        return 0
    m = (1 - prm["fee"]) * prm["loc"] * F - p
    if not d.stackable:
        return 1 if m >= t_nx else 0
    room = prm["s_max"] - s0
    if room <= 0 or m < (t_first if s0 == 0 else t_extra):
        return 0
    return min(int(d.qty_items), room) if m >= t_extra else 1


def lagrange_units(world, stackable, qty, F, p, s0, mu, nu, prm):
    """Units the shadow-price rule buys (module doc)."""
    if not np.isfinite(F) or p > prm["cap"] * F:
        return 0
    m = (1 - prm["fee"]) * prm["loc"] * F - p
    if m <= 0:
        return 0
    D = prm["D"]
    if not stackable:
        h = world.h_piece
        return 1 if m >= mu * (D + h) + nu * p * (D + h) else 0
    best_u, best_v = 0, 0.0
    H0 = world.Hs[s0] - (D if s0 == 0 else 0.0)      # (a new stack holds its slot from the buy: D + H)
    for u in range(1, min(int(qty), prm["s_max"] - s0) + 1):
        Hu = world.Hs[s0 + u]
        v = u * m - mu * (Hu - H0) - nu * u * p * (D + Hu)
        if v > best_v:
            best_u, best_v = u, v
    return best_u


def make_rule_lagrange(mu, nu):
    def rule(world, d, F, p, s0, M, cash, prm):
        return lagrange_units(world, d.stackable, d.qty_items, F, p, s0, mu, nu, prm)
    return rule


M_CAP = 3e6     # above ~2-3M one store's slots are the only limit (profit flat): M is capped there (tested range)
SLOW_CENTRAL = 1.2   # sale speeds assumed 1.2x slower than measured (the same-session rates are an upper end)
# The fitted constants (2026-10-12, refitted for our store at fair - 6%, LOC 0.94; snapshot to 10-12 00:11; central case
# SLOW_CENTRAL; family3.py): 98.1% of the per-M best fixed (MU, NU) on the profit surface. Against the constants fitted
# for LOC 0.90 (2118 / 970,592 / 0.01578 / 0.880), both selling at 0.94 x fair, fresh seeds: +3% to +6% profit per day at
# M 200k-500k, -3% to +3% at 1M and above (same days as the fit), +1% to +14% with sales 2x slower. Fitted on one time
# segment and scored on the other, they trail the owner's tier table by up to ~10% on the later segment (the LOC 0.90
# fit: up to ~4%) and beat the production rule by +11% to +130%.
THETA = dict(mu_hi=2114.0, M_half=964622.0, nu_ref=0.02950, alpha=0.609)


def mu_of(M, th):
    """Mesos per slot-hour: rises with the trading mesos to MU_HI (with little mesos, slots aren't the limit)."""
    M = min(M, M_CAP)
    return th["mu_hi"] * M / (M + th["M_half"])


def nu_of(M, th):
    """Per mesos-hour: the value of a mesos, falling as the trading mesos grow (NU_REF at 1,000,000)."""
    M = min(max(M, 1.0), M_CAP)
    return th["nu_ref"] * (1e6 / M) ** th["alpha"]


def make_rule_family(th):
    def rule(world, d, F, p, s0, M, cash, prm):
        return lagrange_units(world, d.stackable, d.qty_items, F, p, s0, mu_of(M, th), nu_of(M, th), prm)
    return rule


PARAMS_DEFAULT = os.path.join(HERE, "mesos_filter_params.json")     # committed: the fallback the feed always has
SANE = {"h_piece": (0.5, 48.0), "R1": (0.5, 50.0), "gamma": (0.2, 1.5)}


def params_from(rt):
    """The buy rule's parameters (buy_rule.py) from measured rates: THETA, the store physics slowed by SLOW_CENTRAL."""
    h_piece, R_, H, _ = store_physics(rt)
    s_max = P["s_max"]
    return {"theta": THETA, "m_cap": M_CAP, "slow": SLOW_CENTRAL, "h_piece": round(h_piece * SLOW_CENTRAL, 4),
            "H": [round(float(H(s)) * SLOW_CENTRAL, 4) for s in range(0, s_max + 1)], "D": P["D"], "loc": P["loc"],
            "fee": P["fee"], "cap": P["cap"], "s_max": s_max,
            "measured": {"piece_rate_per_h": rt["base"]["piece_rate"], "R1_units_per_day": rt["fit"]["R1"],
                         "gamma": rt["fit"]["gamma"], "n": rt["n"]}}


def write_params(path):
    """Measure the sale rates on the current snapshot and write the parameters to path; refuse (keep the old file) if a
    rate is outside SANE. Returns the parameters, or None when refused."""
    rd, _ = build()
    rt = rates(rd, n_boot=0)   # (the written parameters use base and fit only)
    h = 1.0 / rt["base"]["piece_rate"]
    checks = {"h_piece": h, "R1": rt["fit"]["R1"], "gamma": rt["fit"]["gamma"]}
    bad = {k: v for k, v in checks.items() if not SANE[k][0] <= v <= SANE[k][1]}
    if bad:
        print(f"mesos filter params NOT written: out of range {bad} (the previous file stays)", flush=True)
        return None
    prm = params_from(rt)
    prm["generated_ms"] = int(time.time() * 1000)
    prm["snapshot_ms"] = int(round((mm_paths.last_scan_jd() - 2440587.5) * 86400000))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(prm, f, indent=1)
    os.replace(tmp, path)
    print(f"mesos filter params -> {path}: h_piece {prm['h_piece']:.2f} h, H(1,5,9) {prm['H'][1]:.1f}/{prm['H'][5]:.1f}/"
          f"{prm['H'][9]:.1f} h (x{SLOW_CENTRAL} slower than measured)", flush=True)
    return prm


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "params":
    write_params(sys.argv[2] if len(sys.argv) > 2 else PARAMS_DEFAULT)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "build":
    rd, deals = build()
    rt = rates(rd)
    json.dump(rt, open(os.path.join(OUT, "rates.json"), "w"), indent=1)
    h_piece, R_, H, st_rate = store_physics(rt)
    b, c = rt["base"], rt["ci"]
    print(json.dumps(rt["n"]))
    print(f"piece at fair: {b['piece_rate']:.4f} purchases/h (90% {c['piece_rate'][0]:.4f}-{c['piece_rate'][1]:.4f}), slope "
          f"{b['piece_slope']:.2f} -> h_piece {h_piece:.1f} h")
    for lo, hi in STACK_BUCKETS:
        print(f"stack {lo}-{hi} (mean {b[f'st_size_{lo}']:.2f}): {b[f'st_rate_{lo}']:.4f} purchases/h, "
              f"{b[f'st_udays_{lo}']:.2f} units/day (90% {c[f'st_udays_{lo}'][0]:.2f}-{c[f'st_udays_{lo}'][1]:.2f})")
    f = rt["fit"]
    print(f"R(s) = {f['R1']:.2f} x s^{f['gamma']:.2f} units/day (R1 90% {f['R1_ci'][0]:.2f}-{f['R1_ci'][1]:.2f}, gamma "
          f"{f['gamma_ci'][0]:.2f}-{f['gamma_ci'][1]:.2f}); H(1,2,3,5,9) = {np.round(H([1, 2, 3, 5, 9]), 1)} h; "
          f"stack purchase rate {st_rate:.4f}/h")

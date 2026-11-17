"""The Scalp strategy in ONE place (code review 4.1): its constants, the item kinds, the windows, the engine config,
the fill tables, the store candidates and the 18-slot store. Every research/optimize script and both web exporters
(research/optimize/export_scalp.py, research/backtest/export_web.py) import it, so the Scalp tab, the Backtest tab
and the research scripts run the same strategy.

Owner's decisions (2026-10-10):
  pricing   buy any offer priced at or below fair x 10^(-b sigma) and at least MIN_EDGE = 25% below fair (equipment
            pieces also at >= 50% ROI before fees, MIN_ROI_KIND, 2026-10-11); list it at once at fair x 10^(+b x SELL_FRAC sigma) (SELL_FRAC = 1/4 since 2026-10-10; was 1/2), never
            below cost / 0.97, repriced to the current fair every REPRICE_MIN = 60 min (2026-10-11; was 2 h), no 'lowest offer - 1' cap (ask_cap False); b per kind B_KIND
            (see B_KIND); no mesos cap since 2026-10-10; NO units cap (owner, 2026-10-11: "i don't think there should be
            a stock limit as long as it meets my filters which means it makes good meso per slot"; CAP_FRAC None; was
            max(1, 50% of the item's units sold per 12 h), before that 10%, 1 of a piece): what limits a position is the
            store's slots (store_fcfs) and, live, the buy filter (BUY_FILTER_*).
  selling   fill "A_rank" (review 1.1): each sale at or above our ask after we list gives us p(k) of its units, k = the
            other sellers' live offers below our ask at the epoch start; p(k) from research/optimize/fill_check.py,
            fitted on real listing intervals that END before the window's start (no look-ahead).
  stackable (review 3.3) an item is stackable if the game data says so (Etc / Use / Setup with max_stack != 1) OR it
            was ever seen listed with quantity > 1 in the snapshot; Cash and equipment items otherwise never stack.
            A piece lot (not stackable) can never hold more than 1 unit (asserted in candidates()).
  store     SLOTS = 18, each holding one stack or one piece (owner, 2026-10-11): a stackable item takes one slot per
            full or partial stack it holds, ceil(units held / its stack limit) (game_items.stack_limit: 100 ores, gems,
            potions; 200 monster drops; several stacks of one item allowed), its buys merged into its stacks as the
            inventory does; each piece its own slot from its buy until it sells (the sale's seen_at) or the run's end.
            The store takes buys in time order; a buy needing more slots than are free then is skipped (store_fcfs).
  pass      NET > 0 in both windows and total NET >= PASS_J = 10,000 (owner, 2026-10-11: scored on NET, was J).

Windows (WINDOWS, relative to the snapshot's last scan T): previous 12 h = [T - 1, T - 0.5), recent 12 h = [T - 0.5,
T]. Each window is its OWN engine run (review 1.3): buys in the window, fills, reprices and the end mark up to the
window's end (horizon_end), fair_v3 fitted on data strictly before the window's start (fair_t_fit), the fill table
fitted on listing intervals ending before it (prev: fill_table_T-24h.json, recent: fill_table_T-12h.json), inside
full-coverage hours only (fill_check.py). A window whose table cannot be fitted that way (no full-coverage data before
it: the snapshot's pilot period) or whose run reaches a thin bin is NOT MEASURABLE (NotMeasurable): no J, no ranking
on it.
Optimistic case: the same table with every p(k) at the upper end of its 90% confidence interval (p + 1.645 se, at
most 1), OPT_Z.

The score, NET (per lot; owner, 2026-10-11: "net is the most important metric ... it will sell more often than not at
fair") = its fills' P&L after the 3% fee + (conservative mark - cost) x its units still held at the run's end (the
engine's net; a key with no mark counts its leftovers at 0: a full loss). It is still called J in the code and the
exports' field names (J, J_prev, J_recent, J_per_slot_hour, ...); the pages label it NET. Until 2026-10-11 J was
min(0, mark - cost) for the units held (the engine's net_mark_le_cost: unsold stock could only count against an item).
"""
import math
import os
import sqlite3
import sys
from collections import namedtuple

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.join(os.path.dirname(HERE), "backtest") not in sys.path:
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backtest"))
import engine  # noqa: E402  (puts research/ on sys.path: mm_paths)
import mm_paths  # noqa: E402

T = engine.T_END
KINDS = ("stackable", "NX piece", "equip piece")
B_KIND = {"stackable": 1.0, "NX piece": 1.0, "equip piece": 1.0}   # owner: buy at -b sigma, sell at fair; b chosen 2026-10-10 on all measurable windows (b_grid.py)
SELL_FRAC = 0.0                    # owner, 2026-10-10: sell at fair (was b/4, before that b/2); never below cost / 0.97
SELL_LOC = 1.0                     # owner, 2026-11-16: at fair, no discount (OWNER_DECISIONS 52; was 0.94);
                                   # owner, 2026-10-12: the backtest's ask is the live store's price, fair - 6% rounded
                                   #   down to ...99 (buy_rule.store_price), even below cost; it replaces SELL_FRAC and the
                                   #   cost floor (None: back to them). Same as store.SELL_DISCOUNT and mesos_filter P["loc"]
B_VALUES = tuple(sorted(set(B_KIND.values())))
CAP = None                         # owner, 2026-10-10: no mesos cap per item (was 20,000 at cost)
CAP_FRAC = None                    # owner, 2026-10-11 (later): no stock limit; was 0.50: every kind at most max(1, 50% of the item's
                                   #   average units sold per 12 h = 25% of its 24 h volume, known before the buy) held at
                                   #   once; None: no cap. Raised from 10% (chosen on research/optimize/cap_test_volume.py).
MIN_EDGE = 0.25                    # owner, 2026-10-11: every buy at least 25% below fair (25%, then 20%, then 25% again): the buy
                                   #   limit is the lower of fair x 10^(-b sigma) and fair x (1 - MIN_EDGE) (a narrow-sigma
                                   #   item, e.g. the Selective 5-slot Coupon at sigma 0.03 = 6% off, is then bought only
                                   #   at 25% off)
# The live buyer's filter (owner, 2026-10-11, second version), on top of the buy rule; gains as sold at fair BEFORE the
# 3% fee: the item's NET over the last 24 h (research/optimize/export_item_stats.py, the backtest) >= BUY_FILTER_NET;
# what one full store slot of it would make at this offer's edge, (fair - price) x its stack limit (1 for a piece),
# >= BUY_FILTER_SLOT_GAIN; and this offer's ROI, fair / price - 1, >= BUY_FILTER_ROI (an equipment piece
# BUY_FILTER_ROI_KIND). (First version: the item's 24 h NET + this trade's gain after the fee >= 30,000, ROI >= 25%.)
# Owner, 2026-10-11 night: the item NET filter and the ROI filter removed (None: off); the slot filter stays. (The ROI
# filter decided nothing any more: MIN_EDGE 25% off fair is already >= 33% ROI; equipment isn't traded.)
BUY_FILTER_NET = None              # was 10_000
BUY_FILTER_SLOT_GAIN = 5_000
BUY_FILTER_ROI = None              # was 0.25
BUY_FILTER_ROI_KIND = {}           # was {"equip piece": 0.50}
STATS_EVERY_MIN = 60               # the item stats are recomputed about every hour (refresh_scalp.py --feed)
STATS_MAX_AGE_MIN = 180            # the feed carries them only while their snapshot is at most this old
MIN_ROI_KIND = {"equip piece": 0.50}   # owner, 2026-10-11: equipment pieces (every piece that isn't NX) are bought only
                                   #   at >= 50% ROI before fees: price <= (copy) fair / 1.5, on top of the other rules;
                                   #   stackables and NX pieces as before
REPRICE_MIN = 60                   # owner, 2026-10-11: the ask follows the current fair, adjusted about every hour (was 120)
FAIR = "simple"                    # owner, 2026-10-11 evening: the fair price and sigma of the traded items (stat scrolls, NX) by
                                   #   research/fairprice/fair_simple.py (sqrt(median of the last 20 sales x 25th-percentile
                                   #   live ask); sigma mixed item / group); other items by fair_v3 (was "v3" for all)
TRADED_ONLY = True                 # owner, 2026-10-11 evening: the backtest buys only the traded items (trade_items.py)
# The live buy rule (owner, 2026-10-12): "mesos" = buy_rule.py, the rule by trading mesos and store slots
# (research/optimize/mesos_filter.py: two shadow prices MU(M), NU(M); stat-scroll stacks vs NX pieces; our store at
# 0.94 x fair, fair - 6%); it replaces the buy limit and the slot / ROI filters for the traded items. "limit" = the rule
# before (buy_limit + the BUY_FILTER_* filters). The feed carries the rule's parameters (meta mesos_filter).
BUY_RULE = "mesos"
TRADING_MESOS = 4_000_000          # M: the mesos we trade with (cash + stock at cost; owner 2026-10-16: 4M, was 3M, 2M, 1M, 500k); the owner sets it (a PC's
                                   #   config.local.json "trading_mesos" overrides it on that PC)
PRICING = dict(buy_rule="threshold_only", ask_cap=False, cap=CAP, delay_min=0, min_edge=MIN_EDGE, reprice_min=REPRICE_MIN,
               equip_stats=True,   # owner, 2026-10-11: equipment copies bought, asked and filled by their stats (engine)
               fair=FAIR, sell_loc=SELL_LOC)


_STACK_LIMITS = {}   # db path -> {item id: stack limit}


def _game_items_rules():
    if mm_paths.REPO not in sys.path:
        sys.path.insert(0, mm_paths.REPO)
    import build_game_items
    return build_game_items


def stack_limits(db=None):
    """{item id (str): how many fit in one slot} from game_items.stack_limit (build_game_items.py); a snapshot made
    before that column existed gets the same rule (build_game_items.stack_limit) from category and max_stack."""
    path = db or mm_paths.DB
    if path not in _STACK_LIMITS:
        con = sqlite3.connect(mm_paths.ro_uri(path), uri=True)
        try:
            if "stack_limit" in {r[1] for r in con.execute("PRAGMA table_info(game_items)")}:
                rows = con.execute("SELECT item_id, stack_limit FROM game_items").fetchall()
            else:
                rule = _game_items_rules().stack_limit
                rows = [(i, rule(c, m)[0]) for i, c, m in con.execute("SELECT item_id, category, max_stack FROM game_items")]
        finally:
            con.close()
        _STACK_LIMITS[path] = {str(int(i)): int(n) for i, n in rows if n}
    return _STACK_LIMITS[path]


def units_cap(kind):
    """The engine's cap_units_fn for this {key: kind}: max units held of a key; None when there's no units cap."""
    if CAP_FRAC is None:
        return None

    def f(key, avg12):
        return max(1.0, CAP_FRAC * avg12)   # (every kind alike)
    return f


def stack_limit_of(key, limits):
    """A key's stack limit (units in one slot) from stack_limits()."""
    return limits.get(str(key).split("|")[0]) or _game_items_rules().DEFAULT_STACK
FILL = dict(fill="A_rank", fill_scale=1.0, fill_priority="ask")
SLOTS = 18
HOUR = 1 / 24
MIN_SLOT_H = 1 / 12                # J per slot-hour divides by at least 5 minutes
PASS_J = 10_000
STORE_TOPS = (18, 25, 40)
OPT_Z = 1.6449                     # optimistic fill table: p + OPT_Z x se (the upper end of the 90% interval)
# (name, label, start, end in days before T, the fill table's cutoff in hours before T)
WINDOWS = (("prev", "previous 12 h", 1.0, 0.5, 24), ("recent", "recent 12 h", 0.5, 0.0, 12))
BACKTEST_WINDOW = ("day", "last 24 h", 1.0, 0.0, 24)   # the Backtest tab's run: ONE 24 h window (owner, 2026-10-11; was
                                                       #   the recent 12 h), its fill table fitted before its start (T-24h)
FIT_FIELDS_SKIP = ("lean",)        # a fill table fitted on the full cache serves a lean (server) run of the same snapshot

# A store candidate: one buy (lot). iv: the slot-hours it accounts for, [(start, end)] one per slot (a stack key's
# slot-hours all on its first lot of each holding); seq: causal tie-break; units, sells [(t, units)], limit: what
# store_fcfs needs (units in, when they sell, units per slot).
Cand = namedtuple("Cand", "kind key cid J iv seq units sells limit", defaults=(1.0, (), 1))


def windows(t_end=None):
    """[(name, label, start, end, table hours)] in julian days for the snapshot ending at t_end (default T)."""
    t = T if t_end is None else t_end
    return [(n, lab, t - a, t - b, h) for n, lab, a, b, h in WINDOWS]


def window(name, t_end=None):
    """One window by name: the Scalp tab's (WINDOWS) or the Backtest tab's (BACKTEST_WINDOW)."""
    t = T if t_end is None else t_end
    return next((n, lab, t - a, t - b, h) for n, lab, a, b, h in WINDOWS + (BACKTEST_WINDOW,) if n == name)


# ------------------------------------------------------------------ kinds
def stackable(keys, db=None):
    """Items that stack (owner, 2026-10-10, review 3.3): Etc, Use and Setup items unless their max_stack is 1, plus
    any item ever seen listed with quantity > 1 in the snapshot (Item Megaphone, Safety Charm, ... are Cash items the
    game data calls never-stacking but that were listed 11-12 to a slot)."""
    con = sqlite3.connect(mm_paths.ro_uri(db) if db else engine.DB_URI, uri=True)
    try:
        g = pd.read_sql("SELECT item_id, category, max_stack FROM game_items", con)
        seen = {str(int(i)) for (i,) in con.execute(
            "SELECT DISTINCT item_id FROM listings WHERE quantity > 1 AND item_id IS NOT NULL")}
    finally:
        con.close()
    ok = g[g.category.isin(["Etc", "Use", "Setup"]) & ~(pd.to_numeric(g.max_stack, errors="coerce") == 1)]
    ids = set(ok.item_id.astype(int).astype(str)) | seen
    return {k for k in keys if str(k).split("|")[0] in ids}


def kind_of(groups, stack):
    """{key: kind} from {key: engine group} and the stackable set."""
    return {k: "stackable" if k in stack else ("NX piece" if g == "Cash/NX" else "equip piece")
            for k, g in groups.items()}


def kinds(data, stack=None):
    """{key: kind} for every key of engine.load_data()'s data, and the stackable set."""
    stack = stackable(data["keys"]) if stack is None else stack
    kind = kind_of({k: kd.universe for k, kd in data["keys"].items()}, stack)
    if TRADED_ONLY:                      # (the backtest and the tabs: the traded items only)
        traded = traded_keys(kind)
        kind = {k: v for k, v in kind.items() if k in traded}
    return kind, stack


# ------------------------------------------------------------------ fill tables
def fill_table_path(hours):
    """Where research/optimize/fill_check.py --cutoff-h-before-end <hours> writes its table (MM_WORK / MM_TAG)."""
    return os.path.join(mm_paths.work_dir(HERE, "optimize"),
                        f"fill_table_T-{hours:g}h.json" + (("." + mm_paths.TAG) if mm_paths.TAG else ""))


NotMeasurable = engine.FillTableUnusable   # a window whose fill table cannot measure it (see load_table / run_window)


def load_table(name, optimistic=False, t_end=None):
    """The fill table for window `name`, checked: fitted on THIS snapshot (its fingerprint, MM_LEAN aside) with a
    cutoff at the window's start. optimistic: every p(k) raised to the upper end of its 90% interval. Raises
    NotMeasurable when fill_check could not fit it (e.g. no full-coverage listing data before the window: the
    snapshot's pilot period), so the window is reported as not measurable rather than run on a biased table."""
    _, _, w0, _, hours = window(name, t_end)
    path = fill_table_path(hours)
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path}: run research/optimize/fill_check.py --cutoff-h-before-end {hours:g}")
    t = engine.load_fill_table(path)        # (raises NotMeasurable for a table fill_check marked not valid)
    now = mm_paths.fingerprint(mm_paths.DB)
    diff = sorted(k for k in set(now) | set(t["fingerprint"])
                  if k not in FIT_FIELDS_SKIP and now.get(k) != t["fingerprint"].get(k))
    if diff:
        raise RuntimeError(f"{path} was fitted on another snapshot ({', '.join(diff)} differ): run "
                           f"research/optimize/fill_check.py --cutoff-h-before-end {hours:g}")
    if abs(t["cutoff"] - w0) > 1e-6:
        raise RuntimeError(f"{path}: cutoff {t['cutoff']:.6f} is not the {name} window's start {w0:.6f}")
    if optimistic:
        t = dict(t, p=[min(1.0, p + OPT_Z * (se or 0.0)) for p, se in zip(t["p"], t["se"])],
                 variant=f"p + {OPT_Z} se")
        t.pop("_path", None)
    return t


# ------------------------------------------------------------------ engine runs
def config(b, w0, w1, table, record=False, kind=None, **kw):
    """The engine config of one Scalp run: buy at -b sigma, sell at +b x SELL_FRAC sigma, buys in [w0, w1), scored up to w1,
    fair_v3 and the fill table both fitted before w0."""
    if kind is not None and "cap_units_fn" not in kw:
        kw["cap_units_fn"] = units_cap(kind)
    if kind is not None and "min_slot_gain" not in kw and BUY_FILTER_SLOT_GAIN:   # (the owner's slot filter)
        limits = stack_limits()
        kw.update(min_slot_gain=BUY_FILTER_SLOT_GAIN,
                  slot_units={k: (stack_limit_of(k, limits) if v == "stackable" else 1) for k, v in kind.items()})
    if kind is not None and "min_roi_keys" not in kw and MIN_ROI_KIND:   # (one kind's ROI floor: equipment pieces)
        (kd_, roi_), = MIN_ROI_KIND.items()
        kw.update(min_roi_keys={k for k, v in kind.items() if v == kd_}, min_roi=roi_)
    return dict(PRICING, **FILL, a=b, b=b * SELL_FRAC, buy_start=w0, buy_end=w1, horizon_end=w1, fair_t_fit=w0,
                fill_table=table, record=record, **kw)


def traded_keys(keys):
    """The keys of the items we buy (trade_items.buy_ids: NX and the stat scrolls we buy) among keys."""
    if mm_paths.REPO not in sys.path:
        sys.path.insert(0, mm_paths.REPO)
    import trade_items
    con = sqlite3.connect(engine.DB_URI, uri=True)
    try:
        ids = {str(i) for i in trade_items.buy_ids(con)}
    finally:
        con.close()
    return {k for k in keys if str(k).split("|")[0] in ids}


def keys_of(kind, b):
    """The keys whose kind uses this b."""
    return {k for k, kd in kind.items() if B_KIND[kd] == b}


def run_window(data, name, kind, optimistic=False, record=False, t_end=None, keep=None, **kw):
    """The Scalp strategy over one window: one engine run per b, each key taken from its kind's run. Returns
    {"items", "buys", "fills", "epochs", "fair"} frames (keys of every kind) and "cfg" {b: config}. keep(frame
    name, frame) can cut the frames (memory). fair_v3 must be warmed with t_fit = the window's start first.
    Raises NotMeasurable when the window's fill table is not usable or a run reaches one of its thin bins."""
    _, _, w0, w1, _ = window(name, t_end)
    table = load_table(name, optimistic, t_end)
    out, cfgs = {}, {}
    run_keys = sorted(traded_keys(data["keys"])) if TRADED_ONLY else None
    for b in B_VALUES:
        cfgs[b] = config(b, w0, w1, table, record=record, kind=kind, **kw)
        mine = keys_of(kind, b)
        r = engine.run(data, cfgs[b], keys=sorted(set(run_keys) & mine) if run_keys is not None else None)
        for f in ("items", "buys", "fills", "epochs", "fair"):
            x = r[f]
            x = x[x.key.isin(mine)] if len(x) and "key" in x else x
            if keep:
                x = keep(f, x)
            out.setdefault(f, []).append(x)
        del r
    res = {f: pd.concat(v, ignore_index=True) for f, v in out.items()}
    res["cfg"] = cfgs
    return res


# ------------------------------------------------------------------ the store
def _mark0(m):
    """A key's end mark; a key with none (NaN: the model can't price it at the end) marks its leftovers at 0
    (review OPT-9: min(0.0, nan) was 0.0, i.e. leftovers counted as free)."""
    return float(m) if m is not None and math.isfinite(m) else 0.0


def lot_score(pnl, left, mark, cost):
    """A lot's score (NET): its fills' P&L + (mark - cost) x the units still held at the run's end."""
    return pnl + left * (mark - cost)


def candidates(buys, fills, mark, stack, t_end, limits=None):
    """Store candidates of one run (Cand rows), one per buy (lot), each with its J (NET, as the module docstring says)
    and what the store needs: its units, its sales [(t_credit, units)], and units per slot (a stackable item's stack
    limit from limits = stack_limits(); a piece 1). Slot-hours (iv, one interval per slot): a piece from its buy to its
    sale's credit time (or t_end, the run's end); a stackable item ceil(units held / stack limit) slots at each moment,
    its lots merged into its stacks (as the inventory does), put on the first lot of each holding. buys: key, lot_id,
    t, units, price_each; fills: lot_id, t_credit, units, pnl. A piece lot of more than 1 unit is an error
    (review 3.3)."""
    limits = stack_limits() if limits is None else limits
    fl = {k: g for k, g in fills.groupby("lot_id")} if len(fills) else {}
    out = []
    for key, b in buys.groupby("key"):
        mk = _mark0(mark.get(key))
        lots = []
        for r in b.sort_values(["t", "lot_id"]).itertuples():
            f = fl.get(r.lot_id)
            sold = f.units.sum() if f is not None else 0.0
            left = r.units - sold
            cf = getattr(r, "copy_factor", 1.0)
            cf = 1.0 if cf is None or cf != cf else cf             # (equip_stats: our copy's mark)
            J = lot_score(f.pnl.sum() if f is not None else 0.0, left, mk * cf, r.price_each)
            sells = tuple(sorted(zip(f.t_credit, f.units))) if f is not None else ()
            lots.append((r.lot_id, r.t, float(r.units), left, J, sells))
        if key in stack:
            lim = stack_limit_of(key, limits)
            ev = sorted([(t, u) for _, t, u, _, _, _ in lots] + [(t, -u) for *_, s in lots for t, u in s])
            iv_of, inv, first, last_t = {}, 0.0, None, None   # slot intervals of each holding, on its first lot
            open_since = {}                                   # slot j (1-based) -> since when it's taken
            for t, d in ev + [(t_end, 0.0)]:
                need_before = math.ceil(inv / lim - 1e-9) if inv > 1e-9 else 0
                inv = max(0.0, inv + d)
                need = math.ceil(inv / lim - 1e-9) if inv > 1e-9 else 0
                if need_before == 0 and need > 0:
                    first = next(l[0] for l in lots if l[1] >= t - 1e-12)   # the lot that opens the holding
                for j in range(need_before + 1, need + 1):
                    open_since[j] = t
                for j in range(need + 1, need_before + 1):
                    iv_of.setdefault(first, []).append((open_since.pop(j), t))
            for j, t0 in open_since.items():
                iv_of.setdefault(first, []).append((t0, t_end))
            for lot, t, u, left, J, sells in lots:
                out.append(Cand("stack", key, lot, J, iv_of.get(lot, []), (t, key, lot), u, sells, lim))
        else:
            for lot, t, u, left, J, sells in lots:
                if u > 1 + 1e-9:
                    raise AssertionError(f"piece lot {lot} holds {u} units: a piece never stacks (strategy.stackable)")
                out.append(Cand("piece", key, lot, J, [(t, sells[-1][0] if left <= 1e-9 and sells else t_end)],
                                (t, key, lot), u, sells if left <= 1e-9 else (), 1))
    return out


def store_fcfs(cands, allowed, slots=SLOTS):
    """Causal store (owner, 2026-10-11): buys of allowed items in time order; an item takes one slot per full or
    partial stack it holds (ceil(units / units per slot); a piece 1 slot until it sells), its buys merged into its
    stacks; a buy is taken when the slots it adds fit in what is free at its time (units that sold by then have freed
    theirs), else it is skipped (its J doesn't count, its units never enter). Ties at the same time: sales first,
    then buys by the causal (time, key, lot) order, never by what happened later (review OPT-7). Returns
    (J, {key: J})."""
    import heapq
    starts = sorted((c for c in cands if c.key in allowed), key=lambda c: (c.seq[0], c.seq))
    inv, used, J_tot, per, sells = {}, 0, 0.0, {}, []   # sells: heap of (t, key, units, limit) of taken buys
    def need(units, lim):
        return math.ceil(units / lim - 1e-9) if units > 1e-9 else 0
    for c in starts:
        t0 = c.seq[0]
        while sells and sells[0][0] <= t0:
            t, key, u, lim = heapq.heappop(sells)
            before = need(inv[key], lim)
            inv[key] = max(0.0, inv[key] - u)
            used -= before - need(inv[key], lim)
        have = inv.get(c.key, 0.0)
        add = need(have + c.units, c.limit) - need(have, c.limit)
        if used + add > slots:
            continue
        inv[c.key] = have + c.units
        used += add
        J_tot += c.J
        per[c.key] = per.get(c.key, 0.0) + c.J
        for t, u in c.sells:
            heapq.heappush(sells, (t, c.key, u, c.limit))
    return J_tot, per


def item_stats(cands):
    """{key: (J, slot-hours, entries)} over candidates."""
    d = {}
    for c in cands:
        x = d.setdefault(c.key, [0.0, 0.0, 0])
        x[0] += c.J
        x[1] += sum(b - a for a, b in c.iv) / HOUR
        x[2] += 1
    return {k: tuple(v) for k, v in d.items()}


def rank_items(cands):
    """Items with J > 0, best J per slot-hour first: [(J per slot-hour, key, J, slot-hours)]."""
    return sorted(((J / max(h, MIN_SLOT_H), key, J, h) for key, (J, h, _) in item_stats(cands).items() if J > 0),
                  reverse=True)


def passes(J_by_window, J_total):
    """The owner's pass rule."""
    return all(v > 0 for v in J_by_window) and J_total >= PASS_J


# ------------------------------------------------------------------ research outputs tied to their snapshot
def snapshot_db(name):
    """A named snapshot file in central/ (research_s1.db: the 2026-10-10 12:20 snapshot; research.db: the current)."""
    return os.path.join(mm_paths.REPO, "central", name)


def write_meta(path, **kw):
    """Record next to a research output (<path>.meta.json) which snapshot it came from (review 2.10)."""
    import json
    meta = dict(db=os.path.realpath(mm_paths.DB), t_end=T, **kw)
    with open(path + ".meta.json", "w") as fh:
        json.dump(meta, fh, indent=1)
    return meta


def check_meta(path, t_end, db=None):
    """Refuse an output made on another snapshot than the one expected (t_end, and db when given)."""
    import json
    mp = path + ".meta.json"
    if not os.path.exists(mp):
        raise RuntimeError(f"{path} records no snapshot ({mp} missing): make it again on that snapshot")
    meta = json.load(open(mp))
    if abs(meta["t_end"] - t_end) > 1e-9 or (db and os.path.realpath(db) != meta["db"]):
        raise RuntimeError(f"{path} was made on {meta['db']} (T_END {meta['t_end']:.6f}), not on "
                           f"{db or 'the snapshot'} (T_END {t_end:.6f}): make it again")
    return meta

"""Starting mesos for the owner's setup (2026-10-10), on the fixed engine (code review fixes).

Setup: buyer A walks ch 1-9, buyer B ch 10-18, ~1.5 h per cycle; they buy the moment they see a deal; at each cycle
end (the handover) both hand their items to the shop account (18 slots, a stack = 1 slot), which lists them and hands
back the mesos its sales brought in since the last handover.

Strategy: Scalp (research/optimize/strategy.py: the owner's pricing per kind B_KIND, ask_cap off, never below
cost / 0.97, the stackable rule), with:
  cap      20,000 / 50,000 mesos at cost per item, or none (CAPS)
  listing  an item is listed at the next cycle end: a constant listing delay of 45 min (the average) or 90 min (an
           item bought just after a handover) (DELAYS; the engine has one constant delay, not a per-buy one)
  selling  fill A_rank (review 1.1): each qualifying sale (>= our ask, after we list) gives us p(k) of its units,
           k = cheaper live offers, from the fill table fitted on listing intervals that ended BEFORE the run's start
           (research/optimize/fill_check.py; main, and optimistic = the upper end of p(k)'s 90% interval)
  fair     fair_v3 fitted on data strictly before the run's start (review 1.6: fair_t_fit = the window start)
  window   the last 24 h [T-1, T] with the T-24h table when that table is usable; otherwise (the snapshot's first
           hours were a partial pilot, so fill_check marks the T-24h table not valid) the last 12 h [T-0.5, T] with
           the T-12h table, and the 24 h profit is the 12 h figure x 2 (labelled as such). Every engine run of a
           window buys in it and is scored only on data up to its end (horizon_end).
  shop     18 slots, first come first served (strategy.store_fcfs's order; a deal is skipped when no slot is free at
           its start): "all items" = the buyers take every deal (no item list: causal), "top 40 (hindsight)" = only
           the 40 best items by J per slot-hour IN THE SAME RUN (in sample: an upper bound, not a forecast).
Cash: at each handover the pool must cover the next cycle's buying.
  perfect split    the whole pool is split between the buyers exactly as the next cycle needs:
                   need = max over cycles c of (spend in c + spent minus received before c)
  practical float  each buyer is topped up to its largest cycle spend at every handover:
                   need = F_A + F_B + max over cycles of (spent minus received before c)
Profit = J (fills' P&L after the 3% fee + min(0, mark - cost) for units still held at the end: unsold stock only
counts against) and, separately, the realized P&L. NX at NX_RATE = 4 mesos per NX (the owner's rate).

    .venv/bin/python research/optimize/capital.py [--hours auto|24|12] [--workers 3] [--out capital_scenarios.csv]
"""
import argparse
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import strategy as ST  # noqa: E402

CAPS = {"20k": 20_000, "50k": 50_000, "none": None}
DELAYS = (45, 90)
TABLES = ("main", "optimistic")
CYCLE = 1.5 / 24
NX_RATE = 4
TOP_N = 40
WIN_OF_HOURS = {24: ("prev", 1.0), 12: ("recent", 0.5)}   # the table's window name (its cutoff) and the run's length
_d = None


def job(x):
    global _d
    hours, tab, cap, delay, b = x
    name, days = WIN_OF_HOURS[hours]
    if _d is None:
        _d = engine.load_data(key_start=engine.T_END - 1.0)
    w0, w1 = engine.T_END - days, engine.T_END
    try:
        table = ST.load_table(name, optimistic=(tab == "optimistic"))
        if abs(table["cutoff"] - w0) > 1e-6:
            raise AssertionError(f"table cutoff {table['cutoff']} is not the run's start {w0}")
        r = engine.run(_d, ST.config(b, w0, w1, table, cap=CAPS[cap], delay_min=delay))
    except ST.NotMeasurable as e:
        return x, getattr(e, "reason", str(e))
    if r["fair_cutoff"] is None or r["fair_cutoff"] > w0 + 1e-9:
        raise AssertionError(f"fair fitted up to {r['fair_cutoff']}, after the run's start {w0}")
    return x, (r["items"][["key", "group", "mark_per_unit_end"]],
               r["buys"][["key", "lot_id", "t", "ch", "units", "price_each", "cost"]],
               r["fills"][["lot_id", "t_credit", "units", "proceeds", "pnl"]])


def store_lots(cands, buys, allowed, slots=ST.SLOTS):
    """strategy.store_fcfs with the admitted lots: (J, {lot ids}). A stack candidate's lots are the key's buys inside
    its holding interval (the last interval also takes any later buy, as strategy.candidates counts them)."""
    by_key = {k: g.sort_values(["t", "lot_id"]) for k, g in buys.groupby("key")}
    n_iv = {}
    for c in cands:
        if c.kind == "stack":
            n_iv[c.key] = n_iv.get(c.key, 0) + 1
    ev = sorted((c for c in cands if c.key in allowed), key=lambda c: (c.iv[0][0], c.seq))
    active, J, lots = [], 0.0, set()
    for c in ev:
        t0, t1 = c.iv[0]
        active = [e for e in active if e > t0]
        if len(active) >= slots:
            continue
        active.append(t1)
        J += c.J
        if c.kind == "piece":
            lots.add(c.cid)
        else:
            j = int(c.cid.rsplit("@", 1)[1])
            g = by_key[c.key]
            sel = (g.t >= t0) & (g.t < t1) | ((j == n_iv[c.key] - 1) & (g.t >= t1))
            lots.update(g.lot_id[sel])
    return J, lots


def cash(buys, fills, w0, w1):
    """Cycle table and the two cash needs for admitted buys / their fills (cycles of CYCLE from w0)."""
    n = int(math.ceil((w1 - w0) / CYCLE - 1e-9))
    b = buys.assign(buyer=np.where(buys.ch <= 9, "A (ch 1-9)", "B (ch 10-18)"),
                    cyc=((buys.t - w0) // CYCLE).astype(int).clip(0, n - 1))
    f = fills.assign(cyc=((fills.t_credit - w0) // CYCLE).astype(int).clip(0, n - 1))  # back at the next handover
    spend = (b.groupby(["cyc", "buyer"]).cost.sum().unstack(fill_value=0)
             .reindex(index=range(n), columns=["A (ch 1-9)", "B (ch 10-18)"], fill_value=0))
    proc = f.groupby("cyc").proceeds.sum().reindex(range(n), fill_value=0)
    tot = spend.sum(axis=1)
    out_before = (tot.cumsum() - proc.cumsum()).shift(1, fill_value=0)   # spent minus received before cycle c
    need_perfect = float((tot + out_before).max())
    F = spend.max()
    need_float = float(F.sum() + out_before.clip(lower=0).max())
    tab = spend.assign(proceeds=proc.values, outstanding_before=out_before.values)
    return need_perfect, need_float, F, tab


def scenario(R, hours, tab, cap, delay, kind, stack):
    name, days = WIN_OF_HOURS[hours]
    w0, w1 = engine.T_END - days, engine.T_END
    bl, fl, mk = [], [], {}
    for b in ST.B_VALUES:
        items, buys, fills = R[(hours, tab, cap, delay, b)]
        keys = ST.keys_of(kind, b)
        bb = buys[buys.key.isin(keys)]
        bl.append(bb)
        fl.append(fills[fills.lot_id.isin(set(bb.lot_id))])
        mk.update({k: m for k, m in zip(items.key, items.mark_per_unit_end) if k in keys})
    buys, fills = pd.concat(bl, ignore_index=True), pd.concat(fl, ignore_index=True)
    cands = ST.candidates(buys[["key", "lot_id", "t", "units", "price_each"]],
                          fills[["lot_id", "t_credit", "units", "pnl"]], mk, stack, w1)
    rank = ST.rank_items(cands)
    out = []
    for lst, allowed in (("all items", set(buys.key)), (f"top {TOP_N} (hindsight)", {z[1] for z in rank[:TOP_N]})):
        J, lots = store_lots(cands, buys, allowed)
        J_ref = ST.store_fcfs(cands, allowed)[0]
        if abs(J - J_ref) > 1e-6 * max(1.0, abs(J_ref)):          # the same store as strategy.store_fcfs
            raise AssertionError(f"store J {J} != strategy.store_fcfs {J_ref}")
        ab, af = buys[buys.lot_id.isin(lots)], fills[fills.lot_id.isin(lots)]
        J_lots = 0.0                                              # J again, lot by lot (the candidates' rule)
        for r in ab.itertuples():
            f = af[af.lot_id == r.lot_id]
            J_lots += f.pnl.sum() + (r.units - f.units.sum()) * min(0.0, ST._mark0(mk.get(r.key)) - r.price_each)
        if abs(J_lots - J) > 0.01 * max(1, len(ab)):
            raise AssertionError(f"admitted lots' J {J_lots} != store J {J}")
        need_p, need_f, F, ctab = cash(ab, af, w0, w1)
        held_units = ab.units.sum() - af.units.sum()
        rem = ab.units.values - ab.lot_id.map(af.groupby("lot_id").units.sum()).fillna(0).values
        held_cost = float((rem * ab.price_each.values).sum())             # stock still held at the end, at cost
        out.append(dict(hours=hours, table=tab, cap=cap, delay_min=delay, shop=lst, buys=len(ab),
                        units=ab.units.sum(), sold=af.units.sum(), held_units=held_units, held_cost=held_cost,
                        spent=ab.cost.sum(), proceeds=af.proceeds.sum(), realized=af.pnl.sum(), J=J,
                        J_per_24h=J * 24 / hours, realized_per_24h=af.pnl.sum() * 24 / hours,
                        max_cycle_A=float(F.iloc[0]), max_cycle_B=float(F.iloc[1]),
                        need_perfect=need_p, need_float=need_f, need_perfect_nx=need_p / NX_RATE,
                        need_float_nx=need_f / NX_RATE, _cycles=ctab))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", default="auto", choices=("auto", "24", "12"))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(mm_out(), "capital_scenarios.csv" + (
        "." + ST.mm_paths.TAG if ST.mm_paths.TAG else "")))
    ap.add_argument("--cycles", action="store_true", help="also print each scenario's cycle table")
    args = ap.parse_args(argv)
    hours_try = [24, 12] if args.hours == "auto" else [int(args.hours)]
    with ProcessPoolExecutor(args.workers) as ex:
        for hours in hours_try:
            jobs = [(hours, t, c, d, b) for t in TABLES for c in CAPS for d in DELAYS for b in ST.B_VALUES]
            R = dict(ex.map(job, jobs))
            bad = {k: v for k, v in R.items() if isinstance(v, str)}
            if not bad:
                break
            print(f"last {hours} h: NOT MEASURABLE ({next(iter(bad.values()))})", flush=True)
        else:
            sys.exit("no window is measurable on this snapshot")
    it = next(iter(R.values()))[0].set_index("key")
    stack = ST.stackable(it.index)
    kind = ST.kind_of(it.group.to_dict(), stack)
    rows = []
    for t in TABLES:
        for c in CAPS:
            for d in DELAYS:
                rows += scenario(R, hours, t, c, d, kind, stack)
    name, days = WIN_OF_HOURS[hours]
    print(f"\nsnapshot T = {engine.T_END:.6f}; run window = last {hours} h [T-{days:g}, T]; fill table "
          f"{os.path.basename(ST.fill_table_path(hours))} (cutoff = the window's start); fair_v3 t_fit = the window's "
          f"start; b per kind {ST.B_KIND}; NX at {NX_RATE} mesos/NX"
          + ("" if hours == 24 else "; 24 h profit = the 12 h figure x 2"))
    df = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in rows])
    show = df[["table", "shop", "cap", "delay_min", "buys", "spent", "proceeds", "held_cost", "realized", "J",
               "J_per_24h", "max_cycle_A", "max_cycle_B", "need_perfect", "need_perfect_nx", "need_float",
               "need_float_nx"]]
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    for (t, s), g in show.groupby(["table", "shop"], sort=False):
        print(f"\n=== fill table {t}, shop list {s} ===")
        print(g.drop(columns=["table", "shop"]).round(0).to_string(index=False, float_format=lambda v: f"{v:,.0f}"))
    if args.cycles:
        for r in rows:
            print(f"\n{r['table']} / {r['shop']} / cap {r['cap']} / delay {r['delay_min']} min:")
            print(r["_cycles"].round(0).astype(int).to_string())
    tmp = args.out + f".tmp{os.getpid()}"
    df.to_csv(tmp, index=False)
    os.replace(tmp, args.out)
    ST.write_meta(args.out, hours=hours, window=[engine.T_END - days, engine.T_END], caps=list(CAPS),
                  delays=list(DELAYS), cycle_h=CYCLE * 24, nx_rate=NX_RATE)
    print(f"\n-> {args.out}")


def mm_out():
    return ST.mm_paths.work_dir(HERE, "optimize")


if __name__ == "__main__":
    main()

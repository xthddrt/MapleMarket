"""The Scalp strategy (research/optimize/strategy.py: owner's pricing per kind, cap, 18-slot store) under different
selling (fill) models, previous and recent 12 h, each window its own run scored on its own data:
  A_rank      : the Scalp tab's: each sale >= our ask gives us p(k) of its units, k = cheaper live offers (fill_check.py)
  A_rank opt  : the same at the upper end of p(k)'s 90% interval
  C2_any      : market-wide price-time queue (cheaper/equal offers sell first)
  A_any x1.0  : every sold/partial sale at >= our ask after we list fills us (up to its units)
  A_any x0.48 / x0.25 : the old constant shares (code review 1.1: per-interval probabilities, overstated ~4x)
"J store top25" is shown for the recent window only, with the item list ranked on the previous window (code review
1.2; forward out of sample). An A_rank run whose window has no usable fill table is printed as "not measurable"."""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import strategy as ST  # noqa: E402

FILLS = {"A_rank (Scalp tab)": dict(ST.FILL), "A_rank optimistic": dict(ST.FILL), "C2_any (queue)": dict(fill="C2_any"),
         "A_any x1.0 (owner rule)": dict(fill="A_any", fill_scale=1.0),
         "A_any x0.48 (old)": dict(fill="A_any", fill_scale=0.48), "A_any x0.25 (old)": dict(fill="A_any", fill_scale=0.25)}
WIN = {n: (a, b) for n, _, a, b, _ in ST.windows()}
_d = None


def job(x):
    global _d
    f, b, w = x
    if _d is None:
        _d = engine.load_data(key_start=min(a for a, _ in WIN.values()))
    s, e = WIN[w]
    try:
        table = ST.load_table(w, optimistic="optimistic" in f) if f.startswith("A_rank") else None
        r = engine.run(_d, dict(ST.config(b, s, e, table), **FILLS[f]))
    except ST.NotMeasurable:
        return f, b, w, None, None, None
    return f, b, w, r["items"][["key", "name", "group", "units_bought", "units_sold", "realized", "net_mark_le_cost", "mark_per_unit_end"]], \
        r["buys"][["key", "lot_id", "t", "units", "price_each"]], r["fills"][["lot_id", "t_credit", "units", "pnl"]]


if __name__ == "__main__":
    jobs = [(f, b, w) for f in FILLS for b in ST.B_VALUES for w in WIN]
    with ProcessPoolExecutor(4) as ex:
        R = {(f, b, w): (it, bu, fl) for f, b, w, it, bu, fl in ex.map(job, jobs)}
    it0 = next(v for v in R.values() if v[0] is not None)[0].set_index("key")
    stack = ST.stackable(it0.index)
    kind = ST.kind_of(it0.group.to_dict(), stack)

    def cands(f, w):
        c, ub, us = [], 0.0, 0.0
        for b in ST.B_VALUES:
            it, bu, fl = R[(f, b, w)]
            keys = ST.keys_of(kind, b)
            bb = bu[bu.key.isin(keys)]
            ff = fl[fl.lot_id.isin(set(bb.lot_id))]
            c += ST.candidates(bb, ff, dict(zip(it.key, it.mark_per_unit_end)), stack, WIN[w][1])
            x = it[it.key.isin(keys)]
            ub, us = ub + x.units_bought.sum(), us + x.units_sold.sum()
        return c, us / max(ub, 1)
    ok = lambda f, w: all(R[(f, b, w)][0] is not None for b in ST.B_VALUES)   # noqa: E731
    print(f"{'fill model':28s} {'window':7s} {'J unlimited':>14s} {'J store top25*':>16s} {'sell-through':>12s}")
    for f in FILLS:
        for w in WIN:
            if not ok(f, w):
                print(f"{f:28s} {w:7s} {'not measurable':>14s}")
                continue
            c, st = cands(f, w)
            if w != "recent":
                Jst = "n/a (later list)"
            elif not ok(f, "prev"):
                Jst = "not measurable"
            else:
                rk = ST.rank_items(cands(f, "prev")[0])
                Jst = f"{ST.store_fcfs(c, {x[1] for x in rk[:25]})[0]:,.0f}"
            print(f"{f:28s} {w:7s} {sum(x.J for x in c):>14,.0f} {Jst:>16s} {st:>11.0%}")
    print("* recent window only: the 25 items ranked on the previous window (J per slot-hour there); forward, out of "
          "sample")

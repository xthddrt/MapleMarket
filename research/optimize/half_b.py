"""Owner's pricing (2026-10-10): buy at fair*10^(-b*sigma), sell at fair*10^(+b/2*sigma) (no 'lowest offer - 1' cap;
never below cost/0.97), one factor b per kind; compared with the earlier scalp pricing (sell at min(fair*10^(0.5
sigma), lowest offer - 1)) under several selling models, in the previous and the recent 12 h. The rest is the Scalp
strategy (research/optimize/strategy.py: cap, delay 0, stackable rule, the windows).

Each window is its own run, scored on its own data (code review 1.3 / 1.11: buys, sales, reprices and the end mark up
to the window's end; fair_v3 and the A_rank fill table fitted before its start). "J store top 25" is shown for the
recent window only, with the item list ranked on the previous window (review 1.2, forward out of sample; a list
taken from the later window for the previous row would use future data). The per-kind b is chosen on the previous
window by that kind's J (unlimited slots) and scored on the recent window, the next 12 h (no peeking). An A_rank run
whose window has no usable fill table (strategy.NotMeasurable) is printed as "not measurable".

    .venv/bin/python research/optimize/half_b.py [--fills rank,rank_opt,queue]
    (--fills 25%,35%: the old constant-share variants that half_b_low.py ran)
"""
import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import strategy as ST  # noqa: E402

B_GRID = (0.5, 0.75, 1.0, 1.5)
# selling models: A_rank (the Scalp tab's; "rank_opt": its optimistic table), the market-wide queue, and the old
# constant per-sale shares (kept to reproduce earlier tables; review 1.1: 0.35-0.48 overstate fills ~4x)
FILLS = {"rank": dict(ST.FILL), "rank_opt": dict(ST.FILL), "queue": dict(fill="C2_any"),
         "every": dict(fill="A_any", fill_scale=1.0), "48%": dict(fill="A_any", fill_scale=0.48),
         "35%": dict(fill="A_any", fill_scale=0.35), "25%": dict(fill="A_any", fill_scale=0.25)}
LABEL = {"rank": "A_rank p(k)", "rank_opt": "A_rank p(k) optimistic", "queue": "queue (C2_any)",
         "every": "every sale >= ask", "48%": "48% of sales >= ask", "35%": "35% of sales >= ask",
         "25%": "25% of sales >= ask"}
WIN = {n: (a, b) for n, _, a, b, _ in ST.windows()}
_d = None


def job(x):
    global _d
    pricing, fill, b, w = x
    if _d is None:
        _d = engine.load_data(key_start=min(a for a, _ in WIN.values()))
    w0, w1 = WIN[w]
    try:
        table = ST.load_table(w, optimistic=(fill == "rank_opt")) if fill.startswith("rank") else None
        cfg = dict(ST.config(b, w0, w1, table), **FILLS[fill], b=(b / 2 if pricing == "owner" else 0.5),
                   ask_cap=(pricing != "owner"))
        r = engine.run(_d, cfg)
    except ST.NotMeasurable:
        return pricing, fill, b, w, None, None, None
    return pricing, fill, b, w, r["items"][["key", "group", "units_bought", "units_sold", "net_mark_le_cost", "mark_per_unit_end"]], \
        r["buys"][["key", "lot_id", "t", "units", "price_each"]], r["fills"][["lot_id", "t_credit", "units", "pnl", "ask"]]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fills", default="rank,rank_opt,queue", help=f"comma list of {list(FILLS)}")
    fills = ap.parse_args(argv).fills.split(",")
    bad = [f for f in fills if f not in FILLS]
    if bad:
        ap.error(f"unknown fills {bad}")
    jobs = [(p, f, b, w) for p in ("owner", "current") for f in fills for b in B_GRID for w in WIN
            if not (p == "current" and b not in ST.B_VALUES)]
    with ProcessPoolExecutor(4) as ex:
        R = {(p, f, b, w): (it, bu, fl) for p, f, b, w, it, bu, fl in ex.map(job, jobs)}
    it0 = next(v for v in R.values() if v[0] is not None)[0].set_index("key")
    stack = ST.stackable(it0.index)
    kind = ST.kind_of(it0.group.to_dict(), stack)
    other = {"prev": "recent", "recent": "prev"}

    def measured(p, f, w, b_of):
        return all(R[(p, f, b, w)][0] is not None for b in set(b_of.values()))

    def cands(p, f, w, b_of):
        c, ub, us = [], 0.0, 0.0
        for b in set(b_of.values()):
            it, bu, fl = R[(p, f, b, w)]
            keys = {k for k, v in kind.items() if b_of[v] == b}
            bb = bu[bu.key.isin(keys)]
            ff = fl[fl.lot_id.isin(set(bb.lot_id))]
            c += ST.candidates(bb, ff, dict(zip(it.key, it.mark_per_unit_end)), stack, WIN[w][1])
            x = it[it.key.isin(keys)]
            ub += x.units_bought.sum()
            us += x.units_sold.sum()
        return c, us / max(ub, 1)

    def evaluate(p, f, w, b_of):
        """(J unlimited, J store top 25 or a reason, sell-through); the store only forward: recent, list from prev."""
        if not measured(p, f, w, b_of):
            return None, "not measurable", None
        c, st = cands(p, f, w, b_of)
        if w != "recent":
            store = "n/a (later list)"
        elif not measured(p, f, "prev", b_of):
            store = "not measurable"
        else:
            rk = ST.rank_items(cands(p, f, "prev", b_of)[0])            # the list from the previous window
            store = f"{ST.store_fcfs(c, {z[1] for z in rk[:25]})[0]:,.0f}"
        return sum(z.J for z in c), store, st

    def line(lab, f, w, u, s, st):
        print(f"{lab:44s} {LABEL[f]:24s} {w:7s} {'not measurable' if u is None else f'{u:,.0f}':>14s} {s:>16s} "
              f"{'' if st is None else f'{st:.0%}':>9s}")
    kinds_b = "/".join(f"{ST.B_KIND[k]:g}" for k in ST.KINDS)
    print(f"{'pricing':44s} {'selling model':24s} {'window':7s} {'J unlimited':>14s} {'J store top25*':>16s} {'sell-thru':>9s}")
    for f in fills:
        cur = dict(ST.B_KIND)
        for p, lab in (("current", f"current: b-kind {kinds_b}, ask capped"), ("owner", "owner: same b, sell +b/2, no cap")):
            for w in WIN:
                line(lab, f, w, *evaluate(p, f, w, cur))
        # b per kind chosen on prev by that kind's J (unlimited slots), applied to recent
        if not all(R[("owner", f, b, "prev")][0] is not None for b in B_GRID):
            print(f"{'owner, b per kind chosen on prev':44s} {LABEL[f]:24s} {'recent':7s} not measurable (prev)")
            continue
        best = {}
        for kd in ST.KINDS:
            sc = {}
            for b in B_GRID:
                it, bu, fl = R[("owner", f, b, "prev")]
                keys = {k for k, v in kind.items() if v == kd}
                bb = bu[bu.key.isin(keys)]
                ff = fl[fl.lot_id.isin(set(bb.lot_id))]
                sc[b] = sum(z.J for z in ST.candidates(bb, ff, dict(zip(it.key, it.mark_per_unit_end)), stack,
                                                       WIN["prev"][1]))
            best[kd] = max(sc, key=sc.get)
        line("owner, b per kind chosen on prev " + str(best), f, "recent", *evaluate("owner", f, "recent", best))
    print("* recent window only: the 25 items ranked on the previous window (J per slot-hour there); forward, out of "
          "sample")


if __name__ == "__main__":
    main()

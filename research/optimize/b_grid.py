"""Code review item 25, for the owner (a report, nothing is changed): the per-kind b grid, walk-forward.

For each kind (stackable / NX piece / equip piece) and each b in B_GRID (0.5, 0.75, 1.0, 1.5): the owner's pricing
(buy at fair x 10^(-b sigma), sell at fair x 10^(+b x strategy.SELL_FRAC sigma), no 'lowest offer - 1' cap, never below cost / 0.97,
cap 20,000 at cost, delay 0; strategy.config), fill A_rank, fair_v3 and the fill table both fitted before each
window's start, each window its own run scored on its own data (horizon_end = the window's end). J per kind = the
Scalp tab's J (strategy.candidates: fills' P&L after the 3% fee + min(0, mark - cost) for leftovers; unlimited slots).
The b of each kind is CHOSEN on the earlier window (the largest J there) and SCORED on the later one (walk-forward:
nothing from the later window is used to choose). Compared on the later window with the owner's current b per kind
(strategy.B_KIND) and, labelled hindsight, with the later window's own best b per kind. Also the 18 / 25-slot store
on the later window with the item list ranked on the earlier window (strategy.rank_items; out of sample).

Splits:
  scalp   the Scalp tab's windows: previous 12 h [T-1, T-0.5) (table T-24h) -> recent 12 h [T-0.5, T] (table T-12h)
  6h+6h   inside the hours the scraper covered fully (the previous 12 h has no usable table while the snapshot's
          first day is a partial pilot): [T-12h, T-6h) (table T-12h) -> [T-6h, T] (table T-6h)
  and two more over all ~19 h of full coverage (SPLITS). The tables other than T-24h and T-12h are fitted here by
  fill_check.py (fill_table_T-<h>h.json; the same rules as the Scalp tables).
A window whose table is not usable, or whose run reaches a thin bin, is "not measurable" (strategy.NotMeasurable).

    .venv/bin/python research/optimize/b_grid.py [--workers 3] [--no-fit]
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import mm_paths  # noqa: E402
import strategy as ST  # noqa: E402

B_GRID = (0.5, 0.75, 1.0, 1.5)
T = engine.T_END
H = 1 / 24
# split: [(window name, start, end, table hours before T)] earlier window first
SPLITS = {"scalp": [("prev12", T - 24 * H, T - 12 * H, 24), ("recent12", T - 12 * H, T, 12)],
          "6h+6h": [("prev6", T - 12 * H, T - 6 * H, 12), ("recent6", T - 6 * H, T, 6)],
          # all ~19 h of full coverage (owner, 2026-10-10): one more 6 h step before, and one 9 h + 9 h step
          "6h step1": [("w18-12", T - 18 * H, T - 12 * H, 18), ("w12-6", T - 12 * H, T - 6 * H, 12)],
          "9h+9h": [("w18-9", T - 18 * H, T - 9 * H, 18), ("w9-0", T - 9 * H, T, 9)]}
TABLES = ("main", "optimistic")
_d = None


def load_table(hours, w0, optimistic=False):
    """strategy.load_table's checks for a table by its hours: this snapshot's fingerprint (lean aside), cutoff = the
    window's start; optimistic: p + OPT_Z se."""
    path = ST.fill_table_path(hours)
    t = engine.load_fill_table(path)           # (raises NotMeasurable for a table fill_check marked not valid)
    now = mm_paths.fingerprint(mm_paths.DB)
    diff = sorted(k for k in set(now) | set(t["fingerprint"])
                  if k not in ST.FIT_FIELDS_SKIP and now.get(k) != t["fingerprint"].get(k))
    if diff:
        raise RuntimeError(f"{path} was fitted on another snapshot ({diff}): run fill_check.py")
    if abs(t["cutoff"] - w0) > 1e-6:
        raise RuntimeError(f"{path}: cutoff {t['cutoff']:.6f} is not the window's start {w0:.6f}")
    if optimistic:
        t = dict(t, p=[min(1.0, p + ST.OPT_Z * (se or 0.0)) for p, se in zip(t["p"], t["se"])],
                 variant=f"p + {ST.OPT_Z} se")
        t.pop("_path", None)
    return t


_KIND = None


def _kind():
    """{key: kind} of the loaded data (for strategy's units cap)."""
    global _KIND
    if _KIND is None:
        _KIND = ST.kinds(_d)[0]
    return _KIND


def job(x):
    global _d
    split, wname, tab, b = x
    _, w0, w1, hours = next(w for w in SPLITS[split] if w[0] == wname)
    if _d is None:
        _d = engine.load_data(key_start=T - 1.0)
    try:
        table = load_table(hours, w0, optimistic=(tab == "optimistic"))
        r = engine.run(_d, ST.config(b, w0, w1, table, kind=_kind()))
    except ST.NotMeasurable as e:
        return x, getattr(e, "reason", str(e))
    if r["fair_cutoff"] is None or r["fair_cutoff"] > w0 + 1e-9:
        raise AssertionError(f"fair fitted up to {r['fair_cutoff']}, after the window's start {w0}")
    return x, (r["items"][["key", "group", "units_bought", "units_sold", "mark_per_unit_end"]],
               r["buys"][["key", "lot_id", "t", "units", "price_each"]],
               r["fills"][["lot_id", "t_credit", "units", "pnl"]])


def fit_tables():
    for h in sorted({w[3] for s in SPLITS.values() for w in s} - {12, 24}):   # (12 and 24: the refresh's own)
        out = ST.fill_table_path(h)
        r = subprocess.run([sys.executable, os.path.join(HERE, "fill_check.py"), "--cutoff-h-before-end", f"{h:g}",
                            "--no-pickle", "--out", out], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"fill_check T-{h:g}h failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
        print("\n".join(r.stdout.splitlines()[:12]), flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--no-fit", action="store_true", help="use the T-6h table already written")
    ap.add_argument("--out", default=os.path.join(mm_paths.work_dir(HERE, "optimize"),
                                                  "b_grid.csv" + ("." + mm_paths.TAG if mm_paths.TAG else "")))
    args = ap.parse_args(argv)
    if not args.no_fit:
        fit_tables()
    jobs = [(s, w[0], t, b) for s, ws in SPLITS.items() for w in ws for t in TABLES for b in B_GRID]
    with ProcessPoolExecutor(args.workers) as ex:
        R = dict(ex.map(job, jobs))
    it0 = next(v for v in R.values() if not isinstance(v, str))[0].set_index("key")
    stack = ST.stackable(it0.index)
    kind = ST.kind_of(it0.group.to_dict(), stack)

    def cands(split, wname, tab, b_of):
        """Candidates of window wname with b per kind b_of; None when a needed run is not measurable."""
        w1 = next(w for w in SPLITS[split] if w[0] == wname)[2]
        out, ub, us = [], 0.0, 0.0
        for b in set(b_of.values()):
            v = R[(split, wname, tab, b)]
            if isinstance(v, str):
                return None, v, None
            it, bu, fl = v
            keys = {k for k, kd in kind.items() if b_of[kd] == b}
            bb = bu[bu.key.isin(keys)]
            out += ST.candidates(bb, fl[fl.lot_id.isin(set(bb.lot_id))], dict(zip(it.key, it.mark_per_unit_end)),
                                 stack, w1)
            x = it[it.key.isin(keys)]
            ub += x.units_bought.sum()
            us += x.units_sold.sum()
        return out, None, (us / ub if ub else None)

    rows = []
    for split, ((e_name, e0, e1, eh), (l_name, l0, l1, lh)) in SPLITS.items():
        print(f"\n######## split {split}: choose on {e_name} [T-{(T - e0) * 24:.0f}h, T-{(T - e1) * 24:.0f}h) "
              f"(table T-{eh}h) -> score on {l_name} [T-{(T - l0) * 24:.0f}h, T] (table T-{lh}h)")
        for tab in TABLES:
            grid = {}
            for wname in (e_name, l_name):
                for kd in ST.KINDS:
                    for b in B_GRID:
                        c, why, st = cands(split, wname, tab, {k: b for k in ST.KINDS})
                        J = None if c is None else sum(z.J for z in c if kind[z.key] == kd)
                        grid[(wname, kd, b)] = J
                        rows.append(dict(split=split, table=tab, window=wname, kind=kd, b=b, J=J,
                                         not_measurable=why))
            print(f"\n--- fill table {tab}: J per kind (unlimited slots) by b ---")
            for wname in (e_name, l_name):
                g = pd.DataFrame({kd: {b: grid[(wname, kd, b)] for b in B_GRID} for kd in ST.KINDS}).astype(float)
                g.index.name = f"{wname}: b"
                print(g.to_string(float_format=lambda v: f"{v:,.0f}", na_rep="not measurable"))
            if any(grid[(e_name, kd, b)] is None for kd in ST.KINDS for b in B_GRID):
                print(f"{e_name} not measurable: no walk-forward choice on this split "
                      f"({next(r['not_measurable'] for r in rows if r['split'] == split and r['window'] == e_name)})")
                continue
            chosen = {kd: max(B_GRID, key=lambda b: grid[(e_name, kd, b)]) for kd in ST.KINDS}
            hind = ({kd: max(B_GRID, key=lambda b: grid[(l_name, kd, b)]) for kd in ST.KINDS}
                    if all(grid[(l_name, kd, b)] is not None for kd in ST.KINDS for b in B_GRID) else None)
            print(f"chosen on {e_name}: {chosen}")
            for lab, b_of in (("owner's current b " + str(ST.B_KIND), ST.B_KIND),
                              ("walk-forward (chosen on " + e_name + ") " + str(chosen), chosen),
                              ("hindsight (best on " + l_name + " itself) " + str(hind), hind)):
                if b_of is None:
                    print(f"  {lab}: not measurable")
                    continue
                c, why, st = cands(split, l_name, tab, b_of)
                ce, _, _ = cands(split, e_name, tab, b_of)
                if c is None or ce is None:
                    print(f"  {lab}: not measurable ({why})")
                    continue
                rk = ST.rank_items(ce)
                stores = {n: ST.store_fcfs(c, {z[1] for z in rk[:n]})[0] for n in (18, 25)}
                perk = {kd: sum(z.J for z in c if kind[z.key] == kd) for kd in ST.KINDS}
                Jt = sum(perk.values())
                print(f"  {lab}:\n      {l_name} J {Jt:,.0f} (" + ", ".join(f"{k} {v:,.0f}" for k, v in perk.items())
                      + f"); sell-through {st:.0%}; store top 18 {stores[18]:,.0f}, top 25 {stores[25]:,.0f} "
                        f"(list ranked on {e_name})")
                rows.append(dict(split=split, table=tab, window=l_name, kind="ALL: " + lab.split(" {")[0],
                                 b=str(b_of), J=Jt, store18=stores[18], store25=stores[25], sell_through=st))
    df = pd.DataFrame(rows)
    tmp = args.out + f".tmp{os.getpid()}"
    df.to_csv(tmp, index=False)
    os.replace(tmp, args.out)
    ST.write_meta(args.out, splits={s: [(n, a, b, h) for n, a, b, h in ws] for s, ws in SPLITS.items()},
                  b_grid=list(B_GRID))
    print(f"\n-> {args.out}")


if __name__ == "__main__":
    main()

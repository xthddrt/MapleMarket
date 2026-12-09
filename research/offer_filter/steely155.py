"""The lines compared with a Steely worth a 15.5M fair (owner, 2026-12-08): our list 15,499,999, 15,034,999 after the fee.
    .venv/bin/python steely155.py <market.npz>"""
import datetime as D
import sys

import numpy as np

Z = np.load(sys.argv[1])
V = [str(v) for v in Z["variants"]]
STEELY, SELL = 2070005, 0.97 * 15_499_999
T0 = int(D.datetime(2026, 12, 9, 0, 20, tzinfo=D.timezone.utc).timestamp() * 1000)
u, t, item, pe, units = Z["uni"] == 0, Z["t"], Z["item"], Z["pe"], Z["units"]
p_old = units * (Z["value"] - pe)
p_new = np.where(item == STEELY, units * (SELL - pe), p_old)
pre, cr, st = u & (t < T0), u & (t >= T0), u & (item == STEELY)
M = lambda x: f"{x / 1e6:+.1f}M"   # noqa: E731
print(f"{'line':<12} {'26 days before':>14} {'crash night, later sales':>25} {'crash night, Steely 15.5M':>26} {'27 days, Steely 15.5M':>22}   Steely bought")
for nm, a in [("no filter", np.ones(len(t), bool))] + [(n, Z["acc"][:, V.index(n)]) for n in ("b 0.95", "b 0.90", "b 0.875", "b 0.87", "b 0.85", "b 0.80")]:
    s = st & a
    got = ", ".join(f"{c} x {p / 1e6:.1f}M" for p, c in sorted({float(x): int((pe[s] == x).sum()) for x in np.unique(pe[s])}.items()))
    print(f"{nm:<12} {M(p_old[pre & a].sum()):>14} {M(p_old[cr & a].sum()):>25} {M(p_new[cr & a].sum()):>26} {M(p_new[(pre | cr) & a].sum()):>22}   "
          f"{int(s.sum())} ({M(p_new[s].sum())}; by later sales {M(p_old[s].sum())}): {got}")
    if nm in ("b 0.85", "b 0.87"):
        o = cr & a & ~st
        print(f"{'':<12} crash night without Steely: {int(o.sum())} orders, {pe[o].sum() / 1e6:.1f}M spent, {M(p_old[o].sum())}")

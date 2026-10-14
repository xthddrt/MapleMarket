"""Highest price paid / fair for each rule (M=1M, s=1 and 2), to check the rules against the proposals' tables."""
import sys; sys.dont_write_bytecode = True
import pandas as pd
from sim import prep
import rules as R
P = prep(); ph = P['phys']['pooled']
rs = R.all_rules(ph)
def pmax(r, kind, F, ctx):
    lo, hi = 0.0, 0.75 * F
    if r(kind, F, hi, 1, ctx) <= 0 and r(kind, F, 1.0, 1, ctx) <= 0: return None
    # scan (rules are monotone in price except rounding): highest p that buys
    best = None
    for i in range(1, 1501):
        p = hi * i / 1500
        if r(kind, F, p, 1, ctx) > 0: best = p
    return best
Fs = [2e3, 5e3, 1e4, 2e4, 5e4, 1e5, 2.5e5, 5e5, 1e6]
for s in (1, 2):
  for name in ['CUR_live(M=500k)', 'CUR_realM', 'P1_noSpeed', 'P2_sim', 'P3_fixedH']:
    for kind in ('scroll', 'nx'):
        ctx = dict(M=1e6, s=s, h_nx=6.93, h_sc=5.83, two_stores=False)
        row = [pmax(rs[name], kind, F, ctx) for F in Fs]
        print(f"s{s} {name:18s} {kind:6s}", ' '.join('never' if v is None else f'{v/F:.3f}' for v, F in zip(row, Fs)))

"""speed_by_price.py's measure for the dear items: hours to sell a single unit by price / fair, by the row's fair (owner,
2026-12-01: "show me the stats of hours to sell for different price/fair for the most dear items").

    <repo>/.venv-research/bin/python speed_dear.py <repo> <fair_web folder>

The same rows and the same reading (the share already sold when the shop was first read; the first reading's mean age
per kind from ALL its rows at 0.94-0.99 of fair = 1.6 h there), split by the fair at the row's moment.
"""
import math, os, sqlite3, sys
from collections import defaultdict
import numpy as np

repo = os.path.abspath(sys.argv[1]); FW = sys.argv[2]
sys.path[:0] = [repo]
import buy_rule as BR, trade_items            # noqa: E402
from fair_item import assemble                # noqa: E402

E = [0.90, 0.95, 0.98, 1.00, 1.01, 1.02, 1.04, 1.08, 1.15, 1.30]
FB = [(0, 100e3), (100e3, 300e3), (300e3, 1e6), (1e6, 1e12)]
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
traded = trade_items.tradeable_ids(db, etc=True)
untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
kind_of = lambda i: "stat scrolls and Etc" if trade_items.is_etc(i) or (i // 10000 not in (207, 233) and (stack.get(i) or 1) > 1) else "NX"
C = defaultdict(lambda: np.zeros((2, len(E) - 1))); REF = defaultdict(lambda: np.zeros(2)); ITEMS = defaultdict(set)
for iid in sorted(set(traded) - untradable):
    if not os.path.exists(os.path.join(FW, "item", f"{iid}.json")):
        continue
    s = assemble(FW, str(iid))
    line = [(r[0], r[1]) for r in s["fair"] if r[1]]
    if len(s["sales"]) < BR.MIN_SALES or not line:
        continue
    ft, fv = (np.array(c, float) for c in zip(*line)); k = kind_of(iid)
    f = np.array([(r[0], r[3]) for r in s["sales"] if r[2] == "f" and r[4] == 1 and r[5] == 1 and r[3]], float).reshape(-1, 2)
    u = np.array([(r[0], r[2]) for r in s["quotes"] if r[3] == 1 and r[4] == 1 and r[2]], float).reshape(-1, 2)
    for j, x in enumerate((f, u)):
        if not len(x): continue
        i = np.searchsorted(ft, x[:, 0], "right") - 1; ok = i >= 0; F = fv[np.maximum(i, 0)][ok]; r = x[ok, 1] / F
        REF[k][j] += ((r >= 0.94) & (r < 0.99)).sum()
        for lo, hi in FB:
            m = (F >= lo) & (F < hi)
            if m.any():
                C[(k, lo)][j] += np.histogram(r[m], E)[0]; ITEMS[(k, lo)].add(iid)
for k in ("stat scrolls and Etc", "NX"):
    sref = REF[k][0] / REF[k].sum(); age = sref / ((1 - sref) * (math.log(2) / 1.6))
    for lo, hi in FB:
        m = C[(k, lo)]
        if m.sum() < 2000: continue
        base = m[0, 1] / m[:, 1].sum(); hb = base / (1 - base)
        print(f"\n{k}, fair {lo / 1e3:,.0f}k" + (f"-{hi / 1e3:,.0f}k" if hi < 1e11 else "+") + f": {int(m.sum()):,} single-unit rows of {len(ITEMS[(k, lo)])} items")
        print("  price / fair | rows | already sold at first sight | middle hours to sell | speed against 0.95-0.98")
        for j in range(len(E) - 1):
            n = m[:, j].sum()
            if n < 100: print(f"  {E[j]:.2f}-{E[j + 1]:.2f} | {int(n):>7,} | too few"); continue
            sh = m[0, j] / n
            print(f"  {E[j]:.2f}-{E[j + 1]:.2f} | {int(n):>7,} | {sh:5.1%} | {math.log(2) * (1 - sh) * age / sh if sh > 0 else float('inf'):6.1f} | x {(sh / (1 - sh)) / hb:4.2f}")

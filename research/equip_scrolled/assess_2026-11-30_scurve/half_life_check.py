"""Which half-life makes N tell most about how soon the market next buys? (owner, 2026-12-01: "you can check what half
life is best representative"). Per kind, for every offer of the 14 days: N at half-lives of 1 to 16 days against the
hours to the market's next sale of that item (equipment: of an identical copy); the rank correlation, nearer -1 better.

    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python half_life_check.py <repo> <cache dir> <equipment scratch> <lean state.db folder>
"""
import sqlite3, sys
import numpy as np, pandas as pd
import tabs_basic as TB
import speed_fit as SF
SS = TB.SS

HL = (1, 2, 4, 8, 16)
rank = lambda x: pd.Series(x).rank().values
corr = lambda a, b: float(np.corrcoef(rank(a), rank(b))[0, 1])
print("rank correlation of N with the hours to the market's next sale, by N's half-life in days (4 is live's): " + ", ".join(map(str, HL)))
for ki, name in ((0, "stat scrolls"), (1, "NX"), (2, "Etc")):
    rows = [(x[2][2:], SS.W0 + x[0] / 1440) for x in TB.C2 if x[1] == ki]
    h = np.array([SF.market_hours(k, t, 1) for k, t in rows]); ok = ~np.isnan(h); out = []
    for hl in HL:
        n = np.array([float((2.0 ** (-(t - SS.SALES[k][0][SS.SALES[k][0] <= t]) / hl)).sum()) for k, t in rows])
        out.append(corr(n[ok], h[ok]))
    print(f"  {name:12s} {ok.sum():5d} offers: " + ", ".join(f"{c:+.3f}" for c in out))
st = sqlite3.connect(f"file:{sys.argv[3]}/state.db?mode=ro", uri=True); R = pd.read_pickle(f"{sys.argv[3]}/rows_all.pkl").sort_values("t").drop_duplicates("cid"); R = R[R.next_h.notna()]
cache, N = {}, {hl: [] for hl in HL}
for (item, serial, seller), t in zip(R["copy"], R.t):
    c = st.execute("SELECT cell FROM e_copy WHERE item = ? AND serial = ? AND seller = ? LIMIT 1", (int(item), serial, seller)).fetchone()
    if c is None:
        for hl in HL: N[hl].append(np.nan)
        continue
    cell = c[0]
    if (item, cell) not in cache: cache[item, cell] = np.array([x[0] for x in st.execute("SELECT t FROM e_sale WHERE item = ? AND cell = ?", (int(item), cell))], float)
    s = cache[item, cell]; s = s[s < t]
    for hl in HL: N[hl].append(float((0.5 ** ((t - s) / (hl * 86400e3))).sum()))
ok = ~np.isnan(np.array(N[4]))
print(f"  {'equipment':12s} {ok.sum():5d} copies: " + ", ".join(f"{corr(np.array(N[hl])[ok], R.next_h.values[ok]):+.3f}" for hl in HL) + f"   (check: the rows' own N against the 4-day one here: {corr(np.array(N[4])[ok], R.N.values[ok]):+.3f})")

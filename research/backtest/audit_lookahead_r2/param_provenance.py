"""Were f's book parameters (q_pct, weight, book age) picked on the test window? Re-pick them on PRE-window sales
only (prediction of each sale's log10 price from data strictly before its seen_at), and compare with the test window."""
import sys, bisect
import numpy as np, pandas as pd
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine
data = engine.load_data()
rows = []
for key, kd in data["keys"].items():
    for i, (ts, lp) in enumerate(zip(kd.ts, kd.lp)):
        n = bisect.bisect_left(kd.ts, ts)
        if n < 5:
            continue
        S = kd.S_by_n[n]
        rec = dict(key=key, t=ts, y=lp, S=S, win=ts >= engine.T_START)
        for age in (1.5, 3.0, 6.0):
            b = engine.book_at(kd, ts, None, age)
            x = kd.blp[b]
            rec[f"nb_{age}"] = len(x)
            for q in (0.0, 0.1, 0.2, 0.3, 0.5):
                rec[f"Q_{age}_{q}"] = float(np.quantile(x, q)) if len(x) >= 3 else np.nan
        rows.append(rec)
D = pd.DataFrame(rows)
print("sales scored:", len(D), " pre-window:", int((~D.win).sum()), " window:", int(D.win.sum()))
out = []
for age in (1.5, 3.0, 6.0):
    for q in (0.0, 0.1, 0.2, 0.3, 0.5):
        for w in (0.4, 0.5, 0.6, 0.7, 0.8, 1.0):
            Q = D[f"Q_{age}_{q}"]
            f = np.where(Q.notna(), w * D.S + (1 - w) * Q, D.S)
            e = np.abs(f - D.y)
            out.append(dict(age=age, q=q, w=w, mae_pre=float(np.median(e[~D.win])), mae_win=float(np.median(e[D.win]))))
O = pd.DataFrame(out)
pd.set_option("display.width", 200)
print("\nbest 8 on PRE-window sales:"); print(O.sort_values("mae_pre").head(8).to_string(index=False))
print("\nbest 8 on WINDOW sales:"); print(O.sort_values("mae_win").head(8).to_string(index=False))
print("\nspec choice (3 h, 0.2, 0.6):"); print(O[(O.age == 3.0) & (O.q == 0.2) & (O.w == 0.6)].to_string(index=False))
print("rank of spec choice pre-window:", int((O.mae_pre < O[(O.age == 3.0) & (O.q == 0.2) & (O.w == 0.6)].mae_pre.iloc[0]).sum()) + 1, "of", len(O))

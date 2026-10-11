"""P&L of the fair-price parameter sets that are best on PRE-window data (vs the spec's window-best choice)."""
import sys
import pandas as pd
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine
data = engine.load_data()
cfgs = [dict(name="spec_3h_q0.2_w0.6"), dict(name="pre_best_6h_q0.2_w0.6", book_age_h=6.0),
        dict(name="pre_2nd_3h_q0.2_w0.7", w_sales=0.7), dict(name="q0.1", q_pct=0.1), dict(name="q0.3", q_pct=0.3)]
rows = []
for c in cfgs:
    r = engine.run(data, c)
    for t in engine.totals(r):
        rows.append(dict(run=c["name"], universe=t["universe"], buys=t["buys"], realized=round(t["realized"]), net=round(t["net"])))
print(pd.DataFrame(rows).to_string(index=False))

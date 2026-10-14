import pandas as pd, ast, sys
df = pd.concat([pd.read_csv(f) for f in sys.argv[1:]])
cand = {'k.25/15k/0': "('simple', 0.25, 15000, 0)", 'k.35/15k/0': "('simple', 0.35, 15000, 0)", 'k.30/15k/0': "('simple', 0.3, 15000, 0)",
        'k.2/15k/0': "('simple', 0.2, 15000, 0)", 'k.15/15k/0': "('simple', 0.15, 15000, 0)", 'k.4/15k/0': "('simple', 0.4, 15000, 0)",
        'k.25/8k/0': "('simple', 0.25, 8000, 0)", 'k.35/8k/0': "('simple', 0.35, 8000, 0)", 'k.25/0/0': "('simple', 0.25, 0, 0)", 'k.35/4k/0': "('simple', 0.35, 4000, 0)",
        'cur500k': "('cur', 500000)", 'cur1M': "('cur', 1000000)"}
rows = []
for st, g in df.groupby('setup'):
    g = g.set_index('rule')
    b = g.profit_h.idxmax()
    r = dict(setup=st.replace('"', ''), best=b.replace("'simple', ", ''), best_p=round(g.profit_h.max() / 1000, 1),
             se=round(g.loc[b, 'profit_se'] / 1000, 2), nx_h=round(g.loc[b, 'nx_h'], 2), swaps=round(g.loc[b, 'swaps_per_day'], 1),
             broke=round(g.loc[b, 'broke_share'], 2), unlisted=round(g.loc[b, 'unlisted_cost_avg'] / 1000), listed=round(g.loc[b, 'listed_slots_avg'], 1))
    for c, rk in cand.items():
        r[c] = round(g.loc[rk, 'profit_h'] / 1000, 1) if rk in g.index else None
    rows.append(r)
pd.set_option('display.width', 400); pd.set_option('display.max_columns', 40)
print(pd.DataFrame(rows).to_string(index=False))

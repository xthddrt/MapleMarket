"""Does location (channel, room) explain within-item sale prices? Pooled eta^2 vs a permutation baseline
(same group sizes, shuffled labels), items with >= 50 sales, fat-finger rows (10x off median) dropped."""
import numpy as np, pandas as pd
P = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/ad48b0fb-372b-44eb-a148-aea5db448e74/scratchpad/'
s = pd.read_pickle(P + 'sales.pkl')
s['lp'] = np.log10(s.price_each.clip(lower=0.001))
s = s[(s.lp - s.groupby('item_name').lp.transform('median')).abs() <= 1]
s = s[s.groupby('item_name').lp.transform('size') >= 50]
s['half'] = (s.t_seen >= 2461324.2639930556 - 0.5).astype(int)
s['hour'] = np.floor((s.t_seen - s.t_seen.min()) * 24 / 3).astype(int)   # 3-hour blocks
rng = np.random.default_rng(0)
def eta2(df, col, perm=False):
    tot = expl = 0.0
    for _, g in df.groupby('item_name'):
        lab = g[col].values
        if perm:
            lab = rng.permutation(lab)
        m = g.lp.mean()
        tot += ((g.lp - m) ** 2).sum()
        expl += (pd.Series(g.lp.values).groupby(lab).transform('mean') - m).pow(2).sum()
    return expl / tot
print(f'{len(s)} sales in {s.item_name.nunique()} items')
for col in ('channel', 'room', 'seller', 'hour', 'half', 'kind'):
    base = np.mean([eta2(s, col, True) for _ in range(5)])
    print(f'{col:8s} eta2 {eta2(s, col):.3f}   permutation baseline {base:.3f}')

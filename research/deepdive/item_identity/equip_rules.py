"""Non-weapon equipment: which stat delta should split the key? eta^2 (pooled within-item log-price variance
explained) and the share of rows taken out of the main bucket (fragmentation), by class, sales and quotes."""
import numpy as np, pandas as pd
import equip_keys as K
P = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/ad48b0fb-372b-44eb-a148-aea5db448e74/scratchpad/'
def eta2(e, col):
    tot = expl = 0.0
    for _, g in e.groupby('item_name'):
        m = g.lp.mean(); tot += ((g.lp - m) ** 2).sum()
        expl += (g.groupby(col).lp.transform('mean') - m).pow(2).sum()
    return expl / tot
for label, f in (('sales', 'equip_sales.pkl'), ('quotes', 'equip_quotes.pkl')):
    e = K.add_keys(pd.read_pickle(P + f))
    e = e[e.groupby('item_name').lp.transform('size') >= 20]
    sg = lambda x: np.sign(x).astype(int)
    e['r_total'] = sg(e.d_total); e['r_primary'] = sg(e.d_primary); e['r_attack'] = sg(e.att)
    e['r_def'] = sg(e.deltas.str.contains('weapon_def') * 0 + e.d_total - e.d_primary)  # non-primary part
    e['r_hybrid'] = np.where(e.cls == 'weapon', e.r_attack, np.where(e.cls == 'shield', e.r_total, e.r_primary))
    rows = []
    for c in ['weapon', 'shield', 'armor', 'accessory', 'gloves']:
        sub = e[e.cls == c]
        r = dict(cls=c, rows=len(sub), items=sub.item_name.nunique())
        for col in ('r_attack', 'r_primary', 'r_total', 'r_hybrid'):
            r[col] = round(eta2(sub, col), 3)
            r[col + '_split'] = round((sub[col] != 0).mean(), 3)
        rows.append(r)
    print(f'== {label}'); print(pd.DataFrame(rows).to_string(index=False))

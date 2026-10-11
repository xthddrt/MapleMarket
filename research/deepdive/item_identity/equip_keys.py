"""Compare candidate equipment item keys by how much within-key log-price dispersion they leave.

Keys (all within item_name):
  name        name only
  clean       clean (every stat == base) vs not
  sgn_total   sign of the total stat delta (minus / even / plus)
  main        weapons: sign of attack delta (magic attack for wands/staffs); others: sign of total delta
  main_cap    weapons: attack delta capped to [-2, +3]; others: sign of total delta
  hedonic     log price minus a per-item slope * total delta (slope fit on the *other* rows, leave-one-out
              is approximated by fitting on the history before the test window and evaluating in it)
Metric: pooled within-key MAD (x1.4826) of log10 price_each, and the share of rows in keys with
>= 5 rows (fragmentation cost), for sales and for distinct quotes; by item class.
"""
import numpy as np
import pandas as pd

P = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/ad48b0fb-372b-44eb-a148-aea5db448e74/scratchpad/'
OUT = '/Users/sallyliu/MapleMarket/research/deepdive/item_identity/'
WEAPONS = {"One-handed Sword", "Two-handed Sword", "One-handed Axe", "Two-handed Axe", "One-handed Blunt Weapon",
           "Two-handed Blunt Weapon", "Spear", "Polearm", "Bow", "Crossbow", "Claw", "Dagger", "Wand", "Staff",
           "Knuckle", "Gun"}
MAGIC = {"Wand", "Staff"}
T_TEST = 2461324.2639930556 - 0.5


def cls(t):
    if t in WEAPONS:
        return 'weapon'
    if t in ('Earrings', 'Pendant', 'Ring', 'Face Accessory', 'Eye Accessory', 'Belt', 'Medal', 'Shoulder'):
        return 'accessory'
    if t == 'Shield':
        return 'shield'
    if t == 'Gloves':
        return 'gloves'
    return 'armor'


def add_keys(e):
    e = e[~e.outlier].copy()
    e['cls'] = e.item_type.map(cls)
    att = np.where(e.item_type.isin(MAGIC), e.d_matk, e.d_watk)
    e['att'] = att
    sg = lambda x: np.sign(x).astype(int).astype(str)
    e['k_name'] = 'all'
    e['k_clean'] = e.clean.astype(int).astype(str)
    e['k_sgn_total'] = sg(e.d_total)
    e['k_main'] = np.where(e.cls == 'weapon', 'a' + sg(att), 't' + sg(e.d_total))
    e['k_main_cap'] = np.where(e.cls == 'weapon', 'a' + pd.Series(np.clip(att, -2, 3)).astype(int).astype(str).values,
                               't' + sg(e.d_total))
    return e


def mad(x):
    return 1.4826 * np.median(np.abs(x - np.median(x)))


def evaluate(e, key, min_item=20):
    """pooled within-(item,key) MAD of log price, weighted by rows; share of rows in cells with >=5 rows."""
    num = den = 0.0
    big = 0
    for (_, _), g in e.groupby(['item_name', key]):
        if len(g) >= 5:
            big += len(g)
            num += mad(g.lp.values) * len(g)
            den += len(g)
    return num / den if den else np.nan, big / len(e)


def hedonic(e, min_n=20):
    """Per-item slope of log price on the 'main' delta (attack for weapons, total otherwise), fit on rows
    before the test window, applied to rows in it: residual dispersion out of sample."""
    out = []
    for name, g in e.groupby('item_name'):
        x = np.where(g.cls == 'weapon', g.att, g.d_total).astype(float)
        tr = (g.t_ref < T_TEST).values
        if tr.sum() < min_n or (~tr).sum() < 5 or np.std(x[tr]) == 0:
            continue
        b = np.polyfit(x[tr], g.lp.values[tr], 1)[0]
        b = float(np.clip(b, 0, 0.3))        # a better roll is never worth less; cap at 2x per point
        te = ~tr
        out.append(dict(item=name, cls=g.cls.iloc[0], slope=b, n_te=te.sum(),
                        mad_name=mad(g.lp.values[te]), mad_hed=mad(g.lp.values[te] - b * x[te])))
    return pd.DataFrame(out)


def main():
    es = pd.read_pickle(P + 'equip_sales.pkl'); es['t_ref'] = es.t_seen
    eq = pd.read_pickle(P + 'equip_quotes.pkl'); eq['t_ref'] = eq.t
    lines = []
    for label, e in (('sales', es), ('quotes', eq)):
        e = add_keys(e)
        n_by_item = e.groupby('item_name').lp.transform('size')
        e = e[n_by_item >= 20]
        lines.append(f'\n== {label}: {len(e)} rows in {e.item_name.nunique()} items with >= 20 rows')
        rows = []
        for c in ['all'] + sorted(e.cls.unique()):
            sub = e if c == 'all' else e[e.cls == c]
            r = dict(cls=c, rows=len(sub), items=sub.item_name.nunique())
            for k in ('k_name', 'k_clean', 'k_sgn_total', 'k_main', 'k_main_cap'):
                m, share = evaluate(sub, k)
                r[k] = round(m, 4)
                r[k + '_cov'] = round(share, 3)
            rows.append(r)
        lines.append(pd.DataFrame(rows).to_string(index=False))
        h = hedonic(e)
        if len(h):
            lines.append(f'hedonic out-of-sample (fit before test window, evaluated in it), {len(h)} items:')
            lines.append(h.groupby('cls').apply(lambda g: pd.Series(dict(items=len(g), slope_med=g.slope.median(),
                        mad_name=np.average(g.mad_name, weights=g.n_te), mad_hed=np.average(g.mad_hed, weights=g.n_te))),
                        include_groups=False).round(4).to_string())
            h.sort_values('n_te', ascending=False).to_csv(OUT + f'hedonic_{label}.csv', index=False)
    txt = '\n'.join(lines)
    print(txt)


if __name__ == '__main__':
    main()

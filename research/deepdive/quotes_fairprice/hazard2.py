"""Hazard follow-up on hazard_obs.pkl (hazard.py): logit with clean inputs, in-room rank, splits by category,
time-split stability, and the hazard-weighted-ask fair-price predictor evaluated on test targets."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, Book, OUT, T_TEST  # noqa: E402
from hazard import logit_fit  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)


def main():
    u = pd.read_pickle(f'{OUT}/hazard_obs.pkl')
    scans, lst, sales, cat = load()
    u = u.merge(cat, on='item_name', how='left')
    # in-room rank: other sellers' same-item asks in the same channel+room in the 3 h book
    book = Book(scans, lst)
    lid_loc = dict(zip(lst.listing_id, zip(lst.channel, lst.room)))
    room_lowest, room_n = [], []
    for r in u[['item_name', 't', 'lp', 'who', 'channel', 'room']].itertuples(index=False):
        br = book.at(r.item_name, r.t, 3 / 24, exclude_who=r.who)
        o = [b[0] for b in br if lid_loc[b[2]] == (r.channel, r.room)]
        room_n.append(len(o))
        room_lowest.append(bool(not o or r.lp <= min(o) + 1e-12))
    u['room_n_other'] = room_n
    u['room_lowest'] = room_lowest
    u.to_pickle(f'{OUT}/hazard_obs2.pkl')

    k = u[u.outcome.isin(['sold', 'unsold']) & u.ref.notna() & u.gap_h.notna()].copy()
    k['y'] = (k.outcome == 'sold').astype(float)
    k['lgap'] = np.log(k.gap_h.clip(lower=0.1))
    print('n =', len(k), 'sold share', k.y.mean().round(4))
    print('\nP(sold by next visit): room-lowest vs not, by whether other same-item asks are in the room')
    print(k.groupby([k.room_n_other > 0, 'room_lowest']).y.agg(['size', 'mean']).round(4).to_string())
    print('\nby category, x bins:')
    k['xb'] = pd.cut(k.x, [-10, -0.2, -0.05, 0.05, 0.2, 10])
    print(k.groupby([k.category == 'Equip', 'xb'], observed=True).y.agg(['size', 'mean']).unstack(0).round(3).to_string())
    print('\ntime split (pre-test vs test window scans), x bins:')
    print(k.groupby([k.t >= T_TEST, 'xb'], observed=True).y.agg(['size', 'mean']).unstack(0).round(3).to_string())
    print('\nby gap between visits (h):')
    print(k.groupby(pd.cut(k.gap_h, [0, 1, 2, 3, 4, 6, 100]), observed=True).y.agg(['size', 'mean']).round(3).to_string())

    feats = lambda f: np.column_stack([f.x.clip(-1, 1), f.x.clip(-1, 1) ** 2, f.lgap, f.rank_frac,
                                       f.room_lowest.astype(float)])
    names = ['intercept', 'x', 'x^2', 'log gap_h', 'market rank_frac', 'room_lowest']
    tr = k[k.next_t < T_TEST]
    te = k[k.t >= T_TEST]
    first = k[(k.t >= T_TEST) & (k.next_t < T_TEST + 0.25)]
    last = k[k.t >= T_TEST + 0.25]
    for nm, data in (('pre-test', tr), ('all', k), ('test first 6 h', first)):
        b = logit_fit(feats(data), data.y.values)
        print(f'\nlogit fit on {nm} (n={len(data)}):', dict(zip(names, b.round(3))))
        ev = last if nm == 'test first 6 h' else te
        p = 1 / (1 + np.exp(-(np.column_stack([np.ones(len(ev)), feats(ev)]) @ b)))
        cal = pd.DataFrame({'p': p, 'y': ev.y.values}).groupby(pd.cut(p, [0, .05, .1, .2, .3, .5, 1]), observed=True).agg(
            n=('y', 'size'), pred=('p', 'mean'), obs=('y', 'mean'))
        print(f'  calibration on {"test last 6 h" if nm == "test first 6 h" else "test"}:')
        print(cal.round(3).to_string())
        # AUC
        from scipy.stats import mannwhitneyu
        auc = mannwhitneyu(p[ev.y.values == 1], p[ev.y.values == 0]).statistic / ((ev.y == 1).sum() * (ev.y == 0).sum())
        print(f'  AUC {auc:.3f}')
        if nm == 'test first 6 h':
            b6 = b
        if nm == 'pre-test':
            bpre = b
    pd.to_pickle({'pre': bpre, 'first6h': b6}, f'{OUT}/hazard_coef2.pkl')


if __name__ == '__main__':
    main()

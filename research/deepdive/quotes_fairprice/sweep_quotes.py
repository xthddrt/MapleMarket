"""Sweep quote-based predictors (book quantile, age window, weighting, excluding the target's own shop) and
sales/quote blends; choose on pre-test targets, report on the test window."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import OUT  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 300)


def wq(x, w, p):
    o = np.argsort(x)
    x, w = x[o], w[o]
    c = np.cumsum(w)
    return x[min(np.searchsorted(c, p * c[-1]), len(x) - 1)]


def qfeats(b, max_age, excl_lifted=False):
    m = b['age'] <= max_age
    if excl_lifted:
        m &= ~b['own']
    lp, q = b['lp'][m], b['q'][m]
    f = {'n': int(m.sum())}
    if f['n'] == 0:
        return f
    for p in (0, .05, .1, .15, .2, .25, .3, .4, .5):
        f[f'q{int(p*100)}'] = np.quantile(lp, p)
    f['wq15'] = wq(lp, np.log1p(q), .15)   # weighted by log(1+qty): big stacks count a bit more
    f['wq25'] = wq(lp, np.log1p(q), .25)
    sr = b['same_room'][m]
    if sr.any():
        f['room_min'] = lp[sr].min()
        f['room_med'] = np.median(lp[sr])
    return f


def main():
    d = pd.read_pickle(f'{OUT}/targets.pkl')
    books = pd.read_pickle(f'{OUT}/books.pkl')
    d = d[d.n_prior >= 5].copy()
    res = []
    keep = {}
    for age in (1.0, 2.0, 3.0, 5.0, 8.0):
        for ex in (False, True):
            F = pd.DataFrame([qfeats(books[i], age, ex) for i in d.sale_id], index=d.index)
            tag = f'age{age:g}h' + ('_exOwn' if ex else '')
            keep[tag] = F
            for col in [c for c in F.columns if c != 'n']:
                for split, mask in (('train', ~d.test), ('test', d.test)):
                    sub = d[mask & F[col].notna()]
                    e = (F.loc[sub.index, col] - sub.lp)
                    res.append({'cfg': tag, 'pred': col, 'split': split, 'n': len(sub),
                                'MdAE': e.abs().median(), 'bias': e.median(),
                                'avail': F.loc[d[mask].index, col].notna().mean()})
    r = pd.DataFrame(res)
    piv = r.pivot_table(index=['cfg', 'pred'], columns='split', values=['MdAE', 'bias', 'avail', 'n'])
    piv.columns = [f'{a}_{b}' for a, b in piv.columns]
    piv = piv.sort_values('MdAE_test')
    print(piv.round(4).head(60).to_string())
    piv.to_csv(f'{OUT}/sweep_quotes.csv')
    # best blend on train: w * S_med_last20 + (1-w) * quote quantile, age 3h
    print('\n=== blends S (sales median last 20 / last 10 / ewma3h) with quote quantile (age 3 h); w fit on train')
    F = keep['age3h']
    out = []
    for S in ('S_med_last10', 'S_med_last20', 'S_ewma3h'):
        for qc in ('q10', 'q15', 'q20', 'q25', 'q30', 'wq25'):
            m = d[S].notna() & F[qc].notna()
            tr, te = m & ~d.test, m & d.test
            best = min(((np.median(np.abs(w * d.loc[tr, S] + (1 - w) * F.loc[tr, qc] - d.loc[tr, 'lp'])), w)
                        for w in np.linspace(0, 1, 21)))
            w = best[1]
            pt = w * d.loc[te, S] + (1 - w) * F.loc[te, qc]
            e = pt - d.loc[te, 'lp']
            sp = d.loc[te].kind.isin(['sold', 'partial'])
            out.append({'S': S, 'Q': qc, 'w_sales': w, 'train_MdAE': best[0], 'test_MdAE': e.abs().median(),
                        'test_bias': e.median(), 'test_MdAE_soldpartial': e[sp].abs().median(),
                        'test_MdAE_firstsight': e[~sp].abs().median(), 'n_test': int(te.sum())})
    print(pd.DataFrame(out).sort_values('test_MdAE').round(4).to_string())


if __name__ == '__main__':
    main()

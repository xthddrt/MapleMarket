"""How much does an equipment item's price depend on its stat roll?

For every regular (non-NX) equipment item: log10 price_each vs the stat deltas over the game's base
(parsed in load.stat_quality). Two samples: sales, and distinct quotes (first reading of each
session:slot). Reports per-item Spearman correlations, median price by bucket, and the share of
within-item log-price variance each bucketing explains (eta^2), pooled over items.
"""
import sys

import numpy as np
import pandas as pd
from scipy import stats as ss

P = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/ad48b0fb-372b-44eb-a148-aea5db448e74/scratchpad/'
OUT = '/Users/sallyliu/MapleMarket/research/deepdive/item_identity/'
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40); pd.set_option('display.max_rows', 300)

WEAPONS = {"One-handed Sword", "Two-handed Sword", "One-handed Axe", "Two-handed Axe", "One-handed Blunt Weapon",
           "Two-handed Blunt Weapon", "Spear", "Polearm", "Bow", "Crossbow", "Claw", "Dagger", "Wand", "Staff",
           "Knuckle", "Gun"}
MAGIC = {"Wand", "Staff"}


def score(r):
    """Type-aware quality: weapons by their attack (magic attack for wands/staffs), gloves by weapon
    attack then main stats, everything else by main stats + attack."""
    t = r["item_type"]
    if t in MAGIC:
        return r["d_matk"] + 0.25 * r["d_main4"]
    if t in WEAPONS:
        return r["d_watk"] + 0.25 * r["d_main4"]
    if t == "Gloves":
        return 3 * r["d_watk"] + r["d_main4"]
    return r["d_main4"] + 3 * r["d_attack"]


def prep(df):
    e = df[(df.category == 'Equip') & (df.is_cash == 0) & df.stats.notna() & df.clean.notna()].copy()
    e['lp'] = np.log10(e.price_each.clip(lower=1))
    med = e.groupby('item_name').lp.transform('median')
    e['outlier'] = (e.lp - med).abs() > 1          # 10x off the item's median: fat finger / misprice
    e['score'] = e.apply(score, axis=1)
    e['b_clean'] = np.where(e.clean == 1, 'clean', 'not_clean')
    e['b_sign_primary'] = np.sign(e.d_primary).map({-1: 'minus', 0: 'even', 1: 'plus'})
    e['b_sign_score'] = np.sign(e.score).map({-1: 'minus', 0: 'even', 1: 'plus'})
    e['b_score_cap'] = e.score.clip(-3, 3).round().astype(int).astype(str)
    e['b_sign_total'] = np.sign(e.d_total).map({-1: 'minus', 0: 'even', 1: 'plus'})
    return e


def eta2(e, col, min_n=20):
    """Pooled share of within-item log-price variance explained by `col`, over items with >= min_n rows."""
    tot = expl = 0.0
    for name, g in e[~e.outlier].groupby('item_name'):
        if len(g) < min_n:
            continue
        m = g.lp.mean()
        tot += ((g.lp - m) ** 2).sum()
        expl += (g.groupby(col).lp.transform('mean') - m).pow(2).sum()
    return expl / tot if tot else np.nan


def per_item(e, min_n=40):
    rows = []
    for name, g in e[~e.outlier].groupby('item_name'):
        if len(g) < min_n:
            continue
        r = dict(item=name, type=g.item_type.iloc[0], n=len(g), clean_share=g.clean.mean(),
                 med=g.price_each.median())
        for c in ('d_total', 'd_primary', 'score'):
            rho = ss.spearmanr(g.lp, g[c]).correlation if g[c].nunique() > 1 else np.nan
            r['rho_' + c] = rho
        for b in ('minus', 'even', 'plus'):
            x = g[g.b_sign_score == b].price_each
            r[f'med_{b}'] = x.median() if len(x) >= 3 else np.nan
            r[f'n_{b}'] = len(x)
        r['plus_vs_even'] = r['med_plus'] / r['med_even'] if r['med_even'] else np.nan
        r['minus_vs_even'] = r['med_minus'] / r['med_even'] if r['med_even'] else np.nan
        # within-bucket robust dispersion vs name-only
        mad = lambda x: 1.4826 * np.median(np.abs(x - np.median(x)))
        r['mad_log_name'] = mad(g.lp)
        r['mad_log_in_bucket'] = np.average([mad(x.lp) for _, x in g.groupby('b_sign_score') if len(x) >= 5],
                                            weights=[len(x) for _, x in g.groupby('b_sign_score') if len(x) >= 5]) \
            if any(len(x) >= 5 for _, x in g.groupby('b_sign_score')) else np.nan
        r['eta2_sign_score'] = eta2(g.assign(outlier=False), 'b_sign_score', 1)
        rows.append(r)
    return pd.DataFrame(rows).sort_values('n', ascending=False)


def main():
    s = pd.read_pickle(P + 'sales.pkl')
    q = pd.read_pickle(P + 'quotes.pkl')
    q1 = q.sort_values('t').drop_duplicates('quote_key')        # one row per distinct quote
    q1 = q1.assign(item_type=q1.item_name.map(s.drop_duplicates('item_name').set_index('item_name').item_type))
    # quotes need item_type: from game_items for names not sold
    import load
    db = load.connect()
    gt = pd.read_sql_query("SELECT name, MIN(item_type) AS t FROM game_items WHERE category='Equip' GROUP BY name", db)
    q1['item_type'] = q1.item_name.map(gt.set_index('name').t)
    es, eq = prep(s), prep(q1)
    print('equip sales with stats', len(es), 'outliers (10x off median)', es.outlier.sum())
    print('equip distinct quotes with stats', len(eq), 'outliers', eq.outlier.sum())
    for label, e in (('sales', es), ('quotes', eq)):
        print(f'\n== {label}: share of the bucket distribution')
        print(e.b_sign_score.value_counts(normalize=True).round(3).to_dict(), 'clean', round(e.clean.mean(), 3))
        print('slots_used distribution', e.slots_used.value_counts().head(6).to_dict())
        print(f'pooled eta^2 of within-item log price (items n>=20):')
        for col in ('b_clean', 'b_sign_total', 'b_sign_primary', 'b_sign_score', 'b_score_cap'):
            print(f'   {col:16s} {eta2(e, col):.3f}')
    pis = per_item(es)
    piq = per_item(eq)
    pis.to_csv(OUT + 'equip_stats_per_item_sales.csv', index=False)
    piq.to_csv(OUT + 'equip_stats_per_item_quotes.csv', index=False)
    cols = ['item', 'type', 'n', 'clean_share', 'med', 'rho_d_total', 'rho_score', 'n_minus', 'n_even', 'n_plus',
            'minus_vs_even', 'plus_vs_even', 'mad_log_name', 'mad_log_in_bucket', 'eta2_sign_score']
    print('\n== per item, SALES (n>=40, outliers dropped)')
    print(pis[cols].round(3).to_string(index=False))
    print('\n== per item, QUOTES (n>=40)')
    print(piq[cols].head(40).round(3).to_string(index=False))
    for label, pi in (('sales', pis), ('quotes', piq)):
        print(f'\n{label}: median over items: rho_score {pi.rho_score.median():.3f}, plus/even {pi.plus_vs_even.median():.3f}, '
              f'minus/even {pi.minus_vs_even.median():.3f}, mad_log name {pi.mad_log_name.median():.3f} -> in bucket '
              f'{pi.mad_log_in_bucket.median():.3f}; items with rho_score>0.3: {(pi.rho_score > 0.3).sum()} of {len(pi)}')
    es.to_pickle(P + 'equip_sales.pkl'); eq.to_pickle(P + 'equip_quotes.pkl')


if __name__ == '__main__':
    main()

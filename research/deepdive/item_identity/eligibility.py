"""Recommended item key + eligibility filter for the market-making backtest, with counts.

Item key (see the lens summary):
  * base = item_id (in this snapshot item_name <-> item_id is 1:1 in sales and listings; the owner's rule
    of 2026-10-10 settles same-named items to the non-NX one, so id adds nothing beyond the name)
  * regular (non-NX) equipment: + stat bucket = sign of the "main" stat delta over the game's base:
      weapons: weapon attack (magic attack for wands/staffs); shields: total delta (in practice weapon
      def.); all other equipment: primary-stat delta (STR+DEX+INT+LUK+attack), so DEF/HP/MP/accuracy
      rolls (which buyers don't pay for) don't split the key  -> "<id>|-", "<id>|0", "<id>|+"
  * rechargeable projectiles (throwing stars 207xxxx, bullets 233xxxx): price per listing (one set),
    never price/bundle_size (the reader shows the same set as "1" or "700 for X")
  * everything else: price per item = price / bundle_size
Eligibility (in order): category not Pet; equipment has stats; price not a fat finger (10x off the
key's running median of earlier sales); scrolled copies (slots used > 0) dropped; key has >= K sales known before the
quote's time; key has >= M sales in the test window (else nothing can be sold back).

Writes: eligibility_counts.csv, top_liquid_items.csv, item_keys_sales.csv (sales with key and flags).
"""
import bisect
import os
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(os.path.dirname(_HERE)) not in sys.path:
    sys.path.append(os.path.dirname(os.path.dirname(_HERE)))
import mm_paths  # noqa: E402  (the snapshot: MM_DB / MM_WORK)

OUT = _HERE + os.sep
P = os.path.join(os.environ.get('MM_SCRATCH', _HERE), '')   # main(): where sales.pkl / quotes.pkl were saved (was a scratchpad)
T_END = mm_paths.last_scan_jd()     # last scan of the snapshot, read from it (was 2461324.2639930556 for the 2026-10-10 12:20 snapshot)
T_TEST = T_END - 0.5
WEAPONS = {"One-handed Sword", "Two-handed Sword", "One-handed Axe", "Two-handed Axe", "One-handed Blunt Weapon",
           "Two-handed Blunt Weapon", "Spear", "Polearm", "Bow", "Crossbow", "Claw", "Dagger", "Wand", "Staff",
           "Knuckle", "Gun"}
MAGIC = {"Wand", "Staff"}
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40); pd.set_option('display.max_rows', 200)


def rechargeable(item_id):
    return (item_id // 10000).isin([207, 233])


def add_key(d, type_col='item_type'):
    d = d.copy()
    d['item_id'] = d.item_id.astype('Int64')
    d['is_cash'] = d.is_cash.astype(float)
    d['recharge'] = rechargeable(d.item_id).fillna(False).astype(bool)
    d['unit_price_key'] = np.where(d.recharge, d.price_raw, d.price_raw / d.bundle_size)
    eq = (d.category == 'Equip') & (d.is_cash == 0)
    att = np.where(d[type_col].isin(MAGIC), d.d_matk, d.d_watk)
    main = np.where(d[type_col].isin(WEAPONS), att, np.where(d[type_col] == 'Shield', d.d_total, d.d_primary))
    d['main_delta'] = np.where(eq, main, np.nan)
    sign = pd.Series(np.sign(main), index=d.index).map({-1.0: '-', 0.0: '0', 1.0: '+'})
    d['key'] = d.item_id.astype(str)
    d.loc[eq, 'key'] = d.loc[eq, 'item_id'].astype(str) + '|' + sign[eq].fillna('?')
    d['equip_nostats'] = eq & d.d_total.isna()
    # scrolls that took, from the game server's data when known (2026-11-15: exact); a copy with slots used up by failed
    # scrolls stays scrolled (slots_used: fewer slots left than the item has), as before
    up = d.upgrades if 'upgrades' in d else pd.Series(np.nan, index=d.index)
    d['scrolled'] = eq & ((d.slots_used.fillna(0) > 0) | (pd.to_numeric(up).fillna(0) > 0))
    return d


def running_median_flags(s):
    """Fat finger: a sale 10x off the median of its key's earlier sales (>= 3 of them) — no look-ahead."""
    s = s.sort_values('t_seen')
    flag = np.zeros(len(s), dtype=bool)
    lp = np.log10(s.unit_price_key.clip(lower=1e-3).values)
    keys = s.key.values
    hist = {}   # key -> [its kept prices sorted, a NaN among them]: np.median's value without sorting each time (16 s -> 1)
    for i, (k, x) in enumerate(zip(keys, lp)):
        h = hist.setdefault(k, [[], False])
        srt, n = h[0], len(h[0])
        if n >= 3 and not h[1] and abs(x - (srt[n // 2] if n % 2 else (srt[n // 2 - 1] + srt[n // 2]) / 2)) > 1:
            flag[i] = True
        elif x != x:   # (a NaN: np.median is NaN from then on, nothing flagged)
            h[1] = True
        else:
            bisect.insort(srt, x)
    s['fat_finger'] = flag
    return s


def main():
    s = pd.read_pickle(P + 'sales.pkl').rename(columns={'unit_price': 'price_raw'})
    q = pd.read_pickle(P + 'quotes.pkl').rename(columns={'price': 'price_raw'})
    types = s.drop_duplicates('item_id').set_index('item_id').item_type
    import load
    gt = pd.read_sql_query("SELECT item_id, item_type FROM game_items", load.connect())
    gt['item_id'] = pd.to_numeric(gt.item_id)
    q['item_type'] = q.item_id.map(gt.drop_duplicates('item_id').set_index('item_id').item_type)
    s, q = add_key(s), add_key(q)
    s = running_median_flags(s)
    s['exact_qty'] = s.kind.isin(['sold', 'partial'])
    s['known'] = s.t_seen                     # when the sale became known (no look-ahead)
    s.to_pickle(P + 'sales_keyed.pkl'); q.to_pickle(P + 'quotes_keyed.pkl')

    # ---- filter cascade -------------------------------------------------------------------------
    rows = []
    def rec(step, ss, qq):
        q1 = qq.drop_duplicates('quote_key')
        rows.append(dict(step=step,
                         keys_sales=ss.key.nunique(), sales=len(ss), sales_test=int(ss.in_test.sum()),
                         sales_test_exact_qty=int((ss.in_test & ss.exact_qty).sum()),
                         quote_obs=len(qq), quote_obs_test=int(qq.in_test.sum()),
                         quotes_distinct=len(q1), quotes_distinct_test=qq[qq.in_test].quote_key.nunique(),
                         keys_quoted_test=qq[qq.in_test].key.nunique()))
    rec('0 all (sales; unsold listing rows on usable scans)', s, q)
    s1, q1 = s[s.category != 'Pet'], q[q.category != 'Pet']
    rec('1 drop Pet (level/closeness unknown)', s1, q1)
    s2, q2 = s1[~s1.equip_nostats & ~s1.scrolled], q1[~q1.equip_nostats & ~q1.scrolled]
    rec('2 drop regular equipment read without stats or scrolled', s2, q2)
    s3 = s2[~s2.fat_finger]
    rec('3 drop fat-finger sales (10x off running key median)', s3, q2)
    # per-key sale counts before the test window and inside it
    pre = s3[~s3.in_test].groupby('key').size()
    tst = s3[s3.in_test].groupby('key').size()
    for K in (1, 5, 10, 20):
        for M in (1, 5, 10):
            ok = set(pre[pre >= K].index) & set(tst[tst >= M].index)
            rec(f'4 key: >= {K} sales before test window and >= {M} in it', s3[s3.key.isin(ok)], q2[q2.key.isin(ok)])
    # name-only key for comparison (same cascade, K=5, M=5)
    s3n = s3.assign(key=s3.item_id.astype(str)); q2n = q2.assign(key=q2.item_id.astype(str))
    pre_n = s3n[~s3n.in_test].groupby('key').size(); tst_n = s3n[s3n.in_test].groupby('key').size()
    ok = set(pre_n[pre_n >= 5].index) & set(tst_n[tst_n >= 5].index)
    rec('4n NAME-ONLY key: >= 5 before and >= 5 in test window', s3n[s3n.key.isin(ok)], q2n[q2n.key.isin(ok)])
    cnt = pd.DataFrame(rows)
    cnt.to_csv(OUT + 'eligibility_counts.csv', index=False)
    print(cnt.to_string(index=False))

    # ---- per-time eligibility for test-window quote observations ---------------------------------
    st = s3.sort_values('known')
    times = st.groupby('key').known.apply(np.array).to_dict()
    qt = q2[q2.in_test]
    prior = np.array([np.searchsorted(times.get(k, np.array([])), t, side='left') for k, t in zip(qt.key, qt.t)])
    print('\ntest-window quote observations by # sales of their key known before the quote was seen:')
    for K in (0, 1, 5, 10, 20, 50):
        print(f'  >= {K:3d}: {(prior >= K).sum():7d} obs, {qt[prior >= K].quote_key.nunique():6d} distinct quotes, '
              f'{qt[prior >= K].key.nunique():4d} keys')

    # ---- top liquid eligible keys -----------------------------------------------------------------
    el = s3[s3.key.isin(set(pre[pre >= 5].index) & set(tst[tst >= 5].index))]
    mad = lambda x: 1.4826 * np.median(np.abs(np.log10(x) - np.median(np.log10(x))))
    qtest = q2[q2.in_test].drop_duplicates('quote_key')
    qs = qtest.groupby('key').agg(quotes_test=('quote_key', 'size'), quote_med_test=('unit_price_key', 'median'),
                                  quote_min_test=('unit_price_key', 'min'))
    top = el.groupby('key').agg(
        item=('item_name', 'first'), category=('category', 'first'), nx=('is_cash', 'first'),
        sales=('id', 'size'), sales_test=('in_test', 'sum'), exact_test=('exact_qty', lambda x: x[el.loc[x.index, 'in_test']].sum()),
        sofs_share=('kind', lambda k: k.isin(('sold_on_first_sight', 'partial_on_first_sight')).mean()),
        items_sold_exact=('quantity', lambda x: x[el.loc[x.index, 'exact_qty']].sum()),
        sellers=('seller', 'nunique'),
        top_seller_share=('seller', lambda x: x.value_counts(normalize=True).iloc[0]),
        med_each=('unit_price_key', 'median'),
        med_each_pre=('unit_price_key', lambda x: x[~el.loc[x.index, 'in_test']].median()),
        med_each_test=('unit_price_key', lambda x: x[el.loc[x.index, 'in_test']].median()),
        p10=('unit_price_key', lambda x: x.quantile(.1)), p90=('unit_price_key', lambda x: x.quantile(.9)),
        mad_log10=('unit_price_key', mad),
        iqr_rel=('unit_price_key', lambda x: (x.quantile(.75) - x.quantile(.25)) / x.median()),
    ).join(qs, how='left')
    top['quote_vs_sale_med'] = top.quote_med_test / top.med_each_test
    top['robust_cv_pct'] = (10 ** top.mad_log10 - 1) * 100
    top = top.sort_values('sales_test', ascending=False)
    top.round(4).to_csv(OUT + 'top_liquid_items.csv')
    cols = ['item', 'category', 'nx', 'sales', 'sales_test', 'exact_test', 'sofs_share', 'sellers', 'top_seller_share',
            'med_each', 'med_each_pre', 'med_each_test', 'p10', 'p90', 'robust_cv_pct', 'iqr_rel', 'quotes_test',
            'quote_min_test', 'quote_vs_sale_med']
    print(f'\neligible keys (>=5 pre, >=5 test): {len(top)}; top 45 by test-window sales')
    print(top[cols].head(45).round(3).to_string())
    print('\nby category:', top.groupby('category').agg(keys=('item', 'size'), sales_test=('sales_test', 'sum')).to_dict())
    s3[['id', 'key', 'item_name', 'item_id', 'kind', 'unit_price_key', 'quantity', 'quantity_assumed', 'in_test',
        'fat_finger', 'recharge', 't_after', 't_seen']].to_csv(OUT + 'item_keys_sales.csv', index=False)


if __name__ == '__main__':
    main()

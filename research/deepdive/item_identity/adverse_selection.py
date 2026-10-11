"""Adverse selection from a name-only key, without look-ahead.

For every test-window quote observation of a regular weapon whose name has >= 10 sales known before the
quote's scan: name-only fair = median price of those earlier sales; bucket fair = median of earlier sales
of the same (name, attack-sign bucket), when that bucket has >= 5. A quote is "cheap" at <= 0.75 x fair.
Reports the attack-bucket mix among all vs cheap quotes, and how many name-cheap quotes stay cheap once the
copy's own bucket is used."""
import numpy as np, pandas as pd
P = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/ad48b0fb-372b-44eb-a148-aea5db448e74/scratchpad/'
WEAPONS = {"One-handed Sword", "Two-handed Sword", "One-handed Axe", "Two-handed Axe", "One-handed Blunt Weapon",
           "Two-handed Blunt Weapon", "Spear", "Polearm", "Bow", "Crossbow", "Claw", "Dagger", "Wand", "Staff",
           "Knuckle", "Gun"}
s = pd.read_pickle(P + 'sales_keyed.pkl'); q = pd.read_pickle(P + 'quotes_keyed.pkl')
s = s[~s.fat_finger & ~s.scrolled & ~s.equip_nostats & s.item_type.isin(WEAPONS) & (s.is_cash == 0)].sort_values('t_seen')
q = q[q.in_test & ~q.scrolled & ~q.equip_nostats & q.item_type.isin(WEAPONS) & (q.is_cash == 0)].drop_duplicates('quote_key')
def hist(df, by):
    return {k: (g.t_seen.values, g.unit_price_key.values) for k, g in df.groupby(by)}
hn, hk = hist(s, 'item_name'), hist(s, 'key')
def fair(h, k, t, min_n):
    if k not in h: return np.nan
    ts, ps = h[k]; n = np.searchsorted(ts, t, side='left')
    return np.median(ps[:n]) if n >= min_n else np.nan
q['fair_name'] = [fair(hn, k, t, 10) for k, t in zip(q.item_name, q.t)]
q['fair_key'] = [fair(hk, k, t, 5) for k, t in zip(q.key, q.t)]
q = q[q.fair_name.notna()]
q['bucket'] = q.key.str[-1]
cheap = q.price_raw / q.fair_name <= 0.75
print(f'test-window weapon quotes (distinct) with a name fair: {len(q)}; cheap by name key: {cheap.sum()}')
print('bucket mix, all  :', q.bucket.value_counts(normalize=True).round(3).to_dict())
print('bucket mix, cheap:', q[cheap].bucket.value_counts(normalize=True).round(3).to_dict())
both = cheap & q.fair_key.notna()
still = both & (q.unit_price_key / q.fair_key <= 0.75)
print(f'name-cheap quotes with a bucket fair: {both.sum()}; still cheap vs own bucket: {still.sum()}; '
      f'no longer cheap: {(both & ~still).sum()}')
over = (q.price_raw / q.fair_name >= 1.33)
print('bucket mix, rich (>=1.33x name fair):', q[over].bucket.value_counts(normalize=True).round(3).to_dict())

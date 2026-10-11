"""Probes of the pieces the clean room shares with the engine (quote_events.pkl, lineages, displaced sales).
Prints counts only (no seller names)."""
import sqlite3
import numpy as np
import pandas as pd
R = '/Users/sallyliu/MapleMarket/'
T_END = 2461324.2639930556; T_START = T_END - 0.5
db = sqlite3.connect(f'file:{R}central/research.db?mode=ro', uri=True)
ev = pd.read_pickle(R + 'research/deepdive/quotes/quote_events.pkl')
tr = pd.read_csv(R + 'research/backtest/outputs/trades_default.csv', dtype={'key': str, 'quote_id': str})
buys = tr[tr.event == 'buy']; fills = tr[tr.event == 'fill']

# (1) duplicate shops in an as-of book: same seller with >1 live scan at t
rng = np.random.default_rng(0)
dups = 0; checks = 0; dup_rows = 0
scans = ev.drop_duplicates('scan_id')[['scan_id', 'who', 't', 'valid_until', 'channel', 'room']]
for t in rng.uniform(T_START, T_END, 300):
    live = scans[(scans.t < t) & ~(scans.valid_until <= t) & ((t - scans.t) * 24 <= 3)]
    c = live.groupby('who').size()
    checks += 1; dups += int((c > 1).sum()); dup_rows += int(c[c > 1].sum())
print(f'(1) 300 random t: sellers with >1 live reading in the book: {dups} total ({dups/checks:.2f} per t); '
      f'mean live shops per t {len(scans)/1:.0f} scans overall')
# same with the buy instants and how many book rows the duplicates carry for bought keys
# (2) phantom of lifted quotes: same seller, same key, same price_bundle, same bundle, later obs, other lineage
e2 = ev.set_index('quote_id')
lin = dict(zip(ev.quote_id, ev.lineage_id))
who_by_q = ev.drop_duplicates('quote_id').set_index('quote_id').who
ph = 0; ph_obs = 0; ph_lots = []
evk = ev.groupby('who')
for _, b in buys.iterrows():
    w = who_by_q[b.quote_id]
    g = evk.get_group(w)
    later = g[(g.t > b.t) & (g.item_key == str(b.key).split('|')[0]) & (g.price_bundle == b.price_bundle)
              & (g.bundle_size == b.bundle_size) & (g.lineage_id != lin[b.quote_id])]
    if len(later):
        ph += 1; ph_obs += len(later); ph_lots.append(b.lot_id)
print(f'(2) buys whose seller shows the same item at the same price later under ANOTHER lineage: {ph} of {len(buys)} '
      f'({ph_obs} observations)')
# (3) fills whose tape sale came from a crawl with channel shown wrong or unknown
s = pd.read_sql('SELECT s.id sale_id, c.channel_confirmed cc FROM sales s LEFT JOIN crawls c ON c.id = s.crawl_id', db)
f = fills.merge(s, on='sale_id', how='left')
print('(3) fills by tape-sale crawl channel_confirmed:', f.cc.value_counts(dropna=False).to_dict())
# (4) fills whose tape sale window started before our buy (sale may have happened before we owned the units)
bt = buys.set_index('lot_id').t
f['t_buy'] = f.lot_id.map(bt)
pre = f[f.sale_sold_after < f.t_buy]
print(f'(4) fills whose sale window opened before our buy: {len(pre)} of {len(f)} rows, units {pre.units.sum():.0f} '
      f'of {f.units.sum():.0f}, pnl {pre.pnl.sum():,.0f} of {f.pnl.sum():,.0f}')
pre2 = f[f.sale_sold_after < f.t_buy + 30/1440]
print(f'    ... opened before our listing time (t_buy+30m): {len(pre2)} rows, pnl {pre2.pnl.sum():,.0f}')

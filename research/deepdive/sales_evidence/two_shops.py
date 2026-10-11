"""Sellers with two shops open at once (seen in room A, then B, then A again with A's session continuing):
their sold_on_first_sight bounds from another room's visit are not valid lower bounds."""
import pandas as pd, numpy as np
from q import q
sc = q("""select id, lower(seller) who, channel, room, julianday(scanned_at) t, session_id, session_note from scans
          where excluded is null and complete is not 0 and seller is not null and seller != ''""").sort_values('t')
two = set()
for who, g in sc.groupby('who'):
    loc = list(zip(g.channel, g.room)); ses = g.session_id.tolist()
    for i in range(2, len(loc)):
        if loc[i] == loc[i - 2] and loc[i] != loc[i - 1] and ses[i] == ses[i - 2]:
            two.add(who); break
print('sellers with two shops open at once (A, B, A with A continuing):', len(two), sorted(two)[:30])
ev = pd.read_csv('sales_evidence.csv')
ev['who'] = ev.seller.str.lower()
m = ev.who.isin(two)
print('their sales:', m.sum(), ' by t_lo_src:', ev[m].t_lo_src.value_counts().to_dict())
print('all prev_scan_other_room sales:', (ev.t_lo_src == 'prev_scan_other_room').sum(), ' from two-shop sellers:', (m & (ev.t_lo_src == 'prev_scan_other_room')).sum())
pd.Series(sorted(two)).to_csv('two_shop_sellers.csv', index=False, header=['seller_lower'])

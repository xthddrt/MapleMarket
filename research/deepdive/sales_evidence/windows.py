"""Distribution of sale time windows (seen_at - sold_after) per kind, overall and in the test window."""
import numpy as np, pandas as pd
from q import q, T_END
s = q("""select id, kind, quantity, quantity_assumed, unit_price, bundle_size, mesos, item_name, item_id, category, is_cash,
               seller, channel, room, julianday(sold_after) sa, julianday(seen_at) se, session_id, scan_id, prev_scan_id,
               listing_id, prev_listing_id, julianday(session_first_seen) sfs
        from sales""")
s['win_h'] = (s.se - s.sa) * 24
s['test'] = s.se >= T_END - 0.5
pct = [0, .05, .1, .25, .5, .75, .9, .95, .99, 1]
for test in (False, True):
    sub = s[s.test] if test else s
    print('=== test window only' if test else '=== all')
    print(sub.groupby('kind').win_h.describe(percentiles=pct[1:-1]).round(2).to_string())
s.to_pickle('/Users/sallyliu/MapleMarket/research/deepdive/sales_evidence/sales.pkl')
# windows that straddle the test start (sold_after < T_END-0.5 <= seen_at)
st = s[(s.sa < T_END - 0.5) & (s.se >= T_END - 0.5)]
print('straddle test start:', st.groupby('kind').size().to_dict())
# windows > 6h
print('win > 6h by kind:', s[s.win_h > 6].groupby('kind').size().to_dict(), ' >12h:', s[s.win_h > 12].groupby('kind').size().to_dict())

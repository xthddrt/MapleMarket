"""Build the scratchpad caches the other scripts read (sales.pkl, quotes.pkl). Run first.
Order: build_cache.py -> equip_stats.py -> equip_keys.py / equip_rules.py / location_effect.py / adverse_selection.py
-> eligibility.py ; item_key.py is the importable API (no cache needed)."""
import os
import load
P = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/ad48b0fb-372b-44eb-a148-aea5db448e74/scratchpad/'
os.makedirs(P, exist_ok=True)
db = load.connect()
load.sales_df(db).to_pickle(P + 'sales.pkl')
load.quotes_df(db, quality=True).to_pickle(P + 'quotes.pkl')

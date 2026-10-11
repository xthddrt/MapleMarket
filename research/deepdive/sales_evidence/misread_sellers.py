"""Sales recorded under both spellings of a misread seller name (near-duplicate names in one room, at least one
spelling not read exactly), same item, price and bundle: candidates for one physical sale counted twice."""
import pandas as pd
from q import q
pairs = pd.read_csv('near_duplicate_sellers.csv')
pairs = pairs[(pairs.a_chk != 1) | (pairs.b_chk != 1)]
print('pairs with an unverified spelling:', len(pairs))
s = q("""select id, kind, lower(seller) who, channel, room, item_name, unit_price, bundle_size, quantity, quantity_assumed,
                sold_after, seen_at, julianday(seen_at) se, scan_id, prev_scan_id, session_id, seller_verified from sales""")
out = []
for p in pairs.itertuples():
    A = s[(s.channel == p.channel) & (s.room == p.room) & (s.who == p.a)]
    B = s[(s.channel == p.channel) & (s.room == p.room) & (s.who == p.b)]
    print(f"ch{p.channel} fm{p.room} {p.a!r}({len(A)} sales) / {p.b!r}({len(B)} sales)")
    m = A.merge(B, on=['item_name', 'unit_price', 'bundle_size'], suffixes=('_a', '_b'))
    out.append(m)
m = pd.concat(out)
print(m[['id_a', 'kind_a', 'who_a', 'seen_at_a', 'session_id_a', 'id_b', 'kind_b', 'who_b', 'seen_at_b', 'session_id_b', 'item_name', 'unit_price', 'quantity_a', 'quantity_b']].to_string())

"""Double-count checks: (1) quantity sold per (session, slot) vs quantity listed; (2) first-visit sold_on_first_sight
whose seller name is a near-duplicate of another seller seen in the same channel/room (misread names), with the same
sold item and price; (3) sellers with shops in two rooms at once."""
import difflib, numpy as np, pandas as pd
from q import q, T_END
# (1)
x = q("""with f as (select s.session_id, l.position, sum(s.quantity) sold_q, count(*) n, group_concat(s.kind) kinds
                    from sales s join listings l on l.id = s.listing_id group by 1,2),
            m as (select sc.session_id, l.position, max(l.quantity) maxq
                  from scans sc join listings l on l.scan_id = sc.id where sc.session_id is not null group by 1,2)
       select f.*, m.maxq from f join m using (session_id, position)""")
over = x[x.sold_q > x.maxq]
print('(1) session/slot groups with sales:', len(x), ' sold qty > max listed qty:', len(over))
print(over.head(20).to_string())

# (2) near-duplicate seller names within the same channel/room
sc = q("""select id, lower(seller) who, seller, channel, room, julianday(scanned_at) t, seller_checked, session_note, machine
          from scans where excluded is null and complete is not 0 and seller is not null and seller != ''""")
pairs = []
for (ch, rm), g in sc.groupby(['channel', 'room']):
    names = g.groupby('who').agg(t0=('t', 'min'), t1=('t', 'max'), n=('id', 'size'), chk=('seller_checked', 'max')).reset_index()
    w = names.who.tolist()
    for i in range(len(w)):
        for j in range(i + 1, len(w)):
            r = difflib.SequenceMatcher(None, w[i], w[j]).ratio()
            if r >= 0.8:
                a, b = names.iloc[i], names.iloc[j]
                pairs.append(dict(channel=ch, room=rm, a=a.who, b=b.who, ratio=round(r, 3), a_n=a.n, b_n=b.n,
                                  a_chk=a.chk, b_chk=b.chk, overlap=min(a.t1, b.t1) >= max(a.t0, b.t0) - 0.25))
pairs = pd.DataFrame(pairs)
print('\n(2) near-duplicate seller-name pairs in same channel/room:', len(pairs))
print(pairs.to_string())
pairs.to_csv('near_duplicate_sellers.csv', index=False)

# sales by either name of a pair, same item+price+bundle, both sold-on-first-sight or one SOFS
s = q("""select id, kind, lower(seller) who, channel, room, item_name, unit_price, bundle_size, quantity, quantity_assumed,
                julianday(sold_after) sa, julianday(seen_at) se, scan_id, session_id, seller_verified from sales""")
dup = []
for p in pairs.itertuples():
    A = s[(s.channel == p.channel) & (s.room == p.room) & (s.who == p.a)]
    B = s[(s.channel == p.channel) & (s.room == p.room) & (s.who == p.b)]
    m = A.merge(B, on=['item_name', 'unit_price', 'bundle_size'], suffixes=('_a', '_b'))
    m = m[(m.kind_a == 'sold_on_first_sight') | (m.kind_b == 'sold_on_first_sight')]
    m = m[(m.se_a - m.se_b).abs() < 1.0]
    dup.append(m)
dup = pd.concat(dup) if dup else pd.DataFrame()
print('\nsame item/price sold under both near-duplicate names within 24h (>=1 side SOFS):', len(dup))
if len(dup):
    print(dup[['id_a', 'kind_a', 'who_a', 'id_b', 'kind_b', 'who_b', 'item_name', 'unit_price', 'quantity_a', 'quantity_b', 'scan_id_a', 'scan_id_b']].to_string())
    dup.to_csv('near_duplicate_seller_sales.csv', index=False)

# (3) sellers with two shops at once: usable scans of one seller in two different channel/rooms within 30 min
sc = sc.sort_values('t')
two = []
for who, g in sc.groupby('who'):
    if g[['channel', 'room']].drop_duplicates().shape[0] < 2: continue
    gv = g.values
    loc = list(zip(g.channel, g.room)); t = g.t.values
    for i in range(1, len(g)):
        if loc[i] != loc[i - 1]:
            two.append(dict(who=who, from_=loc[i - 1], to=loc[i], gap_h=round((t[i] - t[i - 1]) * 24, 2)))
two = pd.DataFrame(two)
print('\n(3) seller location changes between successive usable scans:', len(two), ' distinct sellers:', two.who.nunique() if len(two) else 0)
if len(two):
    print(two.gap_h.describe(percentiles=[.1, .25, .5, .75, .9]).round(2).to_string())
    print('changes < 1h apart (likely two shops at once or a move):', (two.gap_h < 1).sum(), 'sellers', two[two.gap_h < 1].who.nunique())
    # sellers who alternate A->B->A
    alt = 0
    for who, g in sc.groupby('who'):
        loc = list(zip(g.channel, g.room))
        for i in range(2, len(loc)):
            if loc[i] == loc[i - 2] and loc[i] != loc[i - 1]:
                alt += 1; break
    print('sellers alternating between two locations (A->B->A):', alt)

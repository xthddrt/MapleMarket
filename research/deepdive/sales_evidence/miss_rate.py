"""How often a complete crawl misses a shop that is there: for each continuing shop session (2+ usable scans in one
room), the complete crawls of that room within its span, and how many of them read the seller (usable or not)."""
import numpy as np, pandas as pd
from q import q
c = q("""select id, channel, room, julianday(started_at) t0, julianday(finished_at) t1, shops_failed from crawls
         where finished_all = 1 and channel_confirmed is not 0""")
cs = q("select crawl_id, x, y, outcome from crawl_shops")
sc = q("""select id, lower(seller) who, channel, room, julianday(scanned_at) t, crawl_id, sign_x, sign_y, session_id,
                 excluded is null and complete is not 0 as usable from scans""")
logged = sc[sc.crawl_id.notna()].groupby('crawl_id').who.apply(set).to_dict()
cs_by = {k: g for k, g in cs.groupby('crawl_id')}
c_by = {k: g for k, g in c.groupby(['channel', 'room'])}
ses = sc[(sc.usable == 1) & sc.session_id.notna()].groupby('session_id').agg(
    who=('who', 'first'), channel=('channel', 'first'), room=('room', 'first'), t_first=('t', 'min'), t_last=('t', 'max'),
    n=('id', 'size'), x=('sign_x', 'median'), y=('sign_y', 'median'))
ses = ses[ses.n >= 2]
tot = seen = unopened = 0
for r in ses.itertuples():
    cr = c_by.get((r.channel, r.room))
    if cr is None: continue
    span = cr[(cr.t0 >= r.t_first - 2 / 1440) & (cr.t0 <= r.t_last)]
    for p in span.itertuples():
        tot += 1
        if r.who in logged.get(p.id, set()):
            seen += 1
        else:
            spots = cs_by.get(p.id)
            if spots is not None and r.x == r.x and len(spots[(spots.outcome != 'logged') & ((spots.x - r.x).abs() <= 30) & ((spots.y - r.y).abs() <= 30)]):
                unopened += 1
print(f'sessions with 2+ scans: {len(ses)}; complete crawls of their room within their span: {tot}')
print(f'  seller read: {seen} ({seen / tot:.1%}); not read but an unopened shop at its spot: {unopened} ({unopened / tot:.1%}); '
      f'not found at all: {tot - seen - unopened} ({(tot - seen - unopened) / tot:.1%})')

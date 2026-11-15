"""Can a room's earlier complete crawl bound when a first-visit shop opened (and so when its already-sold rows sold)?
1) miss rate: complete crawls of a room that fall strictly between two successive scans of one continuing shop session
   and did not log that seller (a shop that was there but not read / not found).
2) for first-visit sold_on_first_sight sales: the latest earlier complete crawl of the room with no reading of the seller
   and no unopened shop at its sign spot -> a lower bound for when it sold."""
import numpy as np, pandas as pd
from q import q, T_END
c = q("""select id, channel, room, julianday(started_at) t0, julianday(finished_at) t1, finished_all from crawls
         where finished_all = 1 and channel_confirmed is not 0""")
cs = q("select crawl_id, x, y, outcome, scan_id from crawl_shops")
sc = q("""select id, lower(seller) who, channel, room, julianday(scanned_at) t, crawl_id, sign_x, sign_y, session_id, session_note,
                 excluded is null and complete is not 0 as usable from scans""")
logged = sc[sc.crawl_id.notna()].groupby('crawl_id').who.apply(set).to_dict()
cs_by = {k: g for k, g in cs.groupby('crawl_id')}
c_by = {k: g.sort_values('t0') for k, g in c.groupby(['channel', 'room'])}
u = sc[sc.usable == 1].sort_values('t')

# 1) miss rate
tot = miss = miss_unopened_spot = 0
for who, g in u.groupby('who'):
    g = g.reset_index(drop=True)
    for i in range(1, len(g)):
        a, b = g.iloc[i - 1], g.iloc[i]
        if not str(b.session_note).startswith('continues') or (a.channel, a.room) != (b.channel, b.room):
            continue
        cr = c_by.get((b.channel, b.room))
        if cr is None: continue
        mid = cr[(cr.t0 > a.t) & (cr.t1 < b.t) & (cr.id != a.crawl_id) & (cr.id != b.crawl_id)]
        for cid in mid.id:
            tot += 1
            if who not in logged.get(cid, set()):
                miss += 1
                spots = cs_by.get(cid)
                if spots is not None and b.sign_x == b.sign_x and len(spots[(spots.outcome != 'logged') & ((spots.x - b.sign_x).abs() <= 30) & ((spots.y - b.sign_y).abs() <= 30)]):
                    miss_unopened_spot += 1
print(f'1) complete crawls between two scans of one continuing session: {tot}; seller not logged: {miss} '
      f'({miss / max(tot, 1):.1%}); of those an unopened shop recorded at its spot: {miss_unopened_spot}')

# 2) bound first-visit SOFS
s = q("""select s.id, s.scan_id, s.channel, s.room, lower(s.seller) who, julianday(s.seen_at) se, s.crawl_id,
                sc.sign_x, sc.sign_y from sales s join scans sc on sc.id = s.scan_id
         where s.kind IN ('sold_on_first_sight', 'partial_on_first_sight') and s.sold_after is null""")
res = []
for r in s.itertuples():
    cr = c_by.get((r.channel, r.room))
    lb = np.nan; reason = 'no earlier complete crawl of the room'
    if cr is not None:
        prev = cr[(cr.t1 < r.se) & (cr.id != r.crawl_id)]
        if len(prev):
            p = prev.iloc[-1]
            spots = cs_by.get(p.id)
            if r.who in logged.get(p.id, set()):
                reason = 'seller logged there (unusable reading)'
            elif spots is None:
                lb = p.t0; reason = 'absent (crawl has no spot records)'
            elif r.sign_x == r.sign_x and len(spots[(spots.outcome != 'logged') & ((spots.x - r.sign_x).abs() <= 30) & ((spots.y - r.sign_y).abs() <= 30)]):
                reason = 'unopened shop at its spot'
            else:
                lb = p.t0; reason = 'absent from earlier complete crawl'
    res.append(dict(id=r.id, se=r.se, lb=lb, reason=reason))
res = pd.DataFrame(res)
res['win_h'] = (res.se - res.lb) * 24
res['test'] = res.se >= T_END - 0.5
print('\n2) first-visit sold_on_first_sight:', len(res), ' in test window:', res.test.sum())
print(res.groupby(['test', 'reason']).size().to_string())
print(res[res.lb.notna()].groupby('test').win_h.describe(percentiles=[.1, .25, .5, .75, .9]).round(2).to_string())
res.to_csv('first_visit_sofs_room_bound.csv', index=False)

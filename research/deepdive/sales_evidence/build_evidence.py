"""Build sales_evidence.csv: every sale with
   t_known  = julianday(seen_at): when the scraper saw it (price known from then; index f by this, never earlier)
   t_hi     = julianday(seen_at): it sold before this
   t_lo     = tight lower bound for when it sold (NaN: unknown), and t_lo_src:
              prev_scan          sold/partial: the start of the shop's previous visit (same room by construction)
              room_absent        sold_on_first_sight: start of the latest earlier complete crawl of this room that did not
                                 find the seller and found no unopened shop at its sign spot (shop opened after it;
                                 complete crawls find a present shop 99.8% of the time, see miss_rate.py)
              prev_scan_same_room sold_on_first_sight relisted in place: the seller's previous visit, same room
              prev_scan_other_room sold_on_first_sight whose seller was last seen in another room (valid only if the
                                 seller had one shop at a time; flagged)
   qty_exact = 0 for quantities assumed (one bundle on first sight)
   price_each: mesos per item; for rechargeable stars/bullets (item_id//10000 in 207, 233) mesos per set (row price)
   flags: dup_misread_seller (same physical sale recorded under a misread seller name), seller_two_shops,
          extreme_price (price_each < 0.1x or > 10x the item's median of other sales; tag only, decide in f)

Code review 1.7 / 1.10 (2026-10-10): reads the snapshot mm_paths resolves (MM_DB / MM_WORK; was a hardcoded
research.db and a stale T_END), flags the double-counted sales by content (mm_paths.duplicate_sales; the ids were
hardcoded and are renumbered between snapshots), computes r_sale / n_item here (was a merge by sale id onto
sales_rel.pkl, built on another snapshot), and writes no seller names. The engine joins this file on
(listing_id, scan_id), which are stable across snapshots.

    python build_evidence.py [--out PATH]      (default: mm_paths.work_dir(this folder)/sales_evidence.csv)"""
import os, sqlite3, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(os.path.dirname(HERE))
if RESEARCH not in sys.path:
    sys.path.append(RESEARCH)
import mm_paths  # noqa: E402
OUT = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else \
    os.path.join(mm_paths.work_dir(HERE, 'sales_evidence'), 'sales_evidence.csv')
_db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
T_END = mm_paths.last_scan_jd()


def q(sql, *a):
    return pd.read_sql_query(sql, _db, params=a)


def loo_median(v):
    """Median of the other values, for each value (leave-one-out; NaN for a single value)."""
    v = np.asarray(v, dtype=float)
    n = len(v)
    if n < 2:
        return np.full(n, np.nan)
    o = np.argsort(v, kind='mergesort')
    a, i, m = v[o], np.arange(n), n - 1           # i: the sorted position removed; m values remain
    kth = lambda r: np.where(r < i, a[r], a[np.minimum(r + 1, n - 1)])   # noqa: E731  r-th smallest of the rest
    med = kth(m // 2) if m % 2 else (kth(m // 2 - 1) + kth(m // 2)) / 2
    out = np.empty(n)
    out[o] = med
    return out


fp0 = mm_paths.fingerprint(_db)
s = q("""select s.id, s.kind, s.item_id, s.item_name, s.category, s.is_cash, s.unit_price, s.bundle_size, s.quantity,
                s.quantity_assumed, s.mesos, s.raw_price, s.stats is not null has_stats, lower(s.seller) who, s.channel, s.room,
                s.seller_verified, s.price_verified, s.name_verified, julianday(s.sold_after) sa, julianday(s.seen_at) se,
                s.scan_id, s.prev_scan_id, s.session_id, s.listing_id, s.prev_listing_id,
                p.channel p_ch, p.room p_rm, sc.crawl_id, sc.sign_x, sc.sign_y, julianday(coalesce(sc.started_at, sc.scanned_at)) scan_t0
         from sales s join scans sc on sc.id = s.scan_id left join scans p on p.id = s.prev_scan_id""")
c = q("""select id, channel, room, julianday(started_at) t0, julianday(finished_at) t1, shops_failed from crawls
         where finished_all = 1 and channel_confirmed is not 0""").sort_values('t0')
allc = q("select id, julianday(started_at) t0 from crawls").set_index('id').t0
cs = q("select crawl_id, x, y, outcome, scan_id from crawl_shops")
sc = q("""select id, lower(seller) who, crawl_id, session_id, excluded is null and complete is not 0 usable,
                 julianday(coalesce(started_at, scanned_at)) t0 from scans where crawl_id is not null""")
by_crawl = {k: g for k, g in sc.groupby('crawl_id')}
cs_by = {k: g for k, g in cs.groupby('crawl_id')}
c_by = {k: g for k, g in c.groupby(['channel', 'room'])}

def room_bound(r):
    cr = c_by.get((r.channel, r.room))
    if cr is None: return np.nan, 'no earlier complete crawl'
    start = allc.get(r.crawl_id, r.scan_t0) if r.crawl_id == r.crawl_id else r.scan_t0
    prev = cr[(cr.t0 < start - 1e-9) & (cr.id != r.crawl_id)]
    if not len(prev): return np.nan, 'no earlier complete crawl'
    p = prev.iloc[-1]
    g = by_crawl.get(p.id)
    if g is not None and (g.who == r.who).any():
        m = g[g.who == r.who].iloc[0]
        if m.usable and m.session_id != r.session_id:
            return m.t0, 'seller there, older session'
        return np.nan, 'seller there, same or unreadable session'
    spots = cs_by.get(p.id)
    if spots is None:
        return (p.t0, 'absent') if p.shops_failed == 0 else (np.nan, 'crawl had unopened shops, no spot records')
    if r.sign_x != r.sign_x:
        return (p.t0, 'absent') if not (spots.outcome != 'logged').any() else (np.nan, 'no sign point')
    if len(spots[(spots.outcome != 'logged') & ((spots.x - r.sign_x).abs() <= 30) & ((spots.y - r.sign_y).abs() <= 30)]):
        return np.nan, 'unopened shop at its spot'
    return p.t0, 'absent'

rb = [room_bound(r) if r.kind in ('sold_on_first_sight', 'partial_on_first_sight') else (np.nan, '') for r in s.itertuples()]
s['room_lb'] = [x[0] for x in rb]; s['room_lb_why'] = [x[1] for x in rb]
same = (s.p_ch == s.channel) & (s.p_rm == s.room)
s['t_lo'] = np.nan; s['t_lo_src'] = 'none'
k = ~s.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))
s.loc[k, 't_lo'] = s.sa[k]; s.loc[k, 't_lo_src'] = 'prev_scan'
f = ~k
for cond, src, val in ((f & same & s.sa.notna(), 'prev_scan_same_room', None),):
    s.loc[cond, 't_lo'] = np.fmax(s.sa[cond], s.room_lb[cond]); s.loc[cond, 't_lo_src'] = src
cond = f & ~same & s.room_lb.notna()
s.loc[cond, 't_lo'] = s.room_lb[cond]; s.loc[cond, 't_lo_src'] = 'room_absent'
cond = f & ~same & s.room_lb.isna() & s.sa.notna()
s.loc[cond, 't_lo'] = s.sa[cond]; s.loc[cond, 't_lo_src'] = 'prev_scan_other_room'
s['t_known'] = s.se; s['t_hi'] = s.se
s['win_h'] = (s.t_hi - s.t_lo) * 24
s['qty_exact'] = 1 - s.quantity_assumed
recharge = (s.item_id // 10000).isin([207, 233])
s['price_each'] = np.where(recharge, s.unit_price, s.unit_price / s.bundle_size)
s['units'] = np.where(recharge, s.quantity / s.bundle_size, s.quantity)   # sets for rechargeables
s['rechargeable'] = recharge.astype(int)
# the same physical sale recorded twice (a misread seller name continued the shop's session): by content
s['dup_misread_seller'] = s.id.isin(mm_paths.duplicate_sales(_db, expect=2)).astype(int)
# price relative to the item's other sales (leave-one-out median; as outliers.py, every sale of the item)
s['pe_raw'] = s.unit_price / s.bundle_size
s['n_item'] = s.groupby('item_id').id.transform('size')
s['r_sale'] = np.nan
for _, g in s[s.item_id.notna()].groupby('item_id'):
    s.loc[g.index, 'r_sale'] = g.pe_raw.values / loo_median(g.pe_raw.values)
s['extreme_price'] = ((s.n_item >= 6) & ((s.r_sale < 0.1) | (s.r_sale > 10))).astype(int)
s['test'] = (s.se >= T_END - 0.5).astype(int)
cols = ['id', 'kind', 'item_id', 'item_name', 'category', 'is_cash', 'rechargeable', 'price_each', 'unit_price', 'bundle_size', 'quantity', 'units',
        'qty_exact', 'mesos', 'raw_price', 'channel', 'room', 't_known', 't_lo', 't_hi', 't_lo_src', 'room_lb_why', 'win_h',
        'seller_verified', 'price_verified', 'dup_misread_seller', 'extreme_price', 'r_sale', 'test', 'scan_id', 'prev_scan_id',
        'session_id', 'listing_id', 'prev_listing_id']
assert not ({'seller', 'who'} & set(cols)), 'no seller names in the output'
if mm_paths.fingerprint(_db) != fp0:
    raise RuntimeError('the snapshot changed while sales_evidence was built')
tmp = OUT + '.tmp%d' % os.getpid()
s[cols].to_csv(tmp, index=False)
os.replace(tmp, OUT)
print('rows:', len(s), '->', OUT, '; double-counted (flagged):', s.id[s.dup_misread_seller == 1].tolist())
print(s.groupby(['test', 'kind', 't_lo_src']).agg(n=('id', 'size'), units=('units', 'sum'), med_win_h=('win_h', 'median'),
      p90_win_h=('win_h', lambda x: x.quantile(.9)), exact_qty=('qty_exact', 'mean')).round(2).to_string())
print('\nfirst-sight room-bound outcome (test window):')
print(s[(s.test == 1) & (s.kind == 'sold_on_first_sight')].groupby(['t_lo_src', 'room_lb_why']).size().to_string())

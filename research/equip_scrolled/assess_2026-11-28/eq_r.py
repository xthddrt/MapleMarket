"""Every equipment copy other sellers listed (as eq_q.py: one episode = one seller's listing of one copy, fair = the lean
state's at its first listing, 3+ identical sales, fair 40k+), with what was known when it was first listed: its group's
identical sales in the 3 and 7 days before, the age of the newest one, the other identical copies up then. Saved for
the tables (eq_s.py)."""
import bisect, collections, pickle, sqlite3, sys
from datetime import datetime
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
key = lambda s: s[6:] if s.startswith("000000") else s[:10]
equip = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category='Equip' AND is_cash=0")}
fair0, cellof = {}, {}
for item, cell, serial, seller, f, ns in st.execute("SELECT item, cell, serial, seller, fair, ns FROM e_copy WHERE fair IS NOT NULL AND ns >= 3"):
    fair0.setdefault((item, serial, seller), 10 ** f); cellof[(item, serial)] = cell
gs = collections.defaultdict(list)   # group -> its sales' times (s), sorted; and item -> its sales' times
its = collections.defaultdict(list)
for item, cell, t in st.execute("SELECT item, cell, t FROM e_sale ORDER BY t"):
    gs[(item, cell)].append(t / 1e3); its[item].append(t / 1e3)
ep = {}
for item, serial, seller, at, price, sold in db.execute(
        "SELECT l.item_id, l.serial, s.seller, s.scanned_at, l.price, l.sold FROM listings l JOIN scans s ON s.id = l.scan_id "
        "WHERE l.serial IS NOT NULL"):
    if item not in equip or not price:
        continue
    k = (item, key(serial), seller)
    if k not in fair0:
        continue
    t = datetime.fromisoformat(at).timestamp()
    e = ep.get(k)
    if e is None:
        e = ep[k] = [t, t, None, price, [], None]
    e[0] = min(e[0], t)
    if sold:
        if e[2] is None or t < e[2]:
            e[2], e[5] = t, price
    else:
        e[1] = max(e[1], t); e[4].append((t, price))
end = max(e[1] for e in ep.values())
by_g = collections.defaultdict(list)
for (item, ser, seller), (t0, tl, ts, p0, path, sp) in ep.items():
    by_g[(item, cellof.get((item, ser)))].append((t0, ts if ts is not None else tl, seller, sorted(path)))
D = 86400.0
rows = []
for (item, ser, seller), (t0, tl, ts, p0, path, sp) in ep.items():
    f = fair0[(item, ser, seller)]
    if f < 40_000:
        continue
    path.sort()
    g = (item, cellof.get((item, ser)))
    S = gs.get(g, [])
    i = bisect.bisect_left(S, t0)
    n3, n7 = i - bisect.bisect_left(S, t0 - 3 * D), i - bisect.bisect_left(S, t0 - 7 * D)
    I = its.get(item, []); j = bisect.bisect_left(I, t0)
    others = [min([p for t, p in pth if t <= t0] or [1e18]) for a, b, sel, pth in by_g[g] if sel != seller and a <= t0 <= b]
    others = [o for o in others if o < 1e17]
    rows.append(dict(item=item, g=g, f=f, p0=path[0][1] if path else p0, t0=t0, tl=tl, ts=ts, sp=sp, n3=n3, n7=n7,
                     age=(t0 - S[i - 1]) / D if i else None, item7=j - bisect.bisect_left(I, t0 - 7 * D),
                     n_other=len(others), c_other=min(others) if others else None, path=path, seller=seller))
pickle.dump({"rows": rows, "end": end}, open(sys.argv[2], "wb"))
print(f"{len(rows):,} listed copies, {sum(r['ts'] is not None for r in rows):,} seen sold; to {datetime.fromtimestamp(end):%m-%d %H:%M}")

# Runs ON THE SERVER, read-only (piped over ssh, nothing written there): the last day's room visits (C rows) and every
# shop those visits listed (S rows: where, whose, its title, first and last visit that listed it, and its first 40 visits).
import sqlite3, json, sys, csv
db = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
w = csv.writer(sys.stdout); shops = {}
for cid, st, fin, ch, room, found, logged, nserver, ss, known, machine in db.execute(
        "select id, started_at, finished_at, channel, room, shops_found, shops_logged, server_shop_count, server_shops, shops_known, machine from crawls order by id"):
    w.writerow(["C", cid, st, fin, ch, room, found, logged, nserver, known, machine])
    if not ss: continue
    for s in json.loads(ss):
        k = (ch, s.get("owner_id"), s.get("shop_id")); r = shops.get(k)
        if r is None: shops[k] = r = [s.get("title"), room, st, st, 0, []]
        r[3] = st; r[4] += 1
        if len(r[5]) < 40: r[5].append(st)
for (ch, oid, sid), (title, room, first, last, n, times) in shops.items():
    w.writerow(["S", ch, room, oid, sid, title, first, last, n, "|".join(times)])

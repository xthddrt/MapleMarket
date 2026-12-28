# What each seller had listed before (from the local central copy, to 12-09 09:50 CST): per shop read, the dearest price
# and the count of dear items. -> stock.json {seller id: [[t, top price, items 1M+, items 300k+, items]]} (the last 21-40 reads kept)
import sqlite3, json, sys, collections, time
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
lo = db.execute("select min(id) from scans where scanned_at >= '2026-11-27'").fetchone()[0]
print("scans from id", lo, flush=True); t0 = time.time(); out = collections.defaultdict(list); n = 0
for sid, at, top, n1m, n300, cnt in db.execute(
        "select s.seller_id, s.scanned_at, max(l.price), sum(l.price >= 1000000), sum(l.price >= 300000), count(*) "
        "from scans s join listings l on l.scan_id = s.id where s.id >= ? and s.seller_id is not null group by s.id", (lo,)):
    n += 1; a = out[sid]; a.append([round(ts(at)), top, n1m, n300, cnt])
    if len(a) > 40: del a[:20]
print("reads", n, "sellers", len(out), f"{time.time() - t0:.0f} s", flush=True)
json.dump({str(k): v for k, v in out.items()}, open(D + "stock.json", "w"), separators=(",", ":"))

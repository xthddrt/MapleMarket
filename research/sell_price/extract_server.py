"""Server side: every packet-read shop row (one line each) and the hourly fair price per item, as gzip CSV in /tmp."""
import csv, glob, gzip, json, os, sqlite3, time, zlib
from datetime import datetime
t0 = time.time()
db = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
n = 0
with gzip.open("/tmp/mm_rows.csv.gz", "wt", newline="", compresslevel=4) as f:
    w = csv.writer(f)
    w.writerow("scan t ch room seller shop pos item price bundle qty listed sold copy upg exp".split())
    cur = db.execute("""SELECT s.id, s.scanned_at, s.channel, s.room, s.seller_id, s.shop_id, l.position, l.item_id, l.price, l.bundle_size,
                               l.quantity, l.listed_quantity, l.sold, l.stats, l.upgrades, l.expires_at
                        FROM scans s JOIN listings l ON l.scan_id = s.id
                        WHERE s.source = 'server' AND s.excluded IS NULL AND l.item_id IS NOT NULL AND l.price > 0""")
    for sid, at, ch, room, seller, shop, pos, item, price, bundle, qty, listed, sold, stats, upg, exp in cur:
        copy = ""
        if stats:
            try:
                d = json.loads(stats)
                copy = zlib.crc32(json.dumps(sorted((k, v.get("value")) for k, v in d.items() if isinstance(v, dict))).encode())
            except Exception:
                copy = -1
        t = int(datetime.fromisoformat(at).timestamp())
        w.writerow((sid, t, ch, room, seller, shop, pos, item, price, bundle or 1, qty or 0, "" if listed is None else listed, sold, copy,
                    upg or 0, 1 if exp else 0))
        n += 1
print(n, "rows", round(time.time() - t0), "s", flush=True)
m = 0
with gzip.open("/tmp/mm_fair.csv.gz", "wt", newline="", compresslevel=4) as f:
    w = csv.writer(f)
    w.writerow(("item", "hour", "fair"))
    for path in sorted(glob.glob("/srv/market/data/fair_web/hist/*.jsonl")):
        item = os.path.basename(path)[:-6]
        if not item.isdigit():
            continue
        last = {}
        with open(path) as h:
            for line in h:
                i = line.find('"f":[[')
                if i < 0:
                    continue
                j = line.find("]]", i)
                try:
                    arr = json.loads(line[i + 4:j + 2])
                except Exception:
                    continue
                for e in arr:
                    if e[1] is not None:
                        last[e[0] // 3600000] = e[1]
        for hr in sorted(last):
            w.writerow((item, hr, last[hr]))
            m += 1
print(m, "fair points", round(time.time() - t0), "s", flush=True)

# ---- the rooms' crawl times (data/mm_crawls.csv.gz) ----
import sys
from datetime import datetime
db = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
print([r[1] for r in db.execute("pragma table_info(crawls)")], file=sys.stderr)
ts = lambda s: int(datetime.fromisoformat(s).timestamp()) if s else ""
with gzip.open("/tmp/mm_crawls.csv.gz", "wt", newline="") as f:
    w = csv.writer(f); w.writerow("crawl ch room start end found logged known".split()); n = 0
    for r in db.execute("SELECT id, channel, room, started_at, finished_at, shops_found, shops_logged, shops_known FROM crawls "
                        "WHERE channel IS NOT NULL AND room IS NOT NULL AND julianday(started_at) >= julianday('2026-11-14')"):
        w.writerow((r[0], r[1], r[2], ts(r[3]), ts(r[4]), r[5] or 0, r[6] or 0, r[7] or 0)); n += 1
print(n, "crawls", file=sys.stderr)

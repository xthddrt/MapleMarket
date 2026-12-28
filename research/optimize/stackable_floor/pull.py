"""Read-only pull for the stackable-floor question: the last days' offers, sales, fair lines, buy orders, inventory."""
import gzip, json, math, os, sqlite3, sys
APP = "/srv/market/refresh"
for p in (APP + "/research/lean", APP + "/research/optimize", APP):
    sys.path.insert(0, p)
import export_deviation as XD  # noqa
import fair  # noqa  (research/lean/fair.py: commit bc4414e)
BR = XD.BR
DATA = "/srv/market/data"
XD.FAIR = DATA + "/fair_web"
DAYS_L, DAYS_S = 7, 14
db = sqlite3.connect(f"file:{DATA}/central.db?mode=ro", uri=True)
st = sqlite3.connect("file:/srv/market/lean/state.db?immutable=1", uri=True)
buy = {int(i) for i in XD.trade_items.buy_ids(db)}
stack = ({i for i, c, m in db.execute("SELECT item_id, category, max_stack FROM game_items")
          if c in ("Etc", "Use", "Setup") and str(m) not in ("1", "1.0")} | set(fair.meta(st, "d_stack", [])))
XD.stackable = lambda _db: stack
fi = XD.items(db, buy)
last = db.execute("SELECT max(scanned_at) FROM scans").fetchone()[0]
last_ms = XD.iso_ms(last)
jd = lambda ms: (ms + 210866760000000) / 86400000.0
out = gzip.open("/tmp/mm_stack_pull.jsonl.gz", "wt", encoding="utf-8")
w = lambda kind, v: out.write(json.dumps([kind, v], separators=(",", ":")) + "\n")
names = dict(db.execute("SELECT item_id, name FROM game_items"))
w("meta", {"last": last, "last_ms": last_ms, "ours": XD.OURS, "min_sales": BR.MIN_SALES,
           "untr": [r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")],
           "perm": fair.meta(st, "perm", []), "t10": fair.meta(st, "d_tenth", {})})
for iid, r in fi.items():
    w("item", [iid, names.get(iid), r["kind"], r["fair"], r["sigma_log10"], r.get("sales_24h"), r.get("new_seen")])
n = 0
since = last_ms - DAYS_L * 86400000
for row in db.execute(
        "SELECT s.id, s.scanned_at, s.machine, s.seller, s.channel, s.room, l.item_id, l.item_name, l.price, l.bundle_size, l.quantity, "
        "l.expires_at, l.position FROM scans s CROSS JOIN listings l ON l.scan_id = s.id WHERE julianday(s.scanned_at) >= ? AND "
        "l.price > 0 AND l.sold = 0 AND (l.item_id IN (SELECT value FROM json_each(?)) OR s.seller IN (SELECT value FROM json_each(?))) "
        "ORDER BY s.scanned_at", (jd(since) - 0.01, json.dumps(sorted(fi)), json.dumps(list(XD.OURS)))):
    row = list(row); row[1] = XD.iso_ms(row[1])
    if row[1] >= since:
        w("L", row); n += 1
print("listings", n, flush=True)
n = 0
since_s = last_ms - DAYS_S * 86400000
for row in db.execute(
        "SELECT x.id, x.seen_at, s.machine, x.seller, x.channel, x.room, x.item_id, x.item_name, x.unit_price, x.bundle_size, x.quantity, "
        "x.expires_at, x.kind, x.sold_after, x.quantity_assumed FROM scans s CROSS JOIN sales x ON x.scan_id = s.id "
        "WHERE julianday(s.scanned_at) >= ? AND x.unit_price > 0 AND (x.item_id IN (SELECT value FROM json_each(?)) OR "
        "x.seller IN (SELECT value FROM json_each(?)))", (jd(since_s) - 0.01, json.dumps(sorted(fi)), json.dumps(list(XD.OURS)))):
    row = list(row); row[1] = XD.iso_ms(row[1]); row[13] = XD.iso_ms(row[13]) if row[13] else None
    w("S", row); n += 1
print("sales", n, flush=True)
n = 0
for iid in fi:
    pts = fair.line_since(XD.FAIR, iid, since_s)
    L = [[int(a), float(f), round(math.log10(h / f), 5)] for a, f, lo, h in pts if f and h and f > 0 and h > f]
    if L:
        w("F", [iid, L]); n += 1
print("lines", n, flush=True)
ops = sqlite3.connect(f"file:{DATA}/ops.db?mode=ro", uri=True)
cols = [r[1] for r in ops.execute("PRAGMA table_info(buy_orders)")]
for row in ops.execute("SELECT * FROM buy_orders"):
    d = dict(zip(cols, row)); d.pop("ref_image", None)
    w("O", d)
for row in ops.execute("SELECT id, machine, taken_at, reason, items FROM inventory ORDER BY id DESC LIMIT 6"):
    w("I", list(row))
out.close()
print("done", os.path.getsize("/tmp/mm_stack_pull.jsonl.gz"), flush=True)

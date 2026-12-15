import json, sqlite3, sys, time, urllib.parse, urllib.request
sys.path.insert(0, "/srv/market/app")
import equip_feed as EF
KEY = '1082000|[[["CR", 2], ["WDEF", 6]], 5]'
out = {}
for name, url in (("chart", "/api/variants/chart?key="), ("level", "/api/buy-level?key=")):
    out[name] = json.load(urllib.request.urlopen("http://127.0.0.1:8765" + url + urllib.parse.quote(KEY), timeout=60))
t = json.load(open("/srv/market/data/equip_deviation_web/equip_feed.json"))
out["group"] = t["items"]["1082000"][KEY.split("|", 1)[1]]
st = sqlite3.connect("file:/srv/market/lean/sales_fair.db?mode=ro", uri=True, timeout=30)
out["grp"] = json.loads(st.execute("SELECT g FROM grp WHERE key = ?", (KEY,)).fetchone()[0])
r = st.execute("SELECT pts FROM quote WHERE key = ?", (KEY,)).fetchone()
out["qpts"] = json.loads(r[0]) if r else None
db = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True, timeout=30)
since = time.time() - 9 * 86400
rows = []
t0 = time.time()
for lid, ts, seller, price, serial, stats, sold in db.execute(
        "SELECT l.id, c.scanned_at, c.seller, l.price, l.serial, l.stats, l.sold FROM listings l JOIN scans c ON c.id = l.scan_id "
        "WHERE l.item_id = 1082000 AND l.id > 14526010"):
    if EF.copy_key(stats) == KEY.split("|", 1)[1]:
        rows.append([lid, ts, seller, price, serial, sold])
out["listings"] = rows
out["took"] = time.time() - t0
json.dump(out, sys.stdout)

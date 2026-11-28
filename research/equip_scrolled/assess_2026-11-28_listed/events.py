"""Every equipment copy's listing history by seller (the central database's listings: every reading), kept as its price
changes and when it was last seen: for the replay with price cuts (replay2.py). A reading's group is its own stats' (a
copy keeps its serial when its next owner scrolls it: the group by serial put a plain copy in the scrolled one's).
    python events.py <state.db> <central.db> <out.pkl>"""
import json, pickle, sqlite3, sys, time
from datetime import datetime
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
db = sqlite3.connect(f"file:{sys.argv[2]}?mode=ro", uri=True)
canon = lambda k: json.dumps(json.loads(k), separators=(",", ":"))
cell_of = {(item, canon(k)): cell for item, cell, k in st.execute("SELECT item, cell, key FROM e_cell")}
fair0 = {}
for item, cell, serial, seller, f in st.execute("SELECT item, cell, serial, seller, fair FROM e_copy ORDER BY t, cid"):
    fair0.setdefault((item, serial, seller, cell), f)
items = sorted({i for i, _ in cell_of})
print(len(cell_of), "groups of", len(items), "items", flush=True)
rec = {}   # (item, serial, seller, cell) -> [last price, last seen, [(t, price), ...]]
T, KEY = {}, {}
n = nokey = 0; t0 = time.time()
q = ",".join(map(str, items))
for item, serial, price, stats, at, seller in db.execute(
        f"SELECT l.item_id, l.serial, l.price, l.stats, s.scanned_at, s.seller FROM listings l JOIN scans s ON s.id = l.scan_id "
        f"WHERE l.serial IS NOT NULL AND l.stats IS NOT NULL AND l.stats_checked = 1 AND COALESCE(l.sold, 0) = 0 AND l.item_id IN ({q}) AND s.excluded IS NOT 1"):
    n += 1
    if not price: continue
    ser = EF.serial_key(serial)
    if not ser.strip("0") or not ser.strip("f"): continue   # (a blank serial is no copy's own)
    ck = KEY.get(stats)
    if ck is None:
        k = EF.copy_key(stats)
        ck = KEY[stats] = canon(k) if k else ""
    cell = cell_of.get((item, ck))
    if cell is None:
        nokey += 1; continue
    t = T.get(at)
    if t is None:
        t = T[at] = datetime.fromisoformat(at).timestamp() * 1000
    k = (item, ser, seller, cell)
    r = rec.get(k)
    if r is None:
        rec[k] = [price, t, [(t, price)]]
    elif t >= r[1]:
        if price != r[0]:
            r[2].append((t, price)); r[0] = price
        r[1] = t
out = {}
for (item, ser, seller, cell), (lp, last, ev) in rec.items():
    out.setdefault((item, cell), []).append((ser, seller, ev[0][0], last, ev, fair0.get((item, ser, seller, cell))))
pickle.dump(out, open(sys.argv[3], "wb"))
print(f"{n:,} readings ({nokey:,} in no known group); {len(rec):,} copy-sellers in {len(out):,} groups; with a price change: "
      f"{sum(1 for r in rec.values() if len(r[2]) > 1):,}; with the lean fair: {sum(1 for k in rec if fair0.get(k) is not None):,}; {time.time() - t0:.0f}s")

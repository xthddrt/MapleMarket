"""Every non-equipment sale and quote as the live fair counts them (research/lean/sales_fair.py), with who sold, for the
regime-change backtest. Lines to stdout:
  S,sale id,item,t ms,price each,qty,seller key,shop id,listing id,has expiry
  L,listing id,slot position                                   (of a sold listing)
  Q,listing id,item,t ms,price each,seller key,has expiry,quantity,bundle,scan id   (unsold listings of a shop's FIRST read, ours left out)
  R,...the same fields...                                      (unsold listings of every LATER read of a shop, ours left out:
                                                                an offer the buy rule sees again; load.py passes them by)
  P,item                                                       (seen listed without an expiry: its expiring copies are another product)

    python3 extract_pts.py <central.db> <repo with trade_items.py> [scans after id] [sales after id] [listings after id] [seed scans]
seed scans: this many scans before <scans after id> are read too, only to know which shops were already open.
"""
import bisect
import sqlite3
import sys
import zlib
from array import array

db_path, repo = sys.argv[1:3]
scan_lo, sale_lo, list_lo, seed = (int(x) for x in (sys.argv[3:7] + ["0"] * 4)[:4])
sys.path.insert(0, repo)
import trade_items  # noqa: E402

db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
JD = "CAST(ROUND((julianday({}) - 2440587.5) * 86400000) AS INTEGER)"
equip = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) != 1")}
ours = {s.lower() for s in trade_items.OUR_SELLERS}
RECH = trade_items.RECHARGE
base = max(0, scan_lo - seed)
top = db.execute("SELECT MAX(id) FROM scans").fetchone()[0]
first_t = array("q", [0]) * (top - base + 1)     # a shop's first read: its time (0: not one, or ours)
t_of = array("q", [0]) * (top - base + 1)        # every read of another seller's shop: its time (0: ours, or a seed scan)
sk_of = array("q", [0]) * (top - base + 1)
shop_of = array("q", [0]) * (top - base + 1)
shops = set()
for sid, seller_id, shop_id, t, seller in db.execute(
        f"SELECT id, seller_id, shop_id, {JD.format('scanned_at')}, seller FROM scans WHERE id > ? ORDER BY id", (base,)):
    i = sid - base
    sk_of[i] = seller_id if seller_id is not None else -1 - zlib.crc32((seller or "").encode())
    shop_of[i] = shop_id if shop_id is not None else -sid
    k = (seller_id, shop_id)
    new = seller_id is None or shop_id is None or k not in shops
    shops.add(k)
    if t is not None and sid > scan_lo and (seller or "").lower() not in ours:
        t_of[i] = t
        if new:
            first_t[i] = t
del shops
print(f"scans read to {top}", file=sys.stderr, flush=True)

out = sys.stdout
lids = array("q")
for sid, item, price, bundle, qty, t, scan, lid, exp in db.execute(
        f"SELECT id, item_id, unit_price, bundle_size, quantity, {JD.format('seen_at')}, scan_id, listing_id, expires_at IS NOT NULL "
        "FROM sales WHERE id > ? ORDER BY id", (sale_lo,)):
    if item is None or price is None or qty is None or t is None or item in equip:
        continue
    pe = float(price) if item // 10000 in RECH else price / (bundle or 1)
    if not pe > 0:
        continue
    i = (scan or 0) - base
    ok = 0 < i < len(sk_of)
    out.write(f"S,{sid},{item},{t},{pe:.6g},{qty},{sk_of[i] if ok else 0},{shop_of[i] if ok else -sid},{lid or 0},{exp}\n")
    if lid:
        lids.append(lid)
lids = array("q", sorted(lids))
print(f"sales read: {len(lids)} with a listing", file=sys.stderr, flush=True)

perm, n = set(), 0
for lid, scan, item, price, bundle, sold, exp, lq, pos, qty in db.execute(
        "SELECT id, scan_id, item_id, price, bundle_size, sold, expires_at IS NOT NULL, listed_quantity IS NOT NULL, position, quantity "
        "FROM listings WHERE id > ?", (list_lo,)):
    if item is None or item in equip:
        continue
    if pos is not None:
        j = bisect.bisect_left(lids, lid)
        if j < len(lids) and lids[j] == lid:
            out.write(f"L,{lid},{pos}\n")      # (a sold listing's slot: S's 9th field is its listing id)
    if lq and not exp:
        perm.add(item)
    i = scan - base
    if sold or not price or price <= 0 or not 0 < i < len(t_of) or not t_of[i]:
        continue
    pe = float(price) if item // 10000 in RECH else price / (bundle or 1)
    out.write(f"{'Q' if first_t[i] else 'R'},{lid},{item},{t_of[i]},{pe:.9g},{sk_of[i]},{exp},{qty or 0},{bundle or 1},{scan}\n")
    n += 1
for item in sorted(perm):
    out.write(f"P,{item}\n")
print(f"quotes written: {n}", file=sys.stderr, flush=True)

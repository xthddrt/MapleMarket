import json, sqlite3, sys
rows = json.load(sys.stdin)
db = sqlite3.connect('file:/srv/market/data/central.db?mode=ro', uri=True)
def bound(ms):
    """the first listing id of a scan at or after ms"""
    jd = ms / 86_400_000 + 2440587.5
    s = db.execute("SELECT id FROM scans WHERE julianday(scanned_at) >= ? ORDER BY julianday(scanned_at) LIMIT 1", (jd,)).fetchone()
    if not s: return 1 << 62
    r = db.execute("SELECT MIN(id) FROM listings WHERE scan_id >= ?", (s[0],)).fetchone()
    return r[0]
DAY = 86_400_000
B = {}
for p in sorted({r['patch_ms'] for r in rows}):
    B[p] = (bound(p - 7 * DAY), bound(p), bound(p + 7 * DAY))
FULL = bound(1795154400000)   # 2026-11-15 00:00 CST: full coverage from here
out = []
for r in rows:
    b7, b0, a7 = B[r['patch_ms']]
    q = lambda lo, hi: db.execute("SELECT COUNT(*) FROM listings WHERE item_name = ? AND id >= ? AND id < ?", (r['name'], lo, hi)).fetchone()[0]
    first = db.execute("SELECT MIN(id) FROM listings WHERE item_name = ?", (r['name'],)).fetchone()[0]
    ft = db.execute("SELECT c.scanned_at FROM listings l JOIN scans c ON c.id = l.scan_id WHERE l.id = ?", (first,)).fetchone() if first else None
    sb = db.execute("SELECT COUNT(*), MIN(seen_at) FROM sales WHERE item_name = ? AND julianday(seen_at) < ?", (r['name'], r['patch_ms'] / DAY + 2440587.5)).fetchone()
    out.append({**r, 'before_all': q(0, b0), 'before_full': q(FULL, b0), 'before_7d': q(b7, b0), 'after_7d': q(b0, a7),
                'first_listing': ft[0] if ft else None, 'sales_before': sb[0], 'first_sale_any': sb[1]})
json.dump(out, sys.stdout)

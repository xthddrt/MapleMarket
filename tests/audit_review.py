"""Audit the review app's Sales and Quotes tabs: for every row the page can show, read the item back out
of the exact picture the page shows for it (row `pos` of the scan's rows image) and compare it with the
record. Also: rows images with an empty row in the middle (would shift every later slot), and room
screenshots / shop positions that are missing.

    python tests/audit_review.py
"""
import os
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import review_server as rs
import shop_reader as sr

db = sqlite3.connect(f"file:{rs.DB_PATH}?mode=ro", uri=True)
db.row_factory = sqlite3.Row
H = sr.ROW_TEXT_H
images, scans = {}, {}


def rows_of(scan_id):
    if scan_id not in images:
        path = db.execute("SELECT image_path FROM scans WHERE id = ?", (scan_id,)).fetchone()[0]
        im = cv2.imread(path) if path and os.path.exists(path) else None
        images[scan_id] = [] if im is None else [im[k * H:(k + 1) * H] for k in range(im.shape[0] // H)]
    return images[scan_id]


def shown(scan_id, pos):
    """What the picture the page shows for this slot says: (name, bundle, price, sold), or a problem."""
    rows = rows_of(scan_id)
    if not rows:
        return "no rows image"
    if pos is None or pos >= len(rows):
        return f"slot {pos} is past the image ({len(rows)} rows)"
    if sr.is_empty_row(rows[pos]):
        return f"slot {pos} is an empty row in the image"
    it = sr.parse_rows([rows[pos]])[0]
    # Greyed (sold) rows can't be read exactly; their OCR fallback is no check of the name.
    return (it["item_name"] if it["name_checked"] else None), it["bundle_size"], it["price"], it["sold"]


def same(record_name, bundle, price, got, check_price=True):
    if isinstance(got, str):
        return got
    name, b, p, _ = got
    if name is None:
        unread.append(record_name)
    elif not (record_name == name or (name.endswith("..") and record_name.startswith(name.rstrip(". ")))):
        return f"picture shows {name!r}"
    if check_price and (b, p) != (bundle, price):
        return f"picture shows {b} for {p}, record {bundle} for {price}"
    return None


problems = Counter()
unread = []   # names in greyed rows (prices still compared)
examples = {}


def bad(kind, msg):
    problems[kind] += 1
    examples.setdefault(kind, []).append(msg)


quotes = rs.quotes_list(db)
for q in quotes:
    got = shown(q["scan_id"], q["pos"])
    err = same(q["item_name"], q["bundle_size"], q["price"], got)
    if not err and not isinstance(got, str):
        it = sr.parse_rows([rows_of(q["scan_id"])[q["pos"]]])[0]
        if it["quantity"] != q["quantity"]:
            err = f"picture shows quantity {it['quantity']}, record {q['quantity']}"
    if err:
        bad("quote picture", f"quote {q['listing_id']} {q['item_name']!r} ({q['seller']}): {err}")
sales = rs.sales_list(db)
for s in sales:
    # the scan that saw it sold: same item in that slot (a sold row shows the price it had)
    err = same(s["item_name"], s["bundle_size"], s["unit_price"], shown(s["scan_id"], s["pos"]))
    if err:
        bad("sale picture", f"sale {s['id']} {s['item_name']!r} ({s['seller']}): {err}")
    if s["prev_pos"] is not None:
        err = same(s["item_name"], s["bundle_size"], s["unit_price"], shown(s["prev_scan_id"], s["prev_pos"]))
        if err:
            bad("sale previous picture", f"sale {s['id']} {s['item_name']!r} ({s['seller']}): {err}")
    elif s["kind"] not in ("sold_on_first_sight", "partial_on_first_sight"):
        bad("sale without previous listing", f"sale {s['id']} {s['kind']}")

# empty rows in the middle of a list: listing positions would no longer be image rows
for (scan_id,) in db.execute("SELECT DISTINCT scan_id FROM listings"):
    rows = rows_of(scan_id)
    filled = [k for k, r in enumerate(rows) if not sr.is_empty_row(r)]
    if filled and filled != list(range(len(filled))):
        bad("gap in rows image", f"scan {scan_id}: filled rows {filled}")

# room screenshots and shop positions behind each scan the tabs show
old_scans = 0
for scan_id in {r["scan_id"] for r in quotes} | {r["scan_id"] for r in sales}:
    d = rs.scan_detail(db, scan_id)
    if db.execute("SELECT crawl_id FROM scans WHERE id = ?", (scan_id,)).fetchone()[0] is None:
        old_scans += 1   # from before crawls (and their room screenshots and shop positions) were recorded
    elif not d["room_image"]:
        bad("no room screenshot", f"scan {scan_id} ({d['seller']}, FM{d['room']}, {d['scanned_at']})")
    elif not d["sign"]:
        bad("no shop position", f"scan {scan_id} ({d['seller']}, FM{d['room']}, {d['scanned_at']})")
    elif not (0 <= d["sign"][0] < 1366 and 0 <= d["sign"][1] < 768):
        bad("shop position off screen", f"scan {scan_id}: {d['sign']}")

print(f"checked {len(quotes)} quotes, {len(sales)} sales")
print(f"  (info) {len(unread)} sold rows whose greyed name can't be read exactly: price checked, name not")
print(f"  (info) {old_scans} scans from before room screenshots/shop positions were recorded")
if not problems:
    print("no problems")
for kind, n in problems.most_common():
    print(f"\n{kind}: {n}")
    for e in examples[kind][:8]:
        print("   ", e)

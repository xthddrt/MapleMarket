"""The Fair tab's chart data has every sale of our own stores marked "o" (central_server.mark_our_sales; owner, 2026-12-28), the ones from
before the refresh marked them itself too; nobody else's; an equipment item's by the second alone (its prices are its typical copy's).
Offline: a temp server database. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import tempfile
from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_oursales_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import sales  # noqa: E402
import trade_items  # noqa: E402

db = cs.DB = cs.open_db()
sales.ensure_table(db)
db.execute("CREATE TABLE IF NOT EXISTS game_items (item_id INTEGER PRIMARY KEY, name TEXT, category TEXT, is_cash INTEGER)")
db.executemany("INSERT INTO game_items (item_id, name, category, is_cash) VALUES (?, ?, 'Equip', ?)", [(1017021, "Mummy Mask", 1), (1302010, "Sword", 0)])


def sold(at, seller, name, price, bundle=1):
    sid = db.execute("INSERT INTO scans (scanned_at, channel, room, seller) VALUES (?, 1, 1, ?)", (at, seller)).lastrowid
    db.execute("INSERT INTO sales (kind, quantity, unit_price, bundle_size, item_name, seen_at, scan_id, seller) VALUES ('sold_on_first_sight', 1, ?, ?, ?, ?, ?, ?)",
               (price, bundle, name, at, sid, seller))


OURS = trade_items.OUR_SELLERS[-1]
sold("2026-12-18T15:41:59Z", OURS, "Mummy Mask", 1_099_999)
sold("2026-12-18T19:19:00Z", "Stranger", "Mummy Mask", 1_050_000)
sold("2026-12-19T03:26:28Z", OURS.upper(), "Mummy Mask", 979_999)
sold("2026-12-20T01:00:00Z", OURS, "Sword", 500_000)
db.commit()
t = cs._ms
row = lambda at, price, flag="", off=0: [t(at) + off, None, "f", price, 1, 1, None, None, None, flag]   # noqa: E731
d = {"key": "1017021", "name": "Mummy Mask", "sales": [
    row("2026-12-18T15:41:59Z", 1_099_999, off=-1), row("2026-12-18T15:41:59Z", 990_000), row("2026-12-18T19:19:00Z", 1_050_000),
    row("2026-12-19T03:26:28Z", 979_999), row("2026-12-27T00:00:00Z", 1_300_000, "o"), row("2026-12-27T01:00:00Z", 1_200_000, "a")]}
cs.mark_our_sales(d)
checks = [("our two old sales marked, a stranger's and one of the same second at another price not, a mark there already once",
           [s[9] for s in d["sales"]], ["o", "", "", "o", "o", "a"])]
e = {"key": "1302010", "name": "Sword", "sales": [row("2026-12-20T01:00:00Z", 431_000), row("2026-12-20T01:00:05Z", 500_000)]}
cs.mark_our_sales(e)
checks.append(("an equipment item's: by the second, its price the typical copy's", [s[9] for s in e["sales"]], ["o", ""]))
n = {"key": "5", "name": "Never", "sales": [row("2026-12-20T01:00:00Z", 1)]}
cs.mark_our_sales(n), cs.mark_our_sales(None)
checks.append(("an item we never sold, and none: as they are", n["sales"][0][9], ""))
cs._OUR_SALES["by"], path, cs.DB_PATH = None, cs.DB_PATH, os.path.join(TMP, "gone", "no.db")
cs.mark_our_sales(n)
cs.DB_PATH = path
checks.append(("a database that can't be read: the chart without the marks", n["sales"][0][9], ""))
conclude(checks)

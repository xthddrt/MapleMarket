"""sync_client.bootstrap: a failure part way (a fetch refused, a table that can't be written) leaves market.db's
tables as they were; it used to leave game_items empty (502 on nx_boxes, 2026-11-16). Offline: the server is faked.

    python tests/test_bootstrap_atomic.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sync_client as sc  # noqa: E402

TABLES = {"game_items": (["item_id", "name"], [[1, "Red Potion"], [2, "Blue Potion"]]),
          "nx_boxes": (["box_name"], [["Gold Apple"]]),
          "nx_box_items": (["box_name", "item_name"], [["Gold Apple", "Red Potion"]]),
          "item_kinds": (["item_name", "has_stats"], [["Red Potion", 0]])}


def fake_server(fail=None, bad_cols=None):
    def get(cfg, path, timeout=120):
        if path == "/api/status":
            return {"uploads": []}
        tbl = path.split("table=")[1]
        if tbl == fail:
            raise urllib.error.HTTPError(path, 502, "Bad Gateway", None, None)
        cols, rows = TABLES[tbl]
        return {"table": tbl, "columns": bad_cols if tbl == "nx_box_items" and bad_cols else cols, "rows": rows}
    return get


def game_items(path):
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT * FROM game_items ORDER BY rowid").fetchall()
    finally:
        db.close()


cfg = {"machine": "test-pc", "token": "x", "server": "http://unused"}
sc.say = lambda msg: None
checks = []
with tempfile.TemporaryDirectory() as d:
    sc.DB_PATH = os.path.join(d, "market.db")
    db = sqlite3.connect(sc.DB_PATH)
    db.execute("CREATE TABLE game_items (item_id, name)")
    db.execute("INSERT INTO game_items VALUES (9, 'old')")
    db.commit()
    db.close()

    for name, get in (("502 on nx_boxes", fake_server(fail="nx_boxes")),
                      ("nx_box_items can't be written (duplicate column)", fake_server(bad_cols=["a", "a"]))):
        sc.get = get
        try:
            sc.bootstrap(cfg)
            raised = False
        except Exception:
            raised = True
        checks.append((f"{name}: raised", raised, True))
        checks.append((f"{name}: game_items as it was", game_items(sc.DB_PATH), [(9, "old")]))

    sc.get = fake_server()
    sc.bootstrap(cfg)
    checks.append(("all fetched: game_items replaced", game_items(sc.DB_PATH), [(1, "Red Potion"), (2, "Blue Potion")]))

    os.remove(sc.DB_PATH)
    sc.get = fake_server(fail="nx_boxes")
    try:
        sc.bootstrap(cfg)
    except Exception:
        pass
    checks.append(("no market.db and a fetch fails: none made", os.path.exists(sc.DB_PATH), False))

failures = 0
for name, got, want in checks:
    ok = got == want
    failures += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {failures}")
sys.exit(1 if failures else 0)

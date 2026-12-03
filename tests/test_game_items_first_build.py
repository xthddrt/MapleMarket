"""A new display's runner with an empty market.db (owner, 2026-12-03: "Yes, add it"; mini-4 :8 stopped every pass at "No
game item data" until the table was built by hand and the runner started again): shop_reader.require_game_data builds
game_items from this display's own game data (build_game_items.refresh) and reads it in everywhere, so the first pass
goes on; with no game data to build from, it still refuses. Needs the game's data on this PC (config.local.json's
wine_prefix, or MM_GAME_DATA=<its Data folder>; skipped without).

    python tests/test_game_items_first_build.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_game_items as bgi  # noqa: E402
import shop_reader as sr  # noqa: E402

if bgi.data_stamp() is None:
    print(f"skipped: no game data in {bgi.DATA}\nFAILURES: 0")
    sys.exit(0)

tmp = tempfile.mkdtemp()
checks, logged = [], []
saved = sr.DB_PATH
try:
    # a new display's market.db: the file there, empty
    sr.DB_PATH = os.path.join(tmp, "market.db")
    open(sr.DB_PATH, "w").close()
    sr.GAME_ITEMS.clear()
    try:
        sr.require_game_data(logged.append)
        raised = None
    except RuntimeError as e:
        raised = str(e)
    con = sqlite3.connect(sr.DB_PATH)
    n = con.execute("SELECT COUNT(*) FROM game_items").fetchone()[0]
    kept = con.execute("SELECT COUNT(*) FROM game_items WHERE sub_category IS NULL "   # (as load_game_items: no looks)
                       "OR sub_category NOT IN ('Hair', 'Face', 'Skin')").fetchone()[0]
    checks += [
        ("an empty market.db: built from the game's data, no refusal", (raised, n > 5000), (None, True)),
        ("... read in everywhere (GAME_ITEMS, the categories)", (len(sr.GAME_ITEMS) > 3000, len(sr.ITEM_CATEGORIES) == kept),
         (True, True)),
        ("... said so, with the count", (any("building it from the game's data" in m for m in logged),
                                         any(f"game_items: {n} items" in m for m in logged)), (True, True)),
    ]
    logged.clear()
    sr.require_game_data(logged.append)
    checks.append(("the table there: nothing built again", logged, []))

    # no game data to build from: refused, saying why
    sr.DB_PATH = os.path.join(tmp, "other.db")
    open(sr.DB_PATH, "w").close()
    sr.GAME_ITEMS.clear()
    stamp, bgi.data_stamp = bgi.data_stamp, lambda: None
    try:
        sr.require_game_data(logged.append)
        raised = None
    except RuntimeError as e:
        raised = str(e)
    finally:
        bgi.data_stamp = stamp
    checks.append(("no game data either: refused, saying so", raised is not None and "no game data" in raised, True))
finally:
    sr.DB_PATH = saved
    sr.reload_game_items()

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

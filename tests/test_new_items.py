"""A shop holding an item game_items hasn't (a game update's new item; 2026-11-18: 13 of 495 shops read from the screen
for 5 new items): packet_shop rebuilds game_items from the game's data files (build_game_items.refresh, swapped in one
transaction), reads it again everywhere (shop_reader.reload_game_items) and reads the shop from the server's data; once
per change of the data files. On a copy of market.db's game_items without Moon and Sun Cape (1107026, new that day);
needs the game's data on this PC (skipped without).

    python tests/test_new_items.py      ends with FAILURES: n
"""
import os
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_game_items as bgi  # noqa: E402
import packet_shop as ps  # noqa: E402
import shop_reader as sr  # noqa: E402

CAPE = 1107026
if bgi.data_stamp() is None:
    print(f"skipped: no game data in {bgi.DATA}\nFAILURES: 0")
    sys.exit(0)

tmp = tempfile.mkdtemp()
db_path = os.path.join(tmp, "market.db")
src = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
db = sqlite3.connect(db_path)
src.backup(db)
db.execute("DELETE FROM game_items WHERE item_id = ?", (CAPE,))
db.commit()
db.close()

checks, logged = [], []
saved = (sr.DB_PATH, ps._ITEMS_BUILT_FOR[0])
slot = {"item_id": CAPE, "bundles": 1, "per": 1, "price": 1000, "kind": 1, "qty": 1, "stats": {}, "slots_left": 7,
        "upgrades": 0, "serial": "00", "expires_at": None, "tag": None, "pet_name": None, "pet_level": None}
try:
    sr.DB_PATH = db_path
    sr.reload_game_items()
    ps._NAMES.clear()
    ps._ITEMS_BUILT_FOR[0] = None
    before = len(sr.GAME_ITEMS)
    try:
        ps.listing(slot, 0)
        raised = None
    except ps.UnknownItem as e:
        raised = e.item_id
    checks.append(("the cape missing: UnknownItem, with its id", (raised, "Moon and Sun Cape" in sr.GAME_ITEMS),
                   (CAPE, False)))
    found = ps.refresh_items(CAPE, logged.append)
    con = sqlite3.connect(db_path)
    checks += [
        ("refresh_items: rebuilt, the cape found, said so", (found, any("Moon and Sun Cape" in m for m in logged)),
         (True, True)),
        ("... the table swapped whole, its index kept", (con.execute("SELECT name FROM game_items WHERE item_id = ?",
                                                                     (CAPE,)).fetchone(),
                                                         con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = "
                                                                     "'idx_game_items_name'").fetchone()[0]),
         (("Moon and Sun Cape",), 1)),
        ("... read again everywhere: names, sorted names, look-alikes, categories",
         ("Moon and Sun Cape" in sr.GAME_ITEMS, "Moon and Sun Cape" in sr.GAME_SORTED,
          sr.game_name_same_glyphs("Moon and Sun Cape"), sr.ITEM_CATEGORIES.get(CAPE), len(sr.GAME_ITEMS) > before),
         (True, True, "Moon and Sun Cape", "Equip", True)),
        ("... the shop's slot reads now", ps.listing(slot, 0)["item_name"], "Moon and Sun Cape"),
        ("the build's file beside the database removed", [f for f in os.listdir(tmp) if "game_items" in f], []),
        ("the same game data: not rebuilt again (an item the data hasn't)", ps.refresh_items(999999999, logged.append),
         False),
    ]
finally:
    sr.DB_PATH, ps._ITEMS_BUILT_FOR[0] = saved
    sr.reload_game_items()
    ps._NAMES.clear()
    shutil.rmtree(tmp)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

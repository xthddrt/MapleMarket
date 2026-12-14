"""A new display's runner with an empty market.db (owner, 2026-12-03: "Yes, add it"; mini-4 :8 stopped every pass at "No
game item data" until the table was built by hand and the runner started again): shop_reader.require_game_data builds
game_items from this display's own game data (build_game_items.refresh) and reads it in everywhere, so the first pass
goes on; with no game data to build from, it still refuses; and a shop's item game_items hasn't rebuilds it once
(packet_shop.refresh_items). Needs the game's data on this PC (config.local.json's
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

# a shop holding an item game_items hasn't (a game update's new item; 2026-11-18: 13 of 495 shops read from the screen for 5
# new items): packet_shop rebuilds game_items (build_game_items.refresh, swapped in one transaction), reads it again
# everywhere (shop_reader.reload_game_items) and reads the shop from the server's data; once per change of the data files.
# On a copy of market.db's game_items without Moon and Sun Cape (1107026, new that day).
import shutil  # noqa: E402
import packet_shop as ps  # noqa: E402
CAPE = 1107026
tmp2 = tempfile.mkdtemp()
db_path = os.path.join(tmp2, "market.db")
src = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
db = sqlite3.connect(db_path)
src.backup(db)
db.execute("DELETE FROM game_items WHERE item_id = ?", (CAPE,))
db.execute("DROP TABLE IF EXISTS game_items_stamp")   # (a table from before the patch: no stamp of today's data)
db.commit()
db.close()
logged = []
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
    checks.append(("the cape missing: UnknownItem, with its id", (raised, "Moon and Sun Cape" in sr.GAME_ITEMS), (CAPE, False)))
    found = ps.refresh_items(CAPE, logged.append)
    con = sqlite3.connect(db_path)
    checks += [
        ("refresh_items: rebuilt, the cape found, said so", (found, any("Moon and Sun Cape" in m for m in logged)), (True, True)),
        ("... the table swapped whole, its index kept",
         (con.execute("SELECT name FROM game_items WHERE item_id = ?", (CAPE,)).fetchone(),
          con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'idx_game_items_name'").fetchone()[0]),
         (("Moon and Sun Cape",), 1)),
        ("... read again everywhere: names, sorted names, look-alikes, categories",
         ("Moon and Sun Cape" in sr.GAME_ITEMS, "Moon and Sun Cape" in sr.GAME_SORTED,
          sr.game_name_same_glyphs("Moon and Sun Cape"), sr.ITEM_CATEGORIES.get(CAPE), len(sr.GAME_ITEMS) > before),
         (True, True, "Moon and Sun Cape", "Equip", True)),
        ("... the shop's slot reads now", ps.listing(slot, 0)["item_name"], "Moon and Sun Cape"),
        ("the build's file beside the database removed", [f for f in os.listdir(tmp2) if "game_items" in f], []),
        ("the same game data: not rebuilt again (an item the data hasn't)", ps.refresh_items(999999999, logged.append), False),
    ]
finally:
    sr.DB_PATH, ps._ITEMS_BUILT_FOR[0] = saved
    sr.reload_game_items()
    ps._NAMES.clear()
    shutil.rmtree(tmp2)

# a table built from older game data (2026-12-14: Brahma's 7,581 items, the other displays' 8,463 after the 12-08 patch;
# order 5103's Ascetic Path turned down as "not an item we buy"): built again before the next pass
# (shop_reader.game_items_current via require_game_data), the stamp kept; the buy list made again; an order's item
# game_items hasn't is learned before it is decided (buyer.know_item)
import buyer  # noqa: E402
PATH = 1442013   # Ascetic Path (the 12-08 patch)
tmp3 = tempfile.mkdtemp()
db_path = os.path.join(tmp3, "market.db")
db = sqlite3.connect(db_path)
src.backup(db)
db.execute("DELETE FROM game_items WHERE item_id = ?", (PATH,))
db.execute("DROP TABLE IF EXISTS game_items_stamp")
db.commit()
db.close()
saved = (sr.DB_PATH, ps._ITEMS_BUILT_FOR[0], sr._CURRENT_TRIED[0])
try:
    sr.DB_PATH = db_path
    sr.reload_game_items()
    ps._ITEMS_BUILT_FOR[0], sr._CURRENT_TRIED[0] = None, None
    gen = sr.GAME_ITEMS_GEN[0]
    checks.append(("a table from before the patch: no Ascetic Path, no stamp, not bought",
                   (PATH in sr.ITEM_CATEGORIES, sr.GAME_ITEMS_FROM[0], buyer.traded(PATH), buyer.is_equip(PATH)),
                   (False, None, False, False)))
    logged = []
    sr.require_game_data(logged.append)
    checks += [
        ("require_game_data: built again from the game's data, said so",
         (any("building it again" in m for m in logged), any("game_items:" in m for m in logged)), (True, True)),
        ("... the patch's items there, read in again, the stamp kept",
         (sr.ITEM_CATEGORIES.get(PATH), sr.GAME_ITEMS_FROM[0] == bgi.stamp_text(), bgi.built_stamp(db_path) == bgi.stamp_text(),
          sr.GAME_ITEMS_GEN[0] > gen), ("Equip", True, True, True)),
        ("... the buyer takes it as equipment now (the Equipment tab's rule)", buyer.is_equip(PATH), True),
    ]
    logged.clear()
    sr.require_game_data(logged.append)
    checks.append(("the next pass: nothing built again", logged, []))

    # the buyer: an order's unknown item rebuilds before it is decided (the same stale copy again)
    db = sqlite3.connect(db_path)
    db.execute("DELETE FROM game_items WHERE item_id = ?", (PATH,))
    db.execute("DELETE FROM game_items_stamp")
    db.commit()
    db.close()
    sr.reload_game_items()
    ps._ITEMS_BUILT_FOR[0], sr._CURRENT_TRIED[0] = None, None
    order = {"id": 5103, "item_id": PATH, "item_name": "Ascetic Path", "price": 66_666, "bundle_size": 1, "units": 1,
             "fair": 209_999.0, "machine": "richard-linux-5", "purpose": None}
    units, why = buyer.order_units(order)
    checks.append(("order 5103 on a stale table: learned first, decided as equipment (not 'not an item we buy')",
                   (PATH in sr.ITEM_CATEGORIES, "not an item we buy" in why, why.startswith("equipment")), (True, False, True)))
    checks.append(("an item the game's data hasn't either: not built again", buyer.know_item(999999999), False))
finally:
    sr.DB_PATH, ps._ITEMS_BUILT_FOR[0], sr._CURRENT_TRIED[0] = saved
    sr.reload_game_items()
    ps._NAMES.clear()
    shutil.rmtree(tmp3)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

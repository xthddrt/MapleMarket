"""Build the game_items reference table in market.db from the MapleStory Classic World data files:
every item's id, name, category, NX (cash) flag, requirements, upgrade slots, base stats, NPC price
and description. Run again after a game patch (packet_shop does it by itself when a shop holds an item the table
hasn't: refresh(), once per change of the game's data files; owner, 2026-11-18).

    python build_game_items.py                      # into market.db
    python build_game_items.py --db other.db        # (e.g. to compare first)

The data files: the game's Data folder (Windows: C:\\Nexon\\...; the Mac client keeps them in its Wine bottle), or
MM_GAME_DATA=<folder>.
"""
import glob
import json
import os
import sqlite3
import sys

import wz_reader


def _linux_data():
    """The Data folder in the game's Wine prefix: config.local.json "wine_prefix", else $WINEPREFIX, else ~/.wine (as
    game_io/linux.py WINE_PREFIX; not imported from there: research/optimize/strategy.py imports this module, and the
    research packages don't include python-xlib)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.local.json"), encoding="utf-8") as f:
            prefix = json.load(f).get("wine_prefix")
    except (OSError, ValueError):
        prefix = None
    prefix = os.path.expanduser(prefix or os.environ.get("WINEPREFIX") or "~/.wine")
    return os.path.join(prefix, "drive_c", "Nexon", "Library", "maplestorycw", "appdata", "Data")


DATA = os.environ.get("MM_GAME_DATA") or (
    os.path.expanduser("~/Library/Application Support/MapleStoryNA/Bottles/maplestory/drive_c/Nexon/Library/"
                       "maplestorycw/appdata/Data") if sys.platform == "darwin"
    else _linux_data() if sys.platform.startswith("linux")
    else r"C:\Nexon\Library\maplestorycw\appdata\Data")
ROOT = os.path.dirname(os.path.abspath(__file__))

# Equipment id ranges (id // 10000) -> what the tooltip calls the item type.
WEAPON_TYPES = {130: "One-handed Sword", 131: "One-handed Axe", 132: "One-handed Blunt Weapon",
                133: "Dagger", 137: "Wand", 138: "Staff", 140: "Two-handed Sword", 141: "Two-handed Axe",
                142: "Two-handed Blunt Weapon", 143: "Spear", 144: "Polearm", 145: "Bow", 146: "Crossbow",
                147: "Claw", 148: "Knuckle", 149: "Gun"}
EQUIP_TYPES = {100: "Hat", 101: "Face Accessory", 102: "Eye Accessory", 103: "Earrings", 104: "Top",
               105: "Outfit", 106: "Bottom", 107: "Shoes", 108: "Gloves", 109: "Shield", 110: "Cape",
               111: "Ring", 112: "Pendant", 113: "Belt", 114: "Medal", 180: "Pet Equipment"}
# Equipment info fields worth their own columns; everything else stays in the info JSON.
STAT_FIELDS = {"incSTR": "str", "incDEX": "dex", "incINT": "int", "incLUK": "luk", "incMHP": "max_hp",
               "incMMP": "max_mp", "incWAT": "weapon_attack", "incPAD": "weapon_attack",
               "incMAT": "magic_attack", "incMAD": "magic_attack", "incPDD": "weapon_def",
               "incMDD": "magic_def", "incACC": "accuracy", "incEVA": "evasion", "incSpeed": "speed",
               "incJump": "jump", "incCRT": "critical_rate", "incCRD": "critical_damage",
               "knockback": "knockback_chance"}


def scalars(d):
    return {k: v for k, v in d.items() if not isinstance(v, dict)}


def load_names():
    """item id -> (name, description, category, sub_category) from String data."""
    s = wz_reader.WzFile(os.path.join(DATA, "String", "String_000.wz"))
    out = {}
    eqp = s.read_image("Eqp.img")
    eqp = eqp.get("ClassicWorld", eqp.get("Eqp", eqp))
    for group, items in eqp.items():
        for iid, d in items.items():
            if isinstance(d, dict) and d.get("name"):
                out[int(iid)] = (d["name"].strip(), d.get("desc"), "Equip", group)   # (some names end in spaces or a line break)
    etc = s.read_image("Etc.img")
    sources = [("Consume.img", "Use", s.read_image("Consume.img")), ("Ins.img", "Setup", s.read_image("Ins.img")),
               ("Cash.img", "Cash", s.read_image("Cash.img")), ("Pet.img", "Pet", s.read_image("Pet.img")),
               ("Etc.img", "Etc", etc.get("Etc", etc))]
    for _, category, items in sources:
        for iid, d in items.items():
            if isinstance(d, dict) and d.get("name") and iid.isdigit():
                out[int(iid)] = (d["name"].strip(), d.get("desc"), category, None)
    return out


def load_info():
    """item id -> info dict (cash flag, requirements, stats, price, ...) from Character and Item."""
    info = {}
    for path in glob.glob(os.path.join(DATA, "Character", "*", "*_0*.wz")):
        wz = wz_reader.WzFile(path)
        for img in wz.images:
            name = img.rsplit("/", 1)[-1]
            if not name[:-4].isdigit():
                continue
            node = wz.read_image(img, only={"info"}).get("info")
            if isinstance(node, dict):
                info[int(name[:-4])] = scalars(node)
    for path in glob.glob(os.path.join(DATA, "Item", "*", "*_0*.wz")):
        wz = wz_reader.WzFile(path)
        for img in wz.images:
            tree = wz.read_image(img)
            # Item images hold many items: {"02000000": {"info": {...}}, ...}; pets are one per image, its info
            # at the top. (Until 2026-10-11 an image of up to 3 items was taken for a pet, and those items lost
            # all their data: Pet Food's stack limit and price, the EXP coupons, Safety Charm... 47 images.)
            items = [(img.rsplit("/", 1)[-1][:-4], tree)] if isinstance(tree.get("info"), dict) else tree.items()
            for iid, node in items:
                if iid.isdigit() and isinstance(node, dict) and isinstance(node.get("info"), dict):
                    info[int(iid)] = scalars(node["info"])
    return info


def load_nx_prices():
    """item id -> (NX price for one, days it lasts or 0 = permanent) from the Cash Shop's list of
    what it sells directly (Etc/Commodity.img). Items only obtainable from boxes aren't in it."""
    wz = wz_reader.WzFile(os.path.join(DATA, "Etc", "Etc_000.wz"))
    offers = {}
    for c in wz.read_image("Commodity.img").values():
        if not isinstance(c, dict) or not c.get("Price") or not c.get("Count"):
            continue
        per_one = c["Price"] / c["Count"]
        key = (not c.get("OnSale"), per_one)   # prefer what's on sale now, then the cheapest per item
        best = offers.get(c["ItemId"])
        if best is None or key < best[0]:
            offers[c["ItemId"]] = (key, round(per_one), c.get("Period", 0))
    return {item: (price, period) for item, (_, price, period) in offers.items()}


DEFAULT_STACK = 100   # the game's stack limit for an item whose data sets no slotMax


def stack_limit(category, slot_max):
    """(how many fit in one inventory slot, where that comes from). Checked 2026-10-11 against every verified shop
    listing on the central server (956 items, desk1 + desk2 + mac): no stack ever above its limit; 56 of the 68 items
    with their own slotMax and 42 of the 214 on the default seen at exactly the limit (a shop slot holds one stack)."""
    if category in ("Equip", "Pet"):
        return 1, "not stackable (equipment, pet)"
    if slot_max:
        return int(slot_max), "game data (slotMax)"
    return DEFAULT_STACK, "game default (no slotMax in the data)"


def item_type(item_id, category):
    if category != "Equip":
        return category
    return WEAPON_TYPES.get(item_id // 10000) or EQUIP_TYPES.get(item_id // 10000)


def main(argv):
    names, info, nx = load_names(), load_info(), load_nx_prices()
    db = sqlite3.connect(argv[argv.index("--db") + 1] if "--db" in argv else os.path.join(ROOT, "market.db"))
    db.executescript("""
        DROP TABLE IF EXISTS game_items;
        CREATE TABLE game_items (
            item_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT,          -- Equip, Use, Etc, Setup, Cash, Pet
            sub_category TEXT,      -- equipment slot group from the game data (Cap, Weapon, Longcoat...)
            item_type TEXT,         -- what the tooltip calls it (Hat, Polearm, Outfit...)
            is_cash INTEGER,        -- 1: NX item
            req_level INTEGER, req_str INTEGER, req_dex INTEGER, req_int INTEGER, req_luk INTEGER,
            req_job INTEGER,        -- bit flags: 1 warrior, 2 magician, 4 bowman, 8 thief, 0 any
            upgrade_slots INTEGER,  -- "Remaining Enhancements" on a fresh copy
            str INTEGER, dex INTEGER, int INTEGER, luk INTEGER, max_hp INTEGER, max_mp INTEGER,
            weapon_attack INTEGER, magic_attack INTEGER, weapon_def INTEGER, magic_def INTEGER,
            accuracy INTEGER, evasion INTEGER, speed INTEGER, jump INTEGER,
            critical_rate INTEGER, critical_damage INTEGER, knockback_chance INTEGER,
            attack_speed INTEGER,
            untradeable INTEGER,    -- 1: can't be traded (tradeBlock)
            one_of_a_kind INTEGER,  -- 1: you can only hold one
            req_fame INTEGER,
            npc_price INTEGER,      -- what an NPC shop pays
            nx_price INTEGER,       -- Cash Shop price in NX for one (NULL: not sold directly, e.g. box-only)
            nx_period_days INTEGER, -- how long the Cash Shop version lasts (0 = permanent)
            max_stack INTEGER,      -- slotMax as in the game data (NULL: not set there)
            description TEXT,
            info TEXT,              -- every info field from the game data, as JSON
            stack_limit INTEGER,    -- how many fit in one inventory slot (and one shop / store slot): see stack_limit()
            stack_limit_source TEXT -- "game data (slotMax)", "game default (no slotMax in the data)", "not stackable ..."
        );
        CREATE INDEX idx_game_items_name ON game_items(name);
    """)
    rows = []
    for iid, (name, desc, category, group) in names.items():
        i = info.get(iid, {})
        stats = {col: None for col in set(STAT_FIELDS.values())}
        for field, col in STAT_FIELDS.items():
            if field in i:
                stats[col] = i[field]
        rows.append((iid, name, category, group, item_type(iid, category),
                     int(bool(i.get("cash"))) if "cash" in i else int(category in ("Cash", "Pet")),
                     i.get("reqLevel"), i.get("reqSTR"), i.get("reqDEX"), i.get("reqINT"), i.get("reqLUK"),
                     i.get("reqJob"), i.get("tuc"),
                     stats["str"], stats["dex"], stats["int"], stats["luk"], stats["max_hp"], stats["max_mp"],
                     stats["weapon_attack"], stats["magic_attack"], stats["weapon_def"], stats["magic_def"],
                     stats["accuracy"], stats["evasion"], stats["speed"], stats["jump"],
                     stats["critical_rate"], stats["critical_damage"], stats["knockback_chance"],
                     i.get("attackSpeed"), int(bool(i.get("tradeBlock"))), int(bool(i.get("only"))),
                     i.get("reqPOP"), i.get("price"), *nx.get(iid, (None, None)), i.get("slotMax"), desc,
                     json.dumps(i) if i else None, *stack_limit(category, i.get("slotMax"))))
    db.executemany(f"INSERT INTO game_items VALUES ({','.join('?' * 42)})", rows)
    db.commit()
    by = {}
    for r in rows:
        by[r[2]] = by.get(r[2], 0) + 1
    print(f"{len(rows)} items ({', '.join(f'{k} {v}' for k, v in sorted(by.items()))}); "
          f"{sum(1 for r in rows if r[-3])} with game info, {sum(r[5] for r in rows)} NX")


def data_files():
    return ([os.path.join(DATA, "String", "String_000.wz"), os.path.join(DATA, "Etc", "Etc_000.wz")]
            + glob.glob(os.path.join(DATA, "Character", "*", "*_0*.wz")) + glob.glob(os.path.join(DATA, "Item", "*", "*_0*.wz")))


def data_stamp():
    """(newest mtime, total size) of the data files a build reads, None if there are none: a game update changes it."""
    stats = [os.stat(f) for f in data_files() if os.path.exists(f)]
    return (max(s.st_mtime_ns for s in stats), sum(s.st_size for s in stats)) if stats else None


STAMP_TABLE = "game_items_stamp"   # (one row: the data's stamp_text a refresh built game_items from)


def stamp_text(stamp=None):
    """data_stamp() (or the stamp given) as kept in STAMP_TABLE: "mtime_ns:size"; None without game data."""
    stamp = data_stamp() if stamp is None else stamp
    return f"{stamp[0]}:{stamp[1]}" if stamp else None


def built_stamp(db_path):
    """The game data's stamp_text game_items in db_path was last built from (refresh), None if not known (a table built
    before 2026-12-14, or by hand)."""
    try:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            row = db.execute(f"SELECT stamp FROM {STAMP_TABLE}").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def refresh(db_path):
    """Rebuild game_items in db_path from the game's data: built into a file beside it, then swapped in one transaction
    (readers never see the table empty or half-built), with the data's stamp it was built from (STAMP_TABLE: a runner
    builds it again when the game's data is newer, shop_reader.game_items_current). Returns its number of rows."""
    stamp = stamp_text()   # (taken first: data changed during the build is built again next time)
    tmp = db_path + ".game_items-new"
    if os.path.exists(tmp):
        os.remove(tmp)
    try:
        main(["--db", tmp])
        db = sqlite3.connect(db_path, isolation_level=None, timeout=30)
        try:
            db.execute("ATTACH DATABASE ? AS new", (tmp,))
            schema = [r[0] for r in db.execute("SELECT sql FROM new.sqlite_master WHERE tbl_name = 'game_items' "
                                               "AND sql IS NOT NULL ORDER BY type = 'index'")]   # (the table first)
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("DROP TABLE IF EXISTS main.game_items")
                for sql in schema:
                    db.execute(sql)
                db.execute("INSERT INTO main.game_items SELECT * FROM new.game_items")
                db.execute(f"CREATE TABLE IF NOT EXISTS main.{STAMP_TABLE} (stamp TEXT)")
                db.execute(f"DELETE FROM main.{STAMP_TABLE}")
                db.execute(f"INSERT INTO main.{STAMP_TABLE} (stamp) VALUES (?)", (stamp,))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            n = db.execute("SELECT COUNT(*) FROM main.game_items").fetchone()[0]
            db.execute("DETACH DATABASE new")
            return n
        finally:
            db.close()
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    main(sys.argv[1:])

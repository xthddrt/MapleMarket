"""Build the game_items reference table in market.db from the MapleStory Classic World data files:
every item's id, name, category, NX (cash) flag, requirements, upgrade slots, base stats, NPC price
and description. Run again after a game patch.

    python build_game_items.py
"""
import glob
import json
import os
import sqlite3

import wz_reader

DATA = r"C:\Nexon\Library\maplestorycw\appdata\Data"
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
            # Item images hold many items: {"02000000": {"info": {...}}, ...}; pets are one per image.
            items = tree.items() if not img.rsplit("/", 1)[-1][:-4].isdigit() or len(tree) > 3 else \
                [(img.rsplit("/", 1)[-1][:-4], tree)]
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


def item_type(item_id, category):
    if category != "Equip":
        return category
    return WEAPON_TYPES.get(item_id // 10000) or EQUIP_TYPES.get(item_id // 10000)


def main():
    names, info, nx = load_names(), load_info(), load_nx_prices()
    db = sqlite3.connect(os.path.join(ROOT, "market.db"))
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
            max_stack INTEGER,
            description TEXT,
            info TEXT               -- every info field from the game data, as JSON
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
                     json.dumps(i) if i else None))
    db.executemany(f"INSERT INTO game_items VALUES ({','.join('?' * 40)})", rows)
    db.commit()
    by = {}
    for r in rows:
        by[r[2]] = by.get(r[2], 0) + 1
    print(f"{len(rows)} items ({', '.join(f'{k} {v}' for k, v in sorted(by.items()))}); "
          f"{sum(1 for r in rows if r[-1])} with game info, {sum(r[5] for r in rows)} NX")


if __name__ == "__main__":
    main()

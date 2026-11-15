"""Check everything recorded in market.db against its evidence:
- item names against the game's item list (exact spelling)
- quantity, bundle size, price and sold against a fresh read of each scan's saved row image
- equipment stats against a fresh read of the saved tooltip, and against the item's base stats
Prints every disagreement. Read-only: it doesn't change the database.

    python audit.py [--since 2026-11-12T15:43]
"""
import sys
import glob
import json
import os
import re
from collections import Counter, defaultdict

import cv2

import shop_reader as sr


def main():
    db = sr.open_db()
    game = {r[0]: r for r in db.execute(
        "SELECT name, weapon_attack, magic_attack, weapon_def, magic_def, str, dex, int, luk, max_hp, "
        "max_mp, accuracy, evasion, speed, jump, critical_rate, critical_damage, knockback_chance, "
        "upgrade_slots FROM game_items")}
    problems = defaultdict(list)
    # (--since 2026-11-12T15:43: only the scans from then on, e.g. one run's; default: all)
    since = sys.argv[sys.argv.index("--since") + 1] if "--since" in sys.argv else ""
    scans = db.execute("SELECT id, scanned_at, channel, room, seller, shop_title, image_path FROM scans "
                       "WHERE scanned_at >= ? ORDER BY id", (since,)).fetchall()
    total = 0
    for sid, at, ch, room, seller, title, img in scans:
        listings = db.execute("SELECT id, position, item_name, quantity, bundle_size, price, sold, name_checked, "
                              "stats, stats_checked, item_id FROM listings WHERE scan_id = ? ORDER BY position",
                              (sid,)).fetchall()
        total += len(listings)
        where = f"scan {sid} {at[:16]} {seller}"
        if room is None or ch is None:
            problems["room/channel missing"].append(where)
        # 1. names against the game list
        for l in listings:
            name = l[2]
            if name not in game:
                problems["name not a game item"].append(f"{where}: slot {l[1] + 1} {name!r}")
            elif not l[7]:
                problems["name is a game item but marked unverified"].append(f"{where}: {name!r}")
        # 2. fields against a fresh read of the saved row image (not for a shop read from the game server's data,
        #    packet_shop: its image is only the first page as evidence, and nothing in its rows was read from it)
        from_server = db.execute("SELECT COUNT(*) FROM listings WHERE scan_id = ? AND raw_price LIKE '%(server data)'",
                                 (sid,)).fetchone()[0]
        if listings and from_server == len(listings):
            continue
        if not img or not os.path.exists(img):
            problems["row image missing"].append(where)
            continue
        im = cv2.imread(img)
        rows = [im[k * sr.ROW_TEXT_H:(k + 1) * sr.ROW_TEXT_H] for k in range(im.shape[0] // sr.ROW_TEXT_H)]
        fresh = sr.parse_rows(rows)
        if len(fresh) != len(listings):
            problems["item count differs from row image"].append(f"{where}: db {len(listings)}, image {len(fresh)}")
        for l, f in zip(listings, fresh):
            _, pos, name, qty, bundle, price, sold, *_ = l
            label = f"{where}: slot {pos + 1} {name!r}"
            shown = re.sub(r"(\.+|…)$", "", f["item_name"]).rstrip()
            if not name.startswith(shown) and not f["item_name"].startswith(re.sub(r"(\.+|…)$", "", name).rstrip()):
                problems["name differs from row image"].append(f"{label}: image reads {f['item_name']!r}")
            if price != f["price"]:
                problems["price differs from row image"].append(f"{label}: db {price}, image {f['price']}")
            if bundle != f["bundle_size"]:
                problems["bundle size differs"].append(f"{label}: db {bundle}, image {f['bundle_size']}")
            if bool(sold) != f["sold"]:
                problems["sold flag differs"].append(f"{label}: db {bool(sold)}, image {f['sold']}")
            if qty != f["quantity"]:
                problems["quantity differs from row image"].append(f"{label}: db {qty}, image {f['quantity']}")
            if f["price"] is None or not f["name_checked"] and f["item_name"] not in game:
                problems["row image itself not readable exactly"].append(f"{label}: {f['item_name']!r} {f['raw_price']!r}")
    # 3. stats: well-formed, and close to the item's base stats from the game data
    columns = {"Weapon Attack": 1, "Magic Attack": 2, "Weapon Def.": 3, "Magic Def.": 4, "STR": 5, "DEX": 6,
               "INT": 7, "LUK": 8, "MaxHP": 9, "MaxMP": 10, "Accuracy": 11, "Evasion": 12, "Speed": 13,
               "Jump": 14, "Critical Rate": 15, "Critical Damage": 16, "Knockback Chance": 17}
    # Base stats by game id: a name can belong to several items (e.g. a regular and an NX Red Headband).
    by_id = {r[0]: (None,) + r[1:] for r in db.execute(
        "SELECT item_id, weapon_attack, magic_attack, weapon_def, magic_def, str, dex, int, luk, max_hp, "
        "max_mp, accuracy, evasion, speed, jump, critical_rate, critical_damage, knockback_chance, "
        "upgrade_slots FROM game_items")}
    for lid, name, stats, checked, seller, item_id in db.execute(
            "SELECT l.id, l.item_name, l.stats, l.stats_checked, s.seller, l.item_id FROM listings l JOIN scans s "
            "ON s.id = l.scan_id WHERE l.stats IS NOT NULL AND s.scanned_at >= ?", (since,)):
        st = json.loads(stats)
        label = f"listing {lid} {seller} {name!r}"
        if not checked:
            problems["stats flagged unverified"].append(f"{label}: {st}")
        if "_unread" in st:
            problems["stat line unreadable"].append(f"{label}: {st['_unread']}")
        g = by_id.get(item_id)
        if not g:
            continue
        for key, v in st.items():
            if not isinstance(v, dict) or key not in columns and key != "Remaining Enhancements":
                continue
            if key == "Remaining Enhancements":
                if g[18] is not None and v["value"] > g[18]:
                    problems["more upgrade slots than the item has"].append(f"{label}: {v['value']} > {g[18]}")
                continue
            base = g[columns[key]]
            if "base" in v and base is not None and v["base"] != base:
                problems["tooltip base differs from game data"].append(f"{label} {key}: tooltip base {v['base']}, game {base}")
            if base is None and v["value"] > 0 and "base" not in v:
                problems["stat the item doesn't normally have"].append(f"{label} {key}: {v['value']}")
            elif base and abs(v["value"] - base) > max(5, base * 0.2):
                problems["stat far from the item's base"].append(f"{label} {key}: {v['value']} vs base {base}")
    print(f"Audited {len(scans)} scans, {total} listings.")
    if not problems:
        print("No problems found.")
    for kind, items in sorted(problems.items(), key=lambda kv: -len(kv[1])):
        print(f"\n{kind}: {len(items)}")
        for x in items[:25]:
            print("   ", x)
        if len(items) > 25:
            print(f"    ... {len(items) - 25} more")


if __name__ == "__main__":
    main()

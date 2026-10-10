"""Verify what the scraping PCs saved unverified, from what was uploaded (the website PC's job): works on a
fresh copy of the central data (deploy/fetch_central.py) and the uploaded screenshots, and sends the
corrections to the server (POST /api/correct), which keeps them over later uploads of the same rows.

    python deploy/fetch_central.py --images     # the data and the screenshots
    python deploy/verify_central.py             # show what it would correct, and why
    python deploy/verify_central.py --apply     # send them (the token: config.local.json or ~/.maple-market-secrets.json)

Only proof counts (never a guess):
  - same listing: another visit of the shop on the same day read this slot verified, and the shop was exactly
    the same in every slot both visits read (title; each slot's price, bundle, quantity and sold, and its name
    where both read it verified). The same listing, so the same item and the same copy (the scraper's own rule
    for reusing an earlier reading). E.g. desk2's first visits read only page 1, so stats copied from them
    were left unverified (2026-10-09).
  - the name's visible start: a name line the cursor or a tooltip covered the end of, read exactly up to
    there (shop_reader.name_from_visible_start), when only one game name starts that way.
  - saved tooltips, for equipment saved without stats: every copy of the item in the shop has a tooltip
    saved when it was hovered, all checked by the game data, and the one left over after the copies already
    verified is this copy's.
  - OWNER_CONFIRMED: names the owner confirmed.
  - a name saved verified that isn't a game item (cut off, before names were checked): un-verified.
"""
import difflib
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import shop_reader as sr   # noqa: E402
import sync_client         # noqa: E402

CENTRAL = os.path.join(ROOT, "central", "central.db")
SERVER = "https://maplestory-market.com"
TOOLTIP_TIME_S = 120   # a tooltip saved within this long before its scan belongs to it
# (machine, seller, scanned_at, slot) -> name the owner confirmed
OWNER_CONFIRMED = {("desk1", "CatLady", "2026-10-09T11:16:35-06:00", 11): "One-Handed Sword Attack Scroll: Intermediate"}
SLOT = ("price", "bundle_size", "quantity", "sold")


def image(machine, path):
    """A screenshot as uploaded (central/images/<machine>/captures/...), or this PC's own copy."""
    if not path:
        return None
    rel = re.sub(r"^.*?/images/[^/]+/", "", path.replace("\\", "/"))
    for p in (os.path.join(ROOT, "central", "images", machine, rel), os.path.join(ROOT, rel)):
        if os.path.exists(p):
            return p
    return None


def captures_dir(machine, day, channel, room, sub):
    for base in (os.path.join(ROOT, "central", "images", machine, "captures"), os.path.join(ROOT, "captures")):
        d = os.path.join(base, day, f"ch{channel}-fm{room}", sub)
        if os.path.isdir(d) and (base.startswith(os.path.join(ROOT, "central")) or machine == this_machine()):
            return d
    return None


def this_machine():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("machine")
    except FileNotFoundError:
        return None


def row_image(l):
    p = image(l["machine"], l["image_path"])
    im = cv2.imread(p) if p else None
    if im is None or (l["position"] + 1) * sr.ROW_TEXT_H > im.shape[0]:
        return None
    return im[l["position"] * sr.ROW_TEXT_H:(l["position"] + 1) * sr.ROW_TEXT_H]


def visible_start(row):
    """The name line's start read exactly (up to the first unknown shape, less one letter), or ""."""
    tx = sr.TEXT_X0 - sr.ROW_X0
    read = sr.font_reader.read_line(row[1:20, tx:sr.TEXT_END], sr.FONT, guess=lambda img: "?")
    if read is None:
        return ""
    return (read[0].split("?")[0][:-1] if read[1] else read[0]).rstrip(" .…")


def game_item(name, stats=None, quantity=None):
    it = {"item_name": name, "stats": stats, "quantity": quantity}
    sr.set_game_item(it)
    return {"item_id": it.get("item_id"), "item_id_checked": int(bool(it.get("item_id_checked")))}


def same_listing(db, l, slots_of):
    """Other listings of the same slot, from visits of the shop (same room, day and seller) where it was exactly as in
    this visit in every slot both read (see the module's description)."""
    mine = slots_of(l["scan_id"])
    out = []
    for s in db.execute("SELECT id, seller, seller_checked, shop_title, title_checked FROM scans WHERE id != ? AND channel = ? "
                        "AND room = ? AND substr(scanned_at, 1, 10) = ? AND excluded IS NULL",
                        (l["scan_id"], l["channel"], l["room"], l["scanned_at"][:10])).fetchall():
        # (the seller's name misread on one visit, flagged: 'VePyAlone' for 'VeryAlone')
        if s["seller"].lower() != l["seller"].lower() and (
                (s["seller_checked"] and l["seller_checked"]) or difflib.SequenceMatcher(None, s["seller"].lower(), l["seller"].lower()).ratio() < 0.75):
            continue
        if s["shop_title"] != l["shop_title"] and s["title_checked"] and l["title_checked"]:
            continue
        theirs = slots_of(s["id"])
        n = min(len(mine), len(theirs))
        if n <= l["position"]:
            continue
        if all(all(a[k] == b[k] for k in SLOT) and (a["item_name"] == b["item_name"] or not (a["name_checked"] and b["name_checked"]))
               for a, b in zip(mine[:n], theirs[:n])):
            out.append(theirs[l["position"]])
    return out


def tooltip_stats(l, name):
    """[stats] read from the tooltips saved for this seller's item shortly before the scan, or None if any
    of them doesn't read whole and check against the game data."""
    folder = captures_dir(l["machine"], l["scanned_at"][:10], l["channel"], l["room"], "tooltips")
    if folder is None:
        return []
    head = re.sub(r"[^\w-]+", "_", str(l["seller"])).strip("_")[:60] + "_" + re.sub(r"[^\w-]+", "_", name).strip("_")[:60] + ".png"
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    out = []
    for n in sorted(os.listdir(folder)):
        m = re.match(r"(\d\d)(\d\d)(\d\d)_(.*)$", n)
        if not m or m[4] != head or not end - TOOLTIP_TIME_S <= int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) <= end:
            continue
        is_eq, stats, _ = sr.read_tooltip_stats(cv2.imread(os.path.join(folder, n)))
        if not is_eq:
            return None
        if sr.ITEM_TYPES.get(name):
            stats["Type"] = sr.ITEM_TYPES[name]
        stats, ok = sr.check_stats_against_game(name, stats)
        if not ok:
            return None
        out.append(stats)
    return out


def main(argv):
    apply = "--apply" in argv
    db = sqlite3.connect(f"file:{CENTRAL}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    cache = {}

    def slots_of(scan_id):
        if scan_id not in cache:
            cache[scan_id] = db.execute("SELECT * FROM listings WHERE scan_id = ? ORDER BY position", (scan_id,)).fetchall()
        return cache[scan_id]

    corrections, why = {}, Counter()

    def fix(l, values, note):
        values = {k: v for k, v in values.items() if l[k] != v}
        if values:
            corrections.setdefault(l["id"], {"listing": l["id"], "set": {}, "note": []})
            corrections[l["id"]]["set"].update(values)
            corrections[l["id"]]["note"].append(note)
            why[note.split(":")[0]] += 1
            print(f"  L{l['id']} {l['machine']} {l['seller']} ch{l['channel']} fm{l['room']} slot {l['position'] + 1} "
                  f"{l['item_name']!r}: {note}\n      -> {values}")

    todo = db.execute("""SELECT l.*, s.machine, s.seller, s.seller_checked, s.channel, s.room, s.scanned_at, s.image_path, s.shop_title, s.title_checked
                         FROM listings l JOIN scans s ON s.id = l.scan_id
                         WHERE l.name_checked = 0 OR l.stats_checked = 0
                            OR (l.name_checked = 1 AND l.item_name NOT IN (SELECT name FROM game_items))
                         ORDER BY l.id""").fetchall()
    print(f"{len(todo)} listings with something unverified (or a verified name that isn't a game item)")
    for l in todo:
        name, name_ok = l["item_name"], bool(l["name_checked"]) and l["item_name"] in sr.GAME_ITEMS
        # names
        owner = OWNER_CONFIRMED.get((l["machine"], l["seller"], l["scanned_at"], l["position"]))
        if not name_ok and owner:
            name, name_ok = owner, True
            fix(l, {"item_name": name, "name_checked": 1, **game_item(name, None, l["quantity"])}, "owner confirmed the name")
        row = row_image(l) if not name_ok else None
        start = visible_start(row) if row is not None else ""
        if not name_ok and row is not None:
            full = sr.name_from_visible_start(row[1:20, sr.TEXT_X0 - sr.ROW_X0:sr.TEXT_END])
            if full:
                name, name_ok = full, True
                fix(l, {"item_name": name, "name_checked": 1, **game_item(name, None, l["quantity"])},
                    f"visible start: {start!r} read exactly; the only game name starting that way")
        others = same_listing(db, l, slots_of)
        if not name_ok:
            for o in others:
                if o["name_checked"] and o["item_name"] in sr.GAME_ITEMS and len(start) >= 4 and o["item_name"].startswith(start):
                    name, name_ok = o["item_name"], True
                    fix(l, {"item_name": name, "name_checked": 1, **game_item(name, None, l["quantity"])},
                        f"same listing: read verified on another visit (listing {o['id']}), the shop the same in every slot; starts {start!r}")
                    break
        if not name_ok and l["name_checked"]:
            fix(l, {"name_checked": 0}, "not a game item name: saved verified before names were checked; un-verified")
            continue
        if not name_ok or l["stats_checked"] != 0:
            continue
        # stats
        mine = json.loads(l["stats"]) if l["stats"] else None
        for o in others:
            if o["item_name"] == name and o["stats_checked"] and o["stats"]:
                theirs = json.loads(o["stats"])
                if mine is None or all(mine[k] == theirs[k] for k in mine.keys() & theirs.keys() if k not in ("_unread", "Type")):
                    fix(l, {"stats": o["stats"], "stats_checked": 1, **game_item(name, theirs, l["quantity"])},
                        f"same listing: stats read verified on another visit (listing {o['id']}), the shop the same in every slot")
                    break
        else:
            if mine is not None:
                continue
            copies = [c for c in slots_of(l["scan_id"]) if c["item_name"] == name]
            unverified = [c for c in copies if not (c["stats_checked"] and c["stats"])]
            read = tooltip_stats(l, name)
            if read is None or len(read) != len(copies) or len(unverified) != 1:
                continue
            left = [json.dumps(s, sort_keys=True) for s in read]
            for c in copies:
                if c is not unverified[0]:
                    key = json.dumps(json.loads(c["stats"]), sort_keys=True)
                    if key not in left:
                        left = None
                        break
                    left.remove(key)
            if left and len(left) == 1:
                stats = json.loads(left[0])
                fix(l, {"stats": json.dumps(stats), "stats_checked": 1, **game_item(name, stats, l["quantity"])},
                    f"saved tooltips: {len(read)} for its {len(copies)} copies, all checked by the game data; this copy's is the one left")

    print(f"\n{len(corrections)} listings to correct:")
    for k, n in why.most_common():
        print(f"  {n:>4}  {k}")
    if not apply:
        print("(nothing sent: run with --apply)")
        return
    if sync_client.configured():   # a scraping PC (also the website PC)
        cfg = sync_client.load_config()
    else:   # the website PC: the token made when the server was set up
        sec = json.load(open(os.path.expanduser(os.path.join("~", ".maple-market-secrets.json")), encoding="utf-8"))
        cfg = {"server": SERVER, "token": sec["token"]}
    batch = [dict(c, note="; ".join(c["note"])) for c in corrections.values()]
    for i in range(0, len(batch), 200):
        print(sync_client.post(cfg, "/api/correct", {"corrections": batch[i:i + 200]}))


if __name__ == "__main__":
    main(sys.argv[1:])

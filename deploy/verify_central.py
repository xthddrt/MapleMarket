"""Verify what the scraping PCs saved unverified, from what was uploaded (the website PC's job): works on a
fresh copy of the central data (deploy/fetch_central.py) and the uploaded screenshots, and sends the
corrections to the server (POST /api/correct), which keeps them over later uploads of the same rows.

    python deploy/fetch_central.py --images     # the data and the screenshots
    python deploy/verify_central.py             # show what it would correct, and why
    python deploy/verify_central.py --apply     # send them (the token: config.local.json or ~/.maple-market-secrets.json)
    --machines desk1,desk2                       # only these PCs' rows. On the Mac (the website PC) the desks' Windows
                                                 # screenshots must be read the Windows way: MM_READ_AS=win (refused
                                                 # otherwise), and the Mac's own rows in a run of their own

Only proof counts (never a guess):
  - same listing: another visit of the shop within a day read this slot verified, and the shop was exactly
    the same in every slot both visits read (title; each slot's price and bundle, its quantity no higher later and not back from sold,
    and its name where both read it verified). The same listing, so the same item and the same copy (the scraper's own rule
    for reusing an earlier reading). E.g. desk2's first visits read only page 1, so stats copied from them
    were left unverified (2026-10-09).
  - the name's visible start: a name line the cursor or a tooltip covered the end of, read exactly up to
    there (shop_reader.name_from_visible_start), when only one game name starts that way.
  - saved tooltips: since 2026-10-10 a tooltip's file names its slot, so this listing's own, read again
    whole and checked by the game data, verifies it. Older files don't say which copy: then every copy of the
    item in the shop must have one, and the one left over after the copies already verified is this copy's.
  - the price line's "N for X mesos" read exactly left of the cursor or a tooltip over it (sr.price_from_visible).
  - a hidden name's ending from the title of the tooltip saved when it was hovered (files found under the
    seller's name as it was saved, even if corrected since).
  - the game item of a verified name, when the same-named items that fit are classified alike (NX or not,
    category; the non-NX one first, the owner's rule of 2026-10-10).
  - OWNER_CONFIRMED: names the owner confirmed.
  - a shop title whose saved title screenshot reads exactly (sr.read_title, no guessing) as the title saved: the
    scraper's own rule for a title (2026-10-11: shapes learned since, e.g. "ATT", "$", "//").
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
SLOT = ("price", "bundle_size")


def unchanged(early, late):
    """The same listing on a later visit, as the scraper's own reuse rule has it: the same price and bundle,
    its quantity the same or lower (sales), and not back from sold."""
    return (all(early[k] == late[k] for k in SLOT) and (late["sold"] or not early["sold"])
            and (early["quantity"] is None or late["quantity"] is None or late["quantity"] <= early["quantity"]))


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


def mac_look_machines():
    """The PCs whose screenshots are drawn the Mac's way (Wine): "mac", and those in config.local.json
    "mac_look_machines" (a Linux PC's name, unless its "look" is "win")."""
    try:
        extra = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("mac_look_machines", [])
    except FileNotFoundError:
        extra = []
    return {"mac", *extra}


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
    """item_id and item_id_checked for a verified name (sr.set_game_item)."""
    it = {"item_name": name, "stats": stats, "quantity": quantity, "name_checked": True}
    sr.set_game_item(it)
    return {"item_id": it.get("item_id"), "item_id_checked": int(bool(it.get("item_id_checked")))}


def same_listing(db, l, slots_of):
    """Other listings of the same slot, from visits of the shop (same room and seller, within a day) where it was exactly as in
    this visit in every slot both read (see the module's description)."""
    mine = slots_of(l["scan_id"])
    out = []
    for s in db.execute("SELECT id, seller, seller_checked, shop_title, title_checked, scanned_at, "
                        "julianday(scanned_at) > julianday(?) AS later FROM scans WHERE id != ? AND channel = ? "
                        "AND room = ? AND abs(julianday(scanned_at) - julianday(?)) <= 1 AND excluded IS NULL",
                        (l["scanned_at"], l["scan_id"], l["channel"], l["room"], l["scanned_at"])).fetchall():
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
        later = bool(s["later"])
        if all((unchanged(a, b) if later else unchanged(b, a))
               and (a["item_name"] == b["item_name"] or not (a["name_checked"] and b["name_checked"]))
               for a, b in zip(mine[:n], theirs[:n])):
            out.append(theirs[l["position"]])
    return out


def saved_seller(l):
    """The seller's name as the scan's screenshots were saved under it (HHMMSS_<seller>_rows.png): a name
    corrected later ('Trashazz' -> 'TrashyJazz') still names its files the first way."""
    m = re.match(r"\d{6}_(.+)_rows\.png$", os.path.basename((l["image_path"] or "").replace("\\", "/")))
    return m.group(1) if m else re.sub(r"[^\w-]+", "_", str(l["seller"])).strip("_")[:60]


def name_from_tooltips(l, start):
    """The full game name of a listing whose name's end was hidden, from the title of the tooltip saved when
    it was hovered (sr.complete_cut_name: the ending read at three sizes, all agreeing), when every such
    tooltip gives the same verified game name; else None."""
    folder = captures_dir(l["machine"], l["scanned_at"][:10], l["channel"], l["room"], "tooltips")
    if folder is None or len(start) < 4:
        return None
    head, item = saved_seller(l) + "_", re.sub(r"[^\w-]+", "_", start).strip("_")
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    names = set()
    for n in sorted(os.listdir(folder)):
        m = re.match(r"(\d\d)(\d\d)(\d\d)_(?:\d{3}ms_)?(?:slot(\d+)_)?(.*?)(?:-\d+)?\.png$", n)
        if (not m or not m[5].startswith(head) or (m[4] is not None and int(m[4]) != l["position"])
                or not end - TOOLTIP_TIME_S <= int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) <= end):
            continue
        saved = m[5][len(head):]
        if not (saved.startswith(item) or item.startswith(saved)):
            continue
        line = sr.tooltip_title_line(cv2.imread(os.path.join(folder, n)), (-100, -100))
        if line is None:
            return None
        it = {"item_name": start + "...", "name_checked": True}
        sr.check_against_game(it)
        if it.get("candidates"):
            sr.complete_cut_name(it, line)
        if not (it["name_checked"] and it["item_name"] in sr.GAME_ITEMS):
            return None
        names.add(it["item_name"])
    return names.pop() if len(names) == 1 else None


def tooltip_stats(l, name):
    """([stats], slot_named) read from the tooltips saved for this seller's item shortly before the scan; None
    if any of them doesn't read whole and check against the game data. Files saved since 2026-10-10 name the
    slot (HHMMSS_mmmms_slotN_<seller>_<item>.png): then only this listing's own (slot_named True)."""
    folder = captures_dir(l["machine"], l["scanned_at"][:10], l["channel"], l["room"], "tooltips")
    if folder is None:
        return [], False
    head = saved_seller(l) + "_" + re.sub(r"[^\w-]+", "_", name).strip("_")[:60]
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    found = []
    for n in sorted(os.listdir(folder)):
        m = re.match(r"(\d\d)(\d\d)(\d\d)_(?:\d{3}ms_)?(?:slot(\d+)_)?(.*?)(?:-\d+)?\.png$", n)
        if not m or m[5] != head or not end - TOOLTIP_TIME_S <= int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) <= end:
            continue
        found.append((n, None if m[4] is None else int(m[4])))
    slot_named = any(slot is not None for _, slot in found)
    if slot_named:
        found = [(n, slot) for n, slot in found if slot == l["position"]]
    out = []
    for n, _ in found:
        is_eq, stats, _ = sr.read_tooltip_stats(cv2.imread(os.path.join(folder, n)))
        if not is_eq:
            return None
        if sr.ITEM_TYPES.get(name):
            stats["Type"] = sr.ITEM_TYPES[name]
        stats, ok = sr.check_stats_against_game(name, stats)
        if not ok:
            return None
        out.append(stats)
    return out, slot_named


def main(argv):
    apply = "--apply" in argv
    machines = next((a.split("=", 1)[1] if "=" in a else argv[argv.index(a) + 1] for a in argv if a.startswith("--machines")), None)
    machines = machines.split(",") if machines else None
    db = sqlite3.connect(f"file:{CENTRAL}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    every = [m for (m,) in db.execute("SELECT DISTINCT machine FROM scans")]
    machines = machines or every
    mac_look = mac_look_machines()
    kinds = {"mac" if m in mac_look else "win" for m in machines}
    if kinds != {sr.READ_AS}:
        raise SystemExit(f"these screenshots ({', '.join(machines)}) are read as {'/'.join(sorted(kinds))}, but this run reads "
                         f"as {sr.READ_AS}: run the Mac's rows and the Windows PCs' rows separately (MM_READ_AS=win for "
                         "desk1/desk2, --machines mac without it)")
    only = f" AND s.machine IN ({','.join('?' * len(machines))})"
    cache = {}

    def slots_of(scan_id):
        if scan_id not in cache:
            cache[scan_id] = db.execute("SELECT * FROM listings WHERE scan_id = ? ORDER BY position", (scan_id,)).fetchall()
        return cache[scan_id]

    corrections, why, scan_fixes = {}, Counter(), []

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
                         WHERE (l.name_checked = 0 OR l.stats_checked = 0 OR l.price_checked = 0 OR (l.name_checked = 1 AND l.item_id_checked IS NOT 1)
                                OR (l.name_checked = 1 AND l.item_name NOT IN (SELECT name FROM game_items)))""" + only + """
                         ORDER BY l.id""", machines).fetchall()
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
        if not name_ok and row is not None and l["stats"] and re.search(r"(\.+|…)$", l["item_name"]) and len(start) >= 4:
            # a cut equipment name its tooltip's title didn't settle (wrapped onto two lines): the type its
            # stats show picks the game name starting that way ("Orihalcon Master Sergea..." + "Type: Bottom")
            seen_type = json.loads(l["stats"]).get("Type")
            fits = [n for n in sr.game_names_starting(start) if sr.ITEM_TYPES.get(n) and sr.ITEM_TYPES.get(n) == seen_type]
            if len(fits) == 1:
                name, name_ok = fits[0], True
                fix(l, {"item_name": name, "name_checked": 1, **game_item(name, json.loads(l["stats"]), l["quantity"])},
                    f"type in its stats: {seen_type!r}, the only game name starting {start!r} of that type")
        if not name_ok and row is not None:
            full = name_from_tooltips(l, start)
            if full:
                name, name_ok = full, True
                fix(l, {"item_name": name, "name_checked": 1, **game_item(name, None, l["quantity"])},
                    f"saved tooltip: its title ends the name whose start {start!r} the row showed")
        # the game item: settled when what fits is classified alike (sr.set_game_item: the non-NX one first)
        if name_ok and l["name_checked"] and l["item_id_checked"] != 1:
            gi = game_item(name, json.loads(l["stats"]) if l["stats"] else None, l["quantity"])
            if gi["item_id_checked"]:
                fix(l, gi, "game item: the same-named items that fit are classified alike (the non-NX one first)")
        if not name_ok and l["name_checked"]:
            fix(l, {"name_checked": 0}, "not a game item name: saved verified before names were checked; un-verified")
            continue
        # price: the whole "N for X mesos" read exactly left of the cursor or a tooltip over its line
        if l["price_checked"] == 0:
            prow = row if row is not None else row_image(l)
            line = sr.price_from_visible(prow[21:38, sr.TEXT_X0 - sr.ROW_X0:sr.TEXT_END]) if prow is not None else None
            if line and sr.parse_qty_price(line) == (l["bundle_size"], l["price"]):
                fix(l, {"price_checked": 1}, f"visible price: {line!r} read exactly, the same as saved")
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
            found = tooltip_stats(l, name)
            if found is None:
                continue
            read, slot_named = found
            shown = lambda st: {k: v for k, v in st.items() if k not in ("_unread", "Type")}
            if slot_named and read and all(shown(r) == shown(read[0]) for r in read) and (
                    mine is None or all(mine[k] == read[0][k] for k in shown(mine).keys() & read[0].keys())):
                stats = read[0]
                fix(l, {"stats": json.dumps(stats), "stats_checked": 1, **game_item(name, stats, l["quantity"])},
                    "saved tooltip: this slot's own, read again whole and checked by the game data")
                continue
            if mine is not None or slot_named:
                continue
            copies = [c for c in slots_of(l["scan_id"]) if c["item_name"] == name]
            unverified = [c for c in copies if not (c["stats_checked"] and c["stats"])]
            if len(read) != len(copies) or len(unverified) != 1:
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

    # seller names and shop titles: confirmed where another visit of the same shop (same room, within a
    # day; the other field alike) read exactly the same text. (Not changed to another reading: a seller's
    # name groups the sales history. Not shown on the public page anyway, owner 2026-10-10.)
    for field, chk in (("seller", "seller_checked"), ("shop_title", "title_checked")):
        for s in db.execute(f"SELECT id, seller, shop_title, channel, room, scanned_at, machine, title_image FROM scans s "
                            f"WHERE {chk} IS NOT 1" + only, machines).fetchall():
            others = db.execute(f"SELECT seller, shop_title FROM scans WHERE id != ? AND channel = ? AND room = ? AND {chk} = 1 "
                                "AND abs(julianday(scanned_at) - julianday(?)) <= 1",
                                (s["id"], s["channel"], s["room"], s["scanned_at"])).fetchall()
            alike = lambda a, b: difflib.SequenceMatcher(None, (a or "").lower(), (b or "").lower()).ratio() >= 0.75
            if field == "seller":
                same = [o for o in others if o["seller"] == s["seller"] and alike(o["shop_title"], s["shop_title"])]
            else:
                same = [o for o in others if (o["seller"] or "").lower() == (s["seller"] or "").lower() and o["shop_title"] == s["shop_title"]]
            if same and s[field]:
                scan_fixes.append({"scan": s["id"], "set": {chk: 1}, "note": f"{field}: read exactly the same on another visit of the shop"})
                why[f"{field} confirmed"] += 1
            elif field == "shop_title" and s["shop_title"]:
                path = image(s["machine"], s["title_image"])
                line = cv2.imread(path) if path else None
                if line is not None:
                    text, exact = sr.read_title(line, guess=False)
                    if exact and text == s["shop_title"]:
                        scan_fixes.append({"scan": s["id"], "set": {chk: 1}, "note": "shop_title: its saved screenshot reads exactly the same"})
                        why["shop_title read exactly from its screenshot"] += 1
    print(f"\n{len(corrections)} listings and {len(scan_fixes)} scans to correct:")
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
    batch = [dict(c, note="; ".join(c["note"])) for c in corrections.values()] + scan_fixes
    for i in range(0, len(batch), 200):
        print(sync_client.post(cfg, "/api/correct", {"corrections": batch[i:i + 200]}))


if __name__ == "__main__":
    main(sys.argv[1:])

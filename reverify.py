"""Read every saved screenshot again with the current readers (font shapes learned since, game-data
checks) and correct the database: seller names, shop titles, item names, prices and equipment stats.
Then rebuild the sales from the corrected scans. Run after the readers learn something new.

    python reverify.py            # show what would change
    python reverify.py --apply    # change it (backs up market.db first)

Hand-checked seller names (tests/seller_labels.json: names checked against the shop's name label and
the seller's name tag in the room, for labels the reader can't read) are applied too.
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

import font_reader as fr
import sales
import shop_reader as sr

ROOT = os.path.dirname(os.path.abspath(__file__))
LABELS = os.path.join(ROOT, "tests", "seller_labels.json")
LABELS_MACHINE = "desk1"   # the labels are keyed by scan ids of that machine's market.db: on another
                           # PC the same ids are other shops (2026-10-09, desk2: 'DarkScythe' -> 'Sylex')
TOOLTIP_TIME_S = 120   # a tooltip saved within this long before its scan belongs to it


def stamp_seconds(path):
    m = re.match(r"(\d\d)(\d\d)(\d\d)_", os.path.basename(path))
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


HAND_CHECKS = os.path.join(ROOT, "tests", "hand_checks.json")


def load_hand_checks():
    """{(visit, channel, room, slot or None, field): value} of readings the owner approved as checked by eye
    against their screenshots (tests/hand_checks.json): machine-independent keys, so they hold on every PC."""
    if not os.path.exists(HAND_CHECKS):
        return {}
    out = {}
    for c in json.load(open(HAND_CHECKS, encoding="utf-8"))["checks"]:
        value = tuple(c["value"]) if isinstance(c["value"], list) else c["value"]
        out[(c["visit"], c["channel"], c["room"], c.get("slot"), c["field"])] = value
    return out


def main(argv):
    apply = "--apply" in argv
    hand = load_hand_checks()

    def hand_checked(s, field, value, slot=None):
        """True if this reading (still the same value) was checked by eye: not to be undone by a re-read."""
        return hand.get((s["scanned_at"], s["channel"], s["room"], slot, field)) == value
    sr.require_game_data()   # (every name check below needs it)
    db = sqlite3.connect(sr.DB_PATH)
    db.row_factory = sqlite3.Row
    font = sr.FONT
    changes, counts = [], Counter()
    # Each scan's listings (position, name): a tooltip file saved before 2026-10-09 doesn't say which
    # of a seller's listings it was, so it's used only if no other listing of the scan could have saved it.
    by_scan = {}
    for sid, pos, name in db.execute("SELECT scan_id, position, item_name FROM listings"):
        by_scan.setdefault(sid, []).append((pos, name or ""))
    others = lambda l: [n for p, n in by_scan.get(l["scan_id"], []) if p != l["position"]]
    has_reuse_cols = "reused_stats" in {r[1] for r in db.execute("PRAGMA table_info(listings)")}

    def change(table, row_id, what, old, new, set_sql, args):
        changes.append((table, row_id, what, old, new, set_sql, args))
        counts[f"{table}: {what}"] += 1

    # ---- seller names ----
    machine = None
    if os.path.exists(os.path.join(ROOT, "config.local.json")):
        machine = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("machine")
    labels = json.load(open(LABELS, encoding="utf-8")) if os.path.exists(LABELS) and machine in (None, LABELS_MACHINE) else {}
    # (not a shop read from the game server's data, packet_shop: its seller, title and rows are exact, and its images
    #  are only one screenshot kept as evidence)
    for s in db.execute("SELECT id, seller, seller_checked, seller_image, scanned_at, channel, room FROM scans "
                        "WHERE seller_image IS NOT NULL AND NOT EXISTS (SELECT 1 FROM listings sl WHERE sl.scan_id = scans.id AND sl.raw_price LIKE '%(server data)')"):
        label = labels.get(str(s["id"]))
        if s["seller_checked"] and hand_checked(s, "seller", s["seller"]):
            continue   # checked by eye (a covered or cut name the reader can't confirm, e.g. Mambaout)
        if label and label["name"]:
            new, how = label["name"], "hand-checked"
        else:
            im = cv2.imread(s["seller_image"])
            text = fr.read_line(im, font) if im is not None else None
            if text is None:
                continue
            # The saved seller line keeps only the white letters: whether something covered some of
            # them (a covered letter can read exactly as another) is in the name box saved beside it.
            # Without that box it can't be told: left as it is.
            box = cv2.imread(s["seller_image"].replace("_seller.png", "_sellerbox.png"))
            if box is None:
                continue
            if sr.cover_changes_seller(im, sr.seller_hidden_in_box(box)):
                if s["seller_checked"]:
                    change("scans", s["id"], "seller (NOT verified: covered letters)", s["seller"], s["seller"],
                           "seller_checked = 0", ())
                continue
            new, how = re.sub(r"[^A-Za-z0-9]", "", text), "read exactly"
        if new != s["seller"] or not s["seller_checked"]:
            change("scans", s["id"], f"seller ({how})", s["seller"], new,
                   "seller = ?, seller_checked = 1", (new,))

    # ---- scans left incomplete because the scrollbar couldn't be read ----
    # Until 2026-10-10 the thumb drawn lit (the cursor parked over the scrollbar) wasn't recognised, so the
    # page turn at the end of a list "couldn't tell whether the list moved" and the scan was saved
    # incomplete: left out of the sales history, and names/stats copied from the last visit un-verified
    # (desk1's run of 2026-10-10 00:29: 1,985 shops). The screenshot saved then, after that turn
    # (failed/HHMMSS_scroll_unknown_<seller>.png), is read again: the thumb at the bottom, and the page
    # shown the last page read, every line exactly the same, is the end of the list. (Not when that page's
    # rows are all alike: a bulk seller's next page could look the same.)
    for s in db.execute("SELECT id, seller, scanned_at, image_path FROM scans WHERE complete = 0 AND image_path IS NOT NULL"):
        shot = scroll_unknown_shot(s)
        rows_img = cv2.imread(s["image_path"]) if shot else None
        if rows_img is None:
            continue
        frame = cv2.imread(shot)
        if frame is None:   # (an unreadable screenshot: this scan left as it is)
            continue
        anchor = sr.find_anchor(frame)
        state = sr.thumb_position(frame, anchor, sr.park_spot(anchor))[0] if anchor is not None else None
        n = rows_img.shape[0] // sr.ROW_TEXT_H
        if state == "none" and n == sr.VISIBLE_ROWS:
            # no thumb on a clear track: one page, all of it read (Realtalk, 2026-10-10)
            change("scans", s["id"], "complete (one page: no scrollbar thumb)", 0, 1, "complete = 1", ())
            continue
        if state != "bottom" or n < sr.VISIBLE_ROWS:
            continue
        read = [sr.exact_lines(rows_img[k * sr.ROW_TEXT_H:(k + 1) * sr.ROW_TEXT_H]) for k in range(n - sr.VISIBLE_ROWS, n)]
        shown = [sr.exact_lines(r) for r in sr.row_images(frame, anchor)]
        if read == shown and all(None not in pair for pair in read) and len(set(read)) > 1:
            change("scans", s["id"], "complete (its last page turn re-read: the scrollbar at the bottom)", 0, 1, "complete = 1", ())

    # ---- shop titles ----
    for s in db.execute("SELECT id, shop_title, title_checked, title_image, scanned_at, channel, room FROM scans "
                        "WHERE title_image IS NOT NULL AND NOT EXISTS (SELECT 1 FROM listings sl WHERE sl.scan_id = scans.id AND sl.raw_price LIKE '%(server data)')"):
        if s["title_checked"] and hand_checked(s, "shop_title", s["shop_title"]):
            continue   # checked by eye
        im = cv2.imread(s["title_image"])
        # (the whole box, text after a wide gap included; a picture over the title, or a title too long
        # for its box: see sr.read_title)
        text, exact = sr.read_title(im, guess=False) if im is not None else (None, False)
        if text is not None and exact and (text != s["shop_title"] or not s["title_checked"]):
            change("scans", s["id"], "title", s["shop_title"], text, "shop_title = ?, title_checked = 1", (text,))
        elif text is not None and not exact and s["title_checked"]:
            change("scans", s["id"], "title (NOT verified: text after a wide gap doesn't read)", s["title_checked"], 0,
                   "title_checked = 0", ())

    # ---- listings: names, prices, stats ----
    tx = sr.TEXT_X0 - sr.ROW_X0
    images = {}
    for l in db.execute("""SELECT l.*, s.image_path, s.seller, s.channel, s.room, s.scanned_at, s.started_at, s.session_note FROM listings l
                           JOIN scans s ON s.id = l.scan_id ORDER BY l.id"""):
        if (l["raw_price"] or "").endswith("(server data)"):
            continue   # (read from the game server's data, packet_shop: nothing in it came from the row image)
        row = None   # (every listing's row: verified names and prices are checked against it too)
        if l["image_path"] not in images:
            im = cv2.imread(l["image_path"]) if l["image_path"] else None
            images.clear()
            images[l["image_path"]] = im
        im = images[l["image_path"]]
        if im is not None and (l["position"] + 1) * 38 <= im.shape[0]:
            row = im[l["position"] * 38:(l["position"] + 1) * 38]
        # name
        named = False
        shown = sr.exact_lines(row)[0] if row is not None else None   # (None under a tooltip: sr.text_overlaid)
        if shown is None and row is not None:
            # its end hidden by the cursor or a tooltip: the start read exactly, left of it, can decide
            shown = sr.name_from_visible_start(row[1:20, tx:sr.TEXT_END])
        # (only from an exact reading of the row: a valid-looking stored name proves nothing)
        if (not l["name_checked"] or l["item_name"] not in sr.GAME_ITEMS) and shown is not None:
            name = l["item_name"]
            it = {"item_name": shown, "name_checked": True}
            sr.check_against_game(it)
            cut = re.search(r"(\.+|…)$", it["item_name"])
            if cut and it.get("candidates") and not complete_from_saved_tooltip(it, l, others(l)):
                it = None   # still cut off: leave it as it is
            if it and not re.search(r"(\.+|…)$", it["item_name"]) and it["name_checked"] and it["item_name"] in sr.GAME_ITEMS:
                if it["item_name"] != name or not l["name_checked"]:
                    # (read from this scan's own row and tooltips: no longer a copy of an earlier scan's)
                    change("listings", l["id"], "item name", name, it["item_name"],
                           "item_name = ?, name_checked = 1" + (", reused_name = 0" if has_reuse_cols else ""),
                           (it["item_name"],))
                    named = True
        # a name still unverified (cut off, or too faint to read exactly): the saved tooltips
        if not l["name_checked"] and not named:
            full = full_name_from_tooltips(l, others(l))
            if full:
                change("listings", l["id"], "item name (from its saved tooltips)", l["item_name"], full,
                       "item_name = ?, name_checked = 1" + (", reused_name = 0" if has_reuse_cols else ""), (full,))
        # A name saved as verified that nothing backs: its row doesn't read exactly (until 2026-10-09 an
        # OCR guess that was a game name was marked verified, and so was a cut name completed from an OCR
        # start; 51 such names, most under a tooltip left over the list), it wasn't copied from an earlier
        # scan (sr.unverify_stale_reuse judges those), and its saved tooltips don't confirm it.
        copied_name = (l["reused_name"] == 1 or l["reused_name"] is None) if has_reuse_cols and l["reused_from"] else bool(l["reused_from"])
        if l["name_checked"] and not named and row is not None and shown is None and not copied_name:
            if full_name_from_tooltips(l, others(l)) != l["item_name"]:
                change("listings", l["id"], "item name (NOT verified: its row doesn't read exactly)", l["item_name"],
                       l["item_name"], "name_checked = 0, item_id_checked = 0", ())
        # A price saved as verified whose line doesn't read exactly and whole (or says another price).
        if l["price_checked"] == 1 and row is not None and not hand_checked(
                l, "price", (l["bundle_size"], l["price"]), l["position"]):   # (checked by eye: the digits show)
            line = sr.exact_lines(row)[1] or sr.price_from_visible(row[21:38, tx:sr.TEXT_END])   # (the cursor over its end)
            if line is None or not sr.price_line_complete(line) or sr.parse_qty_price(line) != (l["bundle_size"], l["price"]):
                change("listings", l["id"], "price (NOT verified: its line doesn't read exactly and whole)",
                       (l["bundle_size"], l["price"]), line, "price_checked = 0", ())
        # price
        if l["price_checked"] == 0 and row is not None:
            line = sr.exact_lines(row)[1] or sr.price_from_visible(row[21:38, tx:sr.TEXT_END])   # (the cursor over its end)
            if line is not None and sr.price_line_complete(line):
                bundle, price = sr.parse_qty_price(line)
                if (bundle, price) == (l["bundle_size"], l["price"]):
                    change("listings", l["id"], "price (read exactly: same)", l["price"], price, "price_checked = 1", ())
                elif price is not None:
                    change("listings", l["id"], "price (read exactly: DIFFERENT)", (l["bundle_size"], l["price"]),
                           (bundle, price), "bundle_size = ?, price = ?, price_checked = 1", (bundle, price))
        # stats
        if l["stats"]:
            stats = json.loads(l["stats"])
            if sr.ITEM_TYPES.get(l["item_name"]):
                stats["Type"] = sr.ITEM_TYPES[l["item_name"]]
            stats, ok = sr.check_stats_against_game(l["item_name"], stats)
            copied = l["reused_stats"] if has_reuse_cols and l["reused_stats"] is not None else bool(l["reused_from"])
            if ok is False and not copied:
                again = stats_from_saved_tooltip(l, stats, others(l))
                if again is not None:
                    stats, ok = again, True
            if ok is not None:
                if l["stats_checked"] is not None and not l["stats_checked"] and copied and ok and l["session_note"] != "continues":
                    ok = False   # copied from an earlier scan of a shop since relisted: not this copy's
                    # (and one whose source no longer holds is un-verified again after the rebuild:
                    # sr.unverify_stale_reuse)
                new = json.dumps(stats)
                if new != l["stats"] or int(ok) != (l["stats_checked"] or 0):
                    change("listings", l["id"], f"stats ({'verified' if ok else 'NOT verified'} by game data)",
                           l["stats_checked"], int(ok), "stats = ?, stats_checked = ?", (new, int(ok)))
        elif l["stats_checked"] == 0 and not l["reused_from"]:
            # Equipment saved without stats (its tooltip couldn't be read): its saved tooltips.
            again = stats_from_all_saved_tooltips(l, others(l))
            if again is not None:
                change("listings", l["id"], "stats (from its saved tooltips, verified by game data)",
                       None, again, "stats = ?, stats_checked = 1", (json.dumps(again),))

    print(f"{len(changes)} changes:")
    for what, n in sorted(counts.items()):
        print(f"  {n:>5}  {what}")
    shown = Counter()
    for table, row_id, what, old, new, _, _ in changes:
        if "item name" in what or "stats" in what or "DIFFERENT" in what:   # few, and the ones that matter most: all
            extra = db.execute("SELECT item_name FROM listings WHERE id = ?", (row_id,)).fetchone()[0] if "stats" in what else ""
            print(f"    {what}: listing {row_id} {extra} {old!r} -> {new!r}")
        elif old != new and shown[what] < 6:
            shown[what] += 1
            print(f"    {what}: {old!r} -> {new!r}")
    if not apply:
        print("(nothing changed: run with --apply)")
        return
    backup = os.path.join(ROOT, f"market_backup_before_reverify_{datetime.now():%Y%m%d_%H%M}.db")
    dst = sqlite3.connect(backup)
    db.backup(dst)
    dst.close()
    for table, row_id, what, old, new, set_sql, args in changes:
        db.execute(f"UPDATE {table} SET {set_sql} WHERE id = ?", (*args, row_id))
    db.commit()
    ids = fix_item_ids(db)
    print(f"applied (backup: {os.path.basename(backup)}); {ids} item ids set for corrected names; rebuilding sales...")
    sales.rebuild(db)
    db.commit()
    filled = fill_from_session(db)
    print(f"filled {filled} names/stats from the same unchanged listing on another visit")
    if filled:
        sales.rebuild(db)
        db.commit()
    # Names and stats copied from an earlier scan whose copy no longer holds after the rebuild (the
    # session doesn't continue, the source scan isn't usable): un-verified, and the sales worked out
    # again with that (which can change sessions again: until nothing changes).
    for _ in range(3):
        stale = sr.unverify_stale_reuse(db)
        print(f"un-verified {stale['names']} copied names and {stale['stats']} copied stats whose source no longer holds")
        if not stale["scans"]:
            break
        db.commit()
        sales.rebuild(db)
        db.commit()
    db.commit()   # (the last round's changes too, when it found nothing stale)
    print("done")


def scroll_unknown_shot(s):
    """The screenshot saved when this scan couldn't tell whether its last page turn moved the list
    (failed/HHMMSS_scroll_unknown_<seller>.png, saved while the shop was being read), or None."""
    folder = os.path.join(sr.CAPTURE_DIR, s["scanned_at"][:10], "failed")
    if not os.path.isdir(folder):
        return None
    t = datetime.fromisoformat(s["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    tail = "_scroll_unknown_" + re.sub(r"[^\w-]+", "_", str(s["seller"])).strip("_")[:60] + ".png"
    found = [n for n in os.listdir(folder) if n.endswith(tail) and stamp_seconds(n) is not None
             and end - TOOLTIP_TIME_S <= stamp_seconds(n) <= end]
    return os.path.join(folder, max(found)) if found else None


def fix_item_ids(db):
    """The game item id of every listing whose id doesn't belong to its (corrected) name, chosen the
    way a scan does (sr.set_game_item: stats, quantity), and item_id_checked off wherever the name
    isn't verified (until 2026-10-09 a unique id counted as verified whatever the name). Names changed
    here didn't update it."""
    n = 0
    for lid, name, quantity, stats, name_checked in db.execute(
            """SELECT id, item_name, quantity, stats, name_checked FROM listings
               WHERE item_id IS NULL OR item_id NOT IN (SELECT item_id FROM game_items WHERE name = listings.item_name)
                  OR (item_id_checked = 1 AND NOT name_checked)""").fetchall():
        it = {"item_name": name, "quantity": quantity, "stats": json.loads(stats) if stats else None,
              "name_checked": bool(name_checked)}
        sr.set_game_item(it)
        if it["item_id"] is not None:
            db.execute("UPDATE listings SET item_id = ?, item_id_checked = ? WHERE id = ?", (it["item_id"], int(it["item_id_checked"]), lid))
            n += 1
        elif not name_checked:
            db.execute("UPDATE listings SET item_id_checked = 0 WHERE id = ?", (lid,))
    db.commit()
    return n


def fill_from_session(db):
    """An unverified name or stats, where another scan of the same unchanged listing (same session:
    nothing about the shop changed in between) read that slot verified, and agrees with it on
    everything both show: the same item (the same copy, for stats), so take the verified reading."""
    n = 0
    db.row_factory = sqlite3.Row   # (sales.rebuild changes it)
    for l in db.execute("""SELECT l.*, s.session_id FROM listings l JOIN scans s ON s.id = l.scan_id
                           WHERE (l.name_checked = 0 OR l.stats_checked = 0) AND s.session_id IS NOT NULL""").fetchall():
        for o in db.execute("""SELECT l2.* FROM listings l2 JOIN scans s2 ON s2.id = l2.scan_id
                               WHERE s2.session_id = ? AND s2.id != ? AND s2.excluded IS NULL AND l2.position = ?
                               AND l2.price = ? AND l2.bundle_size = ?""",
                            (l["session_id"], l["scan_id"], l["position"], l["price"], l["bundle_size"])).fetchall():
            if (not l["name_checked"] and o["name_checked"] and not re.search(r"(\.+|…)$", o["item_name"])
                    and sales._same_text(l["item_name"], o["item_name"], False)):
                db.execute("UPDATE listings SET item_name = ?, name_checked = 1 WHERE id = ?", (o["item_name"], l["id"]))
                n += 1
            if l["stats_checked"] == 0 and o["stats_checked"] and o["stats"] and l["stats"]:
                mine, theirs = json.loads(l["stats"]), json.loads(o["stats"])
                if all(mine[k] == theirs[k] for k in mine.keys() & theirs.keys() if k not in ("_unread", "Type")):
                    db.execute("UPDATE listings SET stats = ?, stats_checked = 1 WHERE id = ?", (o["stats"], l["id"]))
                    n += 1
            break
    db.commit()
    return n


def _file_item(name):
    """An item name as it appears in a tooltip's file name (a cut-off name: its visible start)."""
    return sr.safe_file_part(re.sub(r"(\.+|…)$", "", name))


def _compatible(file_item, name):
    """True if a tooltip file's item part could be this name's (the name itself, or its cut-off
    start when it was hovered, or the other way round)."""
    a, b = squash(file_item), squash(_file_item(name))
    return bool(a) and bool(b) and (a.startswith(b) or b.startswith(a))


def listing_tooltips(l, others, exact_name=None):
    """Tooltips saved for this listing shortly before its scan (paths, newest first). A tooltip saved
    since 2026-10-09 names the listing's slot (sr.TOOLTIP_FILE): only this listing's slot counts. One
    saved before names only the time (to the second), seller and item, and two copies of an item in one
    shop shared one file (scans 41, 409, 484, 752): such a file is used only if no other listing of the
    scan (others: their names) could have saved it. exact_name: the file's item part must be exactly
    this name's (stats: another item's tooltip is no use); else any name compatible with the listing's."""
    folder = os.path.join(sr.CAPTURE_DIR, l["scanned_at"][:10], f"ch{l['channel']}-fm{l['room']}", "tooltips")
    if not os.path.isdir(folder):
        return []
    seller = sr.safe_file_part(l["seller"])
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    start = end - TOOLTIP_TIME_S
    st = l["started_at"] if "started_at" in l.keys() else None
    if st:   # (the scan's own lifetime when it was recorded: a long scan's early tooltips too, none of a visit before)
        s0 = datetime.fromisoformat(st)
        start = s0.hour * 3600 + s0.minute * 60 + s0.second if s0.date() == t.date() else 0
    fits = (lambda f: f == sr.safe_file_part(exact_name)) if exact_name else (lambda f: _compatible(f, l["item_name"]))
    paths = []
    for n in sorted(os.listdir(folder), reverse=True):
        sec = stamp_seconds(n)
        if sec is None or not start <= sec <= end:
            continue
        m = sr.TOOLTIP_FILE.fullmatch(n)
        if m:   # time_ms_slot_seller_item
            if m.group(4) == seller and int(m.group(3)) == l["position"] and not m.group(5).endswith("_OTHER") and fits(m.group(5)):
                paths.append(os.path.join(folder, n))
        elif n[7:].startswith(seller + "_"):   # old style: time_seller_item
            item = n[7 + len(seller) + 1:-4]
            if fits(item) and not any(_compatible(item, o) for o in others):
                paths.append(os.path.join(folder, n))
    return paths


def saved_tooltips(l, item_name, others):
    """Tooltips saved for this item of this listing shortly before the scan (paths, newest first)."""
    return listing_tooltips(l, others, exact_name=item_name)


def stats_from_saved_tooltip(l, stats, others):
    """Unverified stats re-read from the tooltip saved when the item was hovered. The seller may
    sell several copies of an item, so it's used only if every saved tooltip of it whose reading
    agrees with what was read in the scan gives the same verified stats. The stats, or None."""
    known = {k: v for k, v in stats.items() if k != "_unread"}
    found = set()
    for path in saved_tooltips(l, l["item_name"], others):
        box = cv2.imread(path)
        if box is None:
            continue
        is_eq, again, _ = sr.read_tooltip_stats(box)
        if not is_eq:
            continue
        if sr.ITEM_TYPES.get(l["item_name"]):
            again["Type"] = sr.ITEM_TYPES[l["item_name"]]
        again, ok = sr.check_stats_against_game(l["item_name"], again)
        if ok and all(again.get(k) == v for k, v in known.items()):
            found.add(json.dumps(again, sort_keys=True))
    return json.loads(found.pop()) if len(found) == 1 else None


def stats_from_all_saved_tooltips(l, others):
    """Stats for a listing saved with none, from the tooltips saved when its item was hovered. With
    nothing read in the scan to tell a seller's copies apart, every saved tooltip of the item must
    give stats verified by the game data, and all the same. The stats, or None."""
    found = set()
    for path in saved_tooltips(l, l["item_name"], others):
        box = cv2.imread(path)
        is_eq, again, _ = sr.read_tooltip_stats(box) if box is not None else (False, {}, False)
        if not is_eq:
            return None
        if sr.ITEM_TYPES.get(l["item_name"]):
            again["Type"] = sr.ITEM_TYPES[l["item_name"]]
        again, ok = sr.check_stats_against_game(l["item_name"], again)
        if not ok:
            return None
        found.add(json.dumps(again, sort_keys=True))
    return json.loads(found.pop()) if len(found) == 1 else None


NAME_JUNK_MAX = 6
NAME_FIT_MIN, NAME_FIT_MARGIN = 0.9, 0.03   # a name must fit this well, and this much better than the next


def squash(name):
    return re.sub(r"[\W_]", "", name).lower()


_SQUASHED_NAMES = {}


def _squashed_names():
    """{game name: squash(name)}, in sr.GAME_ITEMS's order, worked out once."""
    if not _SQUASHED_NAMES:
        _SQUASHED_NAMES.update((n, squash(n)) for n in sr.GAME_ITEMS)
    return _SQUASHED_NAMES


def full_name_from_tooltips(l, others):
    """The full game name of a listing whose name the list cut off or showed too faintly to read
    exactly, from the tooltips saved when it was hovered: OCR of the whole tooltip at three sizes;
    of the game names starting the way the list showed, one must fit a line (or two: a long name
    wraps) closely and clearly better than any other. The list never shows a long name whole, so
    a whole one is the tooltip's. Used only if every saved tooltip of the item agrees, at two sizes
    or more, on the same name. The name, or None."""
    shown = re.sub(r"(\.+|…)$", "", l["item_name"]).rstrip()
    paths = listing_tooltips(l, others)
    if not paths:
        return None
    # the game names this one can be: those whose start fits what the list showed best (allowing
    # an OCR slip or two in it: "Cape Wweapon Def. Scroll")
    s_shown = squash(shown)
    fit = {n: difflib.SequenceMatcher(None, s_shown, sq[:len(s_shown)]).ratio() for n, sq in _squashed_names().items()}
    top = max(fit.values(), default=0)
    if top < 0.85:
        return None
    possible = [n for n, r in fit.items() if r == top]
    names = set()
    for path in paths:
        box = cv2.imread(path)
        if box is None:
            return None
        votes = Counter()
        for scale in (2, 3, 4):
            big = cv2.resize(box, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            res, _ = sr.ocr_small(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
            lines = []
            for b, text, _ in sorted(res or [], key=lambda r: (r[0][0][1] + r[0][2][1]) / 2):
                y = (b[0][1] + b[2][1]) / 2
                if lines and abs(y - lines[-1][0]) < 6 * scale:
                    lines[-1][1].append((b[0][0], text))
                else:
                    lines.append([y, [(b[0][0], text)]])
            texts = [" ".join(t for _, t in sorted(words)) for _, words in lines]
            # How well each possible name fits the best line (or two): the whole rest of the line
            # after up to NAME_JUNK_MAX characters of background in front ("1,999 Ink-and-Wash...").
            score = {}
            for i in range(len(texts)):
                for k in (1, 2):
                    if i + k > len(texts):
                        continue
                    text = squash(" ".join(texts[i:i + k]))
                    for n in possible:
                        best = max(difflib.SequenceMatcher(None, squash(n), text[j:]).ratio()
                                   for j in range(min(NAME_JUNK_MAX, len(text)) + 1))
                        score[n] = max(score.get(n, 0), best)
            ranked = sorted(score.items(), key=lambda x: -x[1])
            if ranked and ranked[0][1] >= NAME_FIT_MIN and (len(ranked) == 1 or ranked[1][1] <= ranked[0][1] - NAME_FIT_MARGIN):
                votes[ranked[0][0]] += 1
        agreed = [n for n, v in votes.items() if v >= 2]
        if len(agreed) != 1 or len(votes) != 1:
            return None   # unreadable, or more than one name: can't be sure
        names.add(agreed[0])
    return names.pop() if len(names) == 1 else None


def complete_from_saved_tooltip(it, l, others):
    """A cut-off name completed from the tooltip saved when it was hovered (same seller, room and
    slot, saved shortly before the scan; see listing_tooltips). True if that gives a verified game
    name (sr.decide_cut_name's rule)."""
    cut_name, start_exact = it["item_name"], it["name_checked"]
    for path in listing_tooltips(l, others):
        box = cv2.imread(path)
        line = sr.tooltip_title_line(box, (-100, -100)) if box is not None else None
        if line is None:
            continue
        it["item_name"], it["name_checked"] = cut_name, start_exact
        sr.complete_cut_name(it, line)
        if it["name_checked"] and it["item_name"] in sr.GAME_ITEMS:
            return True
    it["item_name"], it["name_checked"] = cut_name, start_exact
    return False


if __name__ == "__main__":
    main(sys.argv[1:])

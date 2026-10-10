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


def main(argv):
    apply = "--apply" in argv
    db = sqlite3.connect(sr.DB_PATH)
    db.row_factory = sqlite3.Row
    font = sr.FONT
    changes, counts = [], Counter()

    def change(table, row_id, what, old, new, set_sql, args):
        changes.append((table, row_id, what, old, new, set_sql, args))
        counts[f"{table}: {what}"] += 1

    # ---- seller names ----
    machine = None
    if os.path.exists(os.path.join(ROOT, "config.local.json")):
        machine = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("machine")
    labels = json.load(open(LABELS, encoding="utf-8")) if os.path.exists(LABELS) and machine in (None, LABELS_MACHINE) else {}
    for s in db.execute("SELECT id, seller, seller_checked, seller_image FROM scans WHERE seller_image IS NOT NULL"):
        label = labels.get(str(s["id"]))
        if label and label["name"]:
            new, how = label["name"], "hand-checked"
        else:
            im = cv2.imread(s["seller_image"])
            text = fr.read_line(im, font) if im is not None else None
            if text is None:
                continue
            new, how = re.sub(r"[^A-Za-z0-9]", "", text), "read exactly"
        if new != s["seller"] or not s["seller_checked"]:
            change("scans", s["id"], f"seller ({how})", s["seller"], new,
                   "seller = ?, seller_checked = 1", (new,))

    # ---- shop titles ----
    for s in db.execute("SELECT id, shop_title, title_checked, title_image FROM scans WHERE title_image IS NOT NULL"):
        im = cv2.imread(s["title_image"])
        text = fr.read_line(im, font) if im is not None else None
        if text is None and im is not None:
            text = sr.read_title_visible(im)   # a picture over the title, or a title too long for its box
        if text is not None and (text != s["shop_title"] or not s["title_checked"]):
            change("scans", s["id"], "title", s["shop_title"], text, "shop_title = ?, title_checked = 1", (text,))

    # ---- listings: names, prices, stats ----
    tx = sr.TEXT_X0 - sr.ROW_X0
    images = {}
    for l in db.execute("""SELECT l.*, s.image_path, s.seller, s.channel, s.room, s.scanned_at, s.session_note FROM listings l
                           JOIN scans s ON s.id = l.scan_id ORDER BY l.id"""):
        row = None
        if not l["name_checked"] or l["price_checked"] == 0:
            if l["image_path"] not in images:
                im = cv2.imread(l["image_path"]) if l["image_path"] else None
                images.clear()
                images[l["image_path"]] = im
            im = images[l["image_path"]]
            if im is not None and (l["position"] + 1) * 38 <= im.shape[0]:
                row = im[l["position"] * 38:(l["position"] + 1) * 38]
        # name
        named = False
        shown = fr.read_line(row[1:20, tx:sr.TEXT_END], font) if row is not None else None
        # (only from an exact reading of the row: a valid-looking stored name proves nothing)
        if (not l["name_checked"] or l["item_name"] not in sr.GAME_ITEMS) and shown is not None:
            name = l["item_name"]
            it = {"item_name": shown, "name_checked": True}
            sr.check_against_game(it)
            cut = re.search(r"(\.+|…)$", it["item_name"])
            if cut and it.get("candidates") and not complete_from_saved_tooltip(it, l):
                it = None   # still cut off: leave it as it is
            if it and not re.search(r"(\.+|…)$", it["item_name"]) and it["name_checked"] and it["item_name"] in sr.GAME_ITEMS:
                if it["item_name"] != name or not l["name_checked"]:
                    change("listings", l["id"], "item name", name, it["item_name"],
                           "item_name = ?, name_checked = 1", (it["item_name"],))
                    named = True
        # a name still unverified (cut off, or too faint to read exactly): the saved tooltips
        if not l["name_checked"] and not named:
            full = full_name_from_tooltips(l)
            if full:
                change("listings", l["id"], "item name (from its saved tooltips)", l["item_name"], full,
                       "item_name = ?, name_checked = 1", (full,))
        # price
        if l["price_checked"] == 0 and row is not None:
            line = fr.read_line(row[21:38, tx:sr.TEXT_END], font)
            if line is not None:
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
            if ok is False and not l["reused_from"]:
                again = stats_from_saved_tooltip(l, stats)
                if again is not None:
                    stats, ok = again, True
            if ok is not None:
                if l["stats_checked"] is not None and not l["stats_checked"] and l["reused_from"] and ok                         and l["session_note"] != "continues":
                    ok = False   # copied from an earlier scan of a shop since relisted: not this copy's
                new = json.dumps(stats)
                if new != l["stats"] or int(ok) != (l["stats_checked"] or 0):
                    change("listings", l["id"], f"stats ({'verified' if ok else 'NOT verified'} by game data)",
                           l["stats_checked"], int(ok), "stats = ?, stats_checked = ?", (new, int(ok)))
        elif l["stats_checked"] == 0 and not l["reused_from"]:
            # Equipment saved without stats (its tooltip couldn't be read): its saved tooltips.
            again = stats_from_all_saved_tooltips(l)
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
    print("done")


def fix_item_ids(db):
    """The game item id of every listing whose id doesn't belong to its (corrected) name, chosen the
    way a scan does (sr.set_game_item: stats, quantity). Names changed here didn't update it."""
    n = 0
    for lid, name, quantity, stats in db.execute(
            """SELECT id, item_name, quantity, stats FROM listings
               WHERE item_id IS NULL OR item_id NOT IN (SELECT item_id FROM game_items WHERE name = listings.item_name)""").fetchall():
        it = {"item_name": name, "quantity": quantity, "stats": json.loads(stats) if stats else None}
        sr.set_game_item(it)
        if it["item_id"] is not None:
            db.execute("UPDATE listings SET item_id = ?, item_id_checked = ? WHERE id = ?", (it["item_id"], int(it["item_id_checked"]), lid))
            n += 1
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


def saved_tooltips(l, item_name):
    """Tooltips saved for this item of this seller shortly before the scan (paths, newest first)."""
    folder = os.path.join(sr.CAPTURE_DIR, l["scanned_at"][:10], f"ch{l['channel']}-fm{l['room']}", "tooltips")
    if not os.path.isdir(folder):
        return []
    head = re.sub(r"[^\w-]+", "_", str(l["seller"])).strip("_")[:60] + "_"
    item = re.sub(r"[^\w-]+", "_", item_name).strip("_")[:60]
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    return [os.path.join(folder, n) for n in sorted(os.listdir(folder), reverse=True)
            if stamp_seconds(n) is not None and end - TOOLTIP_TIME_S <= stamp_seconds(n) <= end
            and n[7:] == head + item + ".png"]


def stats_from_saved_tooltip(l, stats):
    """Unverified stats re-read from the tooltip saved when the item was hovered. The seller may
    sell several copies of an item, so it's used only if every saved tooltip of it whose reading
    agrees with what was read in the scan gives the same verified stats. The stats, or None."""
    known = {k: v for k, v in stats.items() if k != "_unread"}
    found = set()
    for path in saved_tooltips(l, l["item_name"]):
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


def stats_from_all_saved_tooltips(l):
    """Stats for a listing saved with none, from the tooltips saved when its item was hovered. With
    nothing read in the scan to tell a seller's copies apart, every saved tooltip of the item must
    give stats verified by the game data, and all the same. The stats, or None."""
    found = set()
    for path in saved_tooltips(l, l["item_name"]):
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


_SQUASHED = {}
NAME_JUNK_MAX = 6
NAME_FIT_MIN, NAME_FIT_MARGIN = 0.9, 0.03   # a name must fit this well, and this much better than the next


def squash(name):
    return re.sub(r"[\W_]", "", name).lower()


def full_name_from_tooltips(l):
    """The full game name of a listing whose name the list cut off or showed too faintly to read
    exactly, from the tooltips saved when it was hovered: OCR of the whole tooltip at three sizes;
    of the game names starting the way the list showed, one must fit a line (or two: a long name
    wraps) closely and clearly better than any other. The list never shows a long name whole, so
    a whole one is the tooltip's. Used only if every saved tooltip of the item agrees, at two sizes
    or more, on the same name. The name, or None."""
    if not _SQUASHED:
        for n in sr.GAME_ITEMS:
            _SQUASHED.setdefault(squash(n), []).append(n)
    shown = re.sub(r"(\.+|…)$", "", l["item_name"]).rstrip()
    folder = os.path.join(sr.CAPTURE_DIR, l["scanned_at"][:10], f"ch{l['channel']}-fm{l['room']}", "tooltips")
    if not os.path.isdir(folder):
        return None
    head = re.sub(r"[^\w-]+", "_", str(l["seller"])).strip("_")[:60] + "_"
    file_item = re.sub(r"[^\w-]+", "_", shown).strip("_")[:60]
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    paths = [os.path.join(folder, n) for n in os.listdir(folder)
             if stamp_seconds(n) is not None and end - TOOLTIP_TIME_S <= stamp_seconds(n) <= end
             and n[7:].startswith(head) and (file_item.startswith(n[7 + len(head):-4]) or n[7 + len(head):-4].startswith(file_item))]
    # the game names this one can be: those whose start fits what the list showed best (allowing
    # an OCR slip or two in it: "Cape Wweapon Def. Scroll")
    fit = {n: difflib.SequenceMatcher(None, squash(shown), squash(n)[:len(squash(shown))]).ratio() for n in sr.GAME_ITEMS}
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


def complete_from_saved_tooltip(it, l):
    """A cut-off name completed from the tooltip saved when it was hovered (same seller and room,
    saved shortly before the scan). True if that gives a verified game name."""
    folder = os.path.join(sr.CAPTURE_DIR, l["scanned_at"][:10], f"ch{l['channel']}-fm{l['room']}", "tooltips")
    if not os.path.isdir(folder):
        return False
    head = re.sub(r"[^\w-]+", "_", str(l["seller"])).strip("_")[:60] + "_"
    shown = re.sub(r"[^\w-]+", "_", re.sub(r"(\.+|…)$", "", it["item_name"])).strip("_")[:60]
    t = datetime.fromisoformat(l["scanned_at"])
    end = t.hour * 3600 + t.minute * 60 + t.second
    for name in sorted(os.listdir(folder), reverse=True):
        sec = stamp_seconds(name)
        if sec is None or not (end - TOOLTIP_TIME_S <= sec <= end) or name[7:].find(head) != 0:
            continue
        if not shown.startswith(name[7 + len(head):-4]) and not name[7 + len(head):-4].startswith(shown):
            continue
        box = cv2.imread(os.path.join(folder, name))
        line = sr.tooltip_title_line(box, (-100, -100)) if box is not None else None
        if line is None:
            continue
        sr.complete_cut_name(it, line)
        if it["name_checked"] and it["item_name"] in sr.GAME_ITEMS:
            return True
    return False


if __name__ == "__main__":
    main(sys.argv[1:])

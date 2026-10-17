"""Offline checks of the shop reader's integrity rules (2026-10-09 audit): nothing marked verified
that wasn't read so, and no scan saved complete without seeing the end of the list. No game needed:
uses screenshots saved on 2026-10-09 and a throwaway copy of the database. Prints each case and ends
with "FAILURES: n".

    python tests/test_reader_integrity.py

MM_CAPTURES: the captures folder (default: this checkout's, else C:/Users/richa/MapleMarket/captures);
MM_TEST_DB: the database to copy for the database checks (default: market.db)."""
import glob
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import font_reader as fr  # noqa: E402
import reverify  # noqa: E402
import shop_reader as sr  # noqa: E402

CAPTURES = next((c for c in (os.environ.get("MM_CAPTURES"), sr.CAPTURE_DIR, r"C:\Users\richa\MapleMarket\captures")
                 if c and os.path.isdir(os.path.join(c, "2026-10-09"))), None)
DAY = os.path.join(CAPTURES, "2026-10-09") if CAPTURES else None
TEST_DB = os.environ.get("MM_TEST_DB", sr.DB_PATH)

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("ok  " if ok else "FAIL"), name, ("| " + str(detail)) if detail != "" else "")


def skip(name, why):
    print("skip", name, "|", why)


def capture(pattern):
    found = glob.glob(os.path.join(DAY, "**", pattern), recursive=True) if DAY else []
    return found[0] if found else None


# ---------- 1. the scrollbar: a tooltip over the track is not "at the bottom" ----------
FAILED = os.path.join(DAY, "failed") if DAY else None
if FAILED and os.path.isdir(FAILED):
    # Thumb at the top, a tooltip's navy over the track's lower end: the old reader said "bottom".
    for f, want in (("185655_tooltip_Equip_Battle_Axe.png", "above"), ("185745_tooltip_Kyraxx_Fork_on_a_Stick.png", "above"),
                    ("210940_tooltip_Hyuoma_Weighted_Earrings.png", "above"),
                    ("211220_tooltip_mfStarboy_Overall_Armor_DEF_Scroll.png", "above"),
                    ("185043_tooltip_Xyden_Bottomwear_DEF_Scroll.png", "bottom")):   # (really at the bottom)
        frame = cv2.imread(os.path.join(FAILED, f))
        a = sr.find_anchor(frame)
        got = sr.thumb_position(frame, a)
        check(f"scrollbar of {f[:6]} is {want!r}", got[0] == want, got)
# The thumb lit up (the cursor over the scrollbar): read "unknown" in the first run after the audit fixes
# (2026-10-10), which left multi-page shops incomplete.
LIT = os.path.join(os.path.dirname(DAY), "2026-10-10", "failed") if DAY else None
for f, want in (("003019_onepage_verti.png", "bottom"), ("003015_onepage_brah.png", "above")):
    if LIT and os.path.exists(os.path.join(LIT, f)):
        frame = cv2.imread(os.path.join(LIT, f))
        got = sr.thumb_position(frame, sr.find_anchor(frame))
        check(f"lit scrollbar thumb of {f[:6]} is {want!r}", got[0] == want, got)
    frame = cv2.imread(os.path.join(FAILED, "185655_tooltip_Equip_Battle_Axe.png"))
    a = sr.find_anchor(frame)
    check("tooltip over the list seen (185655)", sr.tooltip_over_list(frame, a))
    ax, ay = a
    x0, y0 = ax + sr.SCROLL_DOWN[0] - 7, ay + sr.SCROLL_TRACK[0]
    # The same frame with the thumb hidden under a tooltip's navy: unknown, never "bottom" or "none".
    covered = frame.copy()
    covered[y0:y0 + 60, x0 - 30:x0 + 14] = (125, 78, 76)
    got = sr.thumb_position(covered, a)
    check("thumb under a tooltip -> 'unknown'", got[0] == "unknown", got)
    # A clear track with no thumb: "none"; the parked cursor's area is left out.
    clear = frame.copy()
    clear[y0:ay + sr.SCROLL_TRACK[1], x0:x0 + 14] = sr.TRACK_ROW.astype(np.uint8)
    check("clear track -> 'none'", sr.thumb_position(clear, a)[0] == "none", sr.thumb_position(clear, a))
    hand = clear.copy()
    px, py = sr.park_spot(a)
    hand[py:py + 25, px:px + 12] = 255   # (something white where the cursor is parked)
    check("clear track with the parked cursor -> 'none'", sr.thumb_position(hand, a, (px, py))[0] == "none")
    check("... and 'unknown' if the cursor isn't known to be there", sr.thumb_position(hand, a)[0] == "unknown")
    # The thumb at the top half hidden by the parked cursor is still placed.
    top = frame.copy()
    top[py - 6:py + 32, px - 5:px + 28] = 255
    got = sr.thumb_position(top, a, (px, py))
    check("thumb at the top under the parked cursor -> 'above', offset 0", got == ("above", 0), got)
else:
    skip("scrollbar checks", "no captures/2026-10-09/failed folder")

# Item pictures are never taken for a tooltip over the list: every saved page, put in a blank frame.
# The pages found are first pages (opened with the cursor on the list) that really have a tooltip
# over them (e.g. GeeZ's, 201841: "Garnet" over five rows' right ends).
rows_files = sorted(glob.glob(os.path.join(DAY, "*", "*_rows.png"))) if DAY else []
if rows_files:
    a = (300, 200)
    found = []
    for p in rows_files:
        img = cv2.imread(p)
        for k in range(0, img.shape[0] // sr.ROW_TEXT_H, sr.VISIBLE_ROWS):
            frame = np.full((800, 900, 3), 235, np.uint8)
            for j in range(sr.VISIBLE_ROWS):
                if (k + j + 1) * sr.ROW_TEXT_H <= img.shape[0]:
                    y = a[1] + sr.ROW_TOP + j * sr.ROW_H
                    frame[y:y + sr.ROW_TEXT_H, a[0] + sr.ROW_X0:a[0] + sr.ROW_X1] = img[(k + j) * 38:(k + j + 1) * 38]
            if sr.tooltip_over_list(frame, a):
                found.append((os.path.basename(p), k))
    check(f"pages with a tooltip over them ({len(rows_files)} scans): only first pages, GeeZ's among them",
          all(k == 0 for _, k in found) and any(f.startswith("201841_GeeZ") for f, _ in found), found)


# ---------- 2. telling pages apart ----------
def sig(*rows):
    return [None if r is None else r for r in rows]


A = sig(("Arrow for Bow", "1000 for 1 for 999 mesos", 5, False), ("Ore", "1 for 100 mesos", 3, False))
B = sig(("Arrow for Bow", "1000 for 1 for 998 mesos", 5, False), ("Ore", "1 for 100 mesos", 3, False))
check("same items, another price -> different page", sr.compare_pages(A, B) == "different")
check("... -> scrolled (thumb not seen)", sr.judge_scroll(A, B, ("unknown", None), ("unknown", None)) == "scrolled")
hidden = sig((None, None, None, False), ("Ore", "1 for 100 mesos", 3, False))   # a tooltip over row 1
check("a tooltip going away is not a new page", sr.compare_pages(hidden, A) == "unknown")
check("... -> unknown, not scrolled", sr.judge_scroll(hidden, A, ("unknown", None), ("unknown", None)) == "unknown")
check("thumb seen twice, same place -> not scrolled", sr.judge_scroll(A, B, ("above", 0), ("above", 0)) == "not scrolled")
check("thumb moved, identical rows (bulk seller) -> scrolled", sr.judge_scroll(A, A, ("above", 0), ("above", 37)) == "scrolled")
check("identical rows, no thumb both times -> not scrolled", sr.judge_scroll(A, A, ("none", None), ("none", None)) == "not scrolled")
# 2026-10-10 FPMage: page 1's thumb hidden by the parked cursor, then seen at the bottom, pages alike.
check("first page turn, thumb hidden then at the bottom -> scrolled",
      sr.judge_scroll(A, A, ("unknown", None), ("bottom", 186), at_top=True) == "scrolled")
check("... not on a later page (where the thumb was isn't known)",
      sr.judge_scroll(A, A, ("unknown", None), ("bottom", 186)) == "unknown")
check("first page turn, thumb hidden then seen at the top -> not scrolled",
      sr.judge_scroll(A, A, ("unknown", None), ("above", 0), at_top=True) == "not scrolled")
check("identical rows, thumb unknown -> unknown (could be an identical next page)",
      sr.judge_scroll(A, A, ("unknown", None), ("none", None)) == "unknown")
qty = sig(("Arrow for Bow", "1000 for 1 for 999 mesos", 4, False), ("Ore", "1 for 100 mesos", 3, False))
check("only a quantity differs -> unknown (an overlay on the icon could do that)", sr.compare_pages(A, qty) == "unknown")

# On real rows: two listings of one item at different prices look the same to the old picture test.
db0 = sqlite3.connect(TEST_DB) if os.path.exists(TEST_DB) else None
pair = None
if db0 is not None and DAY:
    for sid, path, n in db0.execute("""SELECT s.id, s.image_path, l.item_name FROM listings l JOIN scans s ON s.id = l.scan_id
                                       WHERE l.price_checked = 1 AND l.name_checked = 1 AND l.sold = 0
                                       GROUP BY s.id, l.item_name HAVING COUNT(DISTINCT l.price) > 1 LIMIT 20""").fetchall():
        if not (path and os.path.exists(path)):
            continue
        poss = [p for (p,) in db0.execute("SELECT position FROM listings WHERE scan_id = ? AND item_name = ? ORDER BY price", (sid, n))]
        img = cv2.imread(path)
        r1, r2 = img[poss[0] * 38:(poss[0] + 1) * 38], img[poss[-1] * 38:(poss[-1] + 1) * 38]
        pair = (sid, n, r1, r2)
        break
if pair:
    sid, n, r1, r2 = pair
    p1, p2 = [r1] * 6, [r2] * 6
    old_same = all(sr.same_image(x, y) for x, y in zip(p1, p2))
    check(f"scan {sid}: {n!r} at two prices: pages 'different' (the old picture test said same: {old_same})",
          sr.compare_pages(sr.page_signature(p1), sr.page_signature(p2)) == "different")
    navy = [r.copy() for r in p1]
    for r in navy[2:4]:
        r[5:30, 60:180] = (125, 78, 76)
    check("the same page with a tooltip over two rows: 'unknown', not 'different'",
          sr.compare_pages(sr.page_signature(navy), sr.page_signature(p1)) == "unknown")
else:
    skip("real-row page checks", "no scan with one item at two prices found")


# ---------- 3. names: OCR never verified; cut names only 3 of 3 / unanimous, from an exact start ----------
def game(name):
    return name in sr.GAME_ITEMS


if sr.GAME_ITEMS:
    sneak = next((n for n in sr.GAME_ITEMS if sr.game_names_starting(n + " ") or [x for x in sr.game_names_starting(n) if x != n]), None)
    it = {"item_name": sneak, "name_checked": False}
    sr.check_against_game(it)
    check(f"OCR-read game name {sneak!r} (start of another) is not verified", not it["name_checked"], it["item_name"])
    plain = next(n for n in sorted(sr.GAME_ITEMS) if not [x for x in sr.game_names_starting(n) if x != n])
    it = {"item_name": plain, "name_checked": False}
    sr.check_against_game(it)
    check(f"OCR-read game name {plain!r} stays unverified", not it["name_checked"] and it["item_name"] == plain)
    it = {"item_name": plain, "name_checked": True}
    sr.check_against_game(it)
    check(f"exactly read game name {plain!r} is verified", it["name_checked"])
    cands = sr.game_names_starting("Overall Armor LUK Scroll:")
    if len(cands) >= 2:
        it = {"item_name": "Overall Armor LUK Scroll:", "name_checked": False}
        sr.check_against_game(it)
        check("OCR 'Overall Armor LUK Scroll:' (dots lost) is read as cut off, not snapped",
              it["item_name"].endswith("...") and it["candidates"] == cands and not it["name_checked"], it["item_name"])
    prefix = "Overall Armor LUK Scroll:"
    if len(cands) >= 2:
        greater = next(c for c in cands if c.endswith("Greater"))
        it = {"item_name": prefix + "...", "name_checked": True, "candidates": cands}
        sr.decide_cut_name(it, prefix, [" Greater", " Greater", None])
        check("cut name: 2 readings of 3 (third unread) -> not verified", not it["name_checked"], it["item_name"])
        it = {"item_name": prefix + "...", "name_checked": True, "candidates": cands}
        sr.decide_cut_name(it, prefix, [" Greater", " Greter", " Greatr"])
        check("cut name: all 3 vote for the same candidate -> verified", it["name_checked"] and it["item_name"] == greater, it["item_name"])
        it = {"item_name": prefix + "...", "name_checked": False, "candidates": cands}
        sr.decide_cut_name(it, prefix, [" Greater", " Greater", " Greater"])
        check("cut name with an OCR-read start: 3 of 3 -> still not verified", not it["name_checked"])
        it = {"item_name": prefix + "...", "name_checked": True, "candidates": None}
        sr.decide_cut_name(it, prefix, [" Greater", " Greater", " Chaos"])
        check("cut name: 2 of 3 agree on a game name, no candidates -> not verified",
              not it["name_checked"] and it["item_name"] == greater, it["item_name"])
    # ambiguous neighbours: "...B1/B2/B3"
    tick = sr.game_names_starting("Ticket to Construction Site B")
    if len(tick) >= 2:
        p = "Ticket to Construction Site"
        it = {"item_name": p + "...", "name_checked": True, "candidates": tick}
        sr.decide_cut_name(it, p, [" B1", " B2", " B1"])
        check("cut name: readings split between B1/B2 -> not verified", not it["name_checked"], it["item_name"])
    # item id verified only with the name
    multi = next(n for n, e in sr.GAME_ITEMS.items() if len(e) == 1)
    it = {"item_name": multi, "name_checked": False, "quantity": 1}
    sr.set_game_item(it)
    check("item_id_checked needs a verified name", it["item_id"] is not None and not it["item_id_checked"])
    it = {"item_name": multi, "name_checked": True, "quantity": 1}
    sr.set_game_item(it)
    check("... a verified name with one id: item_id_checked", it["item_id_checked"])
    # refusing to scrape without game data
    saved = dict(sr.GAME_ITEMS)
    sr.GAME_ITEMS.clear()
    try:
        sr.require_game_data()
        check("no game data -> refuses", False)
    except RuntimeError as e:
        check("no game data -> refuses", "game item data" in str(e))
    finally:
        sr.GAME_ITEMS.update(saved)
else:
    skip("name checks", f"no game data in {sr.DB_PATH}")

# A tooltip whose title is clearly another listed item's.
page = ["Brown Bamboo Hat", "Green Bamboo Hat", "Battle Axe", "Machete"]
check("tooltip title of another listed item is caught",
      sr.tooltip_shows_other_item("Battle Axe", "Machete", page) == "Battle Axe")
check("... OCR slips on its own name are not", sr.tooltip_shows_other_item("BattIe Axe", "Battle Axe", page) is None)
check("... nor a fragment", sr.tooltip_shows_other_item("Hat", "Brown Bamboo Hat", page) is None)


# ---------- 4. prices: verified only if the whole line ("... mesos") read ----------
for line, want in (("1 for 1 9.999 mesos", True), ("1 for 129.999 mesos", True), ("1 000 for 850 mesos", True),
                   ("1 for 1 99 mesos", True), ("1 for 499.999.999.999 me...", True), ("1 for 43.563.457.453 mes...", True),
                   ("1 for 129.99", False), ("1 for 129.99 mesos", False), ("1 for 43.563.4...", False),
                   ("1 for 12,999 mesos Rib", False), ("for 999 mesos", False)):
    check(f"price line {line!r} complete: {want}", sr.price_line_complete(line) == want)
# A tooltip over a line where letters could be: the line isn't read exactly (a box over most of
# "Stinger" read exactly "Sti"); one past the end of the text is harmless.
if pair:
    r = pair[2].copy()
    tx = sr.TEXT_X0 - sr.ROW_X0
    r[5:30, 60:180] = (125, 78, 76)
    check("a tooltip over the letters: the row doesn't read exactly", sr.exact_lines(r) == (None, None), sr.exact_lines(pair[2]))
    r = pair[2].copy()
    r[:, sr.ROW_X1 - sr.ROW_X0 - 30:] = (125, 78, 76)
    check("a tooltip past the end of the text: still read", sr.exact_lines(r) == sr.exact_lines(pair[2]))


# ---------- 5. tooltip files: one per hover, found again by slot ----------
tmp = tempfile.mkdtemp(prefix="mm_tooltips_")
old_dir = sr.CAPTURE_DIR
try:
    sr.CAPTURE_DIR = tmp
    box = np.zeros((40, 100, 3), np.uint8)
    p1 = sr.save_tooltip_image(box, 4, "Seller", "Claw Attack Scroll: Interm...", 7)
    p2 = sr.save_tooltip_image(box, 4, "Seller", "Claw Attack Scroll: Interm...", 9)
    p3 = sr.save_tooltip_image(box, 4, "Seller", "Claw Attack Scroll: Interm...", 9)
    check("tooltip files never overwrite", len({p1, p2, p3}) == 3 and all(os.path.exists(p) for p in (p1, p2, p3)))
    m = sr.TOOLTIP_FILE.fullmatch(os.path.basename(p1))
    check("tooltip file names carry time, ms and slot", m is not None and m.group(3) == "7" and m.group(4) == "Seller", os.path.basename(p1))
    folder = os.path.dirname(p1)
    stamp = os.path.basename(p1)[:6]
    # an old-style file (seconds only, no slot) of the same item
    cv2.imwrite(os.path.join(folder, f"{stamp}_Seller_Claw_Attack_Scroll_Interm.png"), box)
    day = os.path.basename(os.path.dirname(os.path.dirname(folder)))
    hh, mm, ss = stamp[:2], stamp[2:4], stamp[4:6]
    l7 = {"scanned_at": f"{day}T{hh}:{mm}:{ss}+00:00", "channel": sr.CHANNEL, "room": 4, "seller": "Seller",
          "position": 7, "item_name": "Claw Attack Scroll: Interm...", "scan_id": 1}
    l9 = dict(l7, position=9)
    sibling = ["Claw Attack Scroll: Intermediate"]   # (slot 9, its name cut at the same place when hovered)
    got7 = reverify.listing_tooltips(l7, sibling)
    check("slot 7 finds only its own tooltip (not slot 9's, not the old shared one)",
          got7 == [p1], [os.path.basename(p) for p in got7])
    got9 = reverify.listing_tooltips(l9, sibling)
    check("slot 9 finds its two", sorted(got9) == sorted([p2, p3]))
    os.remove(p1)
    got7 = reverify.listing_tooltips(l7, [])
    check("an old-style file is used when no other listing could have saved it",
          [os.path.basename(p) for p in got7] == [f"{stamp}_Seller_Claw_Attack_Scroll_Interm.png"])
    got7 = reverify.listing_tooltips(l7, sibling)
    check("... and not when another listing of the item is in the scan", got7 == [])
finally:
    sr.CAPTURE_DIR = old_dir
    shutil.rmtree(tmp, ignore_errors=True)


# ---------- 6. copied names / stats whose source no longer holds ----------
if db0 is not None:
    work = os.path.join(tempfile.mkdtemp(prefix="mm_db_"), "copy.db")
    db0.close()
    shutil.copy(TEST_DB, work)
    db = sqlite3.connect(work)
    out = sr.unverify_stale_reuse(db)
    print(f"     unverify_stale_reuse: {out['names']} names, {out['stats']} stats un-verified in {len(out['scans'])} scans")
    left = db.execute("""SELECT COUNT(*) FROM listings l JOIN scans s ON s.id = l.scan_id
                         LEFT JOIN listings o ON o.id = l.reused_from LEFT JOIN scans os ON os.id = o.scan_id
                         WHERE l.reused_from IS NOT NULL AND ((l.reused_name = 1 AND l.name_checked = 1) OR (l.reused_stats = 1 AND l.stats_checked = 1))
                         AND (s.session_note IS NOT 'continues' OR os.complete IS 0 OR os.excluded IS NOT NULL
                              OR s.session_id IS NOT os.session_id)""").fetchone()[0]
    check("no copied name/stats left verified whose source doesn't hold", left == 0, left)
    unset = db.execute("SELECT COUNT(*) FROM listings WHERE reused_from IS NOT NULL AND (reused_name IS NULL OR reused_stats IS NULL)").fetchone()[0]
    check("every copied listing now says what was copied", unset == 0, unset)
    again = sr.unverify_stale_reuse(db)
    check("a second run changes nothing", again["names"] == 0 and again["stats"] == 0, again)
    db.close()
    shutil.rmtree(os.path.dirname(work), ignore_errors=True)
else:
    skip("unverify_stale_reuse", f"no database at {TEST_DB}")


# ---------- 7. titles: nothing dropped after a wide gap ----------
t305 = capture("202002_DIOR_title.png")
if t305:
    im = cv2.imread(t305)
    title, exact = sr.read_title(im, guess=False)
    check("scan 305's title keeps '<3' after its wide gap", exact and re.fullmatch(r"TOWN SCROLLS {10,20}<3", title or ""), repr(title))
    check("the plain reader alone stops at the gap (why)", fr.read_line(im, sr.FONT) == "TOWN SCROLLS")
t_davis = capture("202011_Davis_title.png")
if t_davis:
    title, exact = sr.read_title(cv2.imread(t_davis), guess=False)
    check("a title with something unreadable after a wide gap: kept, unverified", not exact and title.startswith("S> Scroll"), repr(title))
if not (t305 or t_davis):
    skip("title checks", "title images not found")


# ---------- 8. a cover over the seller's name ----------
def seller_case(fname):
    p = capture(fname)
    if not p:
        return None
    box = cv2.imread(p)
    a = (300, 200)
    frame = np.zeros((600, 800, 3), np.uint8)
    x0, y0, x1, y1 = sr.SELLER_BOX
    frame[a[1] + y0:a[1] + y1, a[0] + x0:a[0] + x1] = box
    return sr.read_header(frame, a)


for fname, why in (("202328_Rensh1_sellerbox.png", "'Renshi' with the i's dot covered"),
                   ("191506_Mambaou_sellerbox.png", "'Mambaout' with the t covered")):
    h = seller_case(fname)
    if h is None:
        skip(f"seller cover {fname}", "image not found")
        continue
    check(f"covered seller name ({why}) read {h[1]!r}: not verified", not h[4])
h = seller_case("202002_DIOR_sellerbox.png")
if h is not None:
    check(f"an uncovered seller name ({h[1]!r}) is still verified", h[4] and h[1] == "DIOR")


print("FAILURES:", results.count(False))

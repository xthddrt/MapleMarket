"""Room crawler / mover integrity, offline (no game, nothing pressed or clicked): map-name parsing and
the two-reading rule, no Up somewhere unknown, a shop's title against the signs' text (made-up cases,
then every logged scan of the saved room shots), crawls driven through fakes (a click that opens the
neighbour, a board that doesn't match, a misread seller, a pause, a look that found too few shops, a
shop window that opens late), find_shops on the saved room shots, the "full" icon cut off at the left
edge, channel rotation, the re-look decision, channel confirmation by reads only.

The saved-shot checks need the room shots and a database with their crawls: MM_CAPTURES (default
<project>/captures) and MM_DB (default <project>/market.db, opened read-only); skipped if missing.
Prints each case and ends with "FAILURES: n"."""
import glob
import os
import re
import sqlite3
import sys
import tempfile
import time
import types
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2
import numpy as np
import win32con

import channel
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

checks = []
TMP = tempfile.mkdtemp(prefix="mm_crawl_test_")


def check(name, got, want):
    checks.append((name, got, want))


# ---------- map names ----------
for text, want in [
        ("HiddenStreet:FreeMarket<10=", 10), ("Hidden Street :Free Market <10> WORLD", 10),
        ("Hidden Street :Free Market ≤1> 三+ WORLO", 1), ("tc Hidden Street:Free Market <3>", 3),
        ("Hidden Street:Free Market<4> 'olls!", 4), ("HiddenStreet:FreeMarket<11>", 11),
        ("Hidden Street : Free Market Entrance 00C", "entrance"), ("Hidden Street:Free Market Entrance 司 WORLD", "entrance"),
        # what was taken for a room on 2026-10-09 (announcement or sign text under the title), and other junk
        ("Market 2006", None), ("Free Market 2096", None), ("Free Market <2995000>", None), ("Market 0", None),
        ("Free Market <0>", None), ("Free Market <12>", None), ("Free Market <17", None), ("Free Market 3", None),
        ("minImAp :CO:0793390795052 Q", None), ("", None), ("Welcome to the Free Market 2006 event!", None)]:
    check(f"map name {text!r}", rm.parse_map_name(text), want)


def fake_reads(seq):
    """room_mover.read_map_text returning these names in turn (then None), with sr.grab faked."""
    it = iter(seq)
    rm.read_map_text = lambda frame: (lambda n: (n, f"fake {n!r}"))(next(it, None))


real_read_map_text, real_grab, real_capture = rm.read_map_text, sr.grab, sr.capture_path
sr.grab = lambda hwnd: np.full((768, 1366, 3), 80, np.uint8)
sr.capture_path = lambda kind, room=None, seller=None, item=None, what=None: os.path.join(TMP, f"{kind}_{what}_{time.time():.6f}.png")
logged = []
fake_reads([3, 3, 3])
t0 = time.time()
got = rm.map_name_now(None, expect=3, log=logged.append)
check("map name: the expected room still needs two readings >= 0.5 s apart", (got, time.time() - t0 >= rm.MAP_READ_GAP_S, list(logged)), (3, True, []))
fake_reads([3])
check("map name: one reading of the expected room isn't enough", rm.map_name_now(None, expect=3, log=logged.append), None)
check("map name: ... and is logged with a screenshot", bool(logged) and "screenshot" in logged[-1], True)
logged.clear()
fake_reads([7, 3, 3, 3])
got = rm.map_name_now(None, expect=3, log=logged.append)
check("map name: a misread among agreeing readings is logged", (got, len(logged)), (3, 1))
fake_reads([None] * 10)
check("map name: never readable -> unknown", rm.map_name_now(None, log=lambda s: None), None)

# where_am_i / to_entrance: somewhere unknown, nothing is pressed
real_set_minimap, real_leave_room = rm.set_minimap, rm.leave_room
pressed = []
rm.set_minimap = lambda hwnd, want: True
rm.leave_room = lambda hwnd, log=print: pressed.append("Up") or True
rm.set_location(None)
fake_reads([None] * 10)
check("to_entrance somewhere unknown: False, no Up", (rm.to_entrance(None, log=lambda s: None), list(pressed)), (False, []))
rm.set_location(None)
fake_reads([4, 4, 4])
check("to_entrance in room 4: Up", (rm.to_entrance(None, log=lambda s: None), list(pressed)), (True, ["Up"]))
rm.set_minimap, rm.leave_room, rm.read_map_text = real_set_minimap, real_leave_room, real_read_map_text
sr.grab, sr.capture_path = real_grab, real_capture
rm.set_location(None)

# ---------- titles against signs ----------
J = rc.judge_title
check("title matches its board", J("Cheap ores", "Cheap ores", {}), ("own", None))
check("board cut off by the game ('Gems..')", J("Gems, Equips, and Scrolls!", "Gems..", {}), ("own", None))
check("board cut off by the read box", J("Sell ores, scrolls, garnier, leather and more", "Sell ores, scrolls, garnier, leather a", {}), ("own", None))
check("'SSSSSSSSSSSS' board read as '888888888888'", J("SSSSSSSSSSSS", "888888888888", {}), ("own", None))
check("board unread (None): the clicked sign", J("NX ITEMS CHEAP", None, {(1, 1): "Nx items"}), ("own", None))
check("board too short to tell ('E 5')", J("CHEAP NX AND EQUIPS :D", "E 5", {(1, 1): "CHEAP NX AND EQUIPS"}), ("own", None))
check("clear neighbour", J("NX stuff for sale", "Cheap ores here", {(1, 1): "NX stuff for sale", (2, 2): "Scrolls"}), ("other", (1, 1)))
check("'cheap' board isn't 'CHEAP CHEAP CHEAP'", J("CHEAP CHEAP CHEAP", "Equips and ores", {(1, 1): "cheap"}), ("doubt", None))
check("two alike boards: can't tell", J("NX stuff", "Cheap ores here", {(1, 1): "NX stuff", (2, 2): "NX stuf"}), ("doubt", None))
check("matches nothing: doubt", J("TOPRICE", "suana robe, 35 mage, pig ill", {(1, 1): "ores"}), ("doubt", None))
S = lambda seller, title, items=("Ore",): {"seller": seller, "title": title, "items": [{"item_name": n} for n in items]}
check("same shop: seller misread a letter, same title", rc.same_shop(S("B0bby", "Ores"), S("Bobby", "Ores")), True)
check("same shop: same seller, other capitals", rc.same_shop(S("bobby", "x"), S("Bobby", "y")), True)
check("not the same shop: alike names (Sylen, Dylen), other titles and items",
      rc.same_shop(S("Sylen", "Scrolls", ["A"]), S("Dylen", "Cheap equips", ["B"])), False)
check("same shop: seller unreadable alike, same title and items", rc.same_shop(S("Xx", "Big Sale!", ["A", "B"]), S("Qq", "Big Sale!", ["A", "B"])), True)

# ---------- decisions ----------
for found, prev, want in [(0, None, True), (0, 5, True), (10, 22, True), (11, 22, False), (12, None, False), (3, 0, False)]:
    check(f"relook_needed(found={found}, previous={prev})", rc.relook_needed(found, prev), want)
check("share_still_there: all within 15 px", rc.share_still_there([(10, 10), (100, 100)], [(20, 5), (110, 112)]), 1.0)
check("share_still_there: moved 40 px", rc.share_still_there([(10, 10), (100, 100)], [(50, 10), (140, 100)]), 0.0)
# A board whose lettering OCR returns as fragments: every word still matches the title (Knowl, 2026-10-10).
check("judge_title: board 'HILNG BNG' for 'equip, etc, BING CHILLING' is its own", rc.judge_title("equip, etc, BING CHILLING", "HILNG BNG", {}), ("own", None))
check("judge_title: 'sada' for 'S>Spot' is still in doubt", rc.judge_title("S>Spot", "sada", {}), ("doubt", None))
# remembered_spot: 2026-10-10 ch10 FM8, LittleTuan's sign (970,12) opened ZweiLast's shop, which stood at the
# sign found by its counter (893,69) -> (849,3) on both earlier visits.
mem = sqlite3.connect(":memory:")
mem.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, seller, shop_title, channel, room, sign_x, sign_y, crawl_id, scanned_at)")
recent = datetime.now().astimezone().isoformat(timespec="seconds")
for seller, title, sx, sy, cid in (("ZweiLast", "Equips/NX", 849, 3, 55), ("Indra", "cheap eps and some", 418, 476, 55),
                                   ("LittleTuan", "BULK", 970, 12, 55)):
    mem.execute("INSERT INTO scans (seller, shop_title, channel, room, sign_x, sign_y, crawl_id, scanned_at) VALUES (?, ?, 10, 8, ?, ?, ?, ?)",
                (seller, title, sx, sy, cid, recent))
loc = {(970, 12): (970, 12), (893, 69): (849, 3), (400, 470): (418, 476)}
zw = {"seller": "ZweiLast", "title": "Equips/NX"}
check("remembered_spot: the shop next door, by its last spot", rc.remembered_spot(mem, zw, 10, 8, loc, (970, 12), 77), (893, 69))
check("remembered_spot: its own sign", rc.remembered_spot(mem, zw, 10, 8, loc, (893, 69), 77), None)
check("remembered_spot: a misread name, same title", rc.remembered_spot(mem, {"seller": "ZweiLasl", "title": "Equips/NX"}, 10, 8, loc, (970, 12), 77), (893, 69))
check("remembered_spot: relisted under another title: not moved",
      rc.remembered_spot(mem, {"seller": "Indra", "title": "Eqps n Dim sum"}, 10, 8, loc, (970, 12), 77), None)
check("remembered_spot: another room: not known", rc.remembered_spot(mem, zw, 10, 7, loc, (970, 12), 77), None)
check("remembered_spot: the spot isn't a sign found now", rc.remembered_spot(mem, zw, 10, 8, {(970, 12): (970, 12)}, (970, 12), 77), None)
check("remembered_spot: this crawl's own scans don't count", rc.remembered_spot(mem, zw, 10, 8, loc, (970, 12), 55), None)
chs = list(range(13, 19)) + [10, 11, 12]
check("rotated by 0", rm.rotated(chs, 0), chs)
check("rotated by 2 (pass 3)", rm.rotated(chs, 2), [15, 16, 17, 18, 10, 11, 12, 13, 14])
check("rotated by 9 (pass 10) wraps", rm.rotated(chs, 9), chs)
check("rotated by 10 (pass 11)", rm.rotated(chs, 10), chs[1:] + chs[:1])
check("rotated: no channel list", rm.rotated([], 3), [])

# channel confirmation: only reads of the window count, not a 'changed' (screen faded) entry
real_db_path = sr.DB_PATH
sr.DB_PATH = os.path.join(TMP, "channel.db")
cdb = sqlite3.connect(sr.DB_PATH)
cdb.executescript("""CREATE TABLE crawls (id INTEGER PRIMARY KEY, channel INTEGER, started_at TEXT, channel_confirmed INTEGER);
    CREATE TABLE channel_log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL, channel INTEGER, expected INTEGER, note TEXT);
    INSERT INTO channel_log (at, event, channel) VALUES ('2026-10-09T10:00:00-06:00', 'changed', 3),
        ('2026-10-09T11:00:00-06:00', 'changed', 4), ('2026-10-09T11:00:00-06:00', 'read', 4),
        ('2026-10-09T12:00:00-06:00', 'read', 5);
    INSERT INTO crawls (id, channel, started_at) VALUES (1, 3, '2026-10-09T10:05:00-06:00'), (2, 4, '2026-10-09T11:05:00-06:00'),
        (3, 5, '2026-10-09T12:05:00-06:00'), (4, 6, '2026-10-09T12:06:00-06:00');""")
cdb.commit()
channel.confirm_from_earlier_reads()
check("confirmed by reads only (a change alone, a read after a change in the same second, a read, another channel)",
      cdb.execute("SELECT id, channel_confirmed FROM crawls ORDER BY id").fetchall(), [(1, None), (2, 2), (3, 2), (4, None)])
cdb.close()
sr.DB_PATH = real_db_path

# ---------- crawls through fakes ----------
LOOK_FRAME = np.full((768, 1366, 3), 90, np.uint8)
FRESH_FRAME = np.full((768, 1366, 3), 91, np.uint8)


class World:
    """A room: shops at sign points, each with its board text and the shop its click opens."""
    def __init__(self, shops, opens=None, boards_now=None, late=(), pause_after=None, moved=False, looks=None):
        self.shops = shops                      # point -> (board text, seller, title, items)
        self.opens = opens or (lambda p, kind, n: p)   # (clicked sign, "board"/"coin", nth click) -> sign whose shop opens
        self.boards_now = boards_now or {}      # point -> board text in a fresh frame (a sign that changed)
        self.late = set(late)                   # signs whose first click opens a window only after the wait
        self.pause_after, self.moved = pause_after, moved
        self.looks = looks                      # look_round results in turn (default: one look of every shop)
        self.clicks, self.counts, self.window, self.opened, self.saved, self.keys = [], {}, None, None, 0, []


def run_crawl(world, room=3, previous=None):
    db = sqlite3.connect(":memory:")
    db.executescript("""CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT, channel INTEGER,
            room INTEGER, shops_found INTEGER, shops_logged INTEGER, shops_failed INTEGER, finished_all INTEGER, channel_confirmed INTEGER);
        CREATE TABLE crawl_shops (crawl_id INTEGER NOT NULL, x INTEGER, y INTEGER, outcome TEXT, scan_id INTEGER);
        CREATE TABLE scans (id INTEGER PRIMARY KEY, seller TEXT, shop_title TEXT, sign_x INTEGER, sign_y INTEGER, crawl_id INTEGER,
                            channel INTEGER, room INTEGER, scanned_at TEXT);""")
    if previous is not None:
        db.execute("INSERT INTO crawls (started_at, channel, room, shops_found, finished_all) VALUES ('2026-10-09T09:00:00-06:00', 1, ?, ?, 1)",
                   (room, previous))
    pts = list(world.shops)
    look = {"shops": rc.in_visit_order(pts), "location": {p: p for p in pts}, "board_clicks": {p: (p[0] + 40, p[1] - 15) for p in pts},
            "tail_clicks": {}, "seen_in": {p: LOOK_FRAME for p in pts}, "frame": LOOK_FRAME}
    looks = list(world.looks) if world.looks is not None else [look]

    def click(hwnd, x, y, double=False, jitter_x=2, jitter_y=2):
        p, kind = min(((p, k) for p in pts for k in ("board", "coin")),
                      key=lambda e: abs(x - (e[0][0] + (40 if e[1] == "board" else 0))) + abs(y - (e[0][1] - (15 if e[1] == "board" else 0))))
        world.counts[p] = world.counts.get(p, 0) + 1
        world.clicks.append((p, kind))
        target = world.opens(p, kind, world.counts[p])
        if p in world.late and world.counts[p] == 1:
            world.window, world.opened = "late", None
        else:
            world.window, world.opened = ("open" if target else None), target

    def scan_live(hwnd, room_, db_):
        _, seller, title, items = world.shops[world.opened]
        return {"seller": seller, "title": title, "items": [{"item_name": n} for n in items], "title_checked": True, "room": room_}

    def save_scan(db_, scan):
        x, y = scan.get("sign") or (None, None)
        db_.execute("INSERT INTO scans (seller, shop_title, sign_x, sign_y, crawl_id) VALUES (?, ?, ?, ?, ?)",
                    (scan["seller"], scan["title"], x, y, scan["crawl_id"]))
        world.saved += 1
        if world.pause_after is not None and world.saved == world.pause_after:
            sr.PAUSES += 1
        return []

    def leave_shop(hwnd):
        world.window = None
        return True

    fakes = {
        (sr, "bring_to_front"): lambda h: None, (sr, "grab"): lambda h: FRESH_FRAME,
        (sr, "find_anchor"): lambda f: (1, 1) if world.window else None, (sr, "click"): click,
        (sr, "scan_live"): scan_live, (sr, "save_scan"): save_scan, (sr, "press_key"): lambda vk: world.keys.append(vk),
        (sr, "capture_path"): lambda kind, room=None, seller=None, item=None, what=None: os.path.join(TMP, f"{kind}_{room}_{what}.png"),
        (rc, "close_character_info"): lambda h: False, (rc, "dismiss_popup"): lambda h: False, (rc, "leave_shop"): leave_shop,
        (rc, "park_for_room_shot"): lambda h: None, (rc, "look_round"): lambda h: looks.pop(0) if len(looks) > 1 else looks[0],
        (rc, "listen_for_f10"): lambda: None, (rc, "sign_is_full"): lambda f, x, y: False,
        (rc, "wait_for_shop"): lambda h, open_, timeout=3.0: ((1, 1) if world.window == "open" else None) if open_ else True,
        (rc, "sign_text"): lambda f, p: (world.boards_now.get(p, world.shops[p][0]) if f is FRESH_FRAME else world.shops[p][0]),
        (rc, "find_shops"): lambda f: [(x + (40 if world.moved else 0), y) for x, y in pts],
        (rc, "time"): types.SimpleNamespace(sleep=lambda s: None, time=time.time, strftime=time.strftime),
        (rm, "map_name_now"): lambda h, expect=None, log=print: room,
    }
    saved = {k: getattr(*k) for k in fakes}
    for (mod, name), f in fakes.items():
        setattr(mod, name, f)
    sr.CHANNEL = channel.STATE["channel"] = 1
    error = None
    try:
        rc._crawl_room(None, db, room)
    except RuntimeError as e:
        error = str(e)
    finally:
        for (mod, name), f in saved.items():
            setattr(mod, name, f)
    crawl = db.execute("SELECT shops_found, shops_logged, finished_all FROM crawls ORDER BY id DESC LIMIT 1").fetchone()
    spots = {(x, y): (o, db.execute("SELECT seller FROM scans WHERE id = ?", (s,)).fetchone()[0] if s else None)
             for x, y, o, s in db.execute("SELECT x, y, outcome, scan_id FROM crawl_shops")}
    scans = sorted(db.execute("SELECT seller, sign_x, sign_y FROM scans").fetchall(), key=str)
    return crawl, spots, scans, error


A, B, C = (100, 300), (300, 300), (500, 300)
shops3 = {A: ("Cheap ores here", "Alice", "Cheap ores here", ["Ore"]), B: ("NX stuff for sale", "Bob", "NX stuff for sale", ["Hat"]),
          C: ("Scrolls 60 percent", "Carol", "Scrolls 60 percent", ["Scroll"])}
w = World(shops3, opens=lambda p, kind, n: B if p == A and kind == "board" else p)
crawl, spots, scans, err = run_crawl(w)
check("neighbour opened (A's click opens B, not read yet): B saved at B's spot, A read on its retry, B not clicked again",
      (crawl, spots, scans, w.counts.get(B, 0)),
      ((3, 3, 1), {A: ("logged", "Alice"), B: ("logged", "Bob"), C: ("logged", "Carol")},
       [("Alice", 100, 300), ("Bob", 300, 300), ("Carol", 500, 300)], 0))

w = World(shops3, opens=lambda p, kind, n: B if p == A else p)
crawl, spots, scans, err = run_crawl(w)
check("A's sign always opens B: B at its spot, A opens_another_shop (kept by the views), crawl complete",
      (crawl, spots, scans), ((3, 2, 1), {A: ("opens_another_shop", None), B: ("logged", "Bob"), C: ("logged", "Carol")},
                              [("Bob", 300, 300), ("Carol", 500, 300)]))

D, E = (100, 300), (300, 300)
w = World({D: ("Xqzv wkpl board", "Dora", "Totally different", ["A"]), E: ("Ore shop", "Ed", "Ore shop", ["B"])})
crawl, spots, scans, err = run_crawl(w)
check("title matches no board, twice (a misread board): saved without a spot, spot sign_mismatch, crawl complete",
      (crawl, spots, scans, w.counts[D]), ((2, 2, 1), {D: ("sign_mismatch", "Dora"), E: ("logged", "Ed")},
                                           [("Dora", None, None), ("Ed", 300, 300)], 2))

w = World({D: ("suana robe, 35 mage, pig ill", "Montella", "TOPRICE", ["A"]), E: ("Ore shop", "Ed", "Ore shop", ["B"])},
          boards_now={D: "TOPRICE"})
crawl, spots, scans, err = run_crawl(w)
check("the sign changed since the look (read again): saved at its spot", (spots, scans, w.counts[D]),
      ({D: ("logged", "Montella"), E: ("logged", "Ed")}, [("Ed", 300, 300), ("Montella", 100, 300)], 1))

F, G = (100, 300), (300, 300)
shopsFG = {F: (None, "Bobby", "Ores", ["Ore"]), G: (None, "B0bby", "Ores", ["Ore"])}   # G's "shop" is F's, seller misread
w = World(shopsFG, opens=lambda p, kind, n: G if p == G else p)
crawl, spots, scans, err = run_crawl(w)
check("seller misread a letter: the same shop again, not saved twice", (crawl, spots, scans),
      ((2, 1, 1), {F: ("logged", "Bobby"), G: ("opens_another_shop", None)}, [("Bobby", 100, 300)]))

w = World(shops3, pause_after=1, moved=True)
crawl, spots, scans, err = run_crawl(w)
check("paused mid-crawl and the signs moved: stopped, not complete", (crawl, spots),
      ((3, 1, 0), {A: ("logged", "Alice"), B: ("not_tried", None), C: ("not_tried", None)}))
w = World(shops3, pause_after=1)
crawl, spots, scans, err = run_crawl(w)
check("paused mid-crawl, same room and signs: goes on, complete", crawl, (3, 3, 1))

w = World(shops3, late={B})
crawl, spots, scans, err = run_crawl(w)
check("a shop window that opens late is closed, the sign tried again at the end", (crawl, spots, w.counts[B]),
      ((3, 3, 1), {A: ("logged", "Alice"), B: ("logged", "Bob"), C: ("logged", "Carol")}, 2))


def look_of(points):
    return {"shops": list(points), "location": {p: p for p in points}, "board_clicks": {}, "tail_clicks": {},
            "seen_in": {p: LOOK_FRAME for p in points}, "frame": LOOK_FRAME}


w = World(shops3, looks=[look_of([]), look_of([A, B, C])])
crawl, spots, scans, err = run_crawl(w, room=8)
check("upstairs room: no shops in the first look -> jump again, look again, crawl what that found",
      (crawl, w.keys), ((3, 3, 1), [win32con.VK_SHIFT]))
w = World(shops3, looks=[look_of([A, B]), look_of([A])])
crawl, spots, scans, err = run_crawl(w, room=3, previous=20)
check("under half of last time: look again (no jump downstairs), keep the look with more shops", (crawl, w.keys), ((2, 2, 1), []))
w = World(shops3, looks=[look_of([]), look_of([])])
crawl, spots, scans, err = run_crawl(w, room=10, previous=2)
check("two looks agree the room is empty: a complete crawl of 0 shops", crawl, (0, 0, 1))
w = World(shops3, looks=[None])
crawl, spots, scans, err = run_crawl(w)
check("every look black: not crawled, no crawl recorded", (crawl, err is not None and "black" in err), (None, True))

# ---------- saved room shots ----------
CAPTURES = os.environ.get("MM_CAPTURES", os.path.join(ROOT, "captures"))
DB = os.environ.get("MM_DB", os.path.join(ROOT, "market.db"))
shots = sorted(glob.glob(os.path.join(CAPTURES, "*", "ch*-fm*", "*_room_raw.png")))
if not shots or not os.path.exists(DB):
    print(f"skip: saved room shots ({CAPTURES}) or their database ({DB}) not found")
else:
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    crawls = db.execute("SELECT id, started_at, channel, room, shops_found FROM crawls").fetchall()

    def crawl_of(path):
        m = re.search(r"(\d{4}-\d\d-\d\d)[\\/]ch(\d+)-fm(\d+)[\\/](\d{6})_room_raw", path)
        day, ch, room, hms = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        t = datetime.strptime(f"{day} {hms}", "%Y-%m-%d %H%M%S")
        near = [(abs((datetime.fromisoformat(st).replace(tzinfo=None) - t).total_seconds()), cid, n)
                for cid, st, c, r, n in crawls if c == ch and r == room]
        near = [e for e in near if e[0] <= 120]
        return (f"ch{ch}-fm{room}/{hms}",) + (min(near)[1:] if near else (None, None))

    # find_shops finds what the crawl found (the crawl combined 3 looks; the shot is its last). Two rooms
    # now find one more shop each: booths the edge checks added after those crawls.
    ONE_MORE = {"ch1-fm3/191107", "ch1-fm2/191352"}
    wrong, n_shots, full_left = [], 0, set()
    verdicts, odd = {"own": 0, "other": 0, "doubt": 0}, []
    t_ocr = n_ocr = unread = 0
    for path in shots:
        tag, cid, found_then = crawl_of(path)
        frame = cv2.imread(path)
        pts = rc.find_shops(frame)
        ids = [rc.STANDS_FOR.get(p, p) for p in pts]
        if cid is not None:
            n_shots += 1
            if len(pts) != found_then + (tag in ONE_MORE):
                wrong.append((tag, found_then, len(pts)))
        for p, me in zip(pts, ids):
            if rc.sign_is_full_at_left_edge(frame, *p) or rc.sign_is_full_at_left_edge(frame, *me):
                full_left.add((tag, p))
        if cid is None:
            continue
        texts = {}
        for p, me in zip(pts, ids):
            t0 = time.time()
            texts[me] = rc.sign_text(frame, me) if me == p else None
            if texts[me] is not None:
                t_ocr += time.time() - t0
                n_ocr += 1
        for seller, title, sx, sy in db.execute("SELECT seller, shop_title, sign_x, sign_y FROM scans WHERE crawl_id = ?", (cid,)):
            near = [i for i in ids if sx is not None and abs(i[0] - sx) <= 25 and abs(i[1] - sy) <= 25]
            if not near:
                continue
            spot = min(near, key=lambda i: abs(i[0] - sx) + abs(i[1] - sy))
            own = texts[spot]
            unread += own is None or len(rc._norm(own)) < rc.SIGN_TEXT_MIN_CHARS
            verdict, other = rc.judge_title(title, own, {})
            if verdict != "own":
                verdict, other = rc.judge_title(title, own, {i: t for i, t in texts.items() if i != spot})
            verdicts[verdict] += 1
            if verdict != "own":
                odd.append((tag, spot, seller, title, own, verdict, other and texts[other]))
    check(f"find_shops reproduces shops_found on the {n_shots} saved room shots with a crawl", wrong, [])
    check("left-edge full icon: the two shops recorded not_opened, and ch2 FM2's (full at the look, opened later)",
          sorted(full_left), sorted({("ch1-fm10/185523", (4, 537)), ("ch12-fm1/212921", (4, 496)), ("ch2-fm2/181723", (4, 491))}))
    total = sum(verdicts.values())
    print(f"      titles against boards: {total} logged scans at a found spot ({unread} with their board not readable), "
          f"{verdicts}; OCR {t_ocr / max(1, n_ocr) * 1000:.0f} ms a board over {n_ocr} boards")
    for o in odd:
        print("      ", o)
    # The two doubts seen: a balloon whose board shows other text than the title (Vukong "S>Spot" under
    # "sada"; Montella "TOPRICE", opened last, under "suana robe, 35 mage, pig ill": the shop there
    # changed during the crawl). Neither may move a shop; both are retried and read again, not skipped.
    check("titles against boards: none moved to another sign", verdicts["other"], 0)
    check("titles against boards: at most the 2 known doubts", verdicts["doubt"] <= 2, True)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"\n      got  {got}\n      want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

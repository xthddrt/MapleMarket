"""Crawling a room from the game server's messages (owner, 2026-11-15: "the skip screen look and click spots right from
messages packets ... skip shops by channel seller shop number. and consider them scanned for channel staleness"):
packet_shop.parse_shop / map_id / room_view, and room_crawler's learn_view, coin_near, packet_look, known_shops and
the freshness rule. Offline: messages built in the layouts of 2026-11-15's recording, screenshots made up.

    python tests/test_packet_room.py      ends with FAILURES: n
"""
import os
import sqlite3
import struct
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def player(char_id, x, y, title, shop_id, users=0, pet=None):
    """A 0x229: a player in the room with a shop, its owner at (x, y), a pet out when pet = its name."""
    head = struct.pack("<HI", 0x229, char_id) + bytes(40)
    pos = struct.pack("<hhBH", x, y, 4, 3)
    if pet is None:
        mid = b"\x01\x01\x00\x00\x00"
    else:
        petid = struct.pack("<I", 5000033)
        mid = (b"\x01\x01\x00\x01\x00\x00\x00\x00" + petid + struct.pack("<H", len(pet)) + pet.encode()
               + bytes(8) + struct.pack("<hhBH", x + 20, y, 0x18, 0x11) + b"\xff\xff\xff\xff" + petid
               + b"\x00\x00\x64\x00\x00\x00\x00\x00")
    sign = struct.pack("<IIIH", 3, shop_id, users, len(title)) + title.encode()
    return head + pos + mid + b"\x01" + bytes(16) + sign + b"\x00nN\x00" + bytes(39)


s = ps.parse_shop(player(77, -120, -416, "Stuff", 23456, 1))
checks.append(("a shop, no pet: title, shop number, visitors, owner's place", s,
               {"title": "Stuff", "shop_id": 23456, "users": 1, "x": -120, "y": -416, "permit": 0x4E6E00}))
s = ps.parse_shop(player(78, 1500, 1188, "cheap scrolls", 23457, pet="Brown Puppy"))
checks.append(("a pet out: the owner's place, not the pet's", (s["x"], s["y"], s["shop_id"]), (1500, 1188, 23457)))
chair = player(80, 300, -200, "chair", 23458).replace(b"\x01\x01\x00\x00\x00\x01", b"\x01\x01\x01\x00\x00\x01")
checks.append(("sitting on a chair (a flag 01): the owner's place", (ps.parse_shop(chair)["x"], ps.parse_shop(chair)["y"]),
               (300, -200)))
checks.append(("no shop sign: None", ps.parse_shop(player(79, 0, 0, "x", 1)[:-43] + bytes(43)), None))
booth = player(81, 10, 20, "booth", 23459).replace(b"\x00nN\x00", b"\x25nN\x00")   # (5140005 = 0x4E6E25)
checks.append(("the store permit after the title: a booth's (Special), a balloon's (Regular), one not seen yet",
               (ps.parse_shop(booth)["permit"], ps.sign_kind(ps.parse_shop(booth)),
                ps.sign_kind({"permit": 5140000}), ps.sign_kind({"permit": 5140001})),
               (5140005, "booth", "balloon", None)))
setfield = bytearray(103)
setfield[0:2] = struct.pack("<H", 0x1A5)
struct.pack_into("<I", setfield, 36, ps.FM_MAP + 7)
checks.append(("set field: the map (Free Market room 7)", ps.map_id(bytes(setfield)), 80002007))

# room_view: only once the recording's latest set field is this room's, and settled


class FakeFeed:
    def __init__(self, map_, age, signs):
        self.map, self.room_at, self.signs, self.player_at = map_, (time.time() - age) * 1e9, signs, None

    def fresh(self):
        return True

    def poll(self):
        pass


saved_feed = ps.FEED
try:
    ps.FEED = FakeFeed(ps.FM_MAP + 7, 1.5, {77: {"title": "a"}})
    checks.append(("room_view: the room's list", ps.room_view(7, wait_s=0.1), {77: {"title": "a"}}))
    f = FakeFeed(ps.FM_MAP + 7, 1.0, {77: {"title": "a"}})
    f.player_at = time.time() * 1e9   # (a player came just now: more may follow)
    ps.FEED = f
    checks.append(("room_view: players still coming: waits, then None", ps.room_view(7, wait_s=0.1), None))
    ps.FEED = FakeFeed(ps.FM_MAP + 7, 0.5, {77: {"title": "a"}})
    checks.append(("room_view: the set field only 0.5 s old: None (players come in batches up to ~0.9 s)",
                   ps.room_view(7, wait_s=0.1), None))
    ps.FEED = FakeFeed(ps.FM_MAP + 6, 1.0, {77: {"title": "a"}})
    checks.append(("room_view: still the last room's (or the Entrance's) list: None", ps.room_view(7, wait_s=0.1), None))
    # room_has_shops: on entering, True as soon as a shop is listed, False once the list settles with none
    f = FakeFeed(ps.FM_MAP + 7, 0.1, {77: {"title": "a"}})
    f.player_at = time.time() * 1e9
    ps.FEED = f
    t = time.time()
    checks.append(("room_has_shops: a shop listed: True at once, no waiting for the list to settle",
                   (ps.room_has_shops(7, wait_s=1.0), time.time() - t < 0.2), (True, True)))
    ps.FEED = FakeFeed(ps.FM_MAP + 7, 1.5, {})
    checks.append(("room_has_shops: none, the list settled: False", ps.room_has_shops(7, wait_s=0.1), False))
    ps.FEED = FakeFeed(ps.FM_MAP + 7, 0.2, {})
    checks.append(("room_has_shops: none yet, but only 0.2 s in (more players may come): not False",
                   ps.room_has_shops(7, wait_s=0.1), None))
    ps.FEED = FakeFeed(ps.FM_MAP, 1.5, {})
    checks.append(("room_has_shops: still the Entrance's list: None (not known)", ps.room_has_shops(7, wait_s=0.1), None))
    # room_list_state: an upstairs room's jump only for a shop on its top row (owner y under TOP_ROW_Y)
    ps.FEED = FakeFeed(ps.FM_MAP + 8, 0.1, {1: {"title": "a", "y": 975}, 2: {"title": "b", "y": 1505}})
    checks.append(("room_list_state: a shop on the top row: 'top' at once", ps.room_list_state(8, ps.TOP_ROW_Y, 0.1), "top"))
    ps.FEED = FakeFeed(ps.FM_MAP + 8, 1.5, {2: {"title": "b", "y": 1505}, 3: {"title": "c", "y": 1185}})
    checks.append(("... none on the top row, the list settled: 'shops' (no jump)", ps.room_list_state(8, ps.TOP_ROW_Y, 0.1), "shops"))
    ps.FEED = FakeFeed(ps.FM_MAP + 8, 0.2, {2: {"title": "b", "y": 1505}})
    checks.append(("... none on top yet, 0.2 s in (more may come): not known", ps.room_list_state(8, ps.TOP_ROW_Y, 0.1), None))
    ps.FEED = FakeFeed(ps.FM_MAP + 8, 1.5, {})
    checks.append(("... empty, settled: 'empty'", ps.room_list_state(8, ps.TOP_ROW_Y, 0.1), "empty"))
    ps.FEED = FakeFeed(ps.FM_MAP + 3, 0.1, {2: {"title": "b", "y": 30}})
    checks.append(("... a downstairs room (no top_y): any shop, 'top' at once", ps.room_list_state(3, None, 0.1), "top"))
    # room_shops(room): the list now, for the crawl's end (a list read at the entry before the server had sent it all
    # is short: the owners it lacks show here, and the crawl isn't counted complete)
    f = FakeFeed(ps.FM_MAP + 7, 1.5, {77: {"title": "a"}})
    ps.FEED = f
    at_entry = ps.room_view(7, wait_s=0.1)
    f.signs[78] = {"title": "b"}   # (a later batch, after the list was read)
    f.player_at = time.time() * 1e9
    checks.append(("room_shops(room): the owners the list lacked when the room was entered",
                   [o for o in ps.room_shops(7) if o not in at_entry], [78]))
    checks.append(("room_shops(room): another map's list (the room was left): None", ps.room_shops(8), None))
finally:
    ps.FEED = saved_feed
saved_jumped = dict(rm.JUMPED)
rm.JUMPED.update({8: False, 9: True, 3: False})
checks.append(("_view_key: room 8 entered without its jump has its own view; 9 jumped and 3 (downstairs) as before",
               (rc._view_key(8), rc._view_key(9), rc._view_key(3)), ("8-low", "9", "3")))
rm.JUMPED.clear()
rm.JUMPED.update(saved_jumped)

# learn_view: the offset most signs agree on, saved per room
tmp = tempfile.mkdtemp()
rc.VIEWS_PATH = os.path.join(tmp, "room_views.json")
owners = {1: (100, -400), 2: (400, -400), 3: (700, -280), 4: (1000, -280), 5: (50, 900)}   # 5: off screen
OFF = (-306, -456)
pts = [(ox - OFF[0], oy - OFF[1] + d) for (ox, oy), d in zip(list(owners.values())[:4], (0, 4, -8, 4))] + [(1200, 300)]
view = {oid: {"title": f"t{oid}", "shop_id": 100 + oid, "users": 0, "x": x, "y": y} for oid, (x, y) in owners.items()}
got = rc.learn_view(7, view, pts)
checks.append(("learn_view: the offset 4 signs agree on (one stray sign, one owner off screen)", got, (-306, -458)))
checks.append(("... saved for the room", rc.view_offset(7), (-306, -458)))
checks.append(("... too few signs, at an offset no room has: not learned",
               rc.learn_view(8, view, [(x + 100, y) for x, y in pts[:2]]), None))
checks.append(("... unless they agree with another room's layout (learned from 3 or more)",
               rc.learn_view(8, {1: view[1]}, [(406, 56)]), (-306, -456)))
# ch8 FM8, 2026-11-15: booths and balloons stand at other heights over their owners (-16 and +10 px from the room's
# offset); 12 px of slack left two signs unmatched, and they were added again from the server's list and opened 3 times
fm8 = {13: (151 - 591, 1425 + 974), 15: (-565 - 591, 1515 + 974), 18: (-216 - 591, 1515 + 974)}
checks.append(("_agree: signs 16 px above and 10 px below where the server puts them: each matched to its owner",
               rc._agree({o: (x, y) for o, (x, y) in fm8.items()}, [(742, 437), (26, 527), (374, 553)], (-591 * 2, 974 * 2)),
               {(742, 437): 13, (26, 527): 15, (374, 553): 18}))
# ch40 FM8: RedTomato's sign cut off at the left edge, found at (8, 518), its coins at (-50, 528) by the server
checks.append(("_agree_inside: an edge sign's stand-in point matched to the owner whose sign starts 58 px left of it; "
               "not to one 130 px left, nor one already taken",
               (rc._agree_inside({1: (-50 - 591, 528 + 974), 2: (300, 300)}, [(8, 518)], (-591, 974), set()),
                rc._agree_inside({1: (-122 - 591, 528 + 974)}, [(8, 518)], (-591, 974), set()),
                rc._agree_inside({1: (-50 - 591, 528 + 974)}, [(8, 518)], (-591, 974), {1})),
               ({(8, 518): 1}, {}, {})))
checks.append(("_agree_inside: an edge stand-in point at x 4 for coins at -99 (103 px: 36 such signs on 2026-11-15)",
               rc._agree_inside({1: (-99 - 591, 487 + 974)}, [(4, 494)], (-591, 974), set()), {(4, 494): 1}))
checks.append(("... but 103 px right of the coins away from the edge: another sign",
               rc._agree_inside({1: (400 - 591, 487 + 974)}, [(503, 494)], (-591, 974), set()), {}))
# server_verdict: whose sign the shop that opened is, from the server's list
A, B, C = (10, 10), (200, 10), (400, 10)
ids_ = {A: 1, B: 2}
oc = {A: ("not_tried", None), B: ("not_tried", None), C: ("not_tried", None)}
lst = {1: {}, 2: {}, 3: {}}
checks.append(("server_verdict: own; another found sign's; the seller's sign unmatched and this sign unmatched: own (FM8); "
               "this sign another seller's: elsewhere; not on the list or no list: can't tell",
               (rc.server_verdict(ids_, lst, A, 1, oc), rc.server_verdict(ids_, lst, A, 2, oc),
                rc.server_verdict(ids_, lst, C, 3, oc), rc.server_verdict(ids_, lst, A, 3, oc),
                rc.server_verdict(ids_, lst, A, 9, oc), rc.server_verdict(ids_, None, A, 1, oc)),
               (("own", None), ("other", B), ("own", None), ("elsewhere", None), None, None)))
checks.append(("_agree: each sign its owner, one each", rc._agree({1: (100, -400), 2: (110, -400)}, [(406, 56)], OFF), {(406, 56): 1}))

# coin_near and packet_look on a made-up screenshot with coins at the signs' points
frame = np.full((768, 1366, 3), 60, np.uint8)
coin = rc.COINS[1]


def put_coin(f, point):
    x, y = point[0] - 10, point[1] - 7
    f[y:y + coin.shape[0], x:x + coin.shape[1]] = coin


exact = {1: (406, 56), 2: (706, 60), 3: (1006, 168)}
for p in exact.values():
    put_coin(frame, p)
checks.append(("coin_near: the coins' exact point from an expected one 2 px / 8 px off", rc.coin_near(frame, (408, 64)),
               (406, 56)))
checks.append(("... nothing there: None", rc.coin_near(frame, (600, 400)), None))
checks.append(("... a sign 16 px above where expected (a booth): found", rc.coin_near(frame, (706, 76)), (706, 60)))
top = np.full((768, 1366, 3), 60, np.uint8)
put_coin(top, (243, 15))
checks.append(("... at the top edge (ch13 FM6: the box would start above the screen): the coins at (243, 15) found from "
               "(245, 35)", rc.coin_near(top, (245, 35)), (243, 15)))

# The Holiday Store Permit's red booth (5140007, since the 2026-12-09 update; owner, 2026-12-12: "there is a red shop now
# and i don't see you circle the coin"): its coin on the red bar, cut off at the top edge, and a top-row booth that shows
# only its red brick counter (the crawls' "top row, not seen" for 11 of 233 of them on 12-12 morning)
red = np.full((768, 1366, 3), 60, np.uint8)
red_coin = rc.COINS[2]
red[300:315, 500:515] = red_coin
red[0:red_coin.shape[0] - rc.EDGE_CUT, 200:215] = red_coin[rc.EDGE_CUT:]
counter = rc.BOOTH_COUNTERS[3]
red[60:60 + counter.shape[0], 800:800 + counter.shape[1]] = counter
pts = rc.find_shops(red)
checks.append(("red booth: its coin in view and its coin cut off at the top found (point = coins' top-left + (10, 7))",
               sorted(p for p in pts if p in ((510, 307), (210, 3))), [(210, 3), (510, 307)]))
checks.append(("... a top-row red booth by its counter: its sign's point 66 px above, at the top edge (y 3)",
               [(t[1], t[4]) for t in rc.top_signs(red) if t[4] == "counter"], [((814, 3), "counter")]))
checks.append(("... and its permit is a booth's (a booth's clicks and its counter, not a balloon's)",
               ps.sign_kind({"permit": 5140007}), "booth"))

view2 = {oid: {"title": f"t{oid}", "shop_id": 100 + oid, "users": 0, "x": p[0] + OFF[0], "y": p[1] + OFF[1] + 4}
         for oid, p in exact.items()}
view2[4] = {"title": "t4", "shop_id": 104, "users": 0, "x": 50 + OFF[0], "y": -500}   # read before; off screen
rc._views_saved = None
with open(rc.VIEWS_PATH, "w") as f:
    f.write('{"7": [-306, -456, 4, "now"]}')
saved = (sr.grab, sr.is_blank, rc.time.sleep)
shots = []
sr.grab = lambda hwnd: shots.append(1) or frame
sr.is_blank = lambda f: False
rc.time.sleep = lambda s: None
try:
    look, why = rc.packet_look(None, 7, view2, {4: (None, None, "x")})
    checks.append(("packet_look: one screenshot, the coins' exact points, whose each is",
                   (why, len(shots), sorted((p, o) for p, o in look["ids"].items() if o != 4),
                    [p for p in look["shops"] if look["ids"][p] != 4]),
                   (None, 1, [((406, 56), 1), ((706, 60), 2), ((1006, 168), 3)], [(406, 56), (706, 60), (1006, 168)])))
    checks.append(("... the shop read before is listed (to be skipped), not looked for", 4 in look["ids"].values(), True))
    shots.clear()
    look, why = rc.packet_look(None, 7, {**view2, 9: {"title": "gone", "shop_id": 9, "users": 0,
                                                 "x": 300 + OFF[0], "y": 500 + OFF[1]}}, {4: (None, None, "x")})
    checks.append(("... 1 of 4 signs hidden after 3 screenshots: clicked where it stands",
                   (why, len(shots), look["ids"].get((300, 500)) if look else None), (None, 3, 9)))
    look, why = rc.packet_look(None, 7, {o: {"title": f"g{o}", "shop_id": o, "users": 0, "x": 300 + 50 * o + OFF[0],
                                             "y": 500 + OFF[1]} for o in (11, 12, 13)} | {1: view2[1]}, {})
    checks.append(("... 3 of 4 signs not where expected: the screen look, and why",
                   (look, why), (None, "3 of 4 signs not where expected ('g11', 'g12', 'g13')")))
    look, why = rc.packet_look(None, 7, {**view2, 9: {"title": "edge", "shop_id": 9, "users": 0,
                                                 "x": -300 + OFF[0], "y": 300 + OFF[1]}}, {4: (None, None, "x")})
    checks.append(("... a sign off the left edge with nothing showing: left out (the screen look couldn't click it either)",
                   (why, look is not None and 9 not in look["ids"].values()), (None, True)))
    look, why = rc.packet_look(None, 7, {**view2, 9: {"title": "top", "shop_id": 9, "users": 0,
                                                     "x": 300 + OFF[0], "y": 5 + OFF[1]}}, {4: (None, None, "x")})
    checks.append(("... a top-row sign with nothing of it showing: the screen look", (look, why),
                   (None, "'top' is at the screen's edge (top row, not seen)")))
    # a buy order's shop: only it has to be placed (order 124, 2026-11-25: another top-row shop unseen, the fast buy gave up)
    import packet_shop as ps_
    saved_rv = ps_.room_view
    ps_.room_view = lambda room: {**view2, 9: {"title": "top", "shop_id": 9, "users": 0, "x": 300 + OFF[0], "y": 5 + OFF[1]}}
    got = rc.order_click(None, 7, {"title": "t2"})
    checks.append(("order_click: another shop unseen in the top row: the order's shop still placed by the server's list",
                   got is not None and abs(got[0] - 706) < 60 and abs(got[1] - 60) < 60, True))
    checks.append(("... the unseen shop's own order: not placed (the slow way)", rc.order_click(None, 7, {"title": "top"}),
                   None))
    # two shops with the order's title ("stuff", order 1655, 2026-12-06): the order's owner account number places it
    ps_.room_view = lambda room: {**view2, 1: {**view2[1], "title": "stuff"}, 2: {**view2[2], "title": "stuff"}}
    at = lambda got, x, y: got is not None and abs(got[0] - x) < 60 and abs(got[1] - y) < 60   # noqa: E731
    checks.append(("order_click: two shops titled 'stuff': the one of the order's owner (account 2, then 1)",
                   (at(rc.order_click(None, 7, {"title": "stuff", "seller_id": 2}), 706, 60),
                    at(rc.order_click(None, 7, {"title": "stuff", "seller_id": 1}), 406, 56)), (True, True)))
    checks.append(("... its owner not in the room's list: not placed; no owner number (a screen read): by title, as before",
                   (rc.order_click(None, 7, {"title": "stuff", "seller_id": 77}), rc.order_click(None, 7, {"title": "stuff"}),
                    at(rc.order_click(None, 7, {"title": "t3"}), 1006, 168)), (None, None, True)))
    ps_.room_view = saved_rv
    # a top-row balloon (2026-11-23: only its tail shows at the top edge): its tail tip is 36 px right of its point (42
    # before the 2026-12-09 update drew the coins 6 px further right)
    tailed = frame.copy()
    tailed[0:rc.BALLOON_TAIL.shape[0], 320:320 + rc.BALLOON_TAIL.shape[1]] = rc.BALLOON_TAIL   # tip (342, 8)
    sr.grab = lambda hwnd: tailed
    top9 = {"title": "top", "shop_id": 9, "users": 0, "x": 306 + OFF[0], "y": -1 + OFF[1], "permit": 5140000}
    look, why = rc.packet_look(None, 7, {**view2, 9: top9}, {4: (None, None, "x")})
    checks.append(("packet_look: a top-row balloon found by its tail: clicked on the tail, standing for its sign",
                   (why, look["ids"].get((342, 8)) if look else None, look["tail_clicks"].get((342, 8)) if look else None,
                    look["location"].get((342, 8)) if look else None), (None, 9, (342, 1), (306, 3))))
    look, why = rc.packet_look(None, 7, {**view2, 9: dict(top9, permit=5140005)}, {4: (None, None, "x")})
    checks.append(("... the same tail for a booth's shop (Special Store Permit): not taken, the screen look",
                   (look, why), (None, "'top' is at the screen's edge (top row, not seen)")))
    sr.grab = lambda hwnd: shots.append(1) or frame
    # a sign at the right edge whose coins show (2026-11-19: 54 rooms, coins at x 1314-1349): found by its coins
    right = frame.copy()
    put_coin(right, (1340, 540))
    sr.grab = lambda hwnd: right
    look, why = rc.packet_look(None, 7, {**view2, 9: {"title": "right", "shop_id": 9, "users": 0, "x": 1340 + OFF[0],
                                                     "y": 544 + OFF[1], "permit": 5140000}}, {4: (None, None, "x")})
    checks.append(("packet_look: a sign at the right edge, its coins showing: found, clicked on its coins (board off screen)",
                   (why, look["ids"].get((1340, 540)) if look else None,
                    rc.click_spot((1340, 540), look["board_clicks"].get((1340, 540)), 1366) if look else None),
                   (None, 9, (1340, 540))))
    sr.grab = lambda hwnd: shots.append(1) or frame
    checks.append(("at_top / coins_in_view: the top row across the width; the right edge's coins",
                   (rc.at_top((300, -1), frame.shape), rc.at_top((5, -1), frame.shape), rc.at_top((300, 40), frame.shape),
                    rc.coins_in_view((1340, 540), frame.shape), rc.coins_in_view((1360, 540), frame.shape),
                    rc.in_plain_view((1340, 540), frame.shape)), (True, False, False, True, False, False)))
    warm = frame.copy()
    warm[440:460, 0:4] = (0, 200, 240)   # (a yellow roof's tip)
    # edge_click: x 1, its board's height (a balloon by its permit at its board's middle, y - 17; a booth at its roof,
    # y - 37); none when it doesn't reach in, is off the playfield, or (a frame given) is past a balloon's reach with no
    # booth's roof (warm pixels) showing. A sign cut off at the left edge: ch35 FM2 'cheap slop', click point (-90, 482),
    # its roof's corner at x 0-25; the same sign's point is (-84, 482) since the 2026-12-09 update drew the coins 6 px
    # further right (so are the others here): a balloon 92 px off the edge shows nothing and isn't clicked (8 clicks for
    # nothing each visit to FM1 on 4 channels), one at 88 is
    for point, fr, kind, want in (((-84, 482), None, None, (1, 465)), ((-84, 482), frame, None, (1, 465)),
                                  ((-200, 482), None, None, None), ((-50, 30), None, None, None),
                                  ((40, 482), None, None, None), ((-100, 484), None, None, (1, 447)),
                                  ((-100, 484), frame, None, None), ((-100, 484), warm, None, (1, 447)),
                                  ((-72, 482), frame, "balloon", (1, 465)), ((-72, 482), frame, "booth", (1, 445)),
                                  ((-94, 484), warm, "balloon", None), ((-100, 484), warm, "booth", (1, 447)),
                                  ((-92, 483), None, "balloon", None), ((-88, 486), None, "balloon", (1, 469))):
        checks.append((f"edge_click {point}, {'no frame' if fr is None else 'warm' if fr is warm else 'a frame'}, {kind}",
                       rc.edge_click(point, frame.shape, fr, kind), want))
    look, why = rc.packet_look(None, 7, {**view2, 9: {"title": "cheap slop", "shop_id": 9, "users": 0,
                                                     "x": -84 + OFF[0], "y": 482 + OFF[1]}}, {4: (None, None, "x")})
    checks.append(("packet_look: a shop cut off at the left edge is kept, clicked on the part that shows",
                   (why, look["board_clicks"].get((-84, 482)) if look else None, (-84, 482) in look["ids"] if look else None),
                   (None, (1, 465), True)))
    # not_found_on_screen: the shops the server lists that no sign found on screen is
    O = (-591, 974)
    own = {13: (742 + O[0], 453 + O[1]), 15: (-49 + O[0], 540 + O[1]), 16: (-84 + O[0], 300 + O[1]),
           17: (900 + O[0], 300 + O[1])}
    got = rc.not_found_on_screen(own, O, set(), [(742, 437), (9, 549)], frame)
    checks.append(("not_found_on_screen: not a sign found 16 px above (ch8 FM8), nor an edge sign found at its height "
                   "(FM11: (-49, 540) vs (9, 549)); a corner off the left edge and a hidden one are",
                   [(q, c, o) for q, c, o in got], [((-84, 300), (1, 283), 16), ((900, 300), (934, 278), 17)]))
    own2 = {21: (-18 + O[0], 540 + O[1]), 22: (4 + O[0], 543 + O[1]), 23: (300 + O[0], 540 + O[1])}
    checks.append(("... an edge sign found 58 px right of where the server puts it (ch8 FM17 (-18, 540) vs (40, 549), FM11 "
                   "(4, 543) vs (62, 535)): not added again; a shop 120 px from the nearest sign is",
                   [o for _, _, o in rc.not_found_on_screen(own2, O, set(), [(40, 549), (62, 535), (180, 540)], frame)],
                   [23]))
    checks.append(("... a shop already matched to a sign: not again",
                   rc.not_found_on_screen(own, O, {16, 17}, [(742, 437), (9, 549)], frame), []))
    look, why = rc.packet_look(None, 8, view2, {})
    checks.append(("... a shop read before whose message has no place: the screen look (it would drop from the offers)",
                   rc.packet_look(None, 7, {**view2, 4: dict(view2[4], x=None, y=None)}, {4: (1, 2, "x")})[1],
                   "the message for 't4' has no place in it"))
    checks.append(("... a room whose view isn't learned: the screen look", (look, why),
                   (None, "this room's view isn't learned yet")))
finally:
    sr.grab, sr.is_blank, rc.time.sleep = saved

# The signs after the 2026-12-09 game update, which draws every sign's coins 6 px further right (room_crawler's
# coin-relative constants moved by 6): a yellow booth, whose coins the coin template misses (0.65), is found once, by its
# counter, standing for its coins' point (with the old 8 px it stood 6 px left of them, didn't match its owner's place and
# was opened twice: 27 times on :6, 13:53-14:38)
import cv2  # noqa: E402

booth_frame = cv2.imread(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures",
                                      "yellow_booth_20261209.png"))   # (:6, 14:40, its top-left 130, 0)
saved_coins = list(rc.COINS)
rc.COINS[:] = saved_coins[:2]   # (without the red booth's coin: below)
try:
    checks.append(("a yellow booth: one shop, found by its counter", rc.find_shops(booth_frame), [(115, 118)]))
    checks.append(("... standing for its coins' point (77, 43), within a pixel", rc.STANDS_FOR.get((115, 118)), (77, 44)))
finally:
    rc.COINS[:] = saved_coins
# (since 2026-12-12 the red booth's coin, on its red bar, also finds the yellow booth's coins on their orange bar (0.79;
#  the others 0.65 and 0.56): still one shop, at its coins' point, its counter not counted again)
checks.append(("... with the red booth's coin: one shop, at its coins' point (77, 43)", rc.find_shops(booth_frame), [(77, 43)]))


# room_crawler.same_shop: two shops read from the game server's data are the same only by the seller's id (2026-11-17
# 13:16, ch5 FM20: "EastNoLose" and "EastNoLose17", both titled "1", were taken for one shop and EastNoLose's reading was
# dropped; 15:41, ch4 FM1: "SEXY", "SEXY1" the same). Readings without ids (the screen's) are compared as before.
def read(seller, title, seller_id=None, items=("Red Potion",)):
    return {"seller": seller, "title": title, "seller_id": seller_id, "items": [{"item_name": i} for i in items]}


checks += [
    ("same_shop: alike names, the same title and items, different ids: two shops",
     rc.same_shop(read("EastNoLose", "1", 192950384), read("EastNoLose17", "1", 197830287)), False),
    ("same_shop: SEXY and SEXY1: two shops", rc.same_shop(read("SEXY", "10% SCROLL", 1), read("SEXY1", "10% SCROLL", 2)),
     False),
    ("same_shop: the same id: one shop, whatever the name read",
     rc.same_shop(read("EastNoLose", "1", 192950384), read("EastN0Lose", "x", 192950384)), True),
    ("same_shop: no ids (the screen): a misread name with the same title is still the same shop",
     rc.same_shop(read("Iangbamsg", "trash"), read("langbamsg", "trash")), True),
]

# known_shops: the same channel, seller and shop number, a usable reading within KNOWN_HOURS
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, channel, seller_id, shop_id, source, excluded, complete, sign_x, "
           "sign_y, scanned_at)")
now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
old = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - 30 * 3600))
db.executemany("INSERT INTO scans (channel, seller_id, shop_id, source, excluded, complete, sign_x, sign_y, scanned_at) "
               "VALUES (?, ?, ?, 'server', ?, ?, 400, 50, ?)",
               [(5, 1, 101, None, 1, now), (6, 2, 102, None, 1, now), (5, 3, 999, None, 1, now),
                (5, 4, 104, None, 1, old), (5, 5, 105, 1, 1, now)])
db.execute("INSERT INTO scans (channel, seller_id, shop_id, source, complete, scanned_at) VALUES (5, 6, 106, 'server', 1, ?)",
           (now,))   # (saved without a spot)
v = {i: {"shop_id": 100 + i} for i in range(1, 7)}
checks.append(("known_shops: only seller 1 (2: other channel, 3: relisted, 4: 30 h ago, 5: its reading left out, "
               "6: read without a spot)",
               sorted(rc.known_shops(db, 5, v)), [1]))

# freshness: shops read before count as read
# and shops still full at the end (no PC can get in) are left out of the count (owner, 2026-11-16)
db.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, finished_at, shops_found, shops_logged, shops_known, finished_all)")
db.executemany("INSERT INTO crawls (id, finished_at, shops_found, shops_logged, shops_known) VALUES (?, 'x', ?, ?, ?)",
               [(1, 10, 3, 5), (2, 10, 3, 4), (3, 10, 8, None), (4, 3, 0, 2), (5, 6, 2, 2), (6, 6, 2, 1), (7, 1, 0, 0)])
db.execute("CREATE TABLE IF NOT EXISTS crawl_shops (crawl_id, x, y, outcome, scan_id)")
db.executemany("INSERT INTO crawl_shops (crawl_id, outcome) VALUES (?, ?)",
               [(4, "full"), (5, "full"), (5, "full"), (6, "full"), (6, "not_opened"), (7, "full"), (2, "not_opened")])
checks.append(("room_mover.FRESH_SQL: 3 opened + 5 read before of 10 is fresh; 3 + 4 isn't; 8 opened is; 2 read before "
               "of 3 with 1 full is; 2 + 2 of 6 with 2 full is; 2 + 1 of 6 with 1 full and 1 not opened isn't; "
               "a room whose only shop is full is",
               [r[0] for r in db.execute(f"SELECT {rm.FRESH_SQL} FROM crawls ORDER BY id")], [1, 0, 1, 1, 1, 0, 1]))
db.execute("INSERT INTO crawls (id, finished_at, shops_found, shops_logged, shops_known) VALUES (8, 'x', 6, 3, 1)")   # (2 of its 6 being set up: 3 + 1 of 4)
db.executemany("INSERT INTO crawl_shops (crawl_id, outcome) VALUES (?, ?)", [(8, "being_set_up"), (8, "being_set_up")])
checks.append(("... shops being set up (not open yet, not clicked; 2026-11-23) are left out of the count like full ones",
               db.execute(f"SELECT {rm.FRESH_SQL} FROM crawls WHERE id = 8").fetchone()[0], 1))

db.executemany("INSERT INTO crawls (id, finished_at, shops_found, shops_logged, shops_known, finished_all) VALUES "
               "(?, 'x', 0, 0, 0, ?)", [(9, 1), (10, 0), (11, None)])
checks.append(("... no shops seen: fresh when the visit finished completely (or older rows without the mark), not when it "
               "was cut short (channel 20 room 15, 2026-11-29: 0 of ~18 seen, the room 7.5 h stale and taken as read)",
               [r[0] for r in db.execute(f"SELECT {rm.FRESH_SQL} FROM crawls WHERE id >= 9 ORDER BY id")], [1, 0, 1]))

# an empty room (the server listed no shops): saved as a complete crawl that found none, the room fresh
db.execute("DROP TABLE crawls")
db.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at, finished_at, channel, room, shops_found, shops_logged, "
           "shops_failed, finished_all, server_shop_count, server_shops, shops_known)")
import store  # noqa: E402
saved_ch, sr.CHANNEL = sr.CHANNEL, 12
saved_report, store.report_room_spots = store.report_room_spots, lambda *a, **kw: None   # (never a test's room to the server)
try:
    rc.crawl_room(None, db, 9, empty=True)
finally:
    sr.CHANNEL, store.report_room_spots = saved_ch, saved_report
checks.append(("crawl_room(empty=True): one complete crawl with no shops, fresh by FRESH_SQL",
               db.execute(f"SELECT channel, room, shops_found, finished_all, server_shop_count, {rm.FRESH_SQL} "
                          "FROM crawls").fetchall(), [(12, 9, 0, 1, 0, 1)]))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

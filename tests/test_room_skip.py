"""The skip rule (owner, 2026-12-07: "if we have a skip rule by new shops, how would you construct it. we'll use the
30min ... zero new shop and zero shops period you might visit it once every N (large number) pass", then on the points
rule: "yes build this and push and merge and deploy it"; OWNER_DECISIONS 97): a room's points are its shops standing
+ 2 x its new shops of the last 30 min; 9+ comes every pass, 4-8 every 2nd, 2-3 every 4th, 0-1 every 16th (owner,
2026-12-11: "every 2nd 4th and 16th. not 12th"; every 3rd, 6th and 24th from 2026-12-09, owner:
"yes make stricter room tier"; every 2nd, 3rd and 12th before). Every
scraper's room report carries the room's shop numbers (store.report_room_spots), the server keeps each room's state
(central_server.room_seen) and hands a PC following the rule (every Wayland scraper unless its config says "skip_rooms":
false, another PC with "skip_rooms": true; OWNER_DECISIONS 98) the rooms to leave out
with its channel claim (skip_rooms), and that scraper leaves them out of the pass (room_mover.SKIP), all but the
one visited longest ago when that would be every room (owner, 2026-12-09: "fix 4 as well which is full channel
skipping"). Without the game server's list a room the screen shows empty still counts (room_crawler.skip_ids:
"skipping when packets are off for fully empty rooms"), and a channel with one busy room or none is handed out every
2nd or 3rd turn (central_server.channel_turns: "weight channel claims as well by their importance").
Temp folder, no game, no network. Run: python tests/test_room_skip.py"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_skip_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import room_mover   # noqa: E402
import store   # noqa: E402
import sync_client   # noqa: E402

checks = []
cs.DB = cs.open_db()
db = cs.ops()

# ---- the points
# (OWNER_DECISIONS 192, 2026-12-11: 5+ points every pass, 3-4 every 2nd, 1-2 every 4th, 0 every 16th)
checks.append(("5 shops: every pass; 4: every 2nd; 3 and a new one (5 points): every pass",
               (cs.skip_passes(5, 0), cs.skip_passes(4, 0), cs.skip_passes(3, 1)), (1, 2, 1)))
checks.append(("3 shops: every 2nd; 2: every 4th; an empty room with one new shop (2 points): every 4th",
               (cs.skip_passes(3, 0), cs.skip_passes(2, 0), cs.skip_passes(0, 1)), (2, 4, 4)))
checks.append(("1 shop: every 4th; none, nothing new: every 16th", (cs.skip_passes(1, 0), cs.skip_passes(0, 0)), (4, 16)))

# ---- a room's state: its shops standing, its new shops of the last 30 min
T = 1_000_000.0


def state(now):
    at, ids_at, shops, new, skipped = db.execute("SELECT at, ids_at, shops, new, skipped FROM room_skip WHERE channel = 5 "
                                                 "AND room = 7").fetchone()
    return shops, sum(n for t, n in json.loads(new or "[]") if t > now - cs.SKIP_NEW_S), skipped, ids_at == at


cs.room_seen(db, 5, 7, {1, 2, 3}, 3, now=T)
checks.append(("a room's first list: its shops stand, none is new", state(T), (3, 0, 0, True)))
cs.room_seen(db, 5, 7, {1, 2, 3, 4, 5}, 5, now=T + 300)
checks.append(("the next visit: two new shops", state(T + 300), (5, 2, 0, True)))
cs.room_seen(db, 5, 7, {2, 3, 4, 5, 6}, 5, now=T + 900)
checks.append(("... one more, a shop gone: three new in the last 30 min", state(T + 900), (5, 3, 0, True)))
checks.append(("31 min after the first two: only the last one still counts", state(T + 300 + 1860)[1], 1))
cs.room_seen(db, 5, 7, {1, 2, 3, 4, 5, 6}, 6, now=T + 4500)
checks.append(("a shop back after an hour away is not new (listed there in the 6 h before)", state(T + 4500), (6, 0, 0, True)))
cs.room_seen(db, 5, 7, {2, 3}, 2, now=T + 5000)
cs.room_seen(db, 5, 7, {2, 3}, 2, now=T + 4500 + 6 * 3600)
cs.room_seen(db, 5, 7, {1, 2, 3}, 3, now=T + 4500 + 7 * 3600)
checks.append(("... one back after 7 hours is", state(T + 4500 + 7 * 3600)[:2], (3, 1)))
cs.room_seen(db, 5, 7, None, 4, now=T + 40000)
checks.append(("a visit without the shop numbers (an older PC): the room is unknown", state(T + 40000)[3], False))

# ---- the claim: the rooms to leave out, each skipped pass counted, a visit starts the count again
cs.put_room_spots({"machine": "pc1", "rooms": [
    {"channel": 4, "room": 1, "free": 2, "shops": 10, "setup": [], "ids": list(range(100, 110))},   # 10 points: every pass
    {"channel": 4, "room": 2, "free": 9, "shops": 3, "setup": [], "ids": [201, 202, 203]},            # 3: every 2nd
    {"channel": 4, "room": 13, "setup": [], "ids": []},                                              # 0: every 16th
    {"channel": 4, "room": 6, "free": 20, "shops": 0}]})                                             # no numbers: unknown
claim = lambda skip=True, **kw: cs.claim_channel({"machine": "pc1", "candidates": [4], "scraped": None, "skip": skip, **kw})
checks.append(("a PC not told to follow the rule: no rooms left out", claim(skip=False).get("skip_rooms"), None))
r = cs.claim_channel({"machine": "pc1", "candidates": [4], "scraped": None})
checks.append(("... nor one on older code (no word of it in its claim)", r.get("skip_rooms"), None))
checks.append(("the PC told to: the 3-shop room and the empty one are left out; never the full room, the room without "
               "its shop numbers, or a room never reported", claim().get("skip_rooms"), [2, 13]))
checks.append(("the second: the 3-shop room is due (every 2nd), the empty one still out", claim().get("skip_rooms"), [13]))
checks.append(("a due room that wasn't visited stays due", claim().get("skip_rooms"), [13]))
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 4, "room": 2, "free": 9, "shops": 3, "setup": [],
                                               "ids": [201, 202, 203]}]})
checks.append(("its visit starts its count again: out of the next pass; listed by their last visit, the longest ago "
               "first", claim().get("skip_rooms"), [13, 2]))
outs = [13 in (claim().get("skip_rooms") or []) for _ in range(12)]   # (passes 5 to 16 since the empty room's visit)
checks.append(("the empty room is left out of 15 passes and due on the 16th", outs, [True] * 11 + [False]))
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 4, "room": 13, "setup": [[9, 777]], "ids": [777]}]})
checks.append(("a new shop in the empty room (1 shop + 2 x 1 new = 3 points): every 2nd pass, then due until visited",
               [13 in (claim().get("skip_rooms") or []) for _ in range(4)], [True, False, False, False]))
db.execute("UPDATE room_skip SET at = at - 3 * 3600, ids_at = ids_at - 3 * 3600 WHERE channel = 4 AND room = 2")
db.commit()
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 4, "room": 13, "setup": [], "ids": []}]})
checks.append(("a room nobody reported for 3 hours is not left out (room 2); the empty one again",
               claim().get("skip_rooms"), [13]))
cs.PATROL_MIN_PCS = 1
cs.put_room_spots({"machine": "pc2", "rooms": [{"channel": 4, "room": 2, "free": 9, "shops": 5, "setup": [[8, 301]],
                                               "ids": [201, 202, 203, 204, 301]}]})
db.execute("UPDATE setup_shops SET first_seen = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-120 seconds')")
db.commit()
r = claim(patrol=True)
checks.append(("a patrol stop has its own rooms: nothing left out, no skipped pass counted",
               (r.get("rooms"), r.get("skip_rooms")), ([2], None)))

# ---- the channels' turns: by their busy rooms (every-pass points), a quiet channel waits longer for its turn
cs.put_room_spots({"machine": "pc3", "rooms": [
    {"channel": 20, "room": 1, "setup": [], "ids": list(range(1, 11))},          # 2 busy rooms: every turn
    {"channel": 20, "room": 2, "setup": [], "ids": list(range(11, 21))},
    {"channel": 21, "room": 1, "setup": [], "ids": list(range(21, 33))},         # 1 busy room (12 shops): every 2nd
    {"channel": 21, "room": 2, "setup": [], "ids": [33, 34, 35]},
    {"channel": 22, "room": 1, "setup": [], "ids": [36, 37]},                    # none: every 3rd
    {"channel": 22, "room": 2, "free": 20, "shops": 9}]})                        # (9 on the screen: busy all the same)
turns = cs.channel_turns(db)
checks.append(("2 busy rooms: every turn; 1: every 2nd; 9 shops seen on the screen count too (channel 22's room 2)",
               [turns.get(c) for c in (20, 21, 22, 23)], [1, 2, 2, None]))
cs.put_room_spots({"machine": "pc3", "rooms": [{"channel": 22, "room": 2, "setup": [], "ids": []}]})
checks.append(("no busy room: every 3rd; a channel never reported: every turn (not in it)",
               [cs.channel_turns(db).get(c) for c in (22, 23)], [3, None]))


def line_at(**ago):
    for ch, s in ago.items():
        db.execute("INSERT OR REPLACE INTO channel_line (channel, taken_at) VALUES (?, strftime('%Y-%m-%dT%H:%M:%SZ', "
                   "'now', ?))", (int(ch[1:]), f"-{s} seconds"))
    db.commit()


pick = lambda *c: cs.claim_channel({"machine": "pc3", "candidates": list(c), "scraped": None})["channel"]
line_at(c20=100, c21=150, c22=250)
checks.append(("taken 100, 150 and 250 s ago: channel 20 (100 / 1) before 22 (250 / 3 = 83) and 21 (150 / 2 = 75)",
               pick(20, 21, 22), 20))
line_at(c20=100, c21=250, c22=250)
checks.append(("channel 21 taken 250 s ago (250 / 2 = 125): its turn", pick(20, 21, 22), 21))
checks.append(("a channel never taken comes first", pick(20, 21, 22, 23), 23))
db.execute("DELETE FROM room_skip WHERE channel IN (20, 21, 22)")
db.commit()
line_at(c20=100, c21=150, c22=250)
checks.append(("every channel every turn: the one taken longest ago, as before", pick(20, 21, 22), 22))

# ---- the scraper: the shop numbers go with its room report; a claim's left-out rooms are kept for the pass
import room_crawler   # noqa: E402
checks.append(("the shop numbers for the rule: the game server's list; without it none for a room the screen showed "
               "empty, unknown for one with shops", (room_crawler.skip_ids({7: {"shop_id": 41}, 8: {"shop_id": 42}}, []),
                                                    room_crawler.skip_ids(None, []), room_crawler.skip_ids(None, [(1, 2)])),
               ([41, 42], [], None)))
sent = []
saved = sync_client.configured, sync_client.load_config, sync_client.post
sync_client.configured = lambda: True
conf = {"machine": "pc1", "server": "http://127.0.0.1:9", "token": "t"}
sync_client.load_config = lambda: conf
sync_client.post = lambda cfg, path, data, **kw: sent.append((path, data)) or {"channel": 8, "skip_rooms": [11, 3], "line": [8, 1], "n": 9}
try:
    store.report_room_spots(5, 7, [], wait=True, setup=[], ids=[101, 102])
    store.report_room_spots(5, 7, [], wait=True, setup=[])
    checks.append(("the room report carries the shop numbers when the game server's list was read",
                   [d["rooms"][0].get("ids") for _, d in sent], [[101, 102], None]))
    del sent[:]
    import sqlite3
    import room_crawler
    import shop_reader
    local = sqlite3.connect(":memory:")
    local.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at, finished_at, channel, room, shops_found, shops_logged, "
                  "shops_failed, finished_all, server_shop_count, server_shops, shops_known)")
    calls = []
    real, store.report_room_spots = store.report_room_spots, lambda *a, **kw: calls.append((a, kw))
    was, shop_reader.CHANNEL = shop_reader.CHANNEL, 5
    try:
        room_crawler.crawl_room(None, local, 15, empty=True)
    finally:
        store.report_room_spots, shop_reader.CHANNEL = real, was
    checks.append(("a room the game server lists no shop in is reported too, with an empty list of shop numbers",
                   calls, [((5, 15, []), {"stores": [], "setup": [], "ids": []})]))
    store.report_room_spots(5, 15, [], wait=True, stores=[], setup=[], ids=[])
    cs.put_room_spots(sent[0][1])
    checks.append(("the server then knows it stands empty (room 15: no free count, still a known visit with 0 shops)",
                   cs.ops().execute("SELECT shops, ids_at = at FROM room_skip WHERE channel = 5 AND room = 15").fetchone(), (0, 1)))
    del sent[:]
    store.report_room_spots(5, 16, [], wait=True, ids=room_crawler.skip_ids(None, []))
    checks.append(("packets off, room 16 the screen showed empty (no free count, no setup list): still reported, "
                   "with no shop numbers", [d["rooms"][0].get("ids") for _, d in sent], [[]]))
    del sent[:]
    room_mover.claim_channel([1, 8])
    checks.append(('without "skip_rooms" in its config: a Wayland scraper (Linux) asks for the rule, another PC '
                   'doesn\'t', sent[0][1]["skip"], sys.platform.startswith("linux")))
    del sent[:]
    conf["skip_rooms"] = False
    room_mover.claim_channel([1, 8])
    checks.append(('"skip_rooms": false turns it off', sent[0][1]["skip"], False))
    del sent[:]
    conf["skip_rooms"] = True
    got = room_mover.claim_channel([1, 8])
    checks.append(("with it the claim asks, and keeps the channel and its rooms to leave out",
                   (got, sent[0][1]["skip"], room_mover.SKIP[0]), ((8, None), True, (8, [11, 3]))))
    checks.append(("those rooms are left out of that channel's pass, not another channel's",
                   (room_mover.left_out([1, 2, 3, 11, 12], 8), room_mover.left_out([1, 2, 3, 11, 12], 9)), ([3, 11], [])))
    checks.append(("never every room, a channel change for nothing: the one the server lists first (visited longest "
                   "ago) is kept", (room_mover.left_out([3, 11], 8), room_mover.left_out([3], 8)), ([3], [])))
    room_mover.claim_channel([8], keep_line=False)
    checks.append(("a late claim (a channel entered unclaimed) neither asks nor forgets the pass's rooms",
                   (sent[-1][1]["skip"], room_mover.SKIP[0]), (False, (8, [11, 3]))))
    sync_client.post = lambda cfg, path, data, **kw: {"channel": 1, "line": [1, 8], "n": 9}
    room_mover.claim_channel([1, 8])
    checks.append(("an answer without them: every room as usual", (room_mover.SKIP[0], room_mover.left_out([1, 2], 1)), (None, [])))
finally:
    sync_client.configured, sync_client.load_config, sync_client.post = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

"""Split channels (owner, 2026-12-09: "sure we can do that. can you assess how to do this well in terms of automatically
multiple scrapers vs when you then go back to 1 scraper"): a channel whose one pass takes longer than the fleet takes
to come round the line is handed out in two halves along the route, each to its own PC (central_server.channel_split,
claim_channel's "parts"); with few PCs nothing splits, with one never. The runner visits only its half
(room_mover.PART, my_half). Temp folder, no game, no network. Run: python tests/test_channel_split.py"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_split_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import room_mover   # noqa: E402
import sync_client   # noqa: E402

checks = []
cs.DB = cs.open_db()
db = cs.ops()
NOW = time.time()


def route(spec):
    out = []
    for p in spec.split(","):
        a, _, b = p.partition("-")
        a, b = int(a), int(b or a)
        out += list(range(a, b + 1)) if a <= b else list(range(a, b - 1, -1))
    return out


checks.append(("the server's route is the runner's", list(cs.FM_ROUTE), route(room_mover.ROUTE)))
checks.append(("the halves: the route's first 10 rooms and its last 10",
               (list(cs.PART_ROOMS[1]), list(cs.PART_ROOMS[2])),
               ([17, 18, 19, 20, 16, 15, 14, 13, 7, 8], [9, 10, 11, 12, 6, 5, 4, 3, 2, 1])))

# ---- the rooms: channels 1 and 2 busy in every room, the other 38 with a busy room 1 and the rest empty
rows = []
for ch in cs.FM_CHANNELS:
    for room in range(1, 21):
        shops = 20 if ch <= 2 or room == 1 else 0
        rows.append((ch, room, NOW - 60, NOW - 60, shops, json.dumps({}), "[]"))
db.executemany("INSERT OR REPLACE INTO room_skip (channel, room, at, ids_at, shops, seen, new, skipped) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, 0)", rows)
db.commit()
turns = cs.channel_turns(db, now=NOW)
# (a pass of channel 1 or 2: 20 rooms x 8 s = 160 s; the others every 2nd turn, ~14 s a pass: the round is
#  (2 x 166.5 + 38 x 20.8 / 2) / PCs = ~728 s / PCs, under 160 s from 5 PCs)
checks.append(("one PC: nothing split", cs.channel_split(db, 1, turns, now=NOW), set()))
checks.append(("4 PCs: the round (~182 s) is still longer than a busy channel's pass (160 s): nothing split",
               cs.channel_split(db, 4, turns, now=NOW), set()))
checks.append(("5 PCs: the two busy channels split; a channel every 2nd turn never", cs.channel_split(db, 5, turns, now=NOW),
               {1, 2}))


# ---- the claims
def line_at(**ago):
    for ch, s in ago.items():
        db.execute("INSERT OR REPLACE INTO channel_line (channel, taken_at) VALUES (?, strftime('%Y-%m-%dT%H:%M:%SZ', "
                   "'now', ?))", (int(ch[1:]), f"-{s} seconds"))
    db.commit()


def others(n):   # (n other PCs scraping channels 30.. whole)
    db.execute("DELETE FROM channel_claims")
    for i in range(n):
        db.execute("INSERT INTO channel_claims (machine, channel, claimed_at, first_at) VALUES (?, ?, "
                   "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))", (f"o{i}", 30 + i))
    db.commit()


def ask(machine, cands, parts=True, **kw):
    return cs.claim_channel({"machine": machine, "candidates": cands, "scraped": None, "parts": parts, **kw})


line_at(c1=600, c2=500, c3=400)
others(5)
a = ask("a", [1, 2, 3])
checks.append(("with 6 PCs the stalest channel comes in halves: the first half, its rooms",
               (a["channel"], a.get("part"), a.get("part_rooms")), (1, 1, [17, 18, 19, 20, 16, 15, 14, 13, 7, 8])))
b = ask("b", [1, 2, 3])
checks.append(("the next PC gets the other half of the same channel", (b["channel"], b.get("part")), (1, 2)))
c = ask("c", [1, 2, 3], parts=False)
checks.append(("a runner without halves: never a channel another PC has half of; a split one whole if nobody's in it",
               (c["channel"], c.get("part"), c.get("part_rooms")), (2, None, None)))
d = ask("d", [1, 2])
checks.append(("nothing free: both halves of 1 taken, 2 taken whole", (d["channel"], {1, 2} <= set(d["taken"])), (None, True)))
checks.append(("the claims hold their halves", sorted(db.execute("SELECT machine, channel, part FROM channel_claims "
                                                                 "WHERE machine IN ('a', 'b', 'c')").fetchall()),
               [("a", 1, 1), ("b", 1, 2), ("c", 2, None)]))

# a half scraped: that half to the back of the line; the channel's own stamp is its staler half's
db.execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-30 seconds') WHERE machine = 'a'")
db.commit()
before = db.execute("SELECT taken_at FROM channel_line WHERE channel = 1").fetchone()[0]
a2 = ask("a", [1, 3], scraped=1)
stamp_a = db.execute("SELECT taken_at FROM channel_parts WHERE channel = 1 AND part = 1").fetchone()
checks.append(("its half stamped when it was handed out", stamp_a is not None, True))
checks.append(("the channel's stamp stays its other half's (older)",
               db.execute("SELECT taken_at FROM channel_line WHERE channel = 1").fetchone()[0], before))
checks.append(("its half was just taken: channel 3 (400 s) comes first", (a2["channel"], a2.get("part")), (3, None)))
db.execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-90 seconds') WHERE machine = 'b'")
db.commit()
ask("b", [3, 4], scraped=1)
stamp_b = db.execute("SELECT taken_at FROM channel_parts WHERE channel = 1 AND part = 2").fetchone()[0]
checks.append(("both halves scraped: the channel's stamp is the staler half's (b's, handed out 90 s ago, before a's 30)",
               (db.execute("SELECT taken_at FROM channel_line WHERE channel = 1").fetchone()[0], stamp_b < stamp_a[0]),
               (stamp_b, True)))

# a whole pass of a channel clears its halves' stamps
db.execute("INSERT OR REPLACE INTO channel_parts (channel, part, taken_at) VALUES (2, 1, '2026-01-01T00:00:00Z')")
db.commit()
ask("c", [5], parts=False, scraped=2)
checks.append(("a whole pass: the halves' stamps go with it",
               db.execute("SELECT COUNT(*) FROM channel_parts WHERE channel = 2").fetchone()[0], 0))

# the skip rule on a half: only that half's rooms, only theirs counted
db.execute("UPDATE room_skip SET shops = 0 WHERE channel = 1 AND room IN (17, 3)")   # (17: half 1, 3: half 2)
db.execute("DELETE FROM channel_claims WHERE machine IN ('a', 'b', 'c', 'd')")
db.execute("DELETE FROM channel_parts")
db.commit()
line_at(c1=900)
s = ask("s", [1], skip=True)
checks.append(("half 1's pass: only its empty room left out", (s.get("part"), s.get("skip_rooms")), (1, [17])))
checks.append(("the other half's room isn't counted skipped",
               dict(db.execute("SELECT room, skipped FROM room_skip WHERE channel = 1 AND room IN (17, 3)")), {17: 1, 3: 0}))

# back to one PC: nothing split, the whole channel
db.execute("DELETE FROM channel_claims")
db.commit()
one = ask("solo", [1, 2])
checks.append(("one PC scraping: a whole channel again", (one["channel"] in (1, 2), one.get("part")), (True, None)))

# ---- the runner: asks for halves, keeps its half, visits only it
sent = []
saved = sync_client.configured, sync_client.load_config, sync_client.post
sync_client.configured = lambda: True
conf = {"machine": "pc1", "server": "http://127.0.0.1:9", "token": "t"}
sync_client.load_config = lambda: conf
answer = {"channel": 4, "part": 2, "part_rooms": [9, 10, 11, 12, 6, 5, 4, 3, 2, 1], "line": [4, 1], "n": 9}
sync_client.post = lambda cfg, path, data, **kw: sent.append((path, data)) or dict(answer)
try:
    got = room_mover.claim_channel([4, 1])
    checks.append(("the claim asks for halves and keeps its half", (got, sent[0][1]["parts"], room_mover.PART[0]),
                   ((4, None), True, (4, [9, 10, 11, 12, 6, 5, 4, 3, 2, 1]))))
    rooms = route(room_mover.ROUTE)
    checks.append(("its pass: only its half, in the route's order; another channel whole",
                   (room_mover.my_half(rooms, 4), room_mover.my_half(rooms, 5)), ([9, 10, 11, 12, 6, 5, 4, 3, 2, 1], None)))
    conf["channel_halves"] = False
    answer = {"channel": 1, "line": [1, 4], "n": 9}
    room_mover.claim_channel([1, 4])
    checks.append(('"channel_halves": false: not asked; a whole channel forgets the half',
                   (sent[-1][1]["parts"], room_mover.PART[0]), (False, None)))
finally:
    sync_client.configured, sync_client.load_config, sync_client.post = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

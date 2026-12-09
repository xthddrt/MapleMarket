"""Channels 1-4 in fixed halves (owner, 2026-12-09: "Fixed halves"): each of central_server.SPLIT_CHANNELS is two
places in the line, the route's first 10 rooms and its last 10, each handed to its own PC whatever the number of PCs
(claim_channel's "parts"); every other channel whole, one PC. The runner visits only its half (room_mover.PART,
my_half). Temp folder, no game, no network. Run: python tests/test_channel_split.py"""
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

# ---- the rooms (for the turns and the skip rule): channels 1 and 2 busy in every room, the rest busy in room 1 only
rows = []
for ch in range(1, 41):
    for room in range(1, 21):
        shops = 20 if ch <= 2 or room == 1 else 0
        rows.append((ch, room, NOW - 60, NOW - 60, shops, json.dumps({}), "[]"))
db.executemany("INSERT OR REPLACE INTO room_skip (channel, room, at, ids_at, shops, seen, new, skipped) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, 0)", rows)
db.commit()
checks.append(("channels 1-4 are the split ones", cs.SPLIT_CHANNELS, (1, 2, 3, 4)))


# ---- the claims
def line_at(**ago):
    for ch, s in ago.items():
        db.execute("INSERT OR REPLACE INTO channel_line (channel, taken_at) VALUES (?, strftime('%Y-%m-%dT%H:%M:%SZ', "
                   "'now', ?))", (int(ch[1:]), f"-{s} seconds"))
    db.commit()


def ask(machine, cands, parts=True, **kw):
    return cs.claim_channel({"machine": machine, "candidates": cands, "scraped": None, "parts": parts, **kw})


def stamp(ch):
    return db.execute("SELECT taken_at FROM channel_line WHERE channel = ?", (ch,)).fetchone()[0]


line_at(c1=600, c5=500, c6=400)
a = ask("a", [1, 5, 6])
checks.append(("one PC alone: channel 1 still comes in halves (nothing counts the PCs): the first half, its rooms",
               (a["channel"], a.get("part"), a.get("part_rooms"), a["n"]),
               (1, 1, [17, 18, 19, 20, 16, 15, 14, 13, 7, 8], 1)))
b = ask("b", [1, 5, 6])
checks.append(("the next PC gets the other half of the same channel", (b["channel"], b.get("part")), (1, 2)))
c = ask("c", [1, 5, 6], parts=False)
checks.append(("a runner without halves: not channel 1 while a PC is in a half of it; channel 5 whole",
               (c["channel"], c.get("part"), c.get("part_rooms")), (5, None, None)))
d = ask("d", [1, 5])
checks.append(("nothing free: both halves of 1 taken, 5 taken whole", (d["channel"], {1, 5} <= set(d["taken"])), (None, True)))
checks.append(("the claims hold their halves", sorted(db.execute("SELECT machine, channel, part FROM channel_claims "
                                                                 "WHERE machine IN ('a', 'b', 'c')").fetchall()),
               [("a", 1, 1), ("b", 1, 2), ("c", 5, None)]))

# a half scraped: that half to the back of the line; the channel's own stamp is its staler half's
db.execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-30 seconds') WHERE machine = 'a'")
db.commit()
before = stamp(1)
a2 = ask("a", [1, 6], scraped=1)
stamp_a = db.execute("SELECT taken_at FROM channel_parts WHERE channel = 1 AND part = 1").fetchone()
checks.append(("its half stamped when it was handed out", stamp_a is not None, True))
checks.append(("the channel's stamp stays its other half's (older)", stamp(1), before))
checks.append(("its half was just taken: channel 6 (400 s) comes first", (a2["channel"], a2.get("part")), (6, None)))
db.execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-90 seconds') WHERE machine = 'b'")
db.commit()
b2 = ask("b", [1, 7], scraped=1)
stamp_b = db.execute("SELECT taken_at FROM channel_parts WHERE channel = 1 AND part = 2").fetchone()[0]
checks.append(("both halves scraped: the channel's stamp is the staler half's (b's, handed out 90 s ago, before a's 30)",
               (stamp(1), stamp_b < stamp_a[0]), (stamp_b, True)))
checks.append(("each half by its own wait: half 2 (90 s) before half 1 (30 s), channel 7 never taken first",
               (b2["channel"], b2.get("part")), (7, None)))
e = ask("e", [1])
checks.append(("then half 2, the one that has waited longer", (e["channel"], e.get("part")), (1, 2)))

# a runner without halves gets channel 1 whole when no PC is in it; its whole pass clears the halves' stamps
db.execute("DELETE FROM channel_claims")
db.commit()
w = ask("w", [1], parts=False)
checks.append(("a runner without halves, nobody in channel 1: channel 1 whole", (w["channel"], w.get("part")), (1, None)))
ask("w", [5], parts=False, scraped=1)
checks.append(("its whole pass: the halves' stamps go with it",
               db.execute("SELECT COUNT(*) FROM channel_parts WHERE channel = 1").fetchone()[0], 0))

# the skip rule on a half: only that half's rooms, only theirs counted
db.execute("UPDATE room_skip SET shops = 0 WHERE channel = 1 AND room IN (17, 3)")   # (17: half 1, 3: half 2)
db.execute("DELETE FROM channel_claims")
db.execute("DELETE FROM channel_parts")
db.commit()
line_at(c1=900)
sk = ask("s", [1], skip=True)
checks.append(("half 1's pass: only its empty room left out", (sk.get("part"), sk.get("skip_rooms")), (1, [17])))
checks.append(("the other half's room isn't counted skipped",
               dict(db.execute("SELECT room, skipped FROM room_skip WHERE channel = 1 AND room IN (17, 3)")), {17: 1, 3: 0}))

# a PC still in half of a channel the old automatic rule split (channel 5, a22b491): nobody else gets channel 5
db.execute("DELETE FROM channel_claims")
db.execute("INSERT INTO channel_claims (machine, channel, claimed_at, first_at, part) VALUES ('old', 5, "
           "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 1)")
db.commit()
line_at(c5=999, c6=10)
x = ask("x", [5, 6])
checks.append(("channel 5 half-held from before: not handed out, whole or half", (x["channel"], x.get("part")), (6, None)))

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

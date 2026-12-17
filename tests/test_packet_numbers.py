"""A game update can renumber the messages (2026-11-18; owner: "properly account for that a patch can change mappings
this time and in future"): packet_numbers picks the numbers by the game's build; packet_shop's Feed reads each
recording by the build it names (old recordings by their time); an unknown build, or messages that don't fit, turn
packet reading off (the screen reads, the alert "packet_numbers", no false "cut connection") until a set field of known
numbers comes. Offline: a made-up exe and recordings in a temporary folder.

    python tests/test_packet_numbers.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_numbers as pn  # noqa: E402
import packet_shop as ps  # noqa: E402

checks = []
tmp = tempfile.mkdtemp()

# -- the build: MapleStory.exe's PE stamp
exe = os.path.join(tmp, "MapleStory.exe")
with open(exe, "wb") as f:
    f.write(b"MZ" + bytes(0x3A) + struct.pack("<I", 0x80) + bytes(0x80 - 0x40) + b"PE\0\0" + struct.pack("<HHI", 0x8664, 7,
                                                                                                       0x6AFD0604))
open(os.path.join(tmp, "junk.exe"), "wb").write(b"not a program")
checks += [
    ("game_build: the PE stamp", pn.game_build(exe), 0x6AFD0604),
    ("game_build: not a program, no file: None", (pn.game_build(os.path.join(tmp, "junk.exe")),
                                                  pn.game_build(os.path.join(tmp, "none.exe"))), (None, None)),
    ("for_build: 2026-11-18's build, an unknown one", (pn.for_build(0x6AFD0604)["name"], pn.for_build(0x12345678)),
     ("2026-11-18", None)),
    ("for_build: 2026-12-17's update (0x6b22f33c) moved no number: 2026-12-09's set", pn.for_build(0x6B22F33C),
     pn.for_build(0x6B18B39C)),
    ("for_time: before and after 2026-11-18 00:00 CST", (pn.for_time(1794981599 * 10**9)["name"],
                                                          pn.for_time(1794981600 * 10**9)["name"]),
     ("2026-11-15", "2026-11-18")),
    ("numbers: every set's shop header", pn.numbers("shop_header"), {0x57A, 0x578, 0x577, 0x56D}),
]

# -- the Feed on a live recording
rec = os.path.join(tmp, "proxy-20261118-130000.jsonl")
now = time.time_ns()


def write(*records):
    with open(rec, "a") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def setfield(num, room, t):
    body = bytearray(103)
    struct.pack_into("<H", body, 0, num)
    struct.pack_into("<H", body, 10, 4)                  # (channel 5)
    struct.pack_into("<I", body, 36, ps.FM_MAP + room)
    return {"kind": "message", "direction": "server_to_client", "conn": 2, "time_ns": t, "opcode": hex(num),
            "body_hex": bytes(body).hex()}


saved = (ps._setting, ps.alerts.record, ps.FEED)
alerted, logged = [], []
follow, followed = pn.follow, []
pn.follow = lambda unknown, log=print: followed.append(unknown())   # (GitHub isn't asked here: tests/test_numbers_live.py)
try:
    ps._setting = lambda key, default: tmp if key == "packet_capture_dir" else default
    ps.alerts.record = lambda kind, msg: alerted.append(kind)
    ps.FEED = None
    write({"kind": "build", "conn": 1, "time_ns": now, "build": "0x12345678", "known": False, "numbers": None},
          {"kind": "login_server", "direction": "server_to_client", "conn": 1, "time_ns": now + 1})
    got = ps.start(log=logged.append)
    checks += [
        ("an unknown build: start() reads the screen, says why, raises the alert",
         (got, "0x12345678" in " ".join(logged), list(alerted)), (None, True, ["packet_numbers"])),
        ("... and looks for the new numbers on GitHub, from fresh() on its own too (a buyer/seller between orders)",
         (followed[:1], (ps.FEED.fresh(), len(followed))), ([True], (False, 2))),
        ("... and the login with no map isn't taken for a cut connection", ps.back_at_login(), None),
        ("... nor are rooms or the login screens known", (ps.room_shops(), ps.at_login_server(), ps.map_now()),
         (None, None, None)),
    ]
    # the table updated, the proxy started again: a known build and its set field
    write({"kind": "build", "conn": 2, "time_ns": now + 10, "build": "0x6afd0604", "known": True, "numbers": "2026-11-18"},
          setfield(0x1A5, 7, now + 11))
    checks.append(("a known build's set field: packet reading back on", (ps.start(log=logged.append) is not None,
                                                                         ps.map_now(), ps.back_at_login()),
                   (True, ps.FM_MAP + 7, False)))
    write(setfield(0x1A9, 9, now + 12))   # (yesterday's number: another message today, not a set field)
    checks.append(("an old number isn't read as today's set field", ps.map_now(), ps.FM_MAP + 7))
    # the safety net: the proxy saw a known build's connection bring no set field
    write({"kind": "numbers_unknown", "conn": 3, "time_ns": now + 20, "why": "400 messages and no set field 0x1a5"})
    checks.append(("numbers_unknown: off again", (ps.start(log=logged.append), ps.map_now(), ps.channel_now()),
                   (None, None, None)))
    write(setfield(0x1A5, 3, now + 30))
    checks.append(("... until a set field of the known numbers", ps.map_now(), ps.FM_MAP + 3))
    # no build at all (the launcher's connection while it downloads the game: Mini-2 :6 and HOME-1 :5, 2026-12-03),
    # then the game's own connection with the known build: nothing unknown, no alert
    before = len(alerted)
    write({"kind": "build", "conn": 4, "time_ns": now + 40, "build": None, "known": False, "numbers": None},
          {"kind": "build", "conn": 5, "time_ns": now + 41, "build": "0x6afd0604", "known": True, "numbers": "2026-11-18"})
    got = ps.start(log=logged.append)
    checks.append(("a connection with no build (the game still downloading) isn't an unknown build: no alert",
                   (got is not None, len(alerted) - before, ps.FEED.numbers_ok()), (True, 0, True)))
finally:
    ps._setting, ps.alerts.record, ps.FEED = saved
    pn.follow = follow

# -- an old recording (no build records) is read with the numbers of its time
old = ps.Feed("/nonexistent")
old._take(setfield(0x1A9, 12, 1794900000 * 10**9))
old_today = ps.Feed("/nonexistent")
old_today._take(setfield(0x1A9, 12, 1794990000 * 10**9))
checks.append(("an old recording's 0x1a9 (2026-11-17) is a set field; on 2026-11-18 it isn't",
               (old.map, old_today.map), (ps.FM_MAP + 12, None)))

# -- the proxy's numbers on 2026-11-18's first channel connection (its server's message order, 450 of them; recorded):
# with that build's numbers it keeps the set field and isn't alarmed; with the old ones (what happened at 12:45) it
# keeps nothing it should and says so once, at UNREAD_AFTER
import packet_proxy as pp  # noqa: E402

order = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures",
                                    "channel_numbers_20261118.json")))
for name, nums in (("2026-11-18", pn.for_build(0x6AFD0604)), ("2026-11-15", pn.SETS[-1]), ("unknown build", None)):
    n = pp.Numbers(nums)
    whys = [(i, w) for i, op in enumerate(order) if (w := n.saw(op))]
    kept = sorted({hex(op) for op in order if op in n.keep})
    checks.append((f"proxy, {name} numbers: alarmed at, set field kept", ([i for i, _ in whys], "0x1a5" in kept),
                   {"2026-11-18": ([], True), "2026-11-15": ([pp.UNREAD_AFTER - 1], False),
                    "unknown build": ([], False)}[name]))
checks.append(("proxy: an unknown build keeps nothing, the client's side neither",
               (pp.Numbers(None).keep, pp.Numbers(None).client_keep), (set(), set())))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

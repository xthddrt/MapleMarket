"""Shop sell only mode's restart (owner, 2026-12-05: "without doing any mouse or keyboard or any input, i want you to
have a tracker with packet data during the selling only logic where if more than 6 slots of the 12 has been sold and no
one is in the shop for 2 min or more, you restart the shop"; then "lets set it to 4 instead of 6"): who is in our store by the game server's member messages
(a list as someone comes in: slot 0 ours, 1-3 visitors; one's slot as they leave; :8's store 2026-12-05 06:19-06:20),
and the slots sold by its list (stubbed here). Made-up messages in the 2026-11-24 build's numbers. No game.

    python tests/test_sell_only_restart.py      ends with FAILURES: n
"""
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import store_policy  # noqa: E402

T0 = 1_795_900_000 * 10**9   # (the 2026-11-24 build's time: its numbers)
S0 = T0 / 1e9                # (our store set up then)
s = lambda text: struct.pack("<H", len(text)) + text.encode()   # noqa: E731


def look(name):
    worn = bytes([5]) + struct.pack("<I", 1040002) + b"\xff"
    return (bytes(19) + worn + b"\xff" + bytes(25) + bytes(5) + struct.pack("<I", 0) + bytes(256) + bytes(4)
            + (name.encode() + bytes(13))[:13])


def members(*names):   # (action 0: the member list, 4 slots, ours first)
    names = ["Counterfeits"] + list(names) + [""] * (3 - len(names))
    return struct.pack("<HII", 0x576, 0, 4) + b"".join(
        struct.pack("<II", 7, 8) + s(n) + (b"\x01" + look(n) if n else b"\x00") for n in names)


def left(slot):   # (action 3: the one in this slot left)
    return struct.pack("<HIII", 0x576, 3, slot, 2)


msg = lambda t, body: {"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": t,  # noqa: E731
                       "opcode": hex(0x576), "body_hex": body.hex()}
f = ps.Feed(tempfile.mkdtemp())
f.poll = lambda: None
f.fresh = lambda: True
ps.FEED = f
sold = [0]
ps.store_list = lambda since: [(2040000 + i, 0 if i < sold[0] else 1, 1000) for i in range(18)]
checks = []
sec = lambda n: T0 + int(n * 1e9)   # noqa: E731

checks.append(("nobody came since it was set up: empty since then", ps.store_empty_since(S0), S0))
f._take(msg(sec(10), members("JANUSF")))
checks.append(("one came in: someone in it", ps.store_empty_since(S0), None))
f._take(msg(sec(11), members("JANUSF", "AyumiPage")))
f._take(msg(sec(14), left(1)))
checks.append(("two in, one left: someone in it", ps.store_empty_since(S0), None))
f._take(msg(sec(15), left(2)))
checks.append(("both left: empty since the last left", ps.store_empty_since(S0), S0 + 15))
checks.append(("a store set up after that: empty since it was", ps.store_empty_since(S0 + 100), S0 + 100))

sold[0] = 5
checks.append(("5 sold, nobody for 119 s: not yet", store_policy.sell_only_restart(S0, now=S0 + 15 + 119), (False, 5)))
checks.append(("5 sold, nobody for 120 s: restart", store_policy.sell_only_restart(S0, now=S0 + 15 + 120), (True, 5)))
sold[0] = 4
checks.append(("4 sold (not more than 4): no restart", store_policy.sell_only_restart(S0, now=S0 + 1000), (False, 4)))
sold[0] = 9
f._take(msg(sec(500), members("xWave")))
checks.append(("9 sold, someone in it: no restart", store_policy.sell_only_restart(S0, now=S0 + 1000), (False, 9)))
f._take(msg(sec(510), left(1)))
checks.append(("... they left 10 s ago: not yet", store_policy.sell_only_restart(S0, now=S0 + 520), (False, 9)))
checks.append(("... 2 min after: restart", store_policy.sell_only_restart(S0, now=S0 + 630), (True, 9)))
f.visitors = None
f._take(msg(sec(700), members("xWave")[:60]))
checks.append(("a member list that doesn't read: not known, no restart",
               store_policy.sell_only_restart(S0, now=S0 + 9999), (False, 9)))
f._take(msg(sec(701), left(1)))
checks.append(("... and a leaving after it: still not known", ps.store_empty_since(S0), None))
f.fresh = lambda: False
f._take(msg(sec(800), members()))
checks.append(("no fresh recording: not known, no restart", store_policy.sell_only_restart(S0, now=S0 + 9999), (False, 9)))
f.fresh = lambda: True
ps.store_list = lambda since: None
checks.append(("its list not known: no restart", store_policy.sell_only_restart(S0, now=S0 + 9999), (False, 0)))

# every buyer/seller's store relists by this rule, not only in shop sell only mode (owner, 2026-12-05: "for brahma or any
# buyer/seller ... just relist")
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "task_runner.py"), encoding="utf-8").read()
checks.append(("the runner relists any buyer/seller's store by it, not only in sell only mode",
               ("elif traders.sell_only():\n                        due, sold = store_policy.sell_only_restart" in src,
                "due, sold = store_policy.sell_only_restart(store_since)" in src), (False, True)))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

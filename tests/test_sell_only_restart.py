"""Shop sell only mode's restart (owner, 2026-12-05: "without doing any mouse or keyboard or any input, i want you to
have a tracker with packet data during the selling only logic where if more than 6 slots of the 12 has been sold and no
one is in the shop for 2 min or more, you restart the shop"; then "lets set it to 4 instead of 6"): who is in our store by the game server's member messages
(a list as someone comes in: slot 0 ours, 1-3 visitors; one's slot as they leave; :8's store 2026-12-05 06:19-06:20),
and the slots sold by its list (stubbed here). And the restart for its time (owner, 2026-12-15: "shops automatically
relist every 30min its been set up when atleast 1min has passed and nobody is inside"; OWNER_DECISIONS 230), both the moment
nobody is in it since the owner's "not wait 1min until last person there" of the same day (236).
Made-up messages in the 2026-11-24 build's numbers. No game.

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
checks.append(("5 sold, the last one just left: restart at once (owner, 2026-12-15: \"do it the moment the shop is empty\")",
               store_policy.sell_only_restart(S0, now=S0 + 15), (True, 5)))
sold[0] = 4
checks.append(("4 sold (not more than 4): no restart", store_policy.sell_only_restart(S0, now=S0 + 1000), (False, 4)))
sold[0] = 9
f._take(msg(sec(500), members("xWave")))
checks.append(("9 sold, someone in it: no restart", store_policy.sell_only_restart(S0, now=S0 + 1000), (False, 9)))
f._take(msg(sec(510), left(1)))
checks.append(("... they left: restart", store_policy.sell_only_restart(S0, now=S0 + 510), (True, 9)))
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

# the restart for its time: 30 minutes since it was opened (its opening rows' time), nobody in it (a minute of
# nobody until the owner's "do it the moment the shop is empty", the same day; OWNER_DECISIONS 236)
import json  # noqa: E402

import pricing  # noqa: E402
import store  # noqa: E402

tmp = tempfile.mkdtemp()
store_policy.STORE_LISTED = os.path.join(tmp, "store_listed.jsonl")   # (none of this checkout's own logs)
store_policy.STORE_SALES = os.path.join(tmp, "store_sales.jsonl")
store.LIST_RULE_LOG = os.path.join(tmp, "list_rule.jsonl")
store_policy.OPEN_ROWS = os.path.join(tmp, "store_open_rows.json")


def opened(t):
    json.dump({"opened_at": t, "rows": []}, open(store_policy.OPEN_ROWS, "w"))


O = S0 + 2000          # (opened then, its set-up begun 130 s before: the runner's own time for it)
since, MIN = O - 130, 60.0
opened(O)
f.visitors = None
due = lambda at, asked=0.0, since=since: store_policy.timed_relist(since, asked, now=at)[0]   # noqa: E731
checks.append(("up 29.9 min, nobody came: not yet (from its opening, not its set-up's start)", due(O + 29.9 * MIN), False))
checks.append(("up 30 min and 5 s, nobody came: relisted", store_policy.timed_relist(since, now=O + 1805), (True, 1805.0, 0)))
f._take(msg(int((O + 1790) * 1e9), members("xWave")))
checks.append(("someone in it at 30 min: not while they're in", [due(O + 1805), due(O + 45 * MIN)], [False, False]))
f._take(msg(int((O + 2400) * 1e9), left(1)))
checks.append(("they left at 40 min: relisted at once", due(O + 2400), True))
checks.append(("asked for and the store left standing (put off): again after 5 min, not at once",
               [due(O + 2520, O + 2460), due(O + 2760, O + 2460)], [False, True]))
f._take(msg(int((O + 2470) * 1e9), members("xWave")[:60]))
checks.append(("who is in it not known: no restart", due(O + 9999), False))
f.visitors = None
checks.append(("a runner started again with the store up 50 min: its opening's time kept, relisted at once with nobody in it",
               due(O + 3001, since=O + 3000), True))
f._take(msg(int((O + 2990) * 1e9), members("xWave")))
sold[0] = 5
ps.store_list = lambda since: [(2040000 + i, 0 if i < sold[0] else 1, 1000) for i in range(18)]
checks.append(("... one who came in before that start still in it: neither rule, until they leave",
               [due(O + 3001, since=O + 3000), store_policy.sell_only_restart(O + 3000, now=O + 3001)], [False, (False, 5)]))
f._take(msg(int((O + 3010) * 1e9), left(1)))
checks.append(("... they leave: relisted", [due(O + 3010, since=O + 3000), store_policy.sell_only_restart(O + 3000, now=O + 3010)],
               [True, (True, 5)]))
checks.append(("5 sold, asked for and the store left standing: again after 5 min, not at once; a new store opened since: at once",
               [store_policy.sell_only_restart(O + 3000, now=O + 3060, asked=O + 3050)[0],
                store_policy.sell_only_restart(O + 3000, now=O + 3350, asked=O + 3050)[0],
                opened(O + 3100) or store_policy.sell_only_restart(O + 3000, now=O + 3160, asked=O + 3050)[0]],
               [False, True, True]))
f.visitors = None
opened(O + 3200)
checks.append(("opened again: the 30 minutes from the new opening", [due(O + 3200 + 29 * MIN, O + 3060, O + 3070),
                                                                    due(O + 3200 + 31 * MIN, O + 3060, O + 3070)], [False, True]))
os.remove(store_policy.OPEN_ROWS)
checks.append(("its opening's time not kept: by the runner's own", [due(since + 29 * MIN), due(since + 31 * MIN)], [False, True]))
checks.append(("what stood from the opening to the earliest such restart, its closing logged to the second below, is due one cut",
               pricing.cuts_due(store.time_stood([(O + 0.999, int(O + 0.999 + store_policy.RELIST_STOOD_S))], None, {O + 0.999})), 1))

# ... or sooner, once 9 of its items have stood 30 minutes since their last cut, a buy trip in between (owner, 2026-12-15:
# "we should relist earlier at 25min mark if say 9 or more items get a cut"; OWNER_DECISIONS 237)
import time  # noqa: E402

R = float(int(time.time())) - 7200   # (the set-ups' record keeps the last days only)
W = [{"item_id": 1002000 + i, "name": "t", "kind": "equip", "price": 1000 - i, "next": 900, "timer_min": 5.0} for i in range(9)]
new = [{"item_id": 1003000 + i, "name": "n", "kind": "equip", "price": 500, "next": 450, "timer_min": 0.0} for i in range(9)]
f.visitors = None


def stands(rows, at=R, gone=(), before=()):
    """The store opened at `at` with these rows (their set-up 90 s before), the gone ones sold since."""
    with open(store_policy.STORE_LISTED, "w") as fh:
        fh.write("".join(json.dumps({"opened_at": t, "rows": []}) + "\n" for t in (at - 600, at)))
    with open(store.LIST_RULE_LOG, "w") as fh:
        fh.write("".join(json.dumps({"at": t, "rows": r}) + "\n" for t, r in ((at - 690, list(before)), (at - 90, rows))))
    opened(at)
    store_policy._SETUP_ROWS[:] = [None, []]
    ps.store_list = lambda since: [(r["item_id"], 0 if k in gone else 1, r["price"]) for k, r in enumerate(rows)]


at_min = lambda m, asked=0.0: store_policy.timed_relist(R - 130, asked, now=R + m * 60)   # noqa: E731
stands(W + new)
checks.append(("9 items 5 min into their 30 when the store opened again, 9 new: not at 25 min, 6 s later relisted",
               [at_min(25)[::2], at_min(25.1)[::2]], [(False, 0), (True, 9)]))
checks.append(("... asked for and the store left standing: after 5 min", [at_min(26, R + 1510)[0], at_min(30.3, R + 1510)[0]], [False, True]))
stands(W[:8] + new)
checks.append(("8 of them: at 30 min up", [at_min(25.1)[::2], at_min(30.1)[0]], [(False, 8), True]))
stands(W + new, gone=(3,))
checks.append(("9, one of them sold: at 30 min up", [at_min(25.1)[::2], at_min(30.1)[0]], [(False, 8), True]))
stands(W[:8] + [dict(W[8], next=W[8]["price"])] + new)
checks.append(("9, one that can't go lower (an NX piece at its floor): at 30 min up", at_min(25.1)[::2], (False, 8)))
stands([dict(r, kind="scroll") for r in W] + new)
with open(store_policy.STORE_SALES, "w") as fh:
    from datetime import datetime
    fh.write(json.dumps({"item_id": W[0]["item_id"], "units": 1, "at": datetime.fromtimestamp(R + 600).astimezone().isoformat()}) + "\n")
checks.append(("9 stacks, some of one sold since (its clock starts again): 8", at_min(25.1)[::2], (False, 8)))
stands(W[:5] + new, before=W[5:])
checks.append(("the set-up of the store before, 10 minutes earlier: its rows not counted", at_min(25.1)[::2], (False, 5)))
stands([{k: v for k, v in r.items() if k not in ("timer_min", "next")} for r in W + new])
checks.append(("set up by an older runner (no timers kept): at 30 min up", [at_min(25.1)[::2], at_min(30.1)[0]], [(False, 0), True]))
stands(W + new)
f.visitors = (int((R + 1000) * 1e9), 1)   # (as _take keeps it; a message of today has a newer build's numbers)
checks.append(("9 due, someone in it: not while they're in", at_min(25.1)[0], False))
f.visitors = (int((R + 1520) * 1e9), 0)
checks.append(("... they leave: relisted", at_min(25.4)[0], True))
checks.append(("pricing.cut_clock: the cuts and the timer left at a set-up: 5 min in; 35 min takes the cut, from 0; 10 min after it",
               [(n, round(m, 6)) for n, m in map(pricing.cut_clock, ([5 / 60], [0, 35 / 60], [0, 0.5, 0.5 + 10 / 60], []))],
               [(0, 5.0), (1, 0.0), (1, 10.0), (0, 0.0)]))

# a crowd: 3 in it, nobody buying, coming or going for 5 min: closed, set up in another room (owner, 2026-12-18: "if 3 people
# are in the store and they stay in the store and don't buy anything for 5min or longer ... you close the store and go
# somewhere else to open a store")
os.remove(store_policy.OPEN_ROWS)
C = S0 + 90000
f.item_list = None
f._take(msg(int(C * 1e9), members("a", "b")))
checks.append(("2 in it for an hour: no crowd", store_policy.crowded(C - 10, now=C + 3600), 0))
f._take(msg(int((C + 10) * 1e9), members("a", "b", "c")))
checks.append(("3 in it 4.9 min / 5 min, nothing sold", [store_policy.crowded(C - 10, now=C + 304), store_policy.crowded(C - 10, now=C + 310)],
               [0, 300.0]))
f.item_list = (int((C + 100) * 1e9), b"")
checks.append(("... a sale at 1.5 min: 5 min from it", [store_policy.crowded(C - 10, now=C + 310), store_policy.crowded(C - 10, now=C + 400)],
               [0, 300.0]))
f._take(msg(int((C + 200) * 1e9), left(2)))
checks.append(("one left: no crowd", store_policy.crowded(C - 10, now=C + 9999), 0))
f._take(msg(int((C + 210) * 1e9), members("a", "c", "d")))
checks.append(("another came in: 5 min from then", [store_policy.crowded(C - 10, now=C + 500), store_policy.crowded(C - 10, now=C + 510)],
               [0, 300.0]))
f.fresh = lambda: False
checks.append(("no fresh recording: not known, no crowd", store_policy.crowded(C - 10, now=C + 9999), 0))
f.fresh = lambda: True
store.STORE_LOCATION = os.path.join(tmp, "store_location.json")
json.dump({"channel": 38, "room": 4}, open(store.STORE_LOCATION, "w"))
store.crowd_out(lambda *a: None)
checks.append(("its room kept out of the store searches", (38, 4) in store.skip_places(), True))
store.CROWD_OUT[(38, 4)] -= store.CROWD_OUT_S
checks.append(("... for 30 min", (38, 4) in store.skip_places(), False))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

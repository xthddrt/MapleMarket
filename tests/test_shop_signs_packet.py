"""Shop signs set up, opened or gone while we're in a room (S shop_in_field), and our own store's sign, from the
recording (owner, 2026-11-26: "everything that can be packeted be done as a primary"). Offline.

    python tests/test_shop_signs_packet.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import store_policy  # noqa: E402

checks = []
folder = tempfile.mkdtemp()
path = os.path.join(folder, "proxy-20261126-070000.jsonl")
t = time.time_ns()
N = ps.packet_numbers.for_time(t)["server"]


def add(op, body, at):
    with open(path, "a") as f:
        f.write(json.dumps({"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": at,
                            "opcode": hex(op), "body_hex": body.hex()}) + "\n")


def s(text):
    return struct.pack("<H", len(text)) + text.encode()


def sign(char, kind, state, title="shop"):
    body = struct.pack("<HIIII", N["shop_in_field"], char, kind, 0x5231 if kind else 0, state if kind else 0)
    return body + (s(title) + struct.pack("<I", 5140000) if kind else bytes(6))


def player(account, title):
    """A shop owner entering: account at 2, character id account + 1000 at 6 (test_packet_shop's layout)."""
    body = struct.pack("<HII", N["user_enter_field"], account, account + 1000) + bytes(56)
    return body + struct.pack("<III", 3, 0x5231, 2) + s(title) + b" " + b"nN\x00" + bytes(39)


me = struct.pack("<H", N["set_field"]) + bytes(156) + struct.pack("<III", 777, 777, 80) + b"Me".ljust(13, b"\0")
me += bytes(1100 - len(me))
checks.append(("our character from its data: id and name", ps.own_character(me), (777, "Me")))
checks.append(("a room's short set field: none", ps.own_character(me[:103]), None))

add(N["set_field"], me, t)
add(N["user_enter_field"], player(5, "cheap"), t + 1)
ps.FEED = ps.Feed(folder)
checks.append(("in the room, no sign of ours yet: not known", ps.own_store_sign(), None))
add(N["shop_in_field"], sign(1005, 3, 1), t + 2)
ps.FEED.poll()
checks.append(("another shop set up again (being set up)", ps.FEED.signs[5]["users"], 1))
add(N["shop_in_field"], sign(1005, 0, 0), t + 3)
ps.FEED.poll()
checks.append(("another shop gone from the room", 5 in ps.FEED.signs, False))
add(N["shop_in_field"], sign(777, 3, 1, "mine"), t + 4)
checks.append(("our store set up", ps.own_store_sign(), "set up"))
add(N["shop_in_field"], sign(777, 3, 2, "mine"), t + 5)
checks.append(("our store opened", ps.own_store_sign(), "opened"))
checks.append(("our store standing: not gone", store_policy.store_gone(time.time() - 60, None), False))
add(N["shop_in_field"], sign(777, 0, 0), t + 6)
checks.append(("our store's sign gone: gone", (ps.own_store_sign(), store_policy.store_gone(time.time() - 60, None)),
               ("gone", True)))
add(N["shop_in_field"], struct.pack("<HIIII", N["shop_in_field"], 777, 9, 0, 0) + bytes(6), t + 7)
checks.append(("a message of another layout: ignored", ps.own_store_sign(), "gone"))
add(N["set_field"], me, t + 8)
checks.append(("a new map: no store, not known again", ps.own_store_sign(), None))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)

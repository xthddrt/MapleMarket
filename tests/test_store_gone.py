"""The lone buyer knows when its store is gone (store_policy.store_gone; owner, 2026-11-25: "when you are sold out the
store automatically exits ... so you don't think your in store when you actually arent"): by the server's list of our
store, sent whole at every sale (:8's own of that morning: one scroll at 15,999, listed 09:11:13, sold 09:38:48), and by
the screen only without a fresh recording.
Run: python tests/test_store_gone.py"""
import json
import os
import struct
import sys
import tempfile
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402
import store_policy  # noqa: E402

looks = []
sys.modules["store_watch"] = types.SimpleNamespace(still_own_store=lambda hwnd, a: looks.append(hwnd) or STANDS[0])
STANDS = [True]
# (the server's list of our store, as recorded: 1 row, `left` bundles of 1 x item 2043101 at 15,999)
store_list = lambda left: (bytes.fromhex("780500000000010002000100") + struct.pack("<I", left) + bytes.fromhex(   # noqa: E731
    "010000007f3e0000000000000102dd2c1f0000008005bb46e61702ffffffff0101") + bytes(21))

checks = []
ps.FEED = None
checks.append(("no recording, the store's window on screen: it stands", store_policy.store_gone(0.0, 7), False))
STANDS[0] = False
checks.append(("no recording, no store window: gone", store_policy.store_gone(0.0, 7), True))
checks.append(("... both asked of the screen", looks, [7, 7]))

folder = tempfile.mkdtemp()
path = os.path.join(folder, "proxy-test.jsonl")
NUM = packet_numbers.for_time(time.time_ns())


def write(body, t=None):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": t or time.time_ns(),
                             "opcode": hex(NUM["server"]["shop_item_list"]), "body_hex": body.hex()}) + "\n")


write(store_list(0), t=time.time_ns() - 3600 * 10 ** 9)   # (an older store's sold-out list: before this one was set up)
ps.FEED = ps.Feed(folder)
since = time.time() - 60
checks.append(("a recording, no list since the store was set up: nothing sold, it stands",
               store_policy.store_gone(since, 7), False))
write(store_list(1))
checks.append(("the row listed, 1 left: it stands", (ps.store_list(since), store_policy.store_gone(since, 7)),
               ([(2043101, 1, 15999)], False)))
write(store_list(0))
checks.append(("the row sold, nothing left in the store: the game closed it",
               (ps.store_list(since), store_policy.store_gone(since, 7)), ([(2043101, 0, 15999)], True)))
checks.append(("... the screen never asked while the recording tells", looks, [7, 7]))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

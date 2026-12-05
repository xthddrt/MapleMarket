"""The store permit used when two are held (owner, 2026-12-05: "i have bought a pink shop permit which allows for 18
items ... start listing items with that one instead of the 12 items one"): Counterfeits' Cash tab by the game server's
data, a Regular one (5140006) in slot 1 and the Pink (5140002) in slot 3: the Pink's slot (2, from 0) is used.

    python tests/test_permit_pick.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop  # noqa: E402
import store  # noqa: E402

checks = []


def pick(cash):
    packet_shop.inventory_now = lambda: {"cash": cash}
    return store.server_permit_slot()


checks.append(("Regular in slot 1, a pet item, the Pink in slot 3: the Pink's",
               pick({1: [5140006, 1], 2: [5000034, 1], 3: [5140002, 1]}), 2))
checks.append(("the Pink first: the Pink's", pick({1: [5140002, 1], 3: [5140006, 1]}), 0))
checks.append(("a Regular one only: it", pick({2: [5000034, 1], 4: [5140000, 1]}), 3))
checks.append(("no permit: None", pick({2: [5000034, 1]}), None))
checks.append(("past the tab's first page: None (the screen then)", pick({1: [5140006, 1], 31: [5140002, 1]}), None))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

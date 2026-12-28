"""The store permit used when two are held (store.server_permit_slot): the Pink (5140002, 18 items) before a Regular one
(5140006, 12 items), whichever comes first in the Cash tab (owner, 2026-12-05). Slots count from 1 in the game server's
data, from 0 in the answer.

    python tests/test_permit_pick.py      ends with FAILURES: n
"""
import os
import sys
from conclude import conclude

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

conclude(checks)

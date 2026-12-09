"""The store's list checked on the screen (store.verify_listings without the game server's list: the packet path off, as
for an unknown build after a patch): a set of throwing stars or bullets is listed one a set, but its row in the store
window shows the stars in it. 2026-12-09 13:28, Brahma after the patch: 'Steely Throwing Knives' x1000, 'Wooden Top'
x800 and 'Mokbi Throwing Stars' x700 for the three sets listed, each read as "not planned", and the store was left
unopened. Now a set matches on its name and price; everything else still on its count.

    python tests/test_store_star_sets.py      ends with FAILURES: n
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import store  # noqa: E402

PLAN = [{"name": "Steely Throwing Knives", "item_id": 2070007, "price": 17_699_999, "count": 1},
        {"name": "Wooden Top", "item_id": 2070001, "price": 250_999, "count": 1},
        {"name": "Mokbi Throwing Stars", "item_id": 2070003, "price": 218_999, "count": 1},
        {"name": "Earring LUK Scroll: Lesser", "item_id": 2040303, "price": 38_199, "count": 4}]
SHOWN = [{"item_name": "Steely Throwing Knives", "price": 17_699_999, "quantity": 1000},
         {"item_name": "Wooden Top", "price": 250_999, "quantity": 800},
         {"item_name": "Mokbi Throwing Stars", "price": 218_999, "quantity": 700},
         {"item_name": "Earring LUK Scroll: Lesser", "price": 38_199, "quantity": 4}]


def check(rows):
    store.store_all_rows = lambda hwnd: (rows, (0, 0))
    return store.verify_listings(None, PLAN)


checks = [
    ("Brahma's store after the patch: the three sets show their stars, all as planned", check(SHOWN), (True, [])),
    ("a set at another price: not ok", check([dict(SHOWN[0], price=1)] + SHOWN[1:])[0], False),
    ("a scroll at another count: not ok, as before", check(SHOWN[:3] + [dict(SHOWN[3], quantity=3)])[0], False),
    ("a set not planned (another set): not ok", check(SHOWN + [{"item_name": "Ilbi Throwing-Stars", "price": 5_000_000,
                                                                "quantity": 500}])[0], False),
    ("_a_set: stars and bullets only", [store._a_set(i) for i in (2070007, 2330000, 2040303, 1302000, None)],
     [True, True, False, False, False]),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

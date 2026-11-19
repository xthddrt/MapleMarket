"""sales.same_slots' "copy" rule: one serial and one item is the same copy; one serial on another item is not (a new
character's starter set shares one serial: 8 of 13,152 recorded shop lists, 2026-11-18). Offline.

    python tests/test_sales_serial.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sales  # noqa: E402


def row(id_, item_id, name, price, serial, quantity=1, position=0):
    return {"id": id_, "item_id": item_id, "item_name": name, "name_checked": 1, "price": price, "bundle_size": 1,
            "listed_quantity": 1, "serial": serial, "quantity": quantity, "sold": 0, "position": position}


prev = [row(1, 1040002, "White Undershirt", 100, "aa", position=0), row(2, 1060002, "Blue Jean Shorts", 100, "aa", position=1)]
# the shorts sold; the shirt is still there, now at the first place
now = [row(3, 1040002, "White Undershirt", 100, "aa", position=0)]
got = {c: p["id"] for c, p in sales.same_slots(prev, now).items()}
checks = [("the shirt is the shirt (same serial, same item)", got, {3: 1})]
now = [row(4, 1060002, "Blue Jean Shorts", 100, "aa", position=0)]
got = {c: p["id"] for c, p in sales.same_slots(prev[:1], now).items()}
checks.append(("the shorts are not the shirt, whatever their shared serial", got, {}))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

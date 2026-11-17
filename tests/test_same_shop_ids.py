"""room_crawler.same_shop: two shops read from the game server's data are the same only by the seller's id (2026-11-17
13:16, ch5 FM20: "EastNoLose" and "EastNoLose17", both titled "1", were taken for one shop and EastNoLose's reading was
dropped; 15:41, ch4 FM1: "SEXY", "SEXY1" the same). Readings without ids (the screen's) are compared as before.

    python tests/test_same_shop_ids.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc  # noqa: E402


def shop(seller, title, seller_id=None, items=("Red Potion",)):
    return {"seller": seller, "title": title, "seller_id": seller_id, "items": [{"item_name": i} for i in items]}


checks = [
    ("alike names, the same title and items, different ids: two shops",
     rc.same_shop(shop("EastNoLose", "1", 192950384), shop("EastNoLose17", "1", 197830287)), False),
    ("SEXY and SEXY1: two shops", rc.same_shop(shop("SEXY", "10% SCROLL", 1), shop("SEXY1", "10% SCROLL", 2)), False),
    ("the same id: one shop, whatever the name read",
     rc.same_shop(shop("EastNoLose", "1", 192950384), shop("EastN0Lose", "x", 192950384)), True),
    ("no ids (the screen): a misread name with the same title is still the same shop",
     rc.same_shop(shop("Iangbamsg", "trash"), shop("langbamsg", "trash")), True),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

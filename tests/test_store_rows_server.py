"""store.rows_from_server (owner, 2026-12-05: "really glitchy mouse movement" as a half-filled store window was scrolled
through after a restart): a store window being filled gets its listings from the game server's last list of our store,
not by scrolling; the list of the store before (a sold-out row) or none: None, the screen reads it. No game.

    python tests/test_store_rows_server.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop  # noqa: E402
import store  # noqa: E402

lists = {}
packet_shop.store_list = lambda since: lists.get("now")
packet_shop.item_name = lambda iid: {2040804: "Gloves Attack Scroll: Intermediate", 1002020: "Gothic Headband"}.get(iid)

checks = []
lists["now"] = [(2040804, 3, 361_999), (1002020, 1, 69_699)]
checks.append(("a store being filled: its rows from the server's list", store.rows_from_server(),
               [{"item_name": "Gloves Attack Scroll: Intermediate", "item_id": 2040804, "price": 361_999, "quantity": 3},
                {"item_name": "Gothic Headband", "item_id": 1002020, "price": 69_699, "quantity": 1}]))
lists["now"] = [(2040804, 0, 361_999), (1002020, 1, 69_699)]
checks.append(("a sold-out row: the store before, not this one: None (the screen reads it)", store.rows_from_server(), None))
lists["now"] = None
checks.append(("no list recorded: None", store.rows_from_server(), None))
lists["now"] = [(4000000, 2, 10)]
checks.append(("an item without a known name: its id as the name", store.rows_from_server()[0]["item_name"], "4000000"))

lists["now"] = [(2040804, 3, 361_999), (1002020, 1, 69_699)]
checks.append(("the window's first rows the same prices: the server's rows",
               len(store.rows_from_server([{"price": 361_999}, {"price": 69_699}]) or []), 2))
checks.append(("the window empty (its items back in the inventory): None, the list was the closed setup's",
               store.rows_from_server([]), None))
checks.append(("the window's rows other prices: None", store.rows_from_server([{"price": 5}]), None))

# a store that takes no more (the game's "Not available in the current state."): the rest left, none retried
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "store_open_live.py"),
           encoding="utf-8").read()
checks.append(("the listing loop stops at the game's 'takes no more', before any retry",
               ("elif store.FULL_SAID in why:" in src and src.index("elif store.FULL_SAID in why:")
                < src.index("elif tries[e[\"name\"]] <= LISTING_RETRIES:"), store.FULL_SAID), (True, "Not available in the current state")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

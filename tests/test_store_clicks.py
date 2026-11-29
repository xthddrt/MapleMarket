"""Every store set-up click's range (its point ± its jitter) stays inside its button, as measured on :8's screen on
2026-11-28 (owner: "randomize a little the points they click ... but still stay within the buttons"). No game."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402

M = 2   # px kept inside every edge


def inside(point, jitter, box):
    (x, y), (jx, jy), (x0, y0, x1, y1) = point, jitter, box
    return x0 + M <= x - jx and x + jx <= x1 - M and y0 + M <= y - jy and y + jy <= y1 - M


checks = [
    ("TO SELL OK", inside(store.TO_SELL_OK, store.TO_SELL_BTN_JITTER, (127, 116, 169, 129))),
    ("TO SELL CANCEL", inside(store.TO_SELL_CANCEL, store.TO_SELL_BTN_JITTER, (177, 116, 219, 128))),
    ("the count field, right of its digits", inside((store.TO_SELL_COUNT[0] + store.FIELD_CLICK_DX, store.TO_SELL_COUNT[1]),
                                                    store.FIELD_JITTER, (store.TO_SELL_COUNT[0] + 22, 27, 219, 41))),
    ("the price field, right of its digits", inside((store.TO_SELL_PRICE[0] + store.FIELD_CLICK_DX, store.TO_SELL_PRICE[1]),
                                                    store.FIELD_JITTER, (store.TO_SELL_PRICE[0] + 22, 47, 219, 61))),
    ("OPEN STORE", inside(store.OPEN_STORE_BTN, store.STORE_BTN_JITTER, (4, 32, 79, 45))),
    ("CLOSE STORE", inside(store.CLOSE_STORE_BTN, store.STORE_BTN_JITTER, (4, 52, 79, 65))),
    ("an item dropped into the store's list", inside(store.STORE_LIST_POINT, store.STORE_LIST_JITTER, (-138, 92, 65, 332))),
    ("... always left of where the TO SELL box opens (x +10): its release never on the box (SELL IN A BUNDLE)",
     store.STORE_LIST_POINT[0] + store.STORE_LIST_JITTER[0] <= 10 - 8),
    ("... always under the TO SELL box's title (the hand, 30 px tall down from its point, never on it)",
     store.STORE_LIST_POINT[1] - store.STORE_LIST_JITTER[1] > store.TO_SELL_TITLE_Y[1] + 5),
    # (a game box's OK, pressed once lit: its lit check reads 3..20 px left of the point, inside the button too)
    ("the open box's OK", inside(store.CONFIRM_OK, store.DIALOG_OK_JITTER, (132 + 18, 62, 174, 75))),
    ("the close box's OK", inside(store.CLOSE_OK, store.DIALOG_OK_JITTER, (137 + 18, 69, 179, 82))),
    ("the close box's CANCEL", inside(store.CLOSE_CANCEL, store.TO_SELL_BTN_JITTER, (186, 69, 228, 82))),
] + [(f"the {tab} tab", inside(p, store.TAB_JITTER, (p[0] - 16, 20, p[0] + 16, 39))) for tab, p in store.TABS.items()]
# (shop_reader.click's third argument is double: a jitter pair passed as *PAIR made every such click a double-click
#  with the x range as its y, 2026-11-28 00:32-05:30: the item dropped as far as 110 px sideways, off the list)
import inspect, re  # noqa: E401,E402
src = inspect.getsource(store)
starred = re.findall(r"sr\.click\([^\n]*\*[A-Z_]+\)", src)
checks.append(("no click gets its jitter as *PAIR (it would be its double)", not starred))
# (the pick-up click on the icon's middle, never the slot's edge: owner, 2026-11-28, +-7 missed 3 of 17 and each miss's
#  next click took a listed item back out)
checks.append(("the pick-up click within 3 px of the slot's middle", 0 < store.PICK_JITTER <= 3))
# store.taken_out: by the game server's list of our store, what a failed listing's clicks took back out
import packet_shop  # noqa: E402
added = [{"item_id": 1472007, "count": 1, "price": 211_999, "name": "Meba"},
         {"item_id": 1007147, "count": 1, "price": 97_799, "name": "Orange Cat Beanie"},
         {"item_id": 2040302, "count": 2, "price": 18_699, "name": "Two scrolls"}]
packet_shop.store_list = lambda since: [(1007147, 1, 97_799), (2040302, 2, 18_699)]
checks.append(("taken_out: Meba gone from the server's list", [e["name"] for e in store.taken_out(added, 0)] == ["Meba"]))
packet_shop.store_list = lambda since: [(1472007, 1, 211_999), (1007147, 1, 97_799), (2040302, 2, 18_699)]
checks.append(("... all there: none", store.taken_out(added, 0) == []))
packet_shop.store_list = lambda since: None
checks.append(("... no server list: not known (None)", store.taken_out(added, 0) is None))
bad = 0
for name, ok in checks:
    bad += not ok
    print("ok  " if ok else "FAIL", name)
print("FAILURES:", bad)

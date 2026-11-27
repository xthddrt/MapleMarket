"""The pre-shop's look for a store spot in each room it enters (OWNER_DECISIONS 43, owner 2026-10-18: "any shop space you
see while you enter a new room, you go for the shop spot instead of scraping"): money_swap.space_check, called by the
room crawl right after its look at the room. No game: the store opening, the walk back and the server are stand-ins.
Prints each check and ends with "FAILURES: n"."""
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import money_swap as ms  # noqa: E402
import room_crawler  # noqa: E402
import room_mover  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks, posted, calls = [], [], []
ms._post = lambda path, body, retry=True: posted.append((path, body)) or {}
ms._alert = lambda msg, kind="": None
ms._cfg = lambda: {"account": "Brahma"}
sr.CHANNEL = 7
FREE = [[]]
store.look_for_space = lambda hwnd, room, db, log=print, look=None, door_only=False: (calls.append(("look", room, look)) or FREE[0],
                                                                     None, [])
OPENED = [False]
WINDOW = [None]


def fake_run(path, run_name=None):
    calls.append(("open", store.ROOM_ONLY, store.MIN_LISTINGS))
    if OPENED[0] is None:
        raise SystemExit("STOPPED: no store window (see above)")
    return {"opened": OPENED[0]}


runpy.run_path = fake_run
store.store_all_rows = lambda hwnd: ([], WINDOW[0])
room_mover.back_to_room_entrance = lambda hwnd, room, log=print, keep_minimap=False: calls.append(("back", room)) or True
sr.press_key = lambda key: calls.append(("key", key))
ms.time.sleep = lambda s: None
LOOK = {"frame": None, "shops": [], "location": {}}
quiet = lambda *a: None


def run(room=3):
    calls.clear(), posted.clear()
    try:
        return ms.space_check(None, None, room, LOOK, quiet)
    except ms.ShopTime:
        return "ShopTime"
    except room_crawler.SpaceTried:
        return "SpaceTried"
    except ms.Stop:
        return "Stop"


checks.append(("no free spot in the look: nothing (the room is crawled as usual), the crawl's own look used",
               (run(), list(calls)), (None, [("look", 3, LOOK)])))
FREE[0] = [(600, 300)]
OPENED[0] = True
got = run()
checks.append(("a free spot: our store opened there (that room only, any number of listings), the shop added: ShopTime",
               (got, calls[1], [(p, b.get("account"), b.get("op")) for p, b in list(posted)]),
               ("ShopTime", ("open", (3, LOOK), None), [("/api/money/shop", "Brahma", "add")])))
checks.append(("... the room-only mode is cleared after", (store.ROOM_ONLY, store.MIN_LISTINGS), (None, None)))
OPENED[0] = None
got = run(3)
checks.append(("its spots all refused: back to the room's entrance, the room crawled from a fresh look (SpaceTried); "
               "no shop added", (got, calls[-1], list(posted)), ("SpaceTried", ("back", 3), [])))
got = run(9)
checks.append(("... in a jump room (9): the arrival jump again after walking back", (got, calls[-2:]),
               ("SpaceTried", [("back", 9), ("key", "shift")])))
WINDOW[0] = (100, 100)
checks.append(("a store window up but not opened: stopped for the owner (as the usual opening)", run(), "Stop"))
WINDOW[0] = None

# the crawl calls it right after its look, before any shop (room_crawler.SPACE_CHECK), and never for a buy order's crawl
src = open(room_crawler.__file__, encoding="utf-8").read()
body = src[src.index("def _crawl_room("):]
at_look = body.index('print(f"Found {len(shops)} shops in Free Market')
checks.append(("the crawl's hook comes right after its look and only without buy-order targets",
               ("if SPACE_CHECK is not None and targets is None:" in body[at_look:at_look + 400],
                body.index("SPACE_CHECK(hwnd, db, room, look)") < body.index("for i, (x, y) in enumerate(shops, 1)")),
               (True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

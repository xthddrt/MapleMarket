"""A buy order while the store is being filled waits 2-3 s at most (owner, 2026-11-26; one had waited 11 s):
store.add_listing asks store.STOP_SEARCH before it touches the item, once the TO SELL box is up and before OK, and stops
with nothing listed and no box left (the box cancelled). And the client's own put-in-store message in place of reading the
box back (PUT_CHECK). Input stubbed, no game. Ends with "FAILURES: n"."""
import os
import sys
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import store  # noqa: E402
import packet_shop  # noqa: E402

E = {"tab": "use", "slot": 3, "item_id": 2040001, "kind": "scroll", "count": 1, "price": 28_999, "name": "Some Scroll"}
BOX, ANCHOR = (400, 300), (100, 100)
clicks, asked, reads = [], [0], []


def on(point, button):
    """Whether a click at point is on this button of the TO SELL box."""
    return abs(point[0] - BOX[0] - button[0]) <= store.TO_SELL_BTN_JITTER[0] and abs(point[1] - BOX[1] - button[1]) <= 3


def run(stop_on, count=None, put=None):
    """add_listing with STOP_SEARCH answering True from its stop_on-th question on (None: never)."""
    clicks.clear()
    reads.clear()
    asked[0] = 0
    units = [count or 1]

    def stop():
        asked[0] += 1
        return stop_on is not None and asked[0] >= stop_on
    store.STOP_SEARCH = stop
    store.LAST_TAB[0] = "use"
    store.ensure_open = lambda h: ANCHOR
    store._server_units = lambda tab, slot, iid: units[0]
    store.wait_for = lambda h, tpls, timeout=None: (0, BOX)
    store.set_field = lambda h, x, y, value, width=12: None
    store.field_digits = lambda f, a, dy, expected=None: (reads.append(dy), str(expected))[1]
    packet_shop.client_recorded = lambda: put is not None   # (put: the client's put-in-store message the recording has)
    packet_shop.put_since = lambda since, wait_s=0.0: put
    store.slot_xy = lambda a, i: (200, 200)
    store.time.sleep = lambda s: None
    sr.grab = lambda h: None
    sr.find_anchor = lambda f: ANCHOR
    sr.client_rect = lambda h: (0, 0, 1366, 768)
    sr.move_mouse = lambda x, y: None

    def click(h, x, y, **k):
        clicks.append((x, y))
        if on((x, y), store.TO_SELL_OK):
            units[0] = 0   # (OK: the units leave the inventory)
    sr.click = click
    got = store.add_listing(None, dict(E, **({"count": count} if count else {})))
    cancel = any(on(c, store.TO_SELL_CANCEL) for c in clicks)
    ok = any(on(c, store.TO_SELL_OK) for c in clicks)
    return got, len(clicks), cancel, ok, store.MISS_MOVED[0]


checks = []
got, n, cancel, ok, moved = run(None)
checks.append(("no order: listed (drag 2 clicks, OK)", (got[0], n, cancel, ok), (True, 3, False, True)))
checks.append(("...asked 3 times on the way: before the item, with the box up, before OK", asked[0], 3))
got, n, cancel, ok, moved = run(1)
checks.append(("an order before the item: stopped, nothing clicked", (got, n, moved), ((False, store.STOPPED), 0, False)))
got, n, cancel, ok, moved = run(2)
checks.append(("an order once the box is up: cancelled, never OK'd", (got, cancel, ok, moved),
               ((False, store.STOPPED), True, False, False)))
got, n, cancel, ok, moved = run(3)
checks.append(("an order while the price was typed: cancelled before OK", (got, cancel, ok, moved),
               ((False, store.STOPPED), True, False, False)))
store.STOP_SEARCH = None
run(None, count=1)
checks.append(("a x1 scroll: its count typed and read back too (left as it opened, it didn't list)", sorted(reads), [0, 20]))
run(None, count=2)
checks.append(("x2: the typed count and price both read back", sorted(reads), [0, 20]))
got, n, cancel, ok, moved = run(None)
checks.append(("no STOP_SEARCH (every other runner): listed as before", got[0], True))
got, n, cancel, ok, moved = run(None, put=(2, 4, 1, 1, 28_999))
checks.append(("the client's message records it as typed: OK'd with no box read, listed",
               (got[0], "client's own message" in got[1], list(reads), ok), (True, True, [], True)))
got, n, cancel, ok, moved = run(None, put=(2, 4, 1, 1, 2_899))
checks.append(("the client's message shows another price: MISLISTED, and the box read back from then on",
               (got[0], got[1].startswith(store.MISLISTED), store.PUT_CHECK[0]), (False, True, False)))
run(None, put=(2, 4, 1, 1, 28_999))
checks.append(("... the next listing: the box read back again (PUT_CHECK off)", sorted(reads), [0, 20]))
store.PUT_CHECK[0] = True
got, n, cancel, ok, moved = run(None, put=(2, 9, 1, 1, 28_999))
checks.append(("the client's message names another slot (a scroll that missed): MISLISTED",
               (got[0], got[1].startswith(store.MISLISTED), "slot 9" in got[1]), (False, True, True)))
store.PUT_CHECK[0] = True
checks.append(("stop_now() without STOP_SEARCH", store.stop_now(), False))

conclude(checks)

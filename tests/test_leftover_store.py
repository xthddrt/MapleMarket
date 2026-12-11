"""A runner started with our own store open (owner, 2026-12-10 18:41: "it got stuck on close shop popup ... fix it"): the
leftovers' check (room_mover.clear_leftovers) closes it with CLOSE STORE and its confirmation (store.close_store), not Esc
and LEAVE STORE, which left the "close the store?" box up; another player's shop window still goes by leave_shop.
Offline, no game input. Run: python tests/test_leftover_store.py      ends with FAILURES: n"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks, calls = [], []
sr.grab = lambda hwnd: "frame"
channel.find_window = lambda f: False
channel.menu_open = lambda f: False
rc.dismiss_popup = lambda hwnd: calls.append("popup") and False
rc.leave_shop = lambda hwnd, quick=False: calls.append("leave_shop") or True
store.close_store = lambda hwnd: calls.append("close_store") or True


def run(anchor, own):
    calls.clear()
    sr.find_anchor = lambda f: anchor
    store.is_own_store = lambda f, a: own
    log = []
    rm.SCREEN_CLEAR[0] = False
    rm.clear_leftovers(None, log.append)
    return [c for c in calls if c != "popup"], log


got, log = run((100, 100), True)
checks.append(("our store open: closed by close_store (CLOSE STORE + its box), not leave_shop", got, ["close_store"]))
checks.append(("... logged", log, ["  our store was open: closing it"]))
checks.append(("another player's shop window: leave_shop as before", run((100, 100), False)[0], ["leave_shop"]))
checks.append(("no shop window: nothing", run(None, False)[0], []))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

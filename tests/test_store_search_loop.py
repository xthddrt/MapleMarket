"""money_swap.open_store never stops for want of a store spot (owner, 2026-10-13: "you never turn a runner off. if you
can't find a shop spot from the first iteration then literarily do channel 1 to 18, rooms 1, 7 to 11, 6 to 2. you keep
looking for shop location"): the first search in the usual order, then search after search in store.LATER_* order
until one opens; a swap naming us ends it; other failures twice still stop. Nothing in the game is touched (the
opening script, the login check and the server are stand-ins). Prints each case and ends with "FAILURES: n"."""
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login
import money_swap as ms
import store

checks = []
calls, alerts, swap_after = [], [], [None]
login.ensure_in_game = lambda hwnd, log=print: True
ms._alert = lambda text, kind=None: alerts.append(kind)
ms.beat = lambda *a, **k: {}
ms.my_swap = lambda st: {"id": 99} if swap_after[0] is not None and len(calls) >= swap_after[0] else None
quiet = lambda *a, **k: None


def run_with(outcomes):
    """open_store with the opening script answering outcomes in turn ("none": no spot, "open", "other")."""
    calls.clear()
    alerts.clear()
    seq = list(outcomes)

    def fake_run(path, run_name=None):
        calls.append(store.SEARCH_LATER)
        what = seq.pop(0)
        if what == "none":
            raise SystemExit("STOPPED: no store window (see above)")
        if what == "other":
            raise SystemExit("STOPPED: nothing to list; the store window is up but NOT opened")
        return {"opened": True}
    real = runpy.run_path
    runpy.run_path = fake_run
    try:
        ms.open_store(None, quiet)
        return "returned"
    except ms.Stop:
        return "stopped"
    finally:
        runpy.run_path = real


got = run_with(["none", "none", "none", "none", "open"])
checks.append(("no spot 4 times, then one: never stops, opens on the 5th", got, "returned"))
checks.append(("the 1st search in the usual order, every later one in the later order", list(calls),
               [False, True, True, True, True]))
checks.append(("one alert, after the 2nd search without a spot", list(alerts), ["store_searching"]))
checks.append(("SEARCH_LATER put back after", store.SEARCH_LATER, False))
got = run_with(["other", "other"])
checks.append(("another failure (nothing to list) twice: stops as before", got, "stopped"))
swap_after[0] = 2
got = run_with(["none", "none", "none"])
checks.append(("a swap naming us after the 2nd search: returns to give the stock", (got, len(calls)), ("returned", 2)))
swap_after[0] = None

# The later searches: the same order as the first (owner, 2026-10-15: no 6-2 or channel-1 fallback)
places = {(c, r) for c in range(1, 21) for r in range(1, 12)}
seq = []
left = set(places)
for _ in range(12):
    p = store.next_place(None, 1, left, {q: 0.5 for q in places}, store.LATER_CHANNEL_ORDER, store.LATER_ROOMS)
    seq.append(p)
    left.discard(p)
checks.append(("later searches: channel 10 rooms 7-11, then channel 11, 12 ... (no rooms 1-6, not from channel 1)", seq,
               [(10, 7), (10, 8), (10, 9), (10, 10), (10, 11), (11, 7), (11, 8), (11, 9), (11, 10), (11, 11), (12, 7), (12, 8)]))
first = store.next_place(None, 1, set(places), {q: 0.5 for q in places})
checks.append(("the first search: channel 10 room 7 first (room 1 skipped, owner 2026-10-15)", first, (10, 7)))

# The 2nd of two stores searches the other way round (owner, 2026-10-15): channels 9..1 then 20..10, rooms 7-11
check_seq = []
left2 = set(places)
for _ in range(6):
    p2 = store.next_place(None, 1, left2, {q: 0.5 for q in places}, store.SECOND_CHANNEL_ORDER, store.SWEEP_ROOMS)
    check_seq.append(p2)
    left2.discard(p2)
checks.append(("the 2nd store: channel 9 rooms 7-11 first, then channel 8", check_seq,
               [(9, 7), (9, 8), (9, 9), (9, 10), (9, 11), (8, 7)]))
checks.append(("the 2nd store's channels: 9 down to 1, then 20 down to 10", store.SECOND_CHANNEL_ORDER,
               tuple(range(9, 0, -1)) + tuple(range(20, 9, -1))))

# The top floor (owner, 2026-10-15): not in the first search over every channel; only in the searches after it
saved_later = store.SEARCH_LATER
store.SEARCH_LATER = False
first_floors = store.floors(9)
store.SEARCH_LATER = True
later_floors = store.floors(9)
store.SEARCH_LATER = saved_later
checks.append(("room 9 floors: the first search without the top floor (sign y 5); the later ones with it",
               (first_floors, later_floors), ([455, 548, 207], [455, 548, 207, 5])))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

"""The lone buyer's store search (store.ROOMY_ONLY; owner, 2026-11-25: "always choose a just barely not full room ... remove
the step of your last spot. and just choose one from almost full like 2-4 shop space open"): no try where we stand or
at the last spot, only rooms with 2-4 free spots (roomy_places), none of the usual sweep. Navigation stubbed, no game.
Run: python tests/test_roomy_only.py      ends with FAILURES: n"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import room_mover as rm  # noqa: E402
import store  # noqa: E402

quiet = lambda *a, **k: None   # noqa: E731
went, opened = [], []
names = ("crawl_db", "learn_rule", "spot_tries", "cached_space_chances", "roomy_places", "try_here", "try_last_spot",
         "entrance_position", "open_at_free_spot", "set_store_location", "travel_s", "ROOMY_ONLY")
saved = {n: getattr(store, n) for n in names}
saved_rm = {n: getattr(rm, n) for n in ("where_am_i", "back_to_entrance", "change_channel_persistently", "enter_room",
                                         "back_to_room_entrance", "leave_room")}
saved_ch = channel.STATE.get("channel")
checks = []
try:
    store.crawl_db = lambda central=False: None
    store.learn_rule = lambda log: 0
    store.spot_tries = lambda: []
    store.cached_space_chances = lambda: (None, None)
    store.try_here = lambda hwnd, ch, log: went.append("here") or ("named", 3)
    store.try_last_spot = lambda hwnd, ch, log: went.append("last spot") or ("named", ch, 4)
    store.entrance_position = lambda hwnd: (0.0, 0.0)
    store.travel_s = lambda a, b: 1.0
    store.set_store_location = lambda *a, **k: None
    store.open_at_free_spot = lambda hwnd, room, db, log, door_only=False: opened.append((channel.STATE["channel"], room)) or (
        "named" if (channel.STATE["channel"], room) == (12, 9) else "no space")
    rm.where_am_i = lambda hwnd, fresh=True, log=print: "entrance"
    rm.back_to_entrance = rm.back_to_room_entrance = rm.leave_room = lambda *a, **k: True
    rm.enter_room = lambda hwnd, room, log, keep_minimap=True: went.append(room) or True

    def change(hwnd, ch, log=print, **k):
        channel.STATE["channel"] = ch
        went.append(f"ch {ch}")
        return True
    rm.change_channel_persistently = change

    store.ROOMY_ONLY = True
    channel.STATE["channel"] = 5
    store.roomy_places = lambda: [(12, 8), (12, 9)]
    got = store.open_somewhere(None, quiet)
    checks.append(("only the 2-4 free-spot rooms, the newest look first; nothing where we stand or at the last spot",
                   (got, list(went), list(opened)), (True, ["ch 12", 8, 9], [(12, 8), (12, 9)])))
    went.clear(), opened.clear()
    store.roomy_places = lambda: []
    checks.append(("no room with 2-4 free spots: no store, no other room looked into",
                   (store.open_somewhere(None, quiet), list(went), list(opened)), (False, [], [])))
    store.ROOMY_ONLY = False
    checks.append(("others (ROOMY_ONLY off): where we stand first, as before", (store.open_somewhere(None, quiet), list(went)),
                   (True, ["here"])))
finally:
    for n, v in saved.items():
        setattr(store, n, v)
    for n, v in saved_rm.items():
        setattr(rm, n, v)
    channel.STATE["channel"] = saved_ch

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

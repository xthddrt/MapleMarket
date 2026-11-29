"""room_crawler.park_for_room_shot: the cursor glides to the status bar before a room is looked at and once a room is
done; when it's already there (parked at the last room's end) it doesn't glide again (owner, 2026-11-15: one glide,
not two). Offline: the cursor and the window are faked.

    python tests/test_room_park.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
moves = []
cursor = {"at": (100, 100)}
saved = (sr.client_rect, sr.gio.cursor_pos, sr.move_mouse, rc.time.sleep)
sr.client_rect = lambda hwnd: (1000, 500, 2366, 1268)
sr.gio.cursor_pos = lambda: cursor["at"]
sr.move_mouse = lambda x, y: moves.append((x, y)) or cursor.__setitem__("at", (x, y))
rc.time.sleep = lambda s: None
try:
    rc.park_for_room_shot(None)
    x0, y0, x1, y1 = rc.ROOM_PARK
    x, y = moves[-1]
    checks.append(("away from the status bar: one glide there", (len(moves), x0 <= x - 1000 <= x1, y0 <= y - 500 <= y1),
                   (1, True, True)))
    rc.park_for_room_shot(None)
    checks.append(("already there (the room's end parked it): no second glide", len(moves), 1))
    cursor["at"] = (1500, 700)   # (a shop sign clicked meanwhile)
    rc.park_for_room_shot(None)
    checks.append(("moved away again: glides", len(moves), 2))
    # in an FM room: anywhere below its bottom floor, by its map (owner, 2026-11-28), mostly near the top and the middle
    import room_mover as rmv
    saved_loc = rmv.known_location
    try:
        for room, top in ((16, rc.PARK_TOP["A"]), (7, rc.PARK_TOP["B"])):
            rmv.known_location = lambda r=room: r
            pts = [rc.park_point() for _ in range(2000)]
            inside = all(rc.PARK_X[0] <= x <= rc.PARK_X[1] and top <= y <= rc.PARK_BOTTOM for x, y in pts)
            near_top = sum(y <= top + 30 for _, y in pts) / len(pts)
            mid = sum(x for x, _ in pts) / len(pts)
            checks.append((f"room {room}: every point below the floor (y {top}+), above the chat bar, left of the minimap; "
                           "9 in 10 within 30 px of the top; around the middle",
                           (inside, near_top > 0.9, abs(mid - rc.PARK_MID_X) < 30), (True, True, True)))
        rmv.known_location = lambda: 16
        n = len(moves)
        cursor["at"] = (1000 + 900, 500 + 650)   # (below room 16's floor, nowhere near the old status-bar box)
        rc.park_for_room_shot(None)
        checks.append(("room 16, the cursor anywhere below the floor already: no glide", len(moves), n))
        cursor["at"] = (1000 + 900, 500 + 560)   # (on the floor: a store's sign could be there)
        rc.park_for_room_shot(None)
        x, y = moves[-1]
        checks.append(("... above the floor: glides into the zone", (len(moves), y - 500 >= rc.PARK_TOP["A"]), (n + 1, True)))
        rmv.known_location = lambda: "entrance"
        checks.append(("outside a room: the status bar's name, as before", rc.park_zone(), None))
    finally:
        rmv.known_location = saved_loc
finally:
    sr.client_rect, sr.gio.cursor_pos, sr.move_mouse, rc.time.sleep = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

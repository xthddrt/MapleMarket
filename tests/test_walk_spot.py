"""room_mover.walk_to_x at a store spot (owner, 2026-11-29: "when you find a spot in a shop to open, you jump from that
spot to portal then walk back to it ... fix as well"): a dot that stops within a minimap pixel of its target while on a
floor's height has arrived (the minimap shows half pixels; :8 read 109.5 for 108.9 and jumped off "a ladder"); a dot
1-2 px over its floor that doesn't move is on a ladder and still jumps off (room 7's rock, :8 2026-11-27). Offline.

    python tests/test_walk_spot.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def walk(pos, target, room):
    """The dot stays at pos whatever is pressed; (the walk's answer, whether it jumped)."""
    keys = []
    saved = (rm.find_room_dot, rm.known_location, sr.hold_key, sr.key_down, sr.key_up, sr.press_key, rm.time.sleep,
             room_crawler.dismiss_popup)
    rm.find_room_dot = lambda hwnd, tries=6: pos
    rm.known_location = lambda: room
    sr.hold_key = lambda k, s: keys.append(k)
    sr.key_down = sr.key_up = lambda k: None
    sr.press_key = lambda k: keys.append(k)
    rm.time.sleep = lambda s: None
    room_crawler.dismiss_popup = lambda hwnd: False
    try:
        got = rm.walk_to_x(None, target, log=lambda *a: None)
    finally:
        (rm.find_room_dot, rm.known_location, sr.hold_key, sr.key_down, sr.key_up, sr.press_key, rm.time.sleep,
         room_crawler.dismiss_popup) = saved
    return got, "shift" in keys


checks.append(("0.6 px short, on room 4's ground (74.5): arrived, no jump", walk((109.5, 74.5), 108.9, 4),
               ((109.5, 74.5), False)))
checks.append(("1-2 px over room 7's bottom floor (78.5), 0.9 px short: a ladder, jumped off",
               walk((95.5, 76.5), 94.6, 7)[1], True))
checks.append(("3 px short and not moving, on a floor: still a ladder's jump (not that close)",
               walk((100.0, 74.5), 103.0, 4)[1], True))
checks.append(("the room not known: as before (a jump)", walk((109.5, 74.5), 108.9, None)[1], True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

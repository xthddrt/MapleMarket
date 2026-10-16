"""room_mover.enter_room_rush when the rush's fade isn't seen (2026-10-14 02:01, order 327: desk1 was in room 4 by the
order's shop; the careful way looked for its dot on the Entrance minimap, pressed Up in the room and gave the order
up). Now the map's name is read first: the room -> go on; the Entrance or unreadable -> the careful way; another room
-> give up without pressing Up. Offline: the game calls are stubbed.

    python tests/test_rush_entry.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm
import shop_reader as sr

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def run(where, careful_ok=True, room=4):
    calls = {"careful": 0}
    rm.set_minimap = lambda h, want: True
    floor = rm.GROUND_Y if rm.ENTRANCE_PORTALS[room][1] > -100 else rm.UPPER_Y
    rm.find_dot = lambda h, tries=4: (60.0, floor)
    rm.rush_through_portal = lambda h, target, arrived, log=print, **k: False   # (the fade not seen)
    rm.where_am_i = lambda h, fresh=False, log=print: where

    def careful(h, key, went_through, log=print):
        calls["careful"] += 1
        return careful_ok
    rm.go_through_portal = careful
    sr.press_key = lambda k: None
    lines = []
    ok = rm.enter_room_rush(None, room, sign=None, log=lines.append)
    return ok, calls["careful"], lines


ok, careful, lines = run(4)
check("in the room already: entered", ok, True)
check("in the room already: no careful way (no Up in the room)", careful, 0)
check("in the room already: logged", any("going on" in l for l in lines), True)
ok, careful, _ = run("entrance")
check("still in the Entrance: the careful way", careful, 1)
check("still in the Entrance: entered by it", ok, True)
ok, careful, _ = run(None, careful_ok=False)
check("map unreadable, careful way fails: not entered", ok, False)
check("map unreadable: the careful way tried", careful, 1)
ok, careful, lines = run(7)
check("another room: not entered", ok, False)
check("another room: no Up pressed there", careful, 0)

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

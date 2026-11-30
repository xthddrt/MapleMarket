"""A room's known entrance is replaced only by a new spot read on two arrivals in a row (2026-11-30 03:00 on :6: one
misread arrival, off the Entrance's minimap, saved room 8's entrance wrong and stopped the runner 3.5 h). Offline."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402

saved = rm.ROOM_DOTS
rm.ROOM_DOTS = os.path.join(tempfile.mkdtemp(), "room_dots.json")
try:
    with open(rm.ROOM_DOTS, "w") as f:
        json.dump({"8": {"entrance": [70.5, 72.5]}}, f)
    quiet = lambda *a: None   # noqa: E731
    at = lambda room: rm.room_dots()[str(room)]   # noqa: E731

    rm.record_entrance(8, (92.5, 74.5), quiet)   # (the Entrance's dot, read before the fade)
    assert at(8) == {"entrance": [70.5, 72.5], "new_entrance": [92.5, 74.5]}, at(8)
    print("ok  one arrival read elsewhere: the known entrance kept")

    rm.record_entrance(8, (70.8, 72.5), quiet)
    assert at(8) == {"entrance": [70.5, 72.5]}, at(8)
    print("ok  the next arrival at the known spot: the other read forgotten")

    rm.record_entrance(8, (92.5, 74.5), quiet)
    rm.record_entrance(8, (92.0, 74.0), quiet)
    assert at(8) == {"entrance": [92.0, 74.0]}, at(8)
    print("ok  two arrivals in a row at a new spot: it replaces the old")

    rm.record_entrance(9, (70.5, 72.5), quiet)
    assert at(9) == {"entrance": [70.5, 72.5]}, at(9)
    print("ok  a room with no entrance yet: saved at once")

    rm.record_entrance(9, None, quiet)
    assert at(9) == {"entrance": [70.5, 72.5]}, at(9)
finally:
    rm.ROOM_DOTS = saved
print("FAILURES: 0")

"""room_mover._up_here: Up where we stand between the Entrance's stacked floor portals, pressed again while the first is
ignored (owner, 2026-11-15: no step left and back before the next portal), never once on the next floor (an Up there
would climb one too many). Offline: the minimap dot and the keys are faked.

    python tests/test_up_here.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def run(ignored_ups, takes_s=0.0):
    """Floor 1 -> 2: the first `ignored_ups` Ups do nothing; the next one moves the dot after takes_s."""
    state = {"floor": 1, "ups": 0, "moved_at": None, "ups_after": 0}
    clock = {"t": 1000.0}

    def press(key):
        assert key == "up"
        state["ups"] += 1
        if state["floor"] == 2:
            state["ups_after"] += 1
        elif state["ups"] > ignored_ups and state["moved_at"] is None:
            state["moved_at"] = clock["t"] + takes_s

    def dot(*_):
        if state["moved_at"] is not None and clock["t"] >= state["moved_at"]:
            state["floor"] = 2
        return (50.0, state["floor"])

    saved = (rm.find_dot, rm.my_dot, sr.grab, sr.press_key, rm.time.time, rm.time.sleep)
    rm.find_dot, rm.my_dot, sr.grab, sr.press_key = dot, dot, (lambda h: None), press
    rm.time.time = lambda: clock["t"]
    rm.time.sleep = lambda s: clock.__setitem__("t", clock["t"] + s)
    try:
        got = rm._up_here(None, 2)
    finally:
        rm.find_dot, rm.my_dot, sr.grab, sr.press_key, rm.time.time, rm.time.sleep = saved
    return got, state["ups"], state["ups_after"]


checks.append(("the first Up works: one press", run(0), (True, 1, 0)))
checks.append(("the first Up ignored: pressed again, up without walking", run(1), (True, 2, 0)))
checks.append(("the floor comes 0.4 s late: no second press meanwhile", run(0, takes_s=0.4), (True, 1, 0)))
checks.append(("every Up ignored: gives up after UP_HERE_S (the walk to the spot follows)", run(99)[0], False))

# change_floor's steps all still exist (2026-11-15: an edit of _up_here deleted _drop_floor; every drop to a lower floor
# raised NameError and ended the pass)
checks.append(("change_floor's helpers exist", all(callable(getattr(rm, n, None)) for n in
                                                   ("_up_here", "_drop_floor", "_rush_floor", "_careful_floor")), True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

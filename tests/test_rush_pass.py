"""room_mover.rush_through_portal: the rush stops as past the portal only on two readings in a row past it (one alone
can be another dot drawn over ours, a player at the portal: rooms 9 and 19 missed 13 of 31 rushes on 2026-11-15 with
no portal message sent), and a miss says why. Offline: the minimap dot, the keys and the map change are faked.

    python tests/test_rush_pass.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def run(xs):
    """The dot reads xs in turn (one per look); Up pressed while it reads 81-82 takes us in."""
    state = {"i": -1, "in": False, "ups": 0}
    logs = []

    def grab(hwnd):
        state["i"] = min(state["i"] + 1, len(xs) - 1)
        return state["i"]

    def dot(frame):
        return (xs[frame], -237)

    def press(key):
        if key == "up":
            state["ups"] += 1
            if 81 <= xs[state["i"]] <= 82:
                state["in"] = True

    saved = (sr.grab, sr.key_down, sr.key_up, sr.press_key, rm.time.sleep)
    sr.grab, sr.press_key = grab, press
    sr.key_down = press
    sr.key_up = lambda k: None
    rm.time.sleep = lambda s: None
    try:
        got = rm.rush_through_portal(None, 81.5, lambda f: state["in"], logs.append, floor=-237, dot_of=dot)
    finally:
        sr.grab, sr.key_down, sr.key_up, sr.press_key, rm.time.sleep = saved
    return got, logs


got, logs = run([72, 74, 76, 78, 79.5, 86, 80.5, 81.5, 81.5, 81.5])
checks.append(("one stray reading past the spot (another dot): the rush goes on and gets in", (got, logs), (True, [])))
got, logs = run([72, 76, 80, 84, 85, 86, 87] + [87] * 40)
checks.append(("two readings past it: stopped, and the miss says why",
               (got, len(logs), "passed the spot" in logs[0] if logs else None), (False, 1, True)))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

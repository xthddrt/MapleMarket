"""A game message box during a walk (2026-11-19 07:05, :6): a missed rush into room 7 left "The room could not be
found." open; it takes every key, so the careful way's walk_to_dot never moved and its taps grew 1.4x each time,
30 of them: hours. Offline.
- walk_to_dot closes a box when the dot doesn't move, then walks on.
- with nothing to close, the taps stop growing at TAP_MAX_S and the walk gives up in seconds, not hours.
- room_crawler.INFO_BOX lets the box's OK close "The room could not be found." (if Esc doesn't).

    python tests/test_walk_message_box.py      ends with FAILURES: n
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import room_crawler  # noqa: E402
import room_mover as rm  # noqa: E402

failures = 0


def check(name, ok):
    global failures
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}")


def walk(box_open_for, target=104.0):
    """walk_to_dot from 100 to target with a box that blocks the keys for its first `box_open_for` dismiss checks
    (None: a box nothing closes, the keys never work). (reached, seconds held, boxes closed)."""
    st = {"x": 100.0, "box": True, "checks": 0, "held": 0.0, "closed": 0}

    def dismiss(hwnd, allow_ok=True):
        st["checks"] += 1
        if st["box"] and box_open_for is not None and st["checks"] > box_open_for:
            st["box"], st["closed"] = False, st["closed"] + 1
            return True
        return False

    def hold(key, s):
        st["held"] += s
        if not st["box"]:
            st["x"] += (1 if key == "right" else -1) * min(s * rm.WALK_SPEED / rm.MINIMAP_SCALE + 0.5, abs(target - st["x"]))

    room_crawler.dismiss_popup = dismiss
    rm.find_dot = lambda *a, **k: (st["x"], 1)
    rm.sr.hold_key = hold
    rm.time.sleep = lambda s: None
    rm.sr.capture_path = lambda *a, **k: os.devnull
    return rm.walk_to_dot(None, target, log=lambda *a: None), st["held"], st["closed"]


ok, held, closed = walk(box_open_for=1)
check(f"a box closed when the dot didn't move, then the walk got there (closed {closed}, held {held:.1f} s)",
      ok and closed == 1)
ok, held, _ = walk(box_open_for=None, target=101.5)
check(f"a box nothing closes: gives up after {held:.0f} s of holds (under 60 s), not hours", not ok and held < 60)
check("'The room could not be found.' may be closed with its OK",
      bool(room_crawler.INFO_BOX.search("The room could not be found.")) and
      not room_crawler.PURCHASE_BOX.search("The room could not be found."))
print(f"FAILURES: {failures}")
sys.exit(1 if failures else 0)

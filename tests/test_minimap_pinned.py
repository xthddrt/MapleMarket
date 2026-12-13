"""room_mover.set_minimap with the minimap pinned open (PINNED): no M while the game is still fading in after a channel
change or a portal (each M cycled it full -> collapsed -> compact -> full: 3 presses after every channel change on the
buyer, 2026-11-29 06:21); M only once the fade is over and the panel still isn't seen, or seen in another state.
Offline: the frames, the panel's state and the keys are faked.

    python tests/test_minimap_pinned.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
now = [0.0]


def run(frames):
    """frames: (state, dark) per look, the last one kept; each look 0.05 s later. M moves a seen state on in the cycle;
    from an unseen one (the collapsed bar isn't recognised at the bottom right) to compact."""
    state = {"i": -1, "m": 0, "after": None}
    cycle = {"compact": "full", "full": None, "collapsed": "compact", None: "compact"}

    def look():
        if state["after"] is not None:
            return state["after"]
        return frames[min(state["i"], len(frames) - 1)]

    def grab(hwnd):
        state["i"] += 1
        now[0] += 0.05
        return look()

    def press(k):
        if k == "m":
            state["m"] += 1
            state["after"] = (cycle[look()[0]], False)

    keep = (sr.grab, sr.press_key, rm.minimap_state, rm._went_dark, rm.keep_minimap_bottom_right, rm.time.time,
            rm.time.sleep, rm.PINNED, rm._set_minimap_careful, rm._panel_in_corner)
    sr.grab, sr.press_key = grab, press
    rm.minimap_state = lambda f, ocr=True: f[0]
    rm._went_dark = lambda f: f[1]
    rm.keep_minimap_bottom_right = lambda h, log=print, frame=None: True
    rm._panel_in_corner = lambda f: True   # (the panel where keep_minimap_bottom_right leaves it)
    rm.time.time = lambda: now[0]
    rm.time.sleep = lambda s: now.__setitem__(0, now[0] + s)
    rm.PINNED = True
    rm._set_minimap_careful = lambda h, want: False
    try:
        return rm.set_minimap(None, "compact"), state["m"]
    finally:
        (sr.grab, sr.press_key, rm.minimap_state, rm._went_dark, rm.keep_minimap_bottom_right, rm.time.time,
         rm.time.sleep, rm.PINNED, rm._set_minimap_careful, rm._panel_in_corner) = keep


fade = [(None, True)] * 20 + [(None, False)] * 6 + [("full", False)]   # (the watcher's 06:21:30-31 on :8, ~1 s dark)
checks.append(("a channel change's fade, then the panel: no M at all", run(fade), (True, 0)))
checks.append(("full already: no M", run([("full", False)]), (True, 0)))
checks.append(("seen compact (another state): M once to full", run([("compact", False)]), (True, 1)))
checks.append(("the fade over and nothing seen for 1 s (collapsed at the bottom right): M twice, compact, then full",
               run([(None, True)] * 5 + [(None, False)]), (True, 2)))
checks.append(("one look reading compact in a room's fade-in (06:41 on :8), then full: no M",
               run([(None, True)] * 5 + [("compact", True)] + [(None, True)] * 3 + [("full", False)]), (True, 0)))
checks.append(("one compact look as the fade ends, then full: no M", run([(None, True)] * 3 + [("compact", False)]
                                                                         + [("full", False)]), (True, 0)))
checks.append(("a loading screen that never ends: the wait gives up after 5 s, then the M way as before",
               run([(None, True)])[1] > 0, True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

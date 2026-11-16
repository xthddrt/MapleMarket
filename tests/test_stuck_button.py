"""game_io.linux.mouse_down: a mouse button left held by a fake press of a stopped process (2026-11-15 23:04: the scraper
stopped mid-click, then the game's quit box ignored OK) is let go with a fake release at once, not waited on for 10 min;
one that stays held (the real mouse's) is still waited on. Offline: the X display is faked.

    python tests/test_stuck_button.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from game_io import linux  # noqa: E402
from Xlib import X  # noqa: E402

checks, sent = [], []
saved = (linux._stuck_button, linux._fake, linux.STUCK_WAIT_S, linux.time.sleep)
try:
    held = [1]
    linux._stuck_button = lambda: held[0]
    linux._fake = lambda kind, detail=0, x=0, y=0: (sent.append((kind, detail)),
                                                    held.__setitem__(0, None) if kind == X.ButtonRelease else None)
    linux.mouse_down()
    checks.append(("a leftover fake press: released, then the click's own press", list(sent),
                   [(X.ButtonRelease, 1), (X.ButtonPress, 1)]))
    sent.clear()
    held[0] = 1
    linux._fake = lambda kind, detail=0, x=0, y=0: sent.append((kind, detail))   # (the real mouse: stays held)
    linux.STUCK_WAIT_S, linux.time.sleep = 0, lambda s: None
    try:
        linux.mouse_down()
        raised = False
    except RuntimeError:
        raised = True
    checks.append(("the real mouse's held button: still waited on, then an error; no press of ours", (raised, list(sent)),
                   (True, [(X.ButtonRelease, 1)])))
finally:
    linux._stuck_button, linux._fake, linux.STUCK_WAIT_S, linux.time.sleep = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

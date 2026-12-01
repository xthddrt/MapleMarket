"""game_io.linux.mouse_down: a mouse button left held by a fake press of a stopped process (2026-11-15 23:04: the scraper
stopped mid-click, then the game's quit box ignored OK) is let go with a fake release at once, not waited on for 10 min;
one that stays held (the real mouse's) is still waited on; a cursor move lets a held button go first (it would drag
the window under it). Offline: the X display is faked.

    python tests/test_stuck_button.py      ends with FAILURES: n
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from game_io import linux  # noqa: E402
from Xlib import X  # noqa: E402

checks, sent = [], []
XINPUT = """⎡ Virtual core pointer                    	id=2	[master pointer  (3)]
⎜   ↳ Virtual core XTEST pointer              	id=4	[slave  pointer  (2)]
⎜   ↳ xwayland-pointer:14                     	id=6	[slave  pointer  (2)]
⎜   ↳ xwayland-relative-pointer:14            	id=7	[slave  pointer  (2)]
⎣ Virtual core keyboard                   	id=3	[master keyboard (2)]
    ↳ xwayland-keyboard:14                    	id=9	[slave  keyboard (3)]"""   # (:8's, 2026-11-25)
saved = (linux._stuck_button, linux._fake, linux.STUCK_WAIT_S, linux.time.sleep, linux._release_real_buttons,
         linux.subprocess.run)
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
    ran = []
    linux.subprocess.run = lambda cmd, **k: (ran.append(cmd[1:]), types.SimpleNamespace(stdout=XINPUT))[1]
    linux._release_real_buttons = lambda: (saved[4](), held.__setitem__(0, None))   # (turning it off lets it go)
    linux.mouse_down()
    checks.append(("the real mouse's held button: its pointer off and on, then the click's own press", list(sent),
                   [(X.ButtonRelease, 1), (X.ButtonPress, 1)]))
    checks.append(("... only the display's own pointers, never XTEST (ours), each turned on again", ran,
                   [["list", "--short"], ["disable", "6"], ["enable", "6"], ["disable", "7"], ["enable", "7"]]))
    sent.clear()
    held[0] = 1
    linux._release_real_buttons = lambda: None   # (still held after it: a device that wouldn't turn off)
    linux.STUCK_WAIT_S, linux.time.sleep = 0, lambda s: None
    try:
        linux.mouse_down()
        raised = False
    except RuntimeError:
        raised = True
    checks.append(("the real mouse's held button: still waited on, then an error; no press of ours", (raised, list(sent)),
                   (True, [(X.ButtonRelease, 1)])))
    # (2026-11-30 21:45 on :8: a real mouse's held button let go only at the click, after the glide had dragged our
    #  store's window up-left; every move lets it go first now)
    sent.clear()
    held[0] = 1
    linux.STUCK_WAIT_S = 600
    linux._release_real_buttons = lambda: held.__setitem__(0, None)
    linux.set_cursor_pos(10, 20)
    checks.append(("a move with the real mouse's button held: let go before the cursor moves (no drag)", list(sent),
                   [(X.ButtonRelease, 1), (X.MotionNotify, 0)]))
    sent.clear()
    linux.set_cursor_pos(11, 21)
    checks.append(("... a move with nothing held: just the move", list(sent), [(X.MotionNotify, 0)]))
finally:
    (linux._stuck_button, linux._fake, linux.STUCK_WAIT_S, linux.time.sleep, linux._release_real_buttons,
     linux.subprocess.run) = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

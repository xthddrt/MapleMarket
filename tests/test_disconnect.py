"""room_mover.map_name_now: no map name and no game status bar (twice, 0.5 s apart) means the game is on its login
screens: login.Disconnected at once, for the runner to log back in (owner, 2026-11-15: "it should automatically fix that
and go right back to scraping"; the mover read map names on the login screen for 1.5 min). Offline: the screen faked.

    python tests/test_disconnect.py      ends with FAILURES: n
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
frame = np.full((768, 1366, 3), 90, np.uint8)
saved = (sr.grab, rm.read_map_text, login.in_game, rm.time.sleep, sr.capture_path, rm.cv2.imwrite)
sr.grab = lambda hwnd: frame
rm.read_map_text = lambda f: (None, "")
rm.time.sleep = lambda s: None
sr.capture_path = lambda *a, **k: "/dev/null"
rm.cv2.imwrite = lambda *a: True
try:
    login.in_game = lambda f: False
    try:
        rm.map_name_now(None, expect="entrance", log=lambda *a: None)
        got = "no exception"
    except login.Disconnected:
        got = "Disconnected"
    checks.append(("no map name, no status bar: Disconnected at once", got, "Disconnected"))
    login.in_game = lambda f: True
    checks.append(("no map name but in the game (the announcement over the title): None as before",
                   rm.map_name_now(None, expect="entrance", log=lambda *a: None), None))
finally:
    sr.grab, rm.read_map_text, login.in_game, rm.time.sleep, sr.capture_path, rm.cv2.imwrite = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

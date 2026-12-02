"""quick_slots.py: the quick slots' state told by the red arrow at the right end of the bar's icons (down: shown, up:
hidden), on mini-5 :6's screens of both (tests/fixtures/quick_slots: the panel and the bar, pasted back where they were),
and hidden after a login (owner, 2026-12-01: "just like closing the chatbox you should close this too ... do this at
signin"). Prints each check and ends with "FAILURES: n"."""
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import quick_slots  # noqa: E402


def screen(name):
    f = np.full((768, 1366, 3), 40, np.uint8)
    img = cv2.imread(os.path.join(ROOT, "tests", "fixtures", "quick_slots", f"{name}.png"))
    f[615:615 + img.shape[0], 925:925 + img.shape[1]] = img
    return f


checks = []
shown, hidden = screen("shown"), screen("hidden")
blank = np.full((768, 1366, 3), 40, np.uint8)
checks.append(("the quick slots shown (down arrow)", quick_slots.state(shown), ("shown", (1051, 706))))
checks.append(("the quick slots hidden (up arrow)", quick_slots.state(hidden), ("hidden", (1051, 706))))
checks.append(("no bar on the screen: not known (nothing clicked)", quick_slots.state(blank), (None, None)))

# shown: the red arrow clicked once (its middle), then seen hidden; hidden: nothing clicked; drawn late: waited for
import shop_reader as sr  # noqa: E402
import store  # noqa: E402
frames, clicks = [shown], []
saved = (sr.grab, sr.click, store.park, quick_slots.time.sleep)
sr.grab = lambda hwnd: frames.pop(0) if len(frames) > 1 else frames[0]
sr.click = lambda hwnd, x, y, **k: clicks.append((x, y)) or frames.__setitem__(0, hidden)
store.park = lambda hwnd: None
quick_slots.time.sleep = lambda s: None
try:
    after = quick_slots.keep_hidden(None, lambda *a: None)
    checks.append(("shown: the red arrow clicked once, then hidden", (after, list(clicks)), ("hidden", [(1064, 715)])))
    frames[:] = [hidden]
    clicks.clear()
    checks.append(("hidden already: nothing clicked", (quick_slots.keep_hidden(None, lambda *a: None), clicks),
                   ("hidden", [])))
    frames[:] = [blank, blank, shown]
    clicks.clear()
    quick_slots.keep_hidden(None, lambda *a: None, wait_s=3)
    checks.append(("drawn late after a login: waited for and clicked", len(clicks), 1))
    frames[:] = [blank, blank, shown]
    clicks.clear()
    checks.append(("no wait asked: not seen, nothing clicked", (quick_slots.keep_hidden(None, lambda *a: None), clicks),
                   (None, [])))
    sr.grab = lambda hwnd: (_ for _ in ()).throw(OSError("no window"))
    checks.append(("a failed look: None, never raised", quick_slots.keep_hidden(None, lambda *a: None), None))
finally:
    sr.grab, sr.click, store.park, quick_slots.time.sleep = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

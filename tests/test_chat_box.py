"""chat_box.py: the chat box's state told by its toggle button (the owner's recording, 2026-10-13: "+" minimized,
"-" expanded), on desk1's screens of both (tests/fixtures/chat: the bottom of the screen, pasted back where it was).
Prints each check and ends with "FAILURES: n"."""
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import chat_box  # noqa: E402

checks = []
for name in ("minimized", "expanded"):
    f = np.full((768, 1366, 3), 40, np.uint8)
    img = cv2.imread(os.path.join(ROOT, "tests", "fixtures", "chat", f"{name}.png"))
    f[640:640 + img.shape[0], 260:260 + img.shape[1]] = img
    checks.append((f"the chat box {name}", chat_box.state(f), (name, (818, 709))))
blank = np.full((768, 1366, 3), 40, np.uint8)
checks.append(("no chat bar on the screen: not known (nothing clicked)", chat_box.state(blank), (None, None)))
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")

# After a login the chat bar is drawn a moment after the game's messages say it's in a map: waited for, then minimized
import shop_reader as sr  # noqa: E402
import store  # noqa: E402
exp = np.full((768, 1366, 3), 40, np.uint8)
img = cv2.imread(os.path.join(ROOT, "tests", "fixtures", "chat", "expanded.png"))
exp[640:640 + img.shape[0], 260:260 + img.shape[1]] = img
frames, clicks = [blank, blank, exp], []
saved = (sr.grab, sr.click, store.park, chat_box.time.sleep)
sr.grab = lambda hwnd: frames.pop(0) if len(frames) > 1 else frames[0]
sr.click = lambda hwnd, x, y, **k: clicks.append((x, y)) or frames.__setitem__(0, blank)
store.park = lambda hwnd: None
chat_box.time.sleep = lambda s: None
try:
    chat_box.keep_minimized(None, lambda *a: None, wait_s=10)
    late = len(clicks)
    frames[:] = [blank, blank, exp]
    clicks.clear()
    chat_box.keep_minimized(None, lambda *a: None)
    nowait = len(clicks)
finally:
    sr.grab, sr.click, store.park, chat_box.time.sleep = saved
for name, got, want in (("drawn late after a login: waited for and clicked", late, 1),
                        ("no wait asked (the shop's looks): not seen, nothing clicked", nowait, 0)):
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

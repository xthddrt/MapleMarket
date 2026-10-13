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
print("FAILURES:", bad)

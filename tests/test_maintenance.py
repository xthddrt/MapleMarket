"""maintenance.py on the popup recorded on the Mac (2026-10-15 09:00, templates/maintenance_popup_mac.png): read as the
maintenance popup, its "close" button found (never "website"). Offline: the picture only, nothing clicked.

    python tests/test_maintenance.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402

import maintenance  # noqa: E402
import shop_reader as sr  # noqa: E402

img = cv2.imread(os.path.join(sr.ROOT, "templates", "maintenance_popup_mac.png"))
res, _ = sr.ocr(img)
words = [t for _, t, _ in res or []]
checks = [("the recorded popup reads as maintenance", maintenance.says_maintenance(" ".join(words)), True),
          ("its close button is read", any(maintenance._letters(t) == "close" for t in words), True),
          ("an ordinary login box doesn't", maintenance.says_maintenance("That ID is already logged in. OK"), False)]
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

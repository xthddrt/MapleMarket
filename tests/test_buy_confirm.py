"""buyer._confirm_bought: a buy seen (the row grey, or the stack down) counts only if our mesos changed (owner,
2026-10-14: orders 329 and 333 were logged bought by both money accounts racing for them; only AMWF paid). Made-up
frames; nothing in the game. Prints each case and ends with "FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import buyer
import room_crawler as rc
import shop_reader as sr

A = (300, 200)
blank = np.full((768, 1366, 3), 200, np.uint8)
paid = blank.copy()
paid[A[1] + 75:A[1] + 86, A[0]:A[0] + 60] = 20   # (the coin box's digits redrawn: the mesos went down)
screens, boxes, cancels = [], [], []
sr.find_anchor = lambda f: A
rc.popup_ok_button = lambda f: boxes.pop(0) if boxes else None
buyer._box_text = lambda f, ok: "This item is not available."
buyer._cancel = lambda hwnd: cancels.append(1)
buyer.MESOS_CONFIRM_S = 0.6
buyer.note = lambda msg: None


def run(after_frames, popups=()):
    screens[:] = list(after_frames)
    boxes[:] = list(popups)
    sr.grab = lambda hwnd: screens.pop(0) if len(screens) > 1 else screens[0]
    return buyer._confirm_bought(None, A, buyer._coin_box(blank, A))


checks = []
checks.append(("our mesos changed after the buy: bought", run([paid]), "bought"))
checks.append(("...a moment later (two looks unchanged first): bought", run([blank, blank, paid]), "bought"))
got = run([blank])
checks.append(("unchanged: not bought, another buyer got it (sold before the click)",
               got.startswith("sold before the click: the row went grey but our mesos didn't change"), True))
cancels.clear()
got = run([blank], popups=[(1, 1)])
checks.append(("a message box first: read, closed, and in the outcome", ("the game said: This item is not available."
                                                                          in got, len(cancels)), (True, 1)))
checks.append(("no picture from before (not checked): bought as before",
               buyer._confirm_bought(None, A, None), "bought"))

# desk1's two real buys that the first rule (a mean difference) missed, 2026-10-14 08:44: the coin box before and after
import cv2  # noqa: E402
fx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "coin_box")
for tag in ("96809_86810", "86810_66811"):
    b0 = cv2.imread(os.path.join(fx, f"{tag}_before.png")).astype(np.int16)
    b1 = cv2.imread(os.path.join(fx, f"{tag}_after.png")).astype(np.int16)
    checks.append((f"a real buy's coin box ({tag.replace('_', ' -> ')}) counts as changed; the same box twice doesn't",
                   (buyer._box_changed(b0, b1), buyer._box_changed(b0, b0.copy())), (True, False)))

# Brahma's buy that changed only 5 of the coin box's pixels (an 8 to a 3: 308,116 -> 303,116, 2026-10-17 22:59): logged
# "sold before the click" and the unit left out of the ledger. Few pixels changed: the mesos read on both sides decide
b0 = cv2.imread(os.path.join(fx, "308116_303116_before.png")).astype(np.int16)
b1 = cv2.imread(os.path.join(fx, "308116_303116_after.png")).astype(np.int16)
checks.append(("an 8 to a 3 (5 pixels): not enough for the pixel rule alone", buyer._box_changed(b0, b1), False))
checks.append(("... the mesos read on both sides went down (308,116 -> 303,116): spent",
               (buyer._box_mesos(b0), buyer._box_mesos(b1)), (308116, 303116)))
frame = np.zeros((768, 1366, 3), np.uint8)
frame[A[1] + 73:A[1] + 88, A[0] - 4:A[0] + 80] = b1.astype(np.uint8)
checks.append(("... buyer._digits_down on the screen after the buy: True", buyer._digits_down(frame, A, b0), True))
checks.append(("... the same box twice: False (nothing changed)",
               buyer._digits_down(frame, A, b1.copy()), False))
frame[A[1] + 73:A[1] + 88, A[0] - 4:A[0] + 80] = b0.astype(np.uint8)
checks.append(("... a few pixels changed but the mesos went UP (303,116 -> 308,116): not a spend",
               buyer._digits_down(frame, A, b1), False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

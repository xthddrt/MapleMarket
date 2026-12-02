"""The quick slots kept hidden (owner, 2026-12-01: "you should click the red arrow down button if you see the popup of the
key and outcome thing. like it shows shift is jump control is feather skill. just like closing the chatbox you should
close this too ... do this at signin"). The panel of 8 keys over the bottom right of the map, above the bar (Shift: Jump,
Ins, Hm, Pup; Ctrl: the feather, Del, End, Pdn) is shown again by a login although new-to-fm's setup hid it once. The
red button at the right end of the bar's icons toggles it: a down arrow while the panel is shown, an up arrow while it's
hidden (mini-5 :6, 2026-12-01: clicked once, the panel gone, the arrow turned up). Called after every login, with the
chat box (login._login_try)."""
import os
import time

import cv2

import shop_reader as sr

T = os.path.join(sr.ROOT, "templates")
DOWN = cv2.imread(os.path.join(T, "quickslot_button_down.png"))   # the panel shown
UP = cv2.imread(os.path.join(T, "quickslot_button_up.png"))       # the panel hidden
REGION = (1020, 690, 1100, 740)   # where the button is (x0, y0, x1, y1): at (1064, 715) on this client
MATCH = 0.9   # (each arrow matches the other at 0.72)


def state(frame):
    """("shown" | "hidden" | None, the button's top-left): None when it isn't seen (e.g. the cursor over it)."""
    x0, y0, x1, y1 = REGION
    area = frame[y0:y1, x0:x1]
    best = None
    for name, tpl in (("hidden", UP), ("shown", DOWN)):
        res = cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, at = cv2.minMaxLoc(res)
        if score >= MATCH and (best is None or score > best[1]):
            best = (name, score, (x0 + at[0], y0 + at[1]))
    return (best[0], best[2]) if best else (None, None)


def keep_hidden(hwnd, log=print, wait_s=0.0):
    """Hide the quick slots if they're shown (the red arrow, then checked; once more if the click didn't take). Returns
    their state after ("hidden", "shown" if they wouldn't, or None if the button isn't seen). Never raises. wait_s: up to
    this long for the button to be drawn (after a login, as the chat box's)."""
    try:
        import store
        for attempt in range(2):
            store.park(hwnd)   # (the cursor off the button: over it, the button isn't seen)
            time.sleep(0.2)
            now, at = state(sr.grab(hwnd))
            until = time.time() + wait_s
            while now is None and time.time() < until:
                time.sleep(0.5)
                now, at = state(sr.grab(hwnd))
            if now != "shown":
                return now
            log("  the quick slots are shown: hiding them (the red arrow)")
            sr.click(hwnd, at[0] + DOWN.shape[1] // 2, at[1] + DOWN.shape[0] // 2, jitter_x=1, jitter_y=1)
            time.sleep(0.5)
        store.park(hwnd)
        time.sleep(0.2)
        return state(sr.grab(hwnd))[0]
    except Exception as e:   # noqa: BLE001  (never stops what called it)
        log(f"  (the quick slots check failed: {type(e).__name__}: {e})")
        return None

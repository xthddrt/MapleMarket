"""The chat box kept minimized (owner, 2026-10-13: "everytime you log in, you get chat box open, i always want it
minimized ... so if you ever see it not minimized you do it"). The toggle at the right end of the chat bar (the owner's
recording, captures/store_setup_20261013_065550): "-" while it's expanded (the pink box of chat lines above the bar,
over the bottom of the map), "+" while it's minimized (one grey line). Called after every login and before each pass
(login.ensure_in_game) and by the shop at each look at its store (money_swap.shop_loop)."""
import os
import time

import cv2

import shop_reader as sr

T = os.path.join(sr.ROOT, "templates")
PLUS = cv2.imread(os.path.join(T, "chat_button_plus.png"))     # minimized
MINUS = cv2.imread(os.path.join(T, "chat_button_minus.png"))   # expanded
REGION = (760, 680, 880, 740)   # where the button is (x0, y0, x1, y1): at (818, 709) on this client
MATCH = 0.9


def state(frame):
    """("expanded" | "minimized" | None, the button's top-left): None when it isn't seen (e.g. the cursor over it)."""
    x0, y0, x1, y1 = REGION
    area = frame[y0:y1, x0:x1]
    best = None
    for name, tpl in (("minimized", PLUS), ("expanded", MINUS)):
        res = cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, at = cv2.minMaxLoc(res)
        if score >= MATCH and (best is None or score > best[1]):
            best = (name, score, (x0 + at[0], y0 + at[1]))
    return (best[0], best[2]) if best else (None, None)


def keep_minimized(hwnd, log=print, wait_s=0.0):
    """Minimize the chat box if it's expanded (its button, then checked; once more if the click didn't take). Returns
    its state after ("minimized", "expanded" if it wouldn't, or None if the button isn't seen). Never raises. wait_s:
    up to this long for the button to be drawn (after a login: the game's messages say it's in a map before the chat
    bar is on the screen, and the box was left expanded; owner, 2026-11-26: "the scrapers don't minimize their chat box
    anymore")."""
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
            if now != "expanded":
                return now
            log("  the chat box is expanded: minimizing it")
            sr.click(hwnd, at[0] + MINUS.shape[1] // 2, at[1] + MINUS.shape[0] // 2, jitter_x=1, jitter_y=1)
            time.sleep(0.5)
        store.park(hwnd)
        time.sleep(0.2)
        return state(sr.grab(hwnd))[0]
    except Exception as e:   # noqa: BLE001  (never stops what called it)
        log(f"  (the chat box check failed: {type(e).__name__}: {e})")
        return None

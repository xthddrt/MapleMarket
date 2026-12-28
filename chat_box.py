"""The chat box kept minimized: a login opens it (owner, 2026-10-13). The toggle at the right end of the chat bar: "-"
while it's expanded (the pink box of chat lines above the bar, over the bottom of the map), "+" while it's minimized
(one grey line). Called after every login and before each pass (login.ensure_in_game) and by the shop at each look at
its store (money_swap.shop_loop). The quick slots' button works the same way (quick_slots.py)."""
import os
import time

import cv2

import shop_reader as sr

T = os.path.join(sr.ROOT, "templates")
PLUS = cv2.imread(os.path.join(T, "chat_button_plus.png"))     # minimized
MINUS = cv2.imread(os.path.join(T, "chat_button_minus.png"))   # expanded
REGION = (760, 680, 880, 740)   # where the button is (x0, y0, x1, y1): at (818, 709) on this client
MATCH = 0.9   # (the quick slots' two arrows match each other at 0.72)


def look(frame, region, looks):
    """(the name of the look of looks {name: picture} the button in region has, its top-left); (None, None) when it isn't
    seen (e.g. the cursor over it)."""
    x0, y0, x1, y1 = region
    best = None
    for name, tpl in looks.items():
        _, score, _, at = cv2.minMaxLoc(cv2.matchTemplate(frame[y0:y1, x0:x1], tpl, cv2.TM_CCOEFF_NORMED))
        if score >= MATCH and (best is None or score > best[1]):
            best = (name, score, (x0 + at[0], y0 + at[1]))
    return (best[0], best[2]) if best else (None, None)


def state(frame):
    """("expanded" | "minimized" | None, the button's top-left)."""
    return look(frame, REGION, {"minimized": PLUS, "expanded": MINUS})


def put_away(hwnd, state, shown, button, doing, what, log, wait_s):
    """The button (its picture) clicked while state says `shown`, then checked; once more if the click didn't take.
    Returns the state after (None if the button isn't seen). Never raises. wait_s: up to this long for the button to be
    drawn (after a login the game's messages say it's in a map before the chat bar is on the screen)."""
    try:
        import store
        for _ in range(2):
            store.park(hwnd)   # (the cursor off the button: over it, the button isn't seen)
            time.sleep(0.2)
            now, at = state(sr.grab(hwnd))
            until = time.time() + wait_s
            while now is None and time.time() < until:
                time.sleep(0.5)
                now, at = state(sr.grab(hwnd))
            if now != shown:
                return now
            log(f"  {doing}")
            sr.click(hwnd, at[0] + button.shape[1] // 2, at[1] + button.shape[0] // 2, jitter_x=1, jitter_y=1)
            time.sleep(0.5)
        store.park(hwnd)
        time.sleep(0.2)
        return state(sr.grab(hwnd))[0]
    except Exception as e:   # noqa: BLE001  (never stops what called it)
        log(f"  (the {what} check failed: {type(e).__name__}: {e})")
        return None


def keep_minimized(hwnd, log=print, wait_s=0.0):
    """Minimize the chat box if it's expanded (put_away). Its state after: "minimized", "expanded" if it wouldn't, None."""
    return put_away(hwnd, state, "expanded", MINUS, "the chat box is expanded: minimizing it", "chat box", log, wait_s)

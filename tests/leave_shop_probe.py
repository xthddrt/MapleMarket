"""Live probe (scheduled task): is a shop window open, and what does LEAVE STORE do? A screenshot before and after each
step in captures/buy_lab/<time>_leave/: a message box (closed if so), the LEAVE STORE button clicked at its middle,
then Esc."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import win32con
import room_crawler as rc
import shop_reader as sr

out = os.path.join(sr.CAPTURE_DIR, "buy_lab", time.strftime("%Y%m%d_%H%M%S") + "_leave")
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)


def shot(name):
    f = sr.grab(hwnd)
    cv2.imwrite(os.path.join(out, name + ".png"), f)
    a, ok = sr.find_anchor(f), rc.popup_ok_button(f)
    print(f"  [{name}] shop open: {a is not None} (anchor {a}); message box: {ok is not None}"
          + (f" '{__import__('buyer')._box_text(f, ok)}'" if ok else ""), flush=True)
    return a, ok


a, ok = shot("0_now")
if ok:
    rc.dismiss_popup(hwnd)
    a, ok = shot("1_after_dismiss")
for k in range(3):
    if a is None:
        break
    sr.click(hwnd, a[0] + rc.LEAVE_STORE[0], a[1] + rc.LEAVE_STORE[1], jitter_x=0, jitter_y=0)
    time.sleep(1.2)
    a, ok = shot(f"{2 + k}_after_leave_click")
    if ok:
        rc.dismiss_popup(hwnd)
        a, ok = shot(f"{2 + k}b_after_dismiss")
if a is not None:
    sr.press_key(win32con.VK_ESCAPE)
    time.sleep(1.2)
    shot("9_after_esc")
print("done", flush=True)

"""Live test (run through the scheduled task): close the open shop window with leave_shop, logging each
step and saving a screenshot after each to captures/leave_probe/."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import win32con
import room_crawler as rc
import shop_reader as sr

out = os.path.join(sr.CAPTURE_DIR, "leave_probe")
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)


def shot(name):
    f = sr.grab(hwnd)
    cv2.imwrite(os.path.join(out, f"{time.strftime('%H%M%S')}_{name}.png"), f)
    print(f"{name}: brightness {f.mean():.0f}, shop window at {sr.find_anchor(f)}", flush=True)
    return f


shot("0_before")
sr.press_key(win32con.VK_ESCAPE)
time.sleep(1.2)
f = shot("1_after_esc")
a = sr.find_anchor(f)
if a:
    sr.click(hwnd, a[0] + rc.LEAVE_STORE[0], a[1] + rc.LEAVE_STORE[1])
    time.sleep(1.5)
    shot("2_after_leave_store_click")

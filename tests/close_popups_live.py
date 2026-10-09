"""Live test (run through the scheduled task): close whatever is open over the room (a player's
CHARACTER INFO window, a game message box, a shop window), the way a room crawl does before each shop.
Screenshots before and after to captures/popups_before.png / popups_after.png."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import room_crawler as rc
import shop_reader as sr

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)


def open_now(frame):
    found = []
    if cv2.minMaxLoc(cv2.matchTemplate(frame, rc.CHARACTER_INFO, cv2.TM_CCOEFF_NORMED))[1] >= 0.9:
        found.append("CHARACTER INFO")
    if rc.popup_ok_button(frame) is not None:
        found.append("message box")
    if sr.find_anchor(frame) is not None:
        found.append("shop window")
    return found


before = sr.grab(hwnd)
cv2.imwrite(os.path.join(sr.CAPTURE_DIR, "popups_before.png"), before)
print("open before:", open_now(before) or "nothing", flush=True)
print("closed CHARACTER INFO:", rc.close_character_info(hwnd), flush=True)
print("closed a message box:", rc.dismiss_popup(hwnd), flush=True)
print("shop window closed (or none):", rc.leave_shop(hwnd), flush=True)
time.sleep(0.3)
after = sr.grab(hwnd)
cv2.imwrite(os.path.join(sr.CAPTURE_DIR, "popups_after.png"), after)
print("open after:", open_now(after) or "nothing", flush=True)

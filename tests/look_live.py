"""Live look (run through the scheduled task): bring the game to the front and save one screenshot to
captures/look.png. Presses nothing."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import shop_reader as sr

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.6)
f = sr.grab(hwnd)
cv2.imwrite(os.path.join(sr.CAPTURE_DIR, "look.png"), f)
print("mean brightness", round(float(f.mean()), 1), "; shop window at", sr.find_anchor(f), flush=True)

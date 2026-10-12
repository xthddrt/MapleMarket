"""Live check of channel.cursor_off_window: open the Change Channel window, rest the cursor on a channel button (as a
double-click leaves it), then read the channel (read_window moves it off first). Reads only; changes nothing."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import channel

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
anchor = channel.open_window(hwnd)
print("window at", anchor)
if anchor:
    for ch in (8, 6):
        x, y, w, h = channel.button_box(anchor, ch)
        left, top, _, _ = sr.client_rect(hwnd)
        sr.move_mouse(left + x + w // 2, top + y + h // 2)
        time.sleep(0.3)
        print(f"cursor on CH.{ch}: read without moving it:", channel.on_channel(sr.grab(hwnd), anchor))
        print("read_window (moves it off first):", channel.read_window(hwnd))
        anchor = channel.open_window(hwnd)
    channel.close_window(hwnd)

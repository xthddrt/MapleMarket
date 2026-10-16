r"""Live (task_args.txt: --script tests\location_by_clicks_live.py): the channel and the map read with mouse clicks only
(channel.read_by_clicks, room_mover.room_by_clicks; owner 2026-10-16: a store set up by hand has its location recorded
too). Prints both; the character doesn't move."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import channel
import room_mover

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
t = time.time()
room = room_mover.room_by_clicks(hwnd)
t_room = time.time() - t
ch = channel.read_by_clicks(hwnd)
print(f"ROOM {room!r} ({t_room:.1f}s), CHANNEL {ch!r} ({time.time() - t - t_room:.1f}s); minimap now "
      f"{room_mover.minimap_state(sr.grab(hwnd), ocr=False)}, channel window open: {channel.find_window(sr.grab(hwnd)) is not None}",
      flush=True)

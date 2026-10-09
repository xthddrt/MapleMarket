"""Live test (run through the scheduled task), starting in the Free Market Entrance:
  1. go into room 2 and try to change channel: must refuse (channels change only in the Entrance)
  2. go out to the Entrance and change to the other channel: must work, opening the window once
  3. change back.
After each change the channel is read once more (a separate check, not part of changing)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel
import room_mover
import shop_reader as sr

opens = [0]
_open = channel.open_window


def counting_open(*a, **k):
    opens[0] += 1
    return _open(*a, **k)


channel.open_window = counting_open
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
start = channel.current_channel(hwnd)
other = 2 if start != 2 else 1
print("on channel", start, "in", room_mover.where_am_i(hwnd), flush=True)

if not room_mover.to_entrance(hwnd) or not room_mover.enter_room(hwnd, 2):
    raise SystemExit("couldn't get into room 2")
opens[0] = 0
refused = not channel.change_channel(hwnd, other)
print(f"1. in room 2, change to {other}: {'refused (correct)' if refused else 'CHANGED (wrong)'}; "
      f"window opened {opens[0]}x", flush=True)

for step, target in ((2, other), (3, start)):
    if not room_mover.to_entrance(hwnd):
        raise SystemExit("couldn't get to the Entrance")
    opens[0] = 0
    t = time.time()
    ok = channel.change_channel(hwnd, target)
    print(f"{step}. Entrance, change to {target}: {'OK' if ok else 'FAILED'} in {time.time() - t:.1f}s, "
          f"window opened {opens[0]}x; check: game reads channel {channel.current_channel(hwnd)}, "
          f"in {room_mover.where_am_i(hwnd)!r}", flush=True)
    if not ok:
        break

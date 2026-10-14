"""Live test (run through the scheduled task), from the Free Market Entrance, the way a full run changes
channel: 1 -> 2 -> ... -> 20 -> 1, then one last read. No extra checks: each change's own read of the
window shows where the previous change landed (recorded in channel_log), and the last read checks the
last change. Counts how often the window opens per change, and times each change."""
import os
import sqlite3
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
first_log = sqlite3.connect(sr.DB_PATH).execute("SELECT COALESCE(MAX(id), 0) FROM channel_log").fetchone()[0] \
    if sqlite3.connect(sr.DB_PATH).execute("SELECT 1 FROM sqlite_master WHERE name = 'channel_log'").fetchone() else 0
print("start in", room_mover.where_am_i(hwnd, fresh=True), flush=True)
for target in list(range(1, 21)) + [1]:
    opens[0] = 0
    t = time.time()
    ok = room_mover.to_entrance(hwnd) and channel.change_channel(hwnd, target)
    print(f"to {target:>2}: {'OK' if ok else 'FAILED'} in {time.time() - t:.1f}s, window opened {opens[0]}x", flush=True)
    if not ok or channel.MISMATCHES:
        break
opens[0] = 0
print(f"last read: channel {channel.current_channel(hwnd)} (window opened {opens[0]}x)", flush=True)
log = sqlite3.connect(sr.DB_PATH).execute("SELECT event, channel, expected FROM channel_log WHERE id > ? ORDER BY id",
                                          (first_log,)).fetchall()
reads = [(e, ch, exp) for e, ch, exp in log if e != "changed"]
print("reads of the window (event, showed, expected):", reads, flush=True)
print("all changes landed where intended" if not channel.MISMATCHES and all(e == "read" for e, _, _ in reads)
      else f"MISMATCHES: {channel.MISMATCHES}", flush=True)

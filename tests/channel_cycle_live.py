"""Live test (run through the scheduled task), from the Free Market Entrance, the way a full run changes
channel: 1 -> 2 -> ... -> 40 -> 1 (channel.CHANNELS), then one last read. A channel that refuses (full or busy) is
tried again every RETRY_S until it lets us in (owner, 2026-11-09: "if a channel fails. just keep trying until you get
in"). No extra checks: each change's own read of the window shows where the previous change landed (recorded in
channel_log), and the last read checks the last change. Counts how often the window opens per change, and times each
change.

    task_runner.py --script tests/channel_cycle_live.py
"""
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
RETRY_S = 3
print("start in", room_mover.where_am_i(hwnd, fresh=True), flush=True)
tries_all = {}
for target in list(range(1, channel.CHANNELS + 1)) + [1]:
    opens[0] = 0
    t, tries = time.time(), 0
    while True:
        tries += 1
        if room_mover.to_entrance(hwnd) and channel.change_channel(hwnd, target):
            break
        print(f"   {target:>2}: not in (try {tries}); trying again in {RETRY_S}s", flush=True)
        time.sleep(RETRY_S)
    tries_all[target] = tries
    print(f"to {target:>2}: OK in {time.time() - t:.1f}s, {tries} {'try' if tries == 1 else 'tries'}, window opened "
          f"{opens[0]}x" + (f"; mismatches so far {channel.MISMATCHES}" if channel.MISMATCHES else ""), flush=True)
print(f"every channel reached; retried: {({c: n for c, n in tries_all.items() if n > 1}) or 'none'}", flush=True)
opens[0] = 0
print(f"last read: channel {channel.current_channel(hwnd)} (window opened {opens[0]}x)", flush=True)
log = sqlite3.connect(sr.DB_PATH).execute("SELECT event, channel, expected FROM channel_log WHERE id > ? ORDER BY id",
                                          (first_log,)).fetchall()
reads = [(e, ch, exp) for e, ch, exp in log if e != "changed"]
print("reads of the window (event, showed, expected):", reads, flush=True)
print("all changes landed where intended" if not channel.MISMATCHES and all(e == "read" for e, _, _ in reads)
      else f"MISMATCHES: {channel.MISMATCHES}", flush=True)

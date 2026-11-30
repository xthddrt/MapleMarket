"""Live, on a scraper's display with its runner paused (owner, 2026-11-30: "test it on one of the runners scrapers ...
make sure it works before full deploy"): each room entered from the Entrance (a walk-in), left, and at once entered
again from its portal (the rush begins on the portal: 60% missed with the 0.06-0.10 s taps). Counts the rushes that got
in at the first try (no "rush missed", no careful way) and their times.

    cd <scraper checkout>; DISPLAY=:6 MM_NESTED=1 .venv/bin/python tests/rush_hold_live.py [rooms, e.g. 1,2,3]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

rooms = [int(x) for x in sys.argv[1].split(",")] if len(sys.argv) > 1 else list(range(1, 12))
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
room_crawler.leave_shop(hwnd)
room_crawler.dismiss_popup(hwnd)
print("stand + 3 taps in this code:", hasattr(rm, "RUSH_TAPS"), flush=True)
print("to the Entrance:", rm.to_entrance(hwnd), flush=True)
res = {"walk-in": [], "back in": []}


def entry(kind, room):
    lines = []
    t = time.time()
    ok = rm.enter_room(hwnd, room, log=lines.append, leave_if_empty=False)
    took = time.time() - t
    time.sleep(2.0)   # (a scraper's pace: a moment in the room)
    first = bool(ok) and not any("rush missed" in x or "careful way" in x for x in lines)
    res[kind].append((room, first, took))
    print(f"{kind:8s} room {room:2d}: {'first try' if first else 'MISSED' if ok else 'NOT IN'} {took:4.1f}s",
          [x.strip() for x in lines if "rush" in x], flush=True)
    return ok


for room in rooms:
    if not entry("walk-in", room):
        print("  to the Entrance:", rm.to_entrance(hwnd), flush=True)
        continue
    if not rm.leave_room(hwnd, log=lambda m: None):
        print("  couldn't leave; to the Entrance:", rm.to_entrance(hwnd), flush=True)
        continue
    if entry("back in", room):
        rm.leave_room(hwnd, log=lambda m: None)
    else:
        print("  to the Entrance:", rm.to_entrance(hwnd), flush=True)
for kind, v in res.items():
    if v:
        print(f"{kind}: {sum(f for _, f, _ in v)} of {len(v)} at the first try; mean {sum(t for _, _, t in v) / len(v):.1f}s",
              flush=True)

"""Live, on a scraper's display with its runner paused (owner, 2026-11-30: "live test different variations of press up
logic to see what is the best"): straight back into the room just left (the rush begins on its portal), each try one
way of pressing Up, the ways taken in turn:

    today   enter_room as it is (walk at the spot, Up taps 0.06-0.10 s apart; on the spot: one press)
    3 taps  stand, 3 taps 0.15 s apart from at once
    wait+3  stand, 0.2 s, then 3 taps 0.15 s apart
    fast    stand, taps every 0.04 s up to 1 s (what a held key's repeats look like)

A try's time runs from leave_room's return to the client's "enter portal" (the careful way's included for a miss).

    cd <scraper checkout>; DISPLAY=:6 MM_NESTED=1 .venv/bin/python tests/rush_variants_live.py [tries per way, default 8]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
WAYS = ["today", "3 taps", "wait+3", "fast"]
PLAN = {"3 taps": (0.0, 3, 0.15), "wait+3": (0.2, 3, 0.15), "fast": (0.0, 25, 0.04)}   # (wait, taps, apart)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
room_crawler.leave_shop(hwnd)
room_crawler.dismiss_popup(hwnd)
print("to the Entrance:", rm.to_entrance(hwnd), flush=True)
res = {w: [] for w in WAYS}


def stand_and_tap(room, wait, n, apart, t_back):
    """Up tapped n times `apart` s from tap start to tap start, after `wait`, where we stand. (first try, taps used)"""
    rm.set_minimap(hwnd, "compact")
    rm.find_dot(hwnd)
    t0 = time.time()
    arrived = rm._through_portal(t0)
    time.sleep(wait)
    for i in range(n):
        t_tap = time.time()
        sr.key_down("up")
        time.sleep(0.02 if apart < 0.1 else 0.07)
        sr.key_up("up")
        while time.time() < t_tap + apart:
            if arrived(sr.grab(hwnd)):
                break
            time.sleep(0.005)
        if arrived(sr.grab(hwnd)):
            return True, i + 1, t0
    end = time.time() + 0.6
    while time.time() < end:
        if arrived(sr.grab(hwnd)):
            return True, n, t0
        time.sleep(0.02)
    return False, n, t0


rooms = [1, 2, 3, 4, 5, 6, 8, 9, 10, 11]
room = rooms[0]
inside = rm.enter_room(hwnd, room, log=lambda m: None, leave_if_empty=False)
k = 0
while min(len(v) for v in res.values()) < N and k < 6 * N:
    way = WAYS[k % len(WAYS)]
    if not inside:
        room = rooms[k % len(rooms)]
        inside = rm.enter_room(hwnd, room, log=lambda m: None, leave_if_empty=False)
        if not inside:
            print("  couldn't get into a room; to the Entrance:", rm.to_entrance(hwnd), flush=True)
            k += 1
            continue
    time.sleep(2.0)   # (a scraper's pace: a moment in the room)
    if not rm.leave_room(hwnd, log=lambda m: None):
        print("  couldn't leave; to the Entrance:", rm.to_entrance(hwnd), flush=True)
        inside = False
        k += 1
        continue
    t_back = time.time()
    lines = []
    if way == "today":
        ok = rm.enter_room(hwnd, room, log=lines.append, leave_if_empty=False)
        first = bool(ok) and not any("rush missed" in x or "careful way" in x for x in lines)
        taps, took = None, time.time() - t_back
        inside = bool(ok)
    else:
        first, taps, t0 = stand_and_tap(room, *PLAN[way], t_back)
        took = time.time() - t_back
        if first:
            inside = rm._new_map_after_rush(hwnd, room, t0, lambda m: None, settle=0.4)
        else:
            inside = bool(rm.enter_room(hwnd, room, log=lines.append, leave_if_empty=False))
            took = time.time() - t_back
    res[way].append((first, took))
    print(f"{way:7s} room {room:2d}: {'first try' if first else 'MISSED'}"
          + (f" on tap {taps}" if first and taps else "") + f", in {took:.2f}s after leaving", flush=True)
    k += 1
    if k % len(WAYS) == 0:   # (another room now and then)
        rm.leave_room(hwnd, log=lambda m: None)
        room = rooms[(k // len(WAYS)) % len(rooms)]
        inside = rm.enter_room(hwnd, room, log=lambda m: None, leave_if_empty=False)
print()
for w in WAYS:
    v = res[w]
    if v:
        ok = [t for f, t in v if f]
        print(f"{w:7s}: {len(ok)} of {len(v)} at the first try; mean time to the room {sum(t for _, t in v) / len(v):.2f}s"
              + (f" (first tries {sum(ok) / len(ok):.2f}s)" if ok else ""), flush=True)

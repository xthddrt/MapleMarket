"""Live diagnostics for the rooms 7-11 routes (owner, 2026-10-18): (1) how far a tap of the arrow moves us, in screen px,
measured against a store's sign (the view scrolls with us; a sign stands still in the room); (2) the jump from the bottom
onto the rock (room_mover._jump_onto_rock), every frame saved with our dot, to see why it ends at the ladder's foot.
Starts at the room's entrance (minimap open); ends back there.

    task_args.txt: --script tests\\move_calib_live.py <room>
"""
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import room_mover as rm
import room_crawler as rc
import store

room = int(sys.argv[1])
out = os.path.join(sr.CAPTURE_DIR, "move_calib_" + time.strftime("%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.3)


def our_x_in_room(track):
    """Our name tag's x relative to the tracked sign (screen px; + = right of it): our position in the room."""
    pic, ox, oy, sy = track
    f = sr.grab(hwnd)
    me = store.name_tag(f)
    y0 = max(0, sy - 80)
    r = cv2.matchTemplate(f[y0:sy + 80], pic, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(r)
    if me is None or best < 0.7:
        return None
    return me[0] - (at[0] + ox)


try:
    rm.show_room_minimap(hwnd)
    rm._drop(hwnd, room, "bottom")
    rm.fast_walk_to_x(hwnd, 45.5)
    f = sr.grab(hwnd)
    me = store.name_tag(f)
    pts = [rc.STANDS_FOR.get(q, q) for q in rc.find_shops(f)]
    sx, sy = min([p for p in pts if 70 <= me[1] - p[1] <= 120], key=lambda p: abs(p[0] - me[0]))
    track = (f[max(0, sy - 12):sy + 12, max(0, sx - 20):sx + 20].copy(), sx - max(0, sx - 20), sy - max(0, sy - 12), sy)
    print(f"tracking the sign at ({sx}, {sy}); our tag {me}", flush=True)
    for key in ("left", "right"):
        for dur in (0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10, 0.12, 0.15):
            a = our_x_in_room(track)
            sr.key_down(key)
            time.sleep(dur)
            sr.key_up(key)
            time.sleep(0.4)
            b = our_x_in_room(track)
            print(f"tap {key} {dur:.2f}s: {a} -> {b} ({None if a is None or b is None else b - a:+} px)", flush=True)
    # the slide after a walk at full speed let go
    for key in ("left", "right"):
        sr.key_down(key)
        time.sleep(0.8)
        a = our_x_in_room(track)
        sr.key_up(key)
        time.sleep(0.5)
        b = our_x_in_room(track)
        print(f"full speed {key}, let go: at {a}, stopped at {b} ({None if a is None or b is None else b - a:+} px)",
              flush=True)
    # the jump onto the rock, frame by frame
    rm.fast_walk_to_x(hwnd, 40.5)
    t0 = time.time()
    sr.key_down("right")
    try:
        at = rm._wait_dot(hwnd, lambda q: q[0] >= rm.ROCK_JUMP_X, 4.0)
        sr.press_key("shift")
        tj = time.time()
        upped = False
        while time.time() - tj < 1.5:
            if not upped and time.time() - tj >= 0.2:
                sr.key_down("up")
                upped = True
            f = sr.grab(hwnd)
            d = rm.room_dot(f)
            name = f"{time.time() - t0:05.2f}s_{'up' if upped else '--'}_{d}.jpg".replace(", ", "_").replace("(", "").replace(")", "")
            cv2.imwrite(os.path.join(out, name), f, [cv2.IMWRITE_JPEG_QUALITY, 85])
            print(f"  {time.time() - tj:4.2f}s after the jump: dot {d} (up {'held' if upped else 'not yet'})", flush=True)
            time.sleep(0.03)
    finally:
        sr.key_up("up")
        sr.key_up("right")
    print(f"jumped at {at}; now {rm._still_dot(hwnd)}; frames in {out}", flush=True)
    print("back:", rm.back_to_room_entrance(hwnd, room, keep_minimap=True), flush=True)
finally:
    sr.release_keys()

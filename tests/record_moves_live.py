"""(HOVER mode, logs/record_hover.txt present: the cursor's position in the game window logged whenever it moves, and a
frame saved whenever the cursor moved or the game changed, at most FRAME_S apart: the owner showing how to hover an
inventory slot so its tooltip reads, 2026-10-13: "as if you slightly shift where you hover as long as you are in the
item square you will have a slightly different background and thus possibly a tooltip success".)

Live recording of the owner moving the character between a Free Market room's floors (owner, 2026-10-13: "lets do
upper floors with portal. let me know when you are recording and i'll show you how to use it"): for DURATION_S, while
the owner plays, every key's press AND release (so how long each was held), our dot on the room's minimap
(room_mover.room_dot: needs the minimap open) about 6 times a second, and the game window saved while a key is held and
for a moment after (JPEG). Presses and clicks nothing. Stops early when logs/record_stop.txt appears.
Output: captures/moves_<time>/ (frames + events.jsonl)."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import win32api
import win32con
import win32gui
import shop_reader as sr
import room_mover as rm

DURATION_S = 60 * float(sys.argv[1]) if len(sys.argv) > 1 else 20 * 60   # (minutes on the command line)
SAMPLE_S = 0.16        # the dot (or, hovering, the cursor) looked at this often (game in front)
FRAME_S = 0.33         # a frame saved this often while moving
AFTER_S = 1.5          # ...and for this long after the last key is let go
STOP = os.path.join(sr.ROOT, "logs", "record_stop.txt")
out = os.path.join(sr.CAPTURE_DIR, "moves_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
if os.path.exists(STOP):
    os.remove(STOP)
HOVER = os.path.exists(os.path.join(sr.ROOT, "logs", "record_hover.txt"))
hwnd = sr.find_game_window()
events = open(os.path.join(out, "events.jsonl"), "w", encoding="utf-8")
KEYS = {win32con.VK_LEFT: "left", win32con.VK_RIGHT: "right", win32con.VK_UP: "up", win32con.VK_DOWN: "down",
        win32con.VK_SHIFT: "shift", win32con.VK_LSHIFT: "lshift", win32con.VK_RSHIFT: "rshift",
        win32con.VK_CONTROL: "ctrl", win32con.VK_MENU: "alt", win32con.VK_SPACE: "space", win32con.VK_RETURN: "enter",
        win32con.VK_ESCAPE: "esc", win32con.VK_TAB: "tab", win32con.VK_DELETE: "delete", win32con.VK_HOME: "home",
        win32con.VK_END: "end", win32con.VK_PRIOR: "page up", win32con.VK_NEXT: "page down", win32con.VK_INSERT: "insert"}
KEYS.update({c: chr(c) for c in range(0x30, 0x3A)})
KEYS.update({c: chr(c) for c in range(0x41, 0x5B)})
for i in range(1, 13):
    KEYS[getattr(win32con, f"VK_F{i}")] = f"f{i}"
BUTTONS = {win32con.VK_LBUTTON: "left click", win32con.VK_RBUTTON: "right click"}
t0 = time.time()
down, n_saved = {}, 0


def log(rec):
    rec["t"] = round(time.time() - t0, 2)
    rec["clock"] = time.strftime("%H:%M:%S")
    events.write(json.dumps(rec) + "\n")
    events.flush()


def shot():
    """The game window as it is (not sr.grab: that waits for the game to be in front; never take over the PC)."""
    return sr.gio.capture(hwnd, sr.client_rect(hwnd))


print(f"RECORDING moves for {DURATION_S // 60} min into {out} (stop early: create {STOP})", flush=True)
next_sample, next_frame, moving_until, last_dot, last_cur, last_f = 0.0, 0.0, 0.0, None, None, None
while time.time() - t0 < DURATION_S and not os.path.exists(STOP):
    now = time.time()
    front = win32gui.GetForegroundWindow() == hwnd
    left, top, _, _ = sr.client_rect(hwnd)
    for vk, name in {**BUTTONS, **(KEYS if front else {})}.items():
        pressed = win32api.GetAsyncKeyState(vk) & 0x8000
        if pressed and vk not in down:
            down[vk] = now
            rec = {"event": "down", "key": name}
            if vk in BUTTONS:
                x, y = win32api.GetCursorPos()
                rec.update(x=x - left, y=y - top, game_in_front=front)
            log(rec)
        elif not pressed and vk in down:
            log({"event": "up", "key": name, "held_s": round(now - down.pop(vk), 3)})
    if down:
        moving_until = now + AFTER_S
    if front and now >= next_sample:
        next_sample = now + SAMPLE_S
        try:
            f = shot()
        except Exception as e:
            log({"error": str(e)})
            time.sleep(0.5)
            continue
        if HOVER:
            cx, cy = win32api.GetCursorPos()
            cur = (cx - left, cy - top)
            changed = last_f is None or last_f.shape != f.shape or float(abs(f[::4, ::4].astype(int) - last_f[::4, ::4]).mean()) > 0.5
            if cur != last_cur:
                log({"cursor": cur})
            if (cur != last_cur or changed) and now >= next_frame:
                next_frame = now + FRAME_S
                n_saved += 1
                name = f"{now - t0:07.2f}s.jpg"
                cv2.imwrite(os.path.join(out, name), f, [cv2.IMWRITE_JPEG_QUALITY, 92])
                log({"frame": name, "cursor": cur})
                last_f = f
            last_cur = cur
            time.sleep(0.01)
            continue
        dot = rm.room_dot(f)
        dot = None if dot is None else (round(dot[0], 1), round(dot[1], 1))
        if dot != last_dot:
            log({"dot": dot, "keys": sorted(KEYS.get(v, BUTTONS.get(v)) for v in down)})
            last_dot = dot
        if now < moving_until and now >= next_frame:
            next_frame = now + FRAME_S
            n_saved += 1
            name = f"{now - t0:07.2f}s.jpg"
            cv2.imwrite(os.path.join(out, name), f, [cv2.IMWRITE_JPEG_QUALITY, 80])
            log({"frame": name, "dot": dot})
    time.sleep(0.01)
events.close()
print(f"DONE: {n_saved} frames and the events in {out}", flush=True)

"""Live recording (owner, 2026-10-11 night: "screen record ... as i set up the store myself so you can automate it"):
for DURATION_S, while the owner works the game by hand, save the game window whenever it changes (JPEG) and around
every click, and log every mouse click (position in the game window) and key press made while the game is in front,
with times. Presses and clicks nothing. Output: captures/store_setup_<time>/ (frames + events.jsonl)."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
import win32api
import win32con
import win32gui
import shop_reader as sr

DURATION_S = 10 * 60
FRAME_S = 0.4            # look at the game this often
CHANGE_FRAC = 0.004      # save a frame when this share of its pixels changed since the last one saved
out = os.path.join(sr.CAPTURE_DIR, "store_setup_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
events = open(os.path.join(out, "events.jsonl"), "w", encoding="utf-8")
KEYS = {win32con.VK_RETURN: "enter", win32con.VK_ESCAPE: "esc", win32con.VK_BACK: "backspace", win32con.VK_TAB: "tab",
        win32con.VK_SPACE: "space", win32con.VK_LEFT: "left", win32con.VK_RIGHT: "right", win32con.VK_UP: "up",
        win32con.VK_DOWN: "down", win32con.VK_SHIFT: "shift", win32con.VK_CONTROL: "ctrl", win32con.VK_MENU: "alt",
        win32con.VK_DELETE: "delete"}
KEYS.update({c: chr(c) for c in range(0x30, 0x3A)})            # digits
KEYS.update({c: chr(c) for c in range(0x41, 0x5B)})            # letters
for i in range(1, 13):
    KEYS[getattr(win32con, f"VK_F{i}")] = f"f{i}"
for i in range(10):   # the number pad (prices were typed on it: the first recording missed them)
    KEYS[getattr(win32con, f"VK_NUMPAD{i}")] = f"numpad {i}"
KEYS.update({win32con.VK_DECIMAL: "numpad .", win32con.VK_ADD: "numpad +", win32con.VK_SUBTRACT: "numpad -",
             0xBC: ",", 0xBE: ".", win32con.VK_HOME: "home", win32con.VK_END: "end",
             win32con.VK_PRIOR: "page up", win32con.VK_NEXT: "page down", win32con.VK_INSERT: "insert"})
BUTTONS = {win32con.VK_LBUTTON: "left click", win32con.VK_RBUTTON: "right click"}
t0 = time.time()
last_saved, n_saved, burst_until = None, 0, 0.0
down = set()


def log(rec):
    rec["t"] = round(time.time() - t0, 2)
    rec["clock"] = time.strftime("%H:%M:%S")
    events.write(json.dumps(rec) + "\n")
    events.flush()


def shot():
    """The game window as it is (sr.gio.capture directly: sr.grab waits for the game to be in front and is never
    to take over the PC while the owner plays)."""
    return sr.gio.capture(hwnd, sr.client_rect(hwnd))


def save(frame, why):
    global last_saved, n_saved
    n_saved += 1
    name = f"{time.time() - t0:07.2f}s_{why}.jpg".replace(" ", "_")
    cv2.imwrite(os.path.join(out, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    last_saved = frame
    log({"frame": name, "why": why})


print(f"RECORDING for {DURATION_S // 60} min into {out}: set up the store now", flush=True)
next_frame = 0.0
while time.time() - t0 < DURATION_S:
    now = time.time()
    front = win32gui.GetForegroundWindow() == hwnd
    left, top, _, _ = sr.client_rect(hwnd)
    for vk, name in {**BUTTONS, **(KEYS if front else {})}.items():
        pressed = win32api.GetAsyncKeyState(vk) & 0x8000
        if pressed and vk not in down:
            down.add(vk)
            if vk in BUTTONS:
                x, y = win32api.GetCursorPos()
                log({"event": name, "x": x - left, "y": y - top, "game_in_front": front})
                burst_until = now + 1.2   # frames around every click
                if front:
                    try:
                        save(shot(), f"before_{name}")
                    except Exception:
                        pass
            else:
                log({"event": "key", "key": name})
        elif not pressed and vk in down:
            down.discard(vk)
    if now >= next_frame and front:
        next_frame = now + (0.15 if now < burst_until else FRAME_S)
        try:
            f = shot()
        except Exception as e:
            log({"error": str(e)})
            time.sleep(0.5)
            continue
        if last_saved is None or last_saved.shape != f.shape or \
                (np.abs(f.astype(np.int16) - last_saved.astype(np.int16)).max(axis=2) > 24).mean() > CHANGE_FRAC or now < burst_until:
            save(f, "change" if now >= burst_until else "after_click")
    time.sleep(0.02)
events.close()
print(f"DONE: {n_saved} frames and the events in {out}", flush=True)

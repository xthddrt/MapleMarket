"""Live recording on the Mac (owner, 2026-10-12: "a new thing popped up ... record it as you see how i resolve it"):
while the owner works the game by hand, save the game window whenever it changes (JPEG) and right after every click,
and log every mouse click (position in the game window) and key press, with times. Presses and clicks nothing.
The Mac counterpart of record_store_setup_live.py (Windows). Stops after DURATION_S, or when stop_recording.txt
appears in the repository folder. Output: captures/recording_<time>/ (frames + events.jsonl).

    .venv/bin/python tests/record_steps_mac_live.py [minutes]
"""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
from pynput import keyboard, mouse

import game_io as gio
import shop_reader as sr

DURATION_S = 60 * float(sys.argv[1]) if len(sys.argv) > 1 else 10 * 60
FRAME_S = 0.4            # look at the game this often
CHANGE_FRAC = 0.004      # save a frame when this share of its pixels changed since the last one saved
STOP_FILE = os.path.join(sr.ROOT, "stop_recording.txt")
out = os.path.join(sr.CAPTURE_DIR, "recording_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
events = open(os.path.join(out, "events.jsonl"), "w", encoding="utf-8")
lock = threading.Lock()
t0 = time.time()
state = {"last": None, "n": 0, "snap": 0.0}


def grab():
    """The game window as it is (whatever is in front: nothing is clicked to bring it forward)."""
    try:
        return gio.capture(hwnd, gio.client_rect(hwnd))
    except Exception:
        return None


def save(frame, why):
    state["n"] += 1
    name = f"{state['n']:04d}_{time.time() - t0:07.2f}s_{why}.jpg"
    cv2.imwrite(os.path.join(out, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    state["last"] = frame
    return name


def log(ev):
    with lock:
        ev = dict(ev, t=round(time.time() - t0, 2), front=gio.foreground_title())
        events.write(json.dumps(ev) + "\n")
        events.flush()
        print(json.dumps(ev), flush=True)


def on_click(x, y, button, pressed):
    if not pressed:
        return
    try:
        rect = gio.client_rect(hwnd)   # (x, y, width, height) of the game's client area, in screen points
    except RuntimeError:   # (the game window is gone, e.g. force-quit: the click is logged without a game position)
        rect = (0, 0, 0, 0)
    gx, gy = round(x - rect[0]), round(y - rect[1])
    inside = 0 <= gx < rect[2] and 0 <= gy < rect[3]
    log({"click": str(button).split(".")[-1], "game_xy": [gx, gy] if inside else None, "screen_xy": [round(x), round(y)]})
    state["snap"] = time.time() + 0.6   # (the frame right after the click, whatever changed)


def on_key(key):
    k = getattr(key, "char", None) or str(key).split(".")[-1]
    log({"key": k})


print(f"recording to {out} for {DURATION_S / 60:.0f} min (or until {STOP_FILE} appears); clicks and keys are logged, "
      f"nothing is pressed", flush=True)
f = grab()
if f is not None:
    save(f, "start")
mouse.Listener(on_click=on_click).start()
keyboard.Listener(on_press=on_key).start()
while time.time() - t0 < DURATION_S and not os.path.exists(STOP_FILE):
    time.sleep(FRAME_S)
    f = grab()
    if f is None:
        continue
    last = state["last"]
    after_click = state["snap"] and time.time() >= state["snap"]
    changed = last is None or last.shape != f.shape or \
        np.count_nonzero(cv2.absdiff(f, last).max(axis=2) > 24) > CHANGE_FRAC * f.shape[0] * f.shape[1]
    if changed or after_click:
        name = save(f, "click" if after_click else "change")
        if after_click:
            state["snap"] = 0.0
        log({"frame": name})
if os.path.exists(STOP_FILE):
    os.remove(STOP_FILE)
f = grab()
if f is not None:
    save(f, "end")
print(f"done: {state['n']} frames in {out}", flush=True)

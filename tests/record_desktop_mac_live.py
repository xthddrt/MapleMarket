"""Live recording of the whole Mac screen (owner, 2026-10-14: "track what i do next with recordings and screenshots so
you learn what to do in terms of fixing a server down issue": close the game and the Nexon launcher, open the launcher,
sign in with Google, pick the Mac's account, Play MapleStory Classic, log in). Unlike record_steps_mac_live.py (the
game window only), this saves the whole screen, since the steps go through the launcher and the browser.

Saves a frame whenever the screen changes and right after every click; logs every click (screen position, the app in
front). Keys: which key only while the game is in front; elsewhere only that a key was pressed (a sign-in page's
typing is never recorded). Presses and clicks nothing. Stops after DURATION_S or when stop_recording.txt appears.
Output: captures/desktop_<time>/ (frames + events.jsonl).

    .venv/bin/python tests/record_desktop_mac_live.py [minutes]
"""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import mss
import numpy as np
from pynput import keyboard, mouse

import game_io as gio
import shop_reader as sr

DURATION_S = 60 * float(sys.argv[1]) if len(sys.argv) > 1 else 20 * 60
FRAME_S = 0.5
CHANGE_FRAC = 0.003
STOP_FILE = os.path.join(sr.ROOT, "stop_recording.txt")
out = os.path.join(sr.CAPTURE_DIR, "desktop_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
events = open(os.path.join(out, "events.jsonl"), "w", encoding="utf-8")
lock = threading.Lock()
t0 = time.time()
state = {"last": None, "n": 0, "snap": 0.0}
grabber = {"s": None}


def grab():
    if grabber["s"] is None:
        grabber["s"] = mss.mss()
    s = grabber["s"]
    return cv2.cvtColor(np.array(s.grab(s.monitors[1])), cv2.COLOR_BGRA2BGR)


def front():
    try:
        return gio.foreground_title()
    except Exception:   # noqa: BLE001
        return None


def save(frame, why):
    state["n"] += 1
    name = f"{state['n']:04d}_{time.time() - t0:07.2f}s_{why}.jpg"
    cv2.imwrite(os.path.join(out, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    state["last"] = frame
    return name


def log(ev):
    with lock:
        ev = dict(ev, t=round(time.time() - t0, 2), front=front())
        events.write(json.dumps(ev) + "\n")
        events.flush()
        print(json.dumps(ev), flush=True)


def on_click(x, y, button, pressed):
    if pressed:
        log({"click": str(button).split(".")[-1], "screen_xy": [round(x), round(y)]})
        state["snap"] = time.time() + 0.7


def on_key(key):
    f = front() or ""
    if "MapleStory" in f and "Launcher" not in f:
        log({"key": getattr(key, "char", None) or str(key).split(".")[-1]})
    else:
        log({"key": "(a key, not recorded outside the game)"})


print(f"recording the whole screen to {out} for {DURATION_S / 60:.0f} min (or until {STOP_FILE} appears)", flush=True)
mouse.Listener(on_click=on_click).start()
keyboard.Listener(on_press=on_key).start()
save(grab(), "start")
while time.time() - t0 < DURATION_S and not os.path.exists(STOP_FILE):
    time.sleep(FRAME_S)
    f = grab()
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
save(grab(), "end")
print(f"done: {state['n']} frames in {out}", flush=True)

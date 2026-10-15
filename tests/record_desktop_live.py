"""Live recording of the whole Windows desktop while the owner fixes something by hand (owner, 2026-10-14: "please record
what i do next as that will be what you do to fix the issue": AMWF's 'This account has not been verified' box at the
game's channel screen). For DURATION_S: the screen saved whenever it changes (JPEG, half size), and every mouse click
logged with its screen position and the window in front (its title), with times. Keys: only Enter, Esc, Tab, the
arrows, Backspace, Delete, Space and the F-keys are logged by name; letters and digits never are (only that some typing
happened, counted), so nothing typed (a password, a code) is recorded. Presses and clicks nothing. Stops early when
logs/record_stop.txt appears. Output: captures/desktop_<time>/ (frames + events.jsonl)."""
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
from PIL import ImageGrab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DURATION_S = 30 * 60
FRAME_S = 0.5
CHANGE_FRAC = 0.003
STOP = os.path.join(ROOT, "logs", "record_stop.txt")
grab_failed = [False]
out = os.path.join(ROOT, "captures", "desktop_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
if os.path.exists(STOP):
    os.remove(STOP)
events = open(os.path.join(out, "events.jsonl"), "w", encoding="utf-8")
NAMED = {win32con.VK_RETURN: "enter", win32con.VK_ESCAPE: "esc", win32con.VK_TAB: "tab", win32con.VK_BACK: "backspace",
         win32con.VK_DELETE: "delete", win32con.VK_SPACE: "space", win32con.VK_LEFT: "left", win32con.VK_RIGHT: "right",
         win32con.VK_UP: "up", win32con.VK_DOWN: "down"}
NAMED.update({win32con.VK_F1 + i: f"f{i + 1}" for i in range(12)})
TYPED = list(range(0x30, 0x3A)) + list(range(0x41, 0x5B)) + list(range(0x60, 0x70)) + list(range(0xBA, 0xC1)) + \
    list(range(0xDB, 0xE0))   # (letters, digits, numpad, punctuation: counted, never named)
BUTTONS = {win32con.VK_LBUTTON: "left", win32con.VK_RBUTTON: "right"}


def log(kind, **kw):
    events.write(json.dumps(dict(t=round(time.time() - t0, 2), at=time.strftime("%H:%M:%S"), kind=kind, **kw)) + "\n")
    events.flush()


def front():
    try:
        return win32gui.GetWindowText(win32gui.GetForegroundWindow())
    except Exception:   # noqa: BLE001
        return ""


def shot(tag):
    img = cv2.cvtColor(np.array(ImageGrab.grab(all_screens=True)), cv2.COLOR_RGB2BGR)
    small = cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    name = f"{time.time() - t0:07.1f}_{tag}.jpg"
    cv2.imwrite(os.path.join(out, name), small, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return small, name


t0 = time.time()
print(f"recording the desktop to {out} for {DURATION_S // 60} min (stop: create {STOP})", flush=True)
log("start", window=front())
last, _ = shot("start")
down, typed, last_front, next_frame = set(), 0, front(), 0.0
while time.time() - t0 < DURATION_S and not os.path.exists(STOP):
    now = time.time()
    for vk, name in list(BUTTONS.items()) + list(NAMED.items()):
        pressed = bool(win32api.GetAsyncKeyState(vk) & 0x8000)
        if pressed and vk not in down:
            down.add(vk)
            if vk in BUTTONS:
                x, y = win32api.GetCursorPos()
                _, fname = shot(f"click_{name}")
                log("click", button=name, x=x, y=y, window=front(), frame=fname)
            else:
                log("key", key=name, window=front())
        elif not pressed and vk in down:
            down.discard(vk)
    n = sum(1 for vk in TYPED if win32api.GetAsyncKeyState(vk) & 0x0001)
    if n:
        typed += n
        log("typing", keys=n, window=front())   # (how many, never which)
    w = front()
    if w != last_front:
        last_front = w
        log("window", window=w)
    if now >= next_frame:
        next_frame = now + FRAME_S
        try:   # (a Windows security prompt (UAC) blocks screen grabs: noted, the recording goes on)
            img = cv2.cvtColor(np.array(ImageGrab.grab(all_screens=True)), cv2.COLOR_RGB2BGR)
        except OSError:
            img = None
            if not grab_failed[0]:
                log("grab_failed", note="screen grab refused (a Windows security prompt is up?)", window=w)
            grab_failed[0] = True
        if img is not None:
            grab_failed[0] = False
            small = cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            if small.shape != last.shape or float((np.abs(small.astype(np.int16) - last).max(axis=2) > 25).mean()) > CHANGE_FRAC:
                name = f"{now - t0:07.1f}_frame.jpg"
                cv2.imwrite(os.path.join(out, name), small, [cv2.IMWRITE_JPEG_QUALITY, 80])
                last = small
                log("frame", frame=name, window=w)
    time.sleep(0.02)
log("end", typed_keys=typed)
events.close()
print(f"recording ended: {len(os.listdir(out)) - 1} frames in {out}", flush=True)

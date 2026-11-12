"""Records what happens on the game's own display (linux/own_display.sh) while the owner clicks through it by hand
(2026-11-12: "record me clicking stuff in xwayland on :5"): every pointer button and key with where the pointer was
(XRecord), the X focus and the window stack whenever they change, and a screenshot each second. Writes
logs/recording/events.log and shot-*.png. Run with DISPLAY=:5; stop with Ctrl-C."""
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from Xlib import X, display
from Xlib.ext import record
from Xlib.protocol import rq

OUT = Path(__file__).resolve().parents[1] / 'logs/recording'
OUT.mkdir(parents=True, exist_ok=True)
LOG = open(OUT / 'events.log', 'a', buffering=1)
d = display.Display()


def say(s):
    LOG.write(f'{time.strftime("%H:%M:%S")}.{int(time.time() * 1000) % 1000:03d} {s}\n')


def name(wid):
    try:
        w = d.create_resource_object('window', wid)
        while True:
            n = w.get_wm_name()
            if n:
                return f'{hex(wid)} "{n}"'
            p = w.query_tree().parent
            if not p or p.id == d.screen().root.id:
                return hex(wid)
            w = p
    except Exception:   # noqa: BLE001  (gone)
        return hex(wid)


def watch():
    """The focus and the top windows, polled every 0.1 s; a screenshot each second."""
    root, last, n = d.screen().root, None, 0
    while True:
        f = d.get_input_focus().focus
        focus = name(f.id) if hasattr(f, 'id') else str(f)
        top = []
        for w in root.query_tree().children[::-1]:
            try:
                if w.get_attributes().map_state == X.IsViewable and w.get_geometry().width > 50:
                    g = w.get_geometry()
                    top.append(f'{w.get_wm_name() or hex(w.id)}@{g.x},{g.y} {g.width}x{g.height}')
            except Exception:   # noqa: BLE001
                pass
        if (focus, top[:4]) != last:
            say(f'focus {focus} | stack (top first): {" ; ".join(top[:4])}')
            last = (focus, top[:4])
        if n % 10 == 0:
            g = root.get_geometry()
            img = np.frombuffer(root.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff).data, np.uint8)
            cv2.imwrite(str(OUT / f'shot-{time.strftime("%H%M%S")}.png'), img.reshape(g.height, g.width, 4)[:, :, :3])
        n += 1
        time.sleep(0.1)


rd = display.Display()
ctx = rd.record_create_context(0, [record.AllClients], [{
    'core_requests': (0, 0), 'core_replies': (0, 0), 'ext_requests': (0, 0, 0, 0), 'ext_replies': (0, 0, 0, 0),
    'delivered_events': (0, 0), 'device_events': (X.KeyPress, X.MotionNotify), 'errors': (0, 0),
    'client_started': False, 'client_died': False}])
moved = [None]


def got(reply):
    if reply.category != record.FromServer or reply.client_swapped:
        return
    data = reply.data
    while data:
        ev, data = rq.EventField(None).parse_binary_value(data, rd.display, None, None)
        if ev.type == X.MotionNotify:
            moved[0] = (ev.root_x, ev.root_y)
            continue
        if moved[0]:
            say(f'pointer at {moved[0]}')
            moved[0] = None
        kind = {X.ButtonPress: 'button down', X.ButtonRelease: 'button up', X.KeyPress: 'key down',
                X.KeyRelease: 'key up'}[ev.type]
        say(f'{kind} {ev.detail} at ({ev.root_x}, {ev.root_y})')


threading.Thread(target=watch, daemon=True).start()
say('== recording started')
try:
    rd.record_enable_context(ctx, got)
except KeyboardInterrupt:
    say('== recording stopped')

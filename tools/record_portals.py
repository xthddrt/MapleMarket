"""Records where the portals are while the owner walks the Free Market by hand (owner, 2026-11-12: "record me as i
traverse the entire maps so you can log exactly where the portals of each map should be"), with the minimap where it
is (pinned or not). For each Up pressed: the map and our dot then; when the map changes: where we came out (a room's
arrival spot is its entrance, where leaving starts). Dots as room_mover reads them: the Entrance's (x, floor) as
my_dot, a room's (x, y) as room_dot. Writes logs/portals.jsonl and prints each line. Run on the game's display:

    DISPLAY=:5 .venv/bin/python tools/record_portals.py      (Ctrl-C to stop)
"""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Xlib import X, XK, display   # noqa: E402
from Xlib.ext import record   # noqa: E402
from Xlib.protocol import rq   # noqa: E402

import room_mover as rm   # noqa: E402
import shop_reader as sr   # noqa: E402

OUT = os.path.join(sr.ROOT, "logs", "portals.jsonl")
UP = display.Display().keysym_to_keycode(XK.string_to_keysym("Up"))
presses = []   # times Up went down


def keys():
    d = display.Display()
    ctx = d.record_create_context(0, [record.AllClients], [{
        'core_requests': (0, 0), 'core_replies': (0, 0), 'ext_requests': (0, 0, 0, 0), 'ext_replies': (0, 0, 0, 0),
        'delivered_events': (0, 0), 'device_events': (X.KeyPress, X.KeyPress), 'errors': (0, 0),
        'client_started': False, 'client_died': False}])

    def got(reply):
        data = reply.data
        while data:
            ev, data = rq.EventField(None).parse_binary_value(data, d.display, None, None)
            if ev.detail == UP:
                presses.append(time.time())
    d.record_enable_context(ctx, got)


def dot(frame, where):
    return rm.my_dot(frame) if where == "entrance" else rm.room_dot(frame)


def say(entry):
    entry["time"] = time.strftime("%H:%M:%S")
    print(json.dumps(entry), flush=True)
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def main():
    hwnd = sr.find_game_window()
    threading.Thread(target=keys, daemon=True).start()
    where, last_dot, seen = None, None, 0
    say({"event": "start", "pinned": rm.PINNED})
    while True:
        frame = sr.grab(hwnd)
        if rm._went_dark(frame):   # (between maps: read the new one once it shows)
            where = None
            time.sleep(0.05)
            continue
        if where is None:
            name = rm.map_name_now(hwnd, log=lambda *a: None)
            if name is None:
                time.sleep(0.2)
                continue
            frame = sr.grab(hwnd)
            arrived = dot(frame, name)
            say({"event": "map", "map": name, "arrived_at": arrived,
                 "via": None if last_dot is None else {"map": last_dot[0], "dot": last_dot[1]}})
            where, last_dot = name, None
        now = dot(frame, where)
        new = [t for t in presses[seen:]]
        seen = len(presses)
        if new and now is not None:
            say({"event": "up", "map": where, "dot": now})
            last_dot = (where, now)
        time.sleep(0.1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        say({"event": "stop"})

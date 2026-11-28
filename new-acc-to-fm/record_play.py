"""Record the owner playing by hand on a game display, one segment at a time (owner, 2026-11-27: "record me along
side all the packet data of taking an account from level 1 to level 15 ... we'll do it in segments"; the plan:
new-acc-to-fm/LEVEL15_RECORDING.md). Presses and clicks nothing.

  - screen.mkv: the whole display as video (GStreamer ximagesrc -> VP8, 15 fps), the wall clock burnt in at the bottom
    right, outside the game window, so a frame lines up with the other files;
  - input.jsonl: every key and mouse event the display's X server gets (X RECORD): key down/up with its name, button
    down/up and every pointer move with the position on the display; "t" is time.time_ns(), like the packet files;
  - markers.jsonl: the segment's start and stop, each with the game window's place on the display and the sandbox's
    packet recording (~/client-server/captures/sandbox-<display>-*.jsonl) and its size then, so the segment's
    messages are the bytes between the two offsets.

    python new-acc-to-fm/record_play.py <segment> [--display :9] [--note TEXT]
Stops on Ctrl-C, SIGTERM or logs/record_play_stop (which it removes). Output: captures/level15/seg<N>-<time>/ (mode 600).
"""
import argparse
import glob
import json
import os
import signal
import subprocess
import threading
import time

from Xlib import X, XK, display
from Xlib.ext import record
from Xlib.protocol import rq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = os.path.join(ROOT, "logs", "record_play_stop")
CS_CAPTURES = os.path.expanduser("~/client-server/captures")
KINDS = {X.KeyPress: "key_down", X.KeyRelease: "key_up", X.ButtonPress: "button_down",
         X.ButtonRelease: "button_up", X.MotionNotify: "move"}
KEY_NAMES = {v: k[3:] for k, v in vars(XK).items() if k.startswith("XK_")}   # ("Left", "Shift_L", "a", "space")


def game_window(d):
    """The game window's place on the display (None when the game isn't up)."""
    todo = [d.screen().root]
    while todo:
        w = todo.pop()
        try:
            name = w.get_full_text_property(d.intern_atom("_NET_WM_NAME")) or w.get_wm_name()
            if name == "MapleStory":
                g = w.get_geometry()
                xy = w.translate_coords(d.screen().root, 0, 0)
                return {"x": -xy.x, "y": -xy.y, "w": g.width, "h": g.height}
            todo += w.query_tree().children
        except Exception:   # (a window gone while walked)
            pass
    return None


def packets(disp):
    files = glob.glob(f"{CS_CAPTURES}/sandbox-{disp.lstrip(':')}-*.jsonl")
    if not files:
        return None
    f = max(files, key=os.path.getmtime)
    return {"file": f, "offset": os.path.getsize(f)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment")
    ap.add_argument("--display", default=":9")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    os.umask(0o077)
    out = os.path.join(ROOT, "captures", "level15", f"seg{a.segment}-{time.strftime('%Y%m%d-%H%M%S')}")
    os.makedirs(out)
    if os.path.exists(STOP):
        os.remove(STOP)
    local, rec = display.Display(a.display), display.Display(a.display)
    markers = open(os.path.join(out, "markers.jsonl"), "a")

    def mark(event, **kw):
        markers.write(json.dumps({"event": event, "segment": a.segment, "t": time.time_ns(),
                                  "clock": time.strftime("%Y-%m-%d %H:%M:%S"), "display": a.display,
                                  "game_window": game_window(local), "packets": packets(a.display), **kw}) + "\n")
        markers.flush()

    video = subprocess.Popen(
        ["gst-launch-1.0", "-e", "-q", "ximagesrc", f"display-name={a.display}", "use-damage=false",
         "!", "video/x-raw,framerate=15/1", "!", "videoconvert",
         "!", "clockoverlay", "time-format=%H:%M:%S", "halignment=right", "valignment=bottom", "font-desc=Sans 14",
         "!", "videoconvert", "!", "vp8enc", "deadline=1", "cpu-used=8", "threads=4", "target-bitrate=2500000",
         "keyframe-max-dist=60", "!", "matroskamux", "!", "filesink", f"location={out}/screen.mkv"],
        start_new_session=True)   # (its own group: a Ctrl-C reaches it once, from here, as the EOS that closes the file)
    mark("start", note=a.note, video_pid=video.pid)

    events = open(os.path.join(out, "input.jsonl"), "a")
    ctx = rec.record_create_context(0, [record.AllClients], [{
        "core_requests": (0, 0), "core_replies": (0, 0), "ext_requests": (0, 0, 0, 0), "ext_replies": (0, 0, 0, 0),
        "delivered_events": (0, 0), "device_events": (X.KeyPress, X.MotionNotify), "errors": (0, 0),
        "client_started": False, "client_died": False}])

    def got(reply):
        if reply.category != record.FromServer or reply.client_swapped or not reply.data or reply.data[0] < 2:
            return
        data, t = reply.data, time.time_ns()
        while data:
            ev, data = rq.EventField(None).parse_binary_value(data, rec.display, None, None)
            kind = KINDS.get(ev.type)
            if kind is None:
                continue
            r = {"t": t, "kind": kind, "x": ev.root_x, "y": ev.root_y}
            if ev.type in (X.KeyPress, X.KeyRelease):
                sym = local.keycode_to_keysym(ev.detail, 0)
                r.update(key=KEY_NAMES.get(sym, hex(sym)), keycode=ev.detail, state=ev.state)
            elif ev.type != X.MotionNotify:
                r["button"] = ev.detail
            events.write(json.dumps(r) + "\n")

    reader = threading.Thread(target=rec.record_enable_context, args=(ctx, got), daemon=True)
    reader.start()
    stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.set())
    print(f"RECORDING segment {a.segment} on {a.display} into {out} (stop: Ctrl-C or touch {STOP})", flush=True)
    while not stop.wait(0.5):
        events.flush()
        if os.path.exists(STOP):
            os.remove(STOP)
            break
        if video.poll() is not None:
            mark("video_stopped", code=video.returncode)
            break
    local.record_disable_context(ctx)
    local.flush()
    reader.join(5)
    events.close()
    if video.poll() is None:
        video.send_signal(signal.SIGINT)
        try:
            video.wait(30)
        except subprocess.TimeoutExpired:
            video.kill()
    mark("stop")
    print(f"STOPPED segment {a.segment}: {out}", flush=True)


if __name__ == "__main__":
    main()

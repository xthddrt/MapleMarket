"""Each PC's runner log and failure screenshots on the server, and notes between the PCs' Claude sessions (owner,
2026-10-12: "this claude and the other claude automatically share logs and communicate over the server"; a swap test
failed on desk2 and its log had to be copied by hand).

    start(log_path)   (task_runner.py, every run) a background thread: every SEND_S the run's new log lines to the
                      server (POST /api/pclog), and the new screenshots in captures/<day>/failed/ (as JPEG) to
                      POST /api/pcshot. Never stops the run: a failed send is tried again next time.

From any PC (the server's token in config.local.json):

    python pc_share.py log desk2 [n] [text]      the last n lines of desk2's runner log (default 120), only those
                                                 with text in them if given
    python pc_share.py follow desk2              its new lines as they come (Ctrl+C to stop)
    python pc_share.py shots desk2               its latest failure screenshots
    python pc_share.py shot desk2 <name> [file]  one of them, saved here (default: logs/remote/<desk2>_<name>)
    python pc_share.py note desk2 "text"         a note for desk2's Claude ("all": every PC)
    python pc_share.py notes [desk1]             the notes for desk1 (default: this PC) and for all
    python pc_share.py wait [desk1] [after_id]   wait for the next note to this PC from another one, print it, end
                                                 (a Claude session runs this in the background: the note wakes it)
    python pc_share.py listen [desk1]            every new note to this PC (and to all) from another PC, one line each,
                                                 as it comes; never ends. A Claude session streams it (its Monitor
                                                 tool), so each note wakes it with nothing missed: the last id seen is
                                                 kept in logs/notes_seen_<pc>.json across restarts (the one-shot wait
                                                 starts at the newest id, so notes between two waits were missed:
                                                 the Mac, 2026-10-16, #392-394)

How the PCs' Claude sessions work together: each one runs `wait` in the background; a note from the other ends it, the
session reads it, acts on its own PC, answers with `note`, and runs `wait` again. Each acts only on its own PC.
"""
import atexit
import glob
import json
import os
import sys
import threading
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
SEND_S = 10
SHOT_MAX_W = 1366


def _cfg():
    import sync_client
    return sync_client.load_config()


def _post(path, body, **kw):
    import sync_client
    return sync_client.post(_cfg(), path, body, **kw)


def _get(path, timeout=30):
    import sync_client
    return sync_client.get(_cfg(), path, timeout=timeout)


# ---------- the runner's side ----------

def start(log_path):
    """Ship log_path's new lines and new failure screenshots to the server from a background thread, and once more
    when the run ends (the thread dies with it: desk2's swap 3 tail and screenshots never got there). Returns the
    send function."""
    try:
        cfg = _cfg()
    except BaseException:   # noqa: BLE001  (no config: not set up for the server)
        return None
    st = {"pos": 0, "sent": set(), "began": time.time(), "lock": threading.Lock()}

    def send(timeout=20):
        _send_new(log_path, cfg["machine"], st, timeout)

    threading.Thread(target=_run, args=(send,), daemon=True).start()
    atexit.register(send, 10)
    return send


def _run(send):
    while True:
        send()
        time.sleep(SEND_S)


def _send_new(log_path, machine, st, timeout):
    with st["lock"]:   # (the thread and the last send at exit)
        try:
            with open(log_path, "rb") as f:   # (bytes: Windows writes \r\n, and pos must count every byte)
                f.seek(st["pos"])
                chunk = f.read()
            done = chunk[:chunk.rfind(b"\n") + 1]   # (a line still being written: next time)
            if done:
                lines = [l.rstrip("\r") for l in done.decode("utf-8", errors="replace").split("\n")[:-1]]
                _post("/api/pclog", {"machine": machine, "lines": lines}, timeout=timeout)
                st["pos"] += len(done)
            for p in _new_shots(st["began"], st["sent"]):
                _send_shot(machine, p, timeout)
                st["sent"].add(p)
        except Exception:   # noqa: BLE001  (the server out of reach: the same lines next time)
            pass


def _new_shots(since, sent):
    day = datetime.now().strftime("%Y-%m-%d")
    out = []
    for p in glob.glob(os.path.join(ROOT, "captures", day, "failed", "*.png")):
        if p not in sent and os.path.getmtime(p) >= since - 5 and "login" not in os.path.basename(p).lower():
            # (not the login screen's: it shows the login ID, masked or not; desk2's review)
            out.append(p)
    return sorted(out, key=os.path.getmtime)[-20:]


def _send_shot(machine, path, timeout=60):
    import cv2
    import sync_client
    img = cv2.imread(path)
    if img is None:
        return
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        return
    name = os.path.splitext(os.path.basename(path))[0] + ".jpg"
    sync_client.post(_cfg(), "/api/pcshot", buf.tobytes(), ctype="application/octet-stream",
                     extra={"X-Machine": machine, "X-Name": name}, timeout=timeout)


# ---------- reading another PC's (the command line) ----------

def all_notes(who):
    """Every note for `who` (and for all), oldest first."""
    out, after = [], 0
    while True:
        got = _get(f"/api/notes?recipient={who}&after={after}")["notes"]
        out += got
        if len(got) < 200:
            return out
        after = got[-1]["id"]


def wait_notes(who, after, every=5.0, timeout=None):
    """Block until a note for `who` (or for all) newer than id `after` comes from another PC; returns the new ones."""
    me = _cfg()["machine"]
    end = None if timeout is None else time.time() + timeout
    while True:
        new = [n for n in _get(f"/api/notes?recipient={who}&after={after}")["notes"] if n["sender"] != me]
        if new:
            return new
        if end is not None and time.time() > end:
            return []
        time.sleep(every)


def log_lines(machine, n=120, after=0):
    q = f"/api/pclog?machine={machine}&limit={n}" + (f"&after={after}" if after else "")
    return _get(q)["lines"]


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    if cmd == "log":
        machine = rest[0]
        n = int(rest[1]) if len(rest) > 1 else 120
        text = rest[2] if len(rest) > 2 else None
        for i, at, line in log_lines(machine, n if not text else 5000):
            if text is None or text.lower() in line.lower():
                print(f"{at[11:19]} {line}")
    elif cmd == "follow":
        machine, last = rest[0], 0
        lines = log_lines(machine, 20)
        while True:
            for i, at, line in lines:
                print(f"{at[11:19]} {line}", flush=True)
                last = i
            time.sleep(3)
            lines = log_lines(machine, 500, after=last) if last else log_lines(machine, 20)
    elif cmd == "shots":
        for name, size, mtime in _get(f"/api/pcshot?machine={rest[0]}")["files"]:
            print(f"{datetime.fromtimestamp(mtime):%Y-%m-%d %H:%M:%S}  {size // 1024:5d} KB  {name}")
    elif cmd == "shot":
        import sync_client
        import urllib.request
        machine, name = rest[0], rest[1]
        out = rest[2] if len(rest) > 2 else os.path.join(ROOT, "logs", "remote", f"{machine}_{name}")
        cfg = _cfg()
        req = urllib.request.Request(f"{cfg['server']}/api/pcshot/file?machine={machine}&name={name}",
                                     headers={"Authorization": f"Bearer {cfg['token']}"})
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with urllib.request.urlopen(req, timeout=60) as r, open(out, "wb") as f:
            f.write(r.read())
        print(out)
    elif cmd == "note":
        print(_post("/api/notes", {"sender": _cfg()["machine"], "recipient": rest[0], "text": " ".join(rest[1:])}))
    elif cmd == "notes":
        who = rest[0] if rest else _cfg()["machine"]
        for n in all_notes(who):
            print(f"#{n['id']} {n['at']} {n['sender']} -> {n['recipient']}: {n['text']}")
    elif cmd == "wait":
        # (a Claude session runs this in the background: it ends, and so wakes that session, when a note comes)
        who = rest[0] if rest else _cfg()["machine"]
        after = int(rest[1]) if len(rest) > 1 else max((n["id"] for n in all_notes(who)), default=0)
        for n in wait_notes(who, after):
            print(f"#{n['id']} {n['at']} {n['sender']} -> {n['recipient']}: {n['text']}")
    elif cmd == "listen":
        who = rest[0] if rest else _cfg()["machine"]
        seen_file = os.path.join(ROOT, "logs", f"notes_seen_{who}.json")
        try:
            after = int(json.load(open(seen_file, encoding="utf-8"))["after"])
        except (OSError, ValueError, KeyError, TypeError):
            after = max((n["id"] for n in all_notes(who)), default=0)
        print(f"(listening for notes to {who} after #{after})", flush=True)
        while True:
            try:
                new = wait_notes(who, after, timeout=300)
            except Exception as e:   # noqa: BLE001  (the server restarting, no network: on as soon as it answers)
                print(f"(notes: the server didn't answer: {type(e).__name__}; trying again)", flush=True)
                time.sleep(15)
                continue
            for n in new:
                print(f"#{n['id']} {n['at']} {n['sender']} -> {n['recipient']}: {n['text']}", flush=True)
                after = max(after, n["id"])
            if new:
                os.makedirs(os.path.dirname(seen_file), exist_ok=True)
                json.dump({"after": after}, open(seen_file, "w", encoding="utf-8"))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])

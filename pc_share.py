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
"""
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
    """Ship log_path's new lines and new failure screenshots to the server from a background thread."""
    try:
        cfg = _cfg()
    except BaseException:   # noqa: BLE001  (no config: not set up for the server)
        return
    t = threading.Thread(target=_run, args=(log_path, cfg["machine"]), daemon=True)
    t.start()


def _run(log_path, machine):
    pos, sent_shots, began = 0, set(), time.time()
    while True:
        try:
            with open(log_path, "rb") as f:   # (bytes: Windows writes \r\n, and pos must count every byte)
                f.seek(pos)
                chunk = f.read()
            done = chunk[:chunk.rfind(b"\n") + 1]   # (a line still being written: next time)
            if done:
                lines = [l.rstrip("\r") for l in done.decode("utf-8", errors="replace").split("\n")[:-1]]
                _post("/api/pclog", {"machine": machine, "lines": lines}, timeout=20)
                pos += len(done)
            for p in _new_shots(began, sent_shots):
                _send_shot(machine, p)
                sent_shots.add(p)
        except Exception:   # noqa: BLE001  (the server out of reach: the same lines next time)
            pass
        time.sleep(SEND_S)


def _new_shots(since, sent):
    day = datetime.now().strftime("%Y-%m-%d")
    out = []
    for p in glob.glob(os.path.join(ROOT, "captures", day, "failed", "*.png")):
        if p not in sent and os.path.getmtime(p) >= since - 5:
            out.append(p)
    return sorted(out, key=os.path.getmtime)[-20:]


def _send_shot(machine, path):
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
                     extra={"X-Machine": machine, "X-Name": name}, timeout=60)


# ---------- reading another PC's (the command line) ----------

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
        for n in _get(f"/api/notes?recipient={who}")["notes"]:
            print(f"#{n['id']} {n['at']} {n['sender']} -> {n['recipient']}: {n['text']}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])

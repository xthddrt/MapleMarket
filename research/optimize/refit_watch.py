"""The refit PC's side of the Deviation tab's Refit button (owner, 2026-11-19: "have a button i can click for it to refit
all those parameters"). The website only records the request (review_server.ask_refit: deviation_curve/refit.json); this
watches for it over SSH, runs the refit here and uploads the result. The website's server has neither the memory (2 GB,
no swap: the data steps peak ~1.4-2.2 GB) nor the research code for it.

    <repo>/.venv-research/bin/python research/optimize/refit_watch.py            keep watching (every POLL_S)
    <repo>/.venv-research/bin/python research/optimize/refit_watch.py --once     look once (and refit if asked)
    <repo>/.venv-research/bin/python research/optimize/refit_watch.py --now      refit now, asked or not

A request ("requested"): set "running" (this PC's name, the time), run fit_bid_scurve.py --fresh (the server's data now,
frozen, its asks; the fit with the ceiling and floors of the last fit, else the script's), upload its JSON as the website's
deviation_curve/curve.json (the page takes its numbers from there), then "done", or "failed" with the reason. The chart
goes to central/bid_scurve.png. One at a time, and never beside a tab refresh: refresh_scalp.py's lock is held while it
runs. Needs the server's SSH key (~/.ssh/maple-lightsail.pem) and the research Python (DEVIATION_SCURVE.md). Log:
research/optimize/refit_watch.log.
"""
import argparse
import fcntl
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
REPO = os.path.dirname(RESEARCH)
sys.path.insert(0, RESEARCH)
import mm_paths  # noqa: E402

HOST = "maplestory-market.com"
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
REMOTE_DIR = "/srv/market/data/deviation_curve"       # (review_server.CURVE_DIR on the server)
POLL_S = 60
LOG = os.path.join(mm_paths.WORK or HERE, "refit_watch.log")
LOCK = os.path.join(mm_paths.WORK or HERE, "refresh_scalp.lock")   # (refresh_scalp.py's: one refresh or refit at a time)
SSH = ["ssh", "-i", KEY, "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", f"ubuntu@{HOST}"]


def log(msg):
    line = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


LOCAL_DIR = None   # (--local-dir: a folder instead of the server's, for a test against a local review_server.py)


def remote_read(name):
    if LOCAL_DIR:
        path = os.path.join(LOCAL_DIR, name)
        return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
    r = subprocess.run(SSH + [f"cat {REMOTE_DIR}/{name} 2>/dev/null || true"], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ssh: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def remote_write(name, obj):
    """Writes the website's file as the service's user, in one rename (the page never reads half a file)."""
    if LOCAL_DIR:
        os.makedirs(LOCAL_DIR, exist_ok=True)
        with open(os.path.join(LOCAL_DIR, name + ".new"), "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1)
        os.replace(os.path.join(LOCAL_DIR, name + ".new"), os.path.join(LOCAL_DIR, name))
        return
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    try:
        tmp = f"/tmp/refit_{os.getpid()}_{name}"
        subprocess.run(["scp", "-i", KEY, "-o", "BatchMode=yes", "-q", f.name, f"ubuntu@{HOST}:{tmp}"], check=True, timeout=120)
        subprocess.run(SSH + [f"sudo install -d -o market -g market {REMOTE_DIR} && sudo install -o market -g market -m 644 "
                              f"{tmp} {REMOTE_DIR}/{name}.new && sudo mv {REMOTE_DIR}/{name}.new {REMOTE_DIR}/{name} && rm -f {tmp}"],
                       check=True, timeout=60)
    finally:
        os.remove(f.name)


def machine_name():
    """This PC's name as the scraper gives it (config.local.json "machine"), else its host name."""
    try:
        return json.load(open(os.path.join(REPO, "config.local.json"), encoding="utf-8")).get("machine") or socket.gethostname()
    except (OSError, ValueError):
        return socket.gethostname()


def refit(state):
    """Runs the refit (refresh_scalp.py's lock held) and uploads it; returns the new state."""
    machine = machine_name()
    run = {"state": "running", "requested_at": (state or {}).get("requested_at"), "started_at": now(), "machine": machine}
    remote_write("refit.json", run)
    log(f"refit asked {run['requested_at']}: running")
    prev = None
    try:
        prev = remote_read("curve.json")
    except Exception:   # noqa: BLE001  (the bounds then the script's)
        pass
    bounds = []
    sent = (state or {}).get("bounds")   # (the page's boxes when Refit was clicked, checked by the website)
    if sent:
        bounds = ["--ceiling", str(sent["ceiling"]), "--floor-stackable", str(sent["floor_stackable"]),
                  "--floor-nonstackable", str(sent["floor_nonstackable"])]
    elif prev and prev.get("kinds"):   # (else the last fit's)
        bounds = ["--ceiling", str(prev["ceiling"]), "--floor-stackable", str(prev["kinds"]["stackable"]["floor"]),
                  "--floor-nonstackable", str(prev["kinds"]["non-stackable"]["floor"])]
    run["bounds"] = dict(zip(("ceiling", "floor_stackable", "floor_nonstackable"), map(float, bounds[1::2]))) if bounds else None
    remote_write("refit.json", run)
    out = os.path.join(tempfile.gettempdir(), f"bid_scurve_{os.getpid()}.json")
    cmd = [sys.executable, os.path.join(HERE, "fit_bid_scurve.py"), "--fresh", "--out", out,
           "--chart", os.path.join(REPO, "central", "bid_scurve.png")] + bounds
    with open(LOCK, "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)      # (waits for a tab refresh running here to end)
        with open(LOG, "a", encoding="utf-8") as lf:
            r = subprocess.run(cmd, cwd=REPO, stdout=lf, stderr=subprocess.STDOUT)
    if r.returncode != 0 or not os.path.exists(out):
        tail = ""
        try:
            tail = [ln.strip() for ln in open(LOG, encoding="utf-8")][-1][:300]
        except (OSError, IndexError):
            pass
        done = dict(run, state="failed", finished_at=now(), message=f"the fit stopped (exit {r.returncode}): {tail}")
        remote_write("refit.json", done)
        log(f"failed: exit {r.returncode}")
        return done
    fit = json.load(open(out, encoding="utf-8"))
    os.remove(out)
    fit["machine"] = machine
    remote_write("curve.json", fit)
    k = fit["kinds"]
    done = dict(run, state="done", finished_at=now(),
                message=f"stackable half-way {k['stackable']['half_way']:,.0f}, steepness {k['stackable']['steepness']}; "
                        f"non-stackable {k['non-stackable']['half_way']:,.0f}, {k['non-stackable']['steepness']}")
    remote_write("refit.json", done)
    log(f"done: {done['message']}")
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--once", action="store_true", help="look once (refit if asked), then stop")
    ap.add_argument("--now", action="store_true", help="refit now, asked or not, then stop")
    ap.add_argument("--local-dir", help="read and write this folder instead of the server's (a test with a local website)")
    args = ap.parse_args(argv)
    global LOCAL_DIR
    LOCAL_DIR = args.local_dir
    me = open(os.path.join(mm_paths.WORK or HERE, "refit_watch.lock"), "a+")
    try:
        fcntl.flock(me, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("refit_watch: another one is running on this PC")
        return 1
    if args.now:
        refit(None)
        return 0
    log(f"watching {LOCAL_DIR or HOST + ':' + REMOTE_DIR}/refit.json every {POLL_S} s")
    while True:
        try:
            state = remote_read("refit.json")
            if state and state.get("state") == "requested":
                refit(state)
        except Exception as e:   # noqa: BLE001  (the server out of reach, a failed upload: tried again next round)
            log(f"(round failed: {type(e).__name__}: {e})")
        if args.once:
            return 0
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main())

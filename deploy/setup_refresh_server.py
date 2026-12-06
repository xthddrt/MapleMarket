"""The website's Fair price tab and the PCs' pricing feed refreshed ON the central server every hour, and its Deviation
and Equipment deviation tabs when asked for from their pages (mm-refresh-tabs: started by the request file's writing;
owner, 2026-12-06: "deviations and equipments page we only refresh if i click it and request it"), so no PC has to (owner, 2026-11-24: "can you see if you can just add in there to automatically update
deviations and equipments and fair price tabs as well? ... and the pricing feed which is so stale"; "why can't we just
update fair price tab and immediately just use that for substitute for fair price feed").

    python deploy/setup_refresh_server.py            install or update (this checkout's committed code), enable the timer
    python deploy/setup_refresh_server.py --status   the timer, the last run and its log's last lines
    python deploy/setup_refresh_server.py --seed STATE OUT   what a lean refresh on this PC kept (STATE/state.db) and wrote
                                                     (OUT/fair_web) put on the server, so its first run goes on from
                                                     there instead of building it all (minutes, and the server's memory)
    python deploy/setup_refresh_server.py --publish STATE OUT   a lean refresh made on this PC (refresh_lean.sh) put on the
                                                     website: the tabs' folders and the feed (only what changed is sent)
                                                     and what it kept, so the server's own runs go on from it

One job: the lean refresh (research/lean/refresh.py --feed; owner, 2026-11-24: "froze every fair from when we last did it
and only update with new data ... literally minimize all calculations and memory usage and time it takes"), as the
central server's own user on the database itself: no copy of it, no upload; what it keeps between runs is in
/srv/market/lean. The feed is the Fair tab's table again in the buyers' shape (research/lean/feed.py): a fresh one lets
the PCs' buy checks run (buyer.py: none on a feed over 240 min old). The server has 2 CPUs and 1.9 GB of RAM, so the run
is capped: at most 850 MB of RAM, one CPU and the lowest CPU and I/O priority, so the central server keeps answering.
The job it replaces (mm-refresh-feed: research/optimize/refresh_scalp.py --feed --push, the whole pipeline) never
finished a run there and is taken out. Code: `git archive HEAD` into /srv/market/refresh (commit first).
"""
import argparse
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
HOST = "maplestory-market.com"
SSH = ["ssh", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new", f"ubuntu@{HOST}"]
APP = "/srv/market/refresh"
PY = f"{APP}/.venv-research/bin/python"
LOCAL_KEY = "/home/ubuntu/.ssh/mm_local"

UNIT = """[Unit]
Description=MapleMarket website refresh: {what}
After=market.service

[Service]
Type=oneshot
User={user}
WorkingDirectory={app}
Environment={env}PYTHONUNBUFFERED=1
ExecStart=/usr/bin/flock -w {wait} {lock} {py} {args}
Nice=15
IOSchedulingClass=best-effort
IOSchedulingPriority=7
CPUQuota=100%
MemoryMax=850M
MemorySwapMax=4G
TimeoutStartSec=4h
"""
TIMER = """[Unit]
Description=MapleMarket website refresh: {what}

[Timer]
OnCalendar={when}
Persistent=true
RandomizedDelaySec=120

[Install]
WantedBy=timers.target
"""
# A job started by a file being written, not by the clock: the website's request for the two tabs (review_server.ask_tabs)
PATH = """[Unit]
Description=MapleMarket website refresh, when asked for: {what}

[Path]
PathChanged={when}

[Install]
WantedBy=paths.target
"""
LEAN, LOCK = "/srv/market/lean", "/srv/market/refresh.lock"
TABS_DIR = "/srv/market/data/tabs_refresh"   # (review_server.TABS_DIR on the server)
JOBS = {   # name: (what, the command's arguments, its user, its environment, how long to wait for the lock, when: a
    #        calendar time, or the file whose writing starts it)
    "mm-refresh-fair": ("Fair price tab, the buyers' equipment table and the pricing feed",
                        f"research/lean/refresh.py --db /srv/market/data/central.db --state {LEAN} --out /srv/market/data --feed",
                        "market", "", 1800, "*-*-* *:20:00"),
    # (owner, 2026-12-06: "deviations and equipments page we only refresh if i click it and request it")
    "mm-refresh-tabs": ("Deviation and Equipment deviation tabs",
                        f"research/lean/refresh.py --db /srv/market/data/central.db --state {LEAN} --out /srv/market/data --tabs",
                        "market", "", 1800, f"{TABS_DIR}/request"),
}
trigger = lambda when: ".path" if when.startswith("/") else ".timer"   # noqa: E731
RETIRED = ("mm-refresh-feed",)   # (the old pipeline's feed job: stopped and switched off at each install)

SETUP = f"""set -e
if ! dpkg -s python3.12-venv >/dev/null 2>&1; then sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3.12-venv rsync >/dev/null; fi
if [ -z "$(swapon --show --noheadings)" ]; then
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap -q /swapfile && sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
sudo mkdir -p {APP} && sudo chown ubuntu:ubuntu {APP}
sudo mkdir -p {LEAN} && sudo chown market:market {LEAN}
sudo mkdir -p {TABS_DIR} && sudo chown market:market {TABS_DIR}
sudo touch {LOCK} && sudo chmod 666 {LOCK}
tar -xzf /tmp/mm_refresh_code.tar.gz -C {APP} && rm -f /tmp/mm_refresh_code.tar.gz
[ -x {PY} ] || python3 -m venv {APP}/.venv-research
{PY} -m pip install -q --only-binary=:all: -r {APP}/research/requirements.txt
[ -f {LOCAL_KEY} ] || ssh-keygen -q -t ed25519 -N '' -f {LOCAL_KEY} -C mm-refresh-local
grep -q mm-refresh-local ~/.ssh/authorized_keys || cat {LOCAL_KEY}.pub >> ~/.ssh/authorized_keys
ssh -i {LOCAL_KEY} -o StrictHostKeyChecking=accept-new -o BatchMode=yes ubuntu@localhost true
"""


def sh(cmd, **kw):
    return subprocess.run(SSH + [cmd], check=True, **kw)


def install():
    tar = os.path.join(tempfile.mkdtemp(), "code.tar.gz")
    subprocess.run(["git", "-C", ROOT, "archive", "--format=tar.gz", "-o", tar, "HEAD"], check=True)
    subprocess.run(["scp", "-q", "-i", KEY, tar, f"ubuntu@{HOST}:/tmp/mm_refresh_code.tar.gz"], check=True)
    sh(SETUP)
    for name, (what, args, user, env, wait, when) in JOBS.items():
        unit = UNIT.format(what=what, app=APP, user=user, env=env, wait=wait, lock=LOCK, py=PY, args=args)
        start = (PATH if trigger(when) == ".path" else TIMER).format(what=what, when=when)
        for suffix, text in ((".service", unit), (trigger(when), start)):
            subprocess.run(SSH + [f"sudo tee /etc/systemd/system/{name}{suffix} >/dev/null"], input=text.encode(),
                           check=True)
    sh("sudo systemctl daemon-reload && sudo systemctl enable --now " + " ".join(n + trigger(JOBS[n][5]) for n in JOBS)
       + "; " + "; ".join(f"sudo systemctl disable --now {n}.timer 2>/dev/null; sudo systemctl stop {n}.service 2>/dev/null" for n in RETIRED)
       + "; true")
    print("installed: " + ", ".join(f"{n} ({JOBS[n][0]}, {JOBS[n][5]} UTC)" for n in JOBS))


def seed(state, out):
    """A lean refresh's kept state and Fair tab files, made on this PC, put on the server (the timer's job not running
    meanwhile): /srv/market/lean/state.db and /srv/market/data/fair_web, switched in whole."""
    for p in (os.path.join(state, "state.db"), os.path.join(out, "fair_web", "items.json"), os.path.join(out, "fair_web", "hist")):
        if not os.path.exists(p):
            sys.exit(f"{p}: not there")
    sh("sudo systemctl stop mm-refresh-fair.timer mm-refresh-fair.service; rm -f /tmp/mm_lean_seed.tar.gz")
    tar = subprocess.Popen(["tar", "-C", state, "-czf", "-", "state.db", "-C", os.path.abspath(out), "fair_web"], stdout=subprocess.PIPE)
    subprocess.run(SSH + ["cat > /tmp/mm_lean_seed.tar.gz"], stdin=tar.stdout, check=True)
    if tar.wait():
        sys.exit("tar failed")
    d = "/srv/market/data/fair_web"
    sh(f"set -e; sudo rm -rf /tmp/mm_lean_seed {d}.new {d}.old; mkdir /tmp/mm_lean_seed; tar -C /tmp/mm_lean_seed -xzf /tmp/mm_lean_seed.tar.gz; "
       f"sudo mkdir -p {LEAN}; sudo rm -f {LEAN}/state.db-wal {LEAN}/state.db-shm; sudo mv /tmp/mm_lean_seed/state.db {LEAN}/state.db; "
       f"sudo mv /tmp/mm_lean_seed/fair_web {d}.new; sudo chown -R market:market {LEAN} {d}.new; "
       f"if [ -e {d} ]; then sudo mv {d} {d}.old; fi; sudo mv {d}.new {d}; sudo rm -rf {d}.old /tmp/mm_lean_seed /tmp/mm_lean_seed.tar.gz; "
       "sudo systemctl start mm-refresh-fair.timer")
    print(f"seeded: {LEAN}/state.db and {d}; start a run now: sudo systemctl start --no-block mm-refresh-fair.service")


def status():
    sh("systemctl list-timers " + " ".join(f"{n}.timer" for n in JOBS if trigger(JOBS[n][5]) == ".timer") + " --no-pager; "
       + "; ".join(f"echo '== {n}'; systemctl show {n}.service -p ActiveState -p Result -p ExecMainExitTimestamp; "
                   f"journalctl -u {n}.service -n 4 --no-pager -o cat" for n in JOBS)
       + f"; echo '== feed log'; tail -3 {APP}/research/optimize/refresh_scalp.log 2>/dev/null")


def publish(state, out):
    """A lean refresh made on this PC put on the website: its three folders by rsync (push_backtest's: a hard-linked copy
    on the server, only what changed sent, switched in whole) and its kept state, with the server's own job stopped
    meanwhile (its next run goes on from this state: the history files and the state are one refresh's)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import push_backtest as P
    sh("sudo systemctl stop mm-refresh-fair.timer mm-refresh-fair.service")
    for name in ("fair_web", "equip_deviation_web", "deviation_web", "feed_web"):
        src = os.path.join(os.path.abspath(out), name)
        if name == "feed_web" and not os.path.isfile(os.path.join(src, "items.json")):
            continue   # (a refresh made without --feed)
        if P._rsync(src, f"{P.DATA}/{name}", True):
            sys.exit(f"push of {name} failed")
    subprocess.run(["rsync", "-az", "--chown=market:market", "--rsync-path=sudo rsync", "-e", " ".join(SSH[:-1]),
                    os.path.join(state, "state.db"), f"ubuntu@{HOST}:{LEAN}/state.db"], check=True)
    sh(f"sudo rm -f {LEAN}/state.db-wal {LEAN}/state.db-shm; sudo systemctl start mm-refresh-fair.timer")
    print("published: the Fair price, Deviation and Equipment deviation tabs, the pricing feed if made, and the kept state")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--seed", nargs=2, metavar=("STATE", "OUT"))
    ap.add_argument("--publish", nargs=2, metavar=("STATE", "OUT"))
    a = ap.parse_args()
    sys.exit(status() if a.status else seed(*a.seed) if a.seed else publish(*a.publish) if a.publish else install())

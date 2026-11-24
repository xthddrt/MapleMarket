"""The website's Fair price, Deviation and Equipment deviation tabs (every 6 hours) and the pricing feed (every hour)
refreshed ON the central server, so no PC has to (owner, 2026-11-24: "can you see if you can just add in there to
automatically update deviations and equipments and fair price tabs as well? say auto-update every 6 hours. and the
pricing feed which is so stale").

    python deploy/setup_refresh_server.py            install or update (this checkout's committed code), enable the timers
    python deploy/setup_refresh_server.py --status   the timers, the last runs and their logs' last lines

It runs the same code a PC runs (research/optimize/refresh_scalp.py --fair --push / --feed --push), pointed at the
server itself: MM_SERVER_HOST=localhost and a key of its own for ubuntu@localhost, so the fetch (a consistent copy of
central.db) and the push (rsync into /srv/market/data) are the tested paths. The server has 2 CPUs and 1.9 GB of
RAM, so each run is capped: at most 850 MB of RAM (it swaps its own pages past that, into a 4 GB swapfile made here;
the first run builds the frozen stores whole: 3.1 GB on a PC), one CPU and the lowest CPU and I/O priority, so the
central server keeps answering. The two never run at once (one lock). Code: `git archive HEAD` into
/srv/market/refresh (commit first); its central/ folder (the frozen copies and stores) stays between updates.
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
User=ubuntu
WorkingDirectory={app}
Environment=MM_SERVER_HOST=localhost MM_SSH_KEY={key} PYTHONUNBUFFERED=1
ExecStart=/usr/bin/flock -w {wait} /tmp/mm-refresh.lock {py} research/optimize/refresh_scalp.py {args}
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
JOBS = {   # name: (what, refresh_scalp arguments, how long to wait for the other job, when)
    "mm-refresh-fair": ("Fair price, Deviation and Equipment deviation tabs", "--fair --push --equip-every 0", 7200,
                        "*-*-* 00/6:20:00"),
    "mm-refresh-feed": ("pricing feed", "--feed --push", 1500, "*-*-* *:05:00"),
}

SETUP = f"""set -e
if ! dpkg -s python3.12-venv >/dev/null 2>&1; then sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3.12-venv rsync >/dev/null; fi
if [ -z "$(swapon --show --noheadings)" ]; then
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap -q /swapfile && sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
sudo mkdir -p {APP} && sudo chown ubuntu:ubuntu {APP}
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
    for name, (what, args, wait, when) in JOBS.items():
        unit = UNIT.format(what=what, app=APP, key=LOCAL_KEY, wait=wait, py=PY, args=args)
        timer = TIMER.format(what=what, when=when)
        for suffix, text in ((".service", unit), (".timer", timer)):
            subprocess.run(SSH + [f"sudo tee /etc/systemd/system/{name}{suffix} >/dev/null"], input=text.encode(),
                           check=True)
    sh("sudo systemctl daemon-reload && sudo systemctl enable --now " + " ".join(f"{n}.timer" for n in JOBS))
    print("installed: " + ", ".join(f"{n} ({JOBS[n][0]}, {JOBS[n][3]} UTC)" for n in JOBS))


def status():
    sh("systemctl list-timers " + " ".join(f"{n}.timer" for n in JOBS) + " --no-pager; "
       + "; ".join(f"echo '== {n}'; systemctl show {n}.service -p ActiveState -p Result -p ExecMainExitTimestamp; "
                   f"journalctl -u {n}.service -n 4 --no-pager -o cat" for n in JOBS)
       + f"; echo '== log'; tail -5 {APP}/research/optimize/refresh_scalp.log 2>/dev/null")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    sys.exit(status() if a.status else install())

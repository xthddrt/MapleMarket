"""Run the Scalp tab's hourly refresh ON the central server (systemd timer), over SSH like deploy/push_server.py.
DRAFT (2026-10-10): written, not run yet. research/optimize/SERVER_REFRESH.md explains what runs where.

    python deploy/setup_scalp_server.py [--host 99.79.85.228]            install: code, venv, work folder, units
    python deploy/setup_scalp_server.py --update                         new research code only
    python deploy/setup_scalp_server.py --status                         timer, last runs' log, memory, swap
    python deploy/setup_scalp_server.py --disable                        stop the hourly runs (files stay)
    python deploy/setup_scalp_server.py --uninstall                      remove units, code, venv, work folder
    ... --swap                                                           (with install) also a 2 GB /swapfile if
                                                                         the server has no swap
    ... --yes                                                            don't ask before doing it

Every mode prints what it will do on the server and asks first (unless --yes). Needs the server's SSH key
(~/.ssh/maple-lightsail.pem). What it does on install:
  1. copies CODE (only the files the refresh imports, from this checkout; no caches, outputs or data) to
     /srv/market/research (unpacked next to the old copy, then swapped in), owned by root, readable by all
  2. apt: python3-venv; /srv/market/research-venv with research/requirements.txt (PINNED: numpy 2.0.2, pandas 2.3.3,
     scipy 1.13.1 and pandas' own dependencies, binary wheels only: cp312 manylinux wheels exist for all three)
  3. /srv/market/research-work (owned by market): research.db (the trimmed frozen copy), caches, the run stamp
  4. /etc/systemd/system/market-scalp.service (oneshot, User=market, Nice=19, idle I/O, MemoryMax=1200M,
     MemorySwapMax=2G, TimeoutStartSec=20min) and market-scalp.timer (hourly, RandomizedDelaySec=120,
     Persistent=true); enables the timer. The first run comes at the next hour (or: --status shows how to start one)
The service writes /srv/market/data/scalp_web and /srv/market/data/backtest_web, each a symlink to a version folder
next to it (scalp_web.v<time>), switched in one rename; the market app (User=market, review_server.py reads
MARKET_ROOT/scalp_web and backtest_web per request) reads them. After this, don't push them from a PC any more:
deploy/push_backtest.py refuses a symlinked folder unless --force.
"""
import argparse
import os
import subprocess
import sys
import tarfile
import tempfile

HOST = "maplestory-market.com"   # (by name: the server moved from 99.79.85.228 to 16.55.71.78, 2026-11-12, and the fixed address went nowhere)
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SSH = ["-i", KEY, "-o", "StrictHostKeyChecking=accept-new"]
CODE_DIR, VENV, WORK, DATA = "/srv/market/research", "/srv/market/research-venv", "/srv/market/research-work", "/srv/market/data"
# What refresh_scalp.py (server mode) imports or runs, and nothing else (checked by running it from a copy of
# exactly these files). sales.py: quote_book chains scans with it (keep it the same as the app's: --update after
# deploy/push_server.py brings a new one). schema.py: shared with sales.py.
FILES = ["sales.py", "schema.py", "research/mm_paths.py", "research/requirements.txt",
         "research/optimize/refresh_scalp.py", "research/optimize/export_scalp.py", "research/optimize/strategy.py",
         "research/optimize/fill_check.py", "research/backtest/engine.py", "research/backtest/export_web.py",
         "research/fairprice/fair_v3.py", "research/fairprice/harness/data.py",
         "research/fairprice/harness/interface.py", "research/deepdive/quotes/quote_book.py",
         "research/deepdive/item_identity/load.py", "research/deepdive/item_identity/eligibility.py",
         "research/deepdive/item_identity/item_key.py"]
REQUIREMENTS = "research/requirements.txt"   # the venv's pins (one place: refresh_scalp.py checks against it too)
PINNED = [ln.split("#")[0].strip() for ln in open(os.path.join(ROOT, REQUIREMENTS), encoding="utf-8")
          if "==" in ln.split("#")[0]]
# --no-lean: full caches, until the lean ones keep the columns fill_check.py reads (outcome, next_t, next_qty_items:
# quote_book.LEAN_COLS / engine.LEAN_EV); measured on the Mac at today's data: every step <= 0.82 GB resident
REFRESH = (f"{VENV}/bin/python {CODE_DIR}/research/optimize/refresh_scalp.py --source-db {DATA}/central.db "
           f"--out {DATA}/scalp_web --keep-days 3 --no-lean")

SERVICE = f"""[Unit]
Description=Maple market: refresh the Scalp tab (research/optimize/refresh_scalp.py, server mode)
After=market.service
[Service]
Type=oneshot
User=market
Group=market
Environment=MM_WORK={WORK}
Environment=PYTHONUNBUFFERED=1
WorkingDirectory={WORK}
ExecStart={REFRESH}
Nice=19
IOSchedulingClass=idle
MemoryMax=1200M
MemorySwapMax=2G
TimeoutStartSec=20min
"""
TIMER = """[Unit]
Description=Maple market: refresh the Scalp tab every hour
[Timer]
OnCalendar=hourly
RandomizedDelaySec=120
Persistent=true
Unit=market-scalp.service
[Install]
WantedBy=timers.target
"""

CODE_SWAP = f"""
sudo rm -rf {CODE_DIR}.new {CODE_DIR}.old
sudo mkdir -p {CODE_DIR}.new
sudo tar -C {CODE_DIR}.new -xzf /tmp/market_research.tar.gz
sudo chown -R root:root {CODE_DIR}.new && sudo chmod -R a+rX,go-w {CODE_DIR}.new
if [ -d {CODE_DIR} ]; then sudo mv {CODE_DIR} {CODE_DIR}.old; fi
sudo mv {CODE_DIR}.new {CODE_DIR}
sudo rm -rf {CODE_DIR}.old /tmp/market_research.tar.gz
sudo rm -f {WORK}/refresh_scalp.done.json    # the next run rebuilds even without a new scan
"""
INSTALL = f"""set -e
sudo apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3-venv
{CODE_SWAP}
if [ ! -x {VENV}/bin/python ]; then sudo python3 -m venv {VENV}; fi
sudo {VENV}/bin/python -m pip install -q --upgrade pip
sudo {VENV}/bin/python -m pip install -q --no-cache-dir --only-binary=:all: -r {CODE_DIR}/{REQUIREMENTS}
sudo {VENV}/bin/python -c "import numpy, pandas, scipy; print('venv:', numpy.__version__, pandas.__version__, scipy.__version__)"
sudo install -d -o market -g market -m 755 {WORK}
sudo tee /etc/systemd/system/market-scalp.service >/dev/null <<'EOF'
{SERVICE}EOF
sudo tee /etc/systemd/system/market-scalp.timer >/dev/null <<'EOF'
{TIMER}EOF
sudo systemctl daemon-reload
sudo systemctl enable --now market-scalp.timer
systemctl list-timers market-scalp.timer --no-pager
"""
SWAP = """set -e
if [ -n "$(swapon --show --noheadings)" ]; then echo "swap already on:"; swapon --show
elif [ -e /swapfile ]; then echo "/swapfile exists but is not on: left as it is"; ls -la /swapfile
else
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  swapon --show
fi
"""
STATUS = f"""systemctl list-timers market-scalp.timer --no-pager || true
systemctl status market-scalp.service --no-pager -n 0 || true
sudo journalctl -u market-scalp -n 60 --no-pager || true
ls -la {DATA} | grep -E 'scalp_web|backtest_web' || true
sudo cat {WORK}/refresh_scalp.done.json 2>/dev/null; echo
free -m; swapon --show
echo "start a run now: sudo systemctl start --no-block market-scalp; follow it: sudo journalctl -fu market-scalp"
"""
DISABLE = "sudo systemctl disable --now market-scalp.timer\nsystemctl list-timers --all --no-pager | grep market-scalp || true\n"
UNINSTALL = f"""sudo systemctl disable --now market-scalp.timer || true
sudo systemctl stop market-scalp.service || true
sudo rm -f /etc/systemd/system/market-scalp.service /etc/systemd/system/market-scalp.timer
sudo systemctl daemon-reload
sudo rm -rf {CODE_DIR} {VENV} {WORK}
echo "left in place: {DATA}/scalp_web and backtest_web (the website keeps the last exports) and any /swapfile"
"""

PLAN = {
    "install": [f"copy {len(FILES)} code files from {ROOT} to {CODE_DIR} (old copy replaced; root-owned)",
                "apt-get install python3-venv", f"create {VENV}, pip install -r {REQUIREMENTS}: {' '.join(PINNED)} (binary wheels only)",
                f"create {WORK} (owned by market)",
                "write /etc/systemd/system/market-scalp.service and market-scalp.timer, daemon-reload, enable --now the timer",
                f"hourly: {REFRESH} (as market, MM_WORK={WORK})"],
    "update": [f"copy {len(FILES)} code files from {ROOT} to {CODE_DIR} (old copy replaced)",
               f"remove {WORK}/refresh_scalp.done.json (the next hourly run rebuilds)"],
    "status": ["read only: timer, service, last 60 log lines, scalp_web, the last run's stamp, memory, swap"],
    "disable": ["systemctl disable --now market-scalp.timer (code, venv, work folder and scalp_web stay)"],
    "uninstall": ["disable and stop market-scalp, remove its unit files",
                  f"remove {CODE_DIR}, {VENV}, {WORK} (keeps {DATA}/scalp_web, backtest_web and any swap)"],
    "swap": ["if the server has no swap and no /swapfile: create a 2 GB /swapfile, swapon, add it to /etc/fstab"],
}


def ssh(host, script):
    """Run a bash script on the server (sent on stdin; it uses sudo where needed)."""
    subprocess.run(["ssh", *SSH, f"ubuntu@{host}", "bash -s"], input=script.encode(), check=True)


def push_code(host):
    missing = [f for f in FILES if not os.path.isfile(os.path.join(ROOT, f))]
    if missing:
        sys.exit(f"missing in this checkout: {missing}")
    fd, tar = tempfile.mkstemp(suffix=".tar.gz")
    os.close(fd)
    try:
        with tarfile.open(tar, "w:gz") as t:
            for f in FILES:
                t.add(os.path.join(ROOT, f), arcname=f)
        subprocess.run(["scp", "-q", *SSH, tar, f"ubuntu@{host}:/tmp/market_research.tar.gz"], check=True)
    finally:
        os.remove(tar)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default=HOST)
    g = ap.add_mutually_exclusive_group()
    for m in ("update", "status", "disable", "uninstall"):
        g.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--swap", action="store_true", help="(install) also a 2 GB /swapfile if there is no swap")
    ap.add_argument("--yes", action="store_true", help="don't ask before doing it")
    args = ap.parse_args(argv)
    mode = next((m for m in ("update", "status", "disable", "uninstall") if getattr(args, m)), "install")
    if args.swap and mode != "install":
        ap.error("--swap goes with the install")
    steps = PLAN[mode] + (PLAN["swap"] if args.swap else [])
    print(f"on {args.host} ({mode}):\n" + "\n".join(f"  - {s}" for s in steps))
    if mode != "status" and not args.yes and input("go ahead? [y/N] ").strip().lower() != "y":
        print("nothing done")
        return 1
    if mode in ("install", "update"):
        push_code(args.host)
    ssh(args.host, {"install": INSTALL, "update": "set -e\n" + CODE_SWAP, "status": STATUS, "disable": DISABLE,
                    "uninstall": UNINSTALL}[mode])
    if args.swap:
        ssh(args.host, SWAP)
    print("done" + ("; python deploy/setup_scalp_server.py --status shows the runs" if mode == "install" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())

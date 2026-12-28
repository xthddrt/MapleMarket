"""Copy a website tab's data made on this PC to the server's data folder, replacing what's there: central/<folder> ->
/srv/market/data/<folder> (FOLDERS below: each name's folder and what makes it). Needs the server's SSH key
(~/.ssh/maple-lightsail.pem). No restart needed: the server reads the files per request. The pages themselves
(review/*.html) go with deploy/push_server.py.

    python deploy/push_backtest.py                # backtest_web
    python deploy/push_backtest.py scalp          # scalp_web only
    python deploy/push_backtest.py backtest scalp fair  # all three
    ... --force                                   # also over a folder that is a symlink there

Only a folder that is a symlink there (what deploy/setup_scalp_server.py's refresh would make) is refused without --force.
The live refresh's (deploy/setup_refresh_server.py: fair_web, feed_web, equip_deviation_web, deviation_web) are plain
folders: a push of fair, feed, equip_deviation or deviation replaces them, live prices included, without asking.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HOST = os.environ.get("MM_SERVER_HOST", "maplestory-market.com")   # (by name: its address changed on 2026-11-12; localhost: run on the server itself)
KEY = os.path.expanduser(os.environ.get("MM_SSH_KEY") or os.path.join("~", ".ssh", "maple-lightsail.pem"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = "/srv/market/data"
SSH = ["-i", KEY, "-o", "StrictHostKeyChecking=accept-new"]
# Made by, in this order: research/backtest/export_web.py, research/optimize/export_scalp.py, research/fairprice/export_fair.py,
# research/optimize/export_feed.py, deploy/export_spots.py, and in research/optimize refresh_factors.py,
# export_deviation.py, export_equip_deviation.py
FOLDERS = {"backtest": "backtest_web", "scalp": "scalp_web", "fair": "fair_web", "feed": "feed_web", "spots": "spots_web",
           "factors": "factors_web", "deviation": "deviation_web", "equip_deviation": "equip_deviation_web"}
MARKER = {"spots_web": ("index.json", "img"), "factors_web": ("factors.json", "."),
          "deviation_web": ("quotes.json", "."), "equip_deviation_web": ("quotes.json", ".")}   # (the others: items.json and item/)


def remote_script(d, tar, force=False):
    """The server side of a push: unpacked next to the old copy, then swapped in, so the page never reads half a
    copy. A symlinked folder is the server's own refresh output: refused (exit 3) unless force, which replaces the
    link by this copy (the link's target stays until the server's next export removes it)."""
    guard = "" if force else (f"if [ -L {d} ]; then rm -f {tar}; echo '{d} is a symlink: the server refresh publishes it; "
                              f"not replaced (--force replaces it)' >&2; exit 3; fi; ")
    return (f"set -e; {guard}sudo rm -rf {d}.new {d}.old; sudo mkdir {d}.new; "
            f"sudo tar -C {d}.new -xzf {tar} --strip-components=1; "
            f"sudo chown -R market:market {d}.new; "
            f"if [ -e {d} ] || [ -L {d} ]; then sudo mv {d} {d}.old; fi; "
            f"sudo mv {d}.new {d}; sudo rm -rf {d}.old {tar}")


def _rsync(src, d, force):
    """The same push by rsync, much faster (fair_web is 209 MB, but each file changes only at its end): the live folder
    hard-linked to d.new on the server, rsync replaces each changed file there with a new one built from the old (the
    live copy's files are never written), then the same swap.
    Returns the ssh exit of the last step (3: a symlinked folder, refused); raises when rsync isn't here or fails."""
    if not shutil.which("rsync"):
        raise RuntimeError("rsync not installed")
    ssh = ["ssh", *SSH, f"ubuntu@{HOST}"]
    guard = "" if force else (f"if [ -L {d} ]; then echo '{d} is a symlink: the server refresh publishes it; "
                              f"not replaced (--force replaces it)' >&2; exit 3; fi; ")
    r = subprocess.run(ssh + [f"set -e; {guard}sudo rm -rf {d}.new {d}.old; "
                              f"if [ -d {d} ] && [ ! -L {d} ]; then sudo cp -al {d} {d}.new; fi"])
    if r.returncode:
        return r.returncode
    subprocess.run(["rsync", "-az", "--delete", "--chown=market:market", "--rsync-path=sudo rsync",
                    "-e", " ".join(ssh[:-1]), src + "/", f"ubuntu@{HOST}:{d}.new/"], check=True)
    return subprocess.run(ssh + [f"set -e; if [ -e {d} ] || [ -L {d} ]; then sudo mv {d} {d}.old; fi; "
                                 f"sudo mv {d}.new {d}; sudo rm -rf {d}.old"]).returncode


def push(name, force=False):
    src = os.path.join(ROOT, "central", name)
    marker, sub = MARKER.get(name, ("items.json", "item"))
    if not os.path.isfile(os.path.join(src, marker)):
        sys.exit(f"no {src}/{marker}: export it first")
    d = f"{DATA}/{name}"
    try:
        r = _rsync(src, d, force)
    except Exception as e:   # noqa: BLE001  (no rsync here, e.g. Windows, or it failed: the tar copy)
        print(f"rsync push of {name} not used ({type(e).__name__}: {e}): the tar copy", flush=True)
        r = _tar(src, name, d, force)
    if r == 3:
        sys.exit(f"not pushed: {HOST}:{d} is the server's own refresh output (--force replaces it)")
    if r:
        sys.exit(f"push of {name} failed (exit {r})")
    print(f"copied {src} ({len(os.listdir(os.path.join(src, sub)))} files) to {HOST}:{d}")


def _tar(src, name, d, force):
    fd, tar = tempfile.mkstemp(suffix=".tar.gz")
    os.close(fd)
    try:
        with tarfile.open(tar, "w:gz") as t:   # one file up, not 800 (one item file per key)
            t.add(src, arcname=name)
        subprocess.run(["scp", "-q", *SSH, tar, f"ubuntu@{HOST}:/tmp/{name}.tar.gz"], check=True)
    finally:
        os.remove(tar)
    return subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}", remote_script(d, f"/tmp/{name}.tar.gz", force)]).returncode


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", default=["backtest"], help=f"which: {list(FOLDERS)} (default backtest)")
    ap.add_argument("--force", action="store_true", help="also replace a folder the server's own refresh publishes")
    args = ap.parse_args(argv)
    bad = [n for n in args.names if n not in FOLDERS]
    if bad:
        sys.exit(f"unknown {bad}: choose from {list(FOLDERS)}")
    for n in args.names:
        push(FOLDERS[n], args.force)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

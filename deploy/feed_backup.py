"""Don't run it now (README.md, "The website's tabs"): the server builds the feed itself every 15 minutes
(deploy/setup_refresh_server.py), and when that is late this puts the model of before 2026-12-06 over it.
Backup for desk1's pricing feed (owner, 2026-10-12). Run every 15 minutes on another PC (scheduled task
"MapleMarketFeedBackup", deploy\\setup_feed_backup_task.cmd): if the server's feed (/api/feed meta.generated_ms) is
older than --max-age-min (30 by default: desk1 built it every 15), build and push it here with desk1's own command,
research/optimize/refresh_scalp.py --feed --push (same code, same feed; whichever PC pushes last wins). Needs what
desk1's task needs: the server's SSH key (~/.ssh/maple-lightsail.pem; copied by the owner, never through git) and
.venv-research. Fresh feed: nothing is done. Log: research/optimize/feed_backup.log.

    .venv\\Scripts\\python.exe deploy\\feed_backup.py [--max-age-min 30]
"""
import argparse
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import sync_client  # noqa: E402

LOG = os.path.join(REPO, "research", "optimize", "feed_backup.log")
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
RESEARCH_PY = os.path.join(REPO, ".venv-research", "Scripts" if os.name == "nt" else "bin",
                           "python.exe" if os.name == "nt" else "python")
REFRESH_TIMEOUT_S = 20 * 60


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def feed_age_min():
    """Minutes since the server's feed was built, or None if it can't be read."""
    try:
        meta = sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["meta"]
        return (time.time() * 1000 - meta["generated_ms"]) / 60000
    except Exception as e:
        log(f"couldn't read the server's feed: {type(e).__name__}: {e}")
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age-min", type=float, default=30.0)
    args = ap.parse_args(argv)
    age = feed_age_min()
    if age is not None and age <= args.max_age_min:
        return 0   # (the server keeps it fresh: nothing to do, nothing logged)
    log(f"the feed is {'unreadable' if age is None else f'{age:.0f} min old'} (over {args.max_age_min:.0f}): "
        f"building it here")
    if not os.path.exists(KEY):
        log(f"no SSH key at {KEY}: can't fetch the server's data or push (the owner copies it from desk1)")
        return 1
    if not os.path.exists(RESEARCH_PY):
        log(f"no research environment ({RESEARCH_PY}): python -m venv .venv-research, "
            f"then pip install -r research/requirements.txt")
        return 1
    t0 = time.time()
    try:
        r = subprocess.run([RESEARCH_PY, os.path.join("research", "optimize", "refresh_scalp.py"), "--feed", "--push"],
                           cwd=REPO, timeout=REFRESH_TIMEOUT_S)
        code = r.returncode
    except subprocess.TimeoutExpired:
        code = "timed out"
    after = feed_age_min()
    log(f"refresh_scalp.py --feed --push: exit {code} in {time.time() - t0:.0f}s; the feed is now "
        f"{'unreadable' if after is None else f'{after:.0f} min old'} (its own log: research/optimize/refresh_scalp.log)")
    return 0 if code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

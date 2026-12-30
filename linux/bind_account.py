"""A new display tied to the Google account the owner just signed in with, and its scraper started: one command, seconds
(owner, 2026-12-30, after :17 waited ~8 minutes for these steps done by hand: "why is there such a long delay between when
I tell you to do it and its done. fix that as well").

linux/new_display.sh builds a display before its account is known: its sandbox's identity is STATE/id/default, made at
the build and seen by Nexon and Google at the owner's sign-in. This keeps that identity for the account (not a new one:
the account would look like it moved to a new device), and writes the account where the sandbox and the runner read it.

    python3 linux/bind_account.py N                 tie :N to the account its Chrome is signed in to
    python3 linux/bind_account.py N --start H       ... then start its runner and keeper (keep_runner.sh H): H the hours
                                                    left in the shift slot it will have (the shift timer stops it at the
                                                    slot's end once the server's rotation names it)
    python3 linux/bind_account.py N --dry-run       what it would do

Refused: Chrome signed in to no account or to several; the sandbox holding another account's identity (a display is one
account's for good: sandbox_identity.other_accounts). Done again on a display already tied to its account: nothing changes.
"""
import argparse
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sandbox_identity as si  # noqa: E402

HOME = os.path.expanduser("~")
RUNNER_ARGS = "--mover --channel 1-40 --next oldest --repeat"


def chrome_accounts(n):
    """The Google accounts display :n's Chrome is signed in to."""
    out = set()
    for p in glob.glob(os.path.join(HOME, ".config", f"google-chrome-maple-{n}", "*", "Preferences")):
        try:
            prefs = json.load(open(p, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.update(str(a.get("email") or "").strip().lower() for a in prefs.get("account_info") or [] if a.get("email"))
    return sorted(out)


def checkout(n):
    try:
        c = subprocess.run([sys.executable, os.path.join(HERE, "display_walls.py"), "checkout", str(n)],
                           capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        c = ""
    return c or os.path.join(HOME, f"MapleMarket-{n}")


def write_json(path, data):
    t = path + ".tmp"
    with open(t, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.chmod(t, os.stat(path).st_mode & 0o777)
    os.replace(t, path)


def write_in_place(path, text):
    """In place, not replaced: the running sandbox has STATE/google_account bound read-only (a new file wouldn't show)."""
    with open(path, "a+", encoding="utf-8") as f:
        f.seek(0)
        f.truncate()
        f.write(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int)
    ap.add_argument("--start", type=int, metavar="HOURS")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    n, dry = a.n, a.dry_run
    accounts = chrome_accounts(n)
    if len(accounts) != 1:
        sys.exit(f"STOP: :{n}'s Chrome is signed in to {len(accounts)} accounts ({', '.join(accounts) or 'none'}): one is needed")
    acc = accounts[0]
    state = os.path.join(HOME, ".config", f"maple-sandbox-{n}")
    co = checkout(n)
    cfg_path = os.path.join(co, "config.local.json")
    if not os.path.isdir(state) or not os.path.isfile(cfg_path):
        sys.exit(f"STOP: no display :{n} here ({state}, {cfg_path})")
    others = si.other_accounts(state, acc)
    if others:
        sys.exit(f"STOP: :{n}'s sandbox holds another account's identity ({', '.join(others)}): a new account gets a display "
                 "built from nothing (linux/new_display.sh)")
    ids = os.path.join(state, "id")
    mine, default = os.path.join(ids, si.slug(acc)), os.path.join(ids, "default")
    did = []
    if not os.path.isdir(mine) and os.path.isdir(default):
        did.append(f"identity: {default} kept for {acc} (renamed)")
        if not dry:
            os.rename(default, mine)
    ident = os.path.join(mine, "identity.json")
    if os.path.isfile(ident):
        d = json.load(open(ident, encoding="utf-8"))
        if d.get("account") != acc:
            did.append("identity.json: its account set")
            if not dry:
                d["account"] = acc
                write_json(ident, d)
    for f in ("google_account", "marker-owner"):
        p = os.path.join(state, f)
        try:
            now = open(p, encoding="utf-8").read().strip()
        except OSError:
            now = None
        if now != acc:
            did.append(f"{p}: the account")
            if not dry:
                write_in_place(p, acc + "\n")
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    if cfg.get("google_account") != acc:
        did.append(f"{cfg_path}: google_account")
        if not dry:
            cfg["google_account"] = acc
            write_json(cfg_path, cfg)
    print(f":{n} is {acc}'s" + ("" if did else " already"))
    for line in did:
        print(("  would: " if dry else "  ") + line)
    if a.start:
        cmd = (f"cd {co} && MM_RUNNER_ARGS='{RUNNER_ARGS}' MM_DISPLAY=:{n} setsid nohup linux/keep_runner.sh {a.start} "
               ">/dev/null 2>&1 </dev/null & disown")
        if dry:
            print(f"  would: start its runner and keeper for {a.start} h")
            return
        # (a unit name of the keeper's own pattern: the shift timer stops it by that at the slot's end)
        subprocess.run(["systemd-run", "--user", "--scope", "-q", f"--unit=mm{n}-keeper-{os.getpid()}", "bash", "-c", cmd],
                       check=True)
        print(f"  its runner and keeper started for {a.start} h: logs/keep_runner_{n}.log, logs/crawl_*.log in {co}")


if __name__ == "__main__":
    main()

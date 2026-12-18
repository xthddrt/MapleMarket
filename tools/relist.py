"""Ask buyer/seller runners for a relist of their store (owner, 2026-12-11: "lets do a reslist fully which is like
consider everything in inventory and storage. choose what it needs the relist. do we have that built i can call for",
then "check same spot first before looking for new fresh spot"; since 2026-12-18 every new store goes up in another
room than the one before: OWNER_DECISIONS 299).

    .venv/bin/python tools/relist.py 11             the quick relist: closed, and a new store set up at once in another
                                                    room (store_reprice.txt)
    .venv/bin/python tools/relist.py 11 --full      the full relist: closed, then as after a buy trip: the storage step
                                                    tried again at once (what to take out for the store, what to store),
                                                    a new plan of the listings from all that's held, a new store in
                                                    another room (store_relist_full.txt)
    .venv/bin/python tools/relist.py 8 11 --full    several displays at once

A display number is its checkout (linux/display_walls.py checkout N, else ~/MapleMarket-N); a path is taken as the
checkout itself. Only the file is written: the runner takes it at its next look (a buy order first). Exit 1 when a
checkout isn't found or has no runner running (the file is written all the same: the runner takes it when it starts).
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = {False: "store_reprice.txt", True: "store_relist_full.txt"}   # (task_runner: the quick one, the full one)


def checkout(arg):
    """The checkout a display number or a path names (its real path), or None."""
    if os.path.isdir(arg):
        return os.path.realpath(arg)
    if not arg.isdigit():
        return None
    walls = os.path.join(ROOT, "linux", "display_walls.py")
    if os.path.exists(walls):
        out = subprocess.run([sys.executable, walls, "checkout", arg], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip() and os.path.isdir(out.stdout.strip().splitlines()[-1]):
            return os.path.realpath(out.stdout.strip().splitlines()[-1])
    guess = os.path.expanduser(f"~/MapleMarket-{arg}")
    return os.path.realpath(guess) if os.path.isdir(guess) else None


def runner_in(co):
    """True when a task_runner.py runs in checkout `co` (Linux: by its working folder; elsewhere: not known, True)."""
    if not sys.platform.startswith("linux"):
        return True
    out = subprocess.run(["pgrep", "-f", r"^[^ ]*python[^ ]*( -[^ ]+)* ([^ ]*/)?task_runner\.py( |$)"],
                         capture_output=True, text=True).stdout
    for p in out.split():
        try:
            if os.path.realpath(os.readlink(f"/proc/{p}/cwd")) == co:
                return True
        except OSError:
            pass
    return False


def ask(co, full):
    """The relist file written in checkout `co`: its path."""
    path = os.path.join(co, FILES[full])
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"asked by hand (tools/relist.py{' --full' if full else ''}) {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    return path


def main(argv):
    full = "--full" in argv
    names = [a for a in argv if a != "--full"]
    if not names or any(a.startswith("-") for a in names):
        print(__doc__.strip().split("\n\n")[1])
        return 2
    rc = 0
    for a in names:
        co = checkout(a)
        if co is None:
            print(f"{a}: no checkout found")
            rc = 1
            continue
        path = ask(co, full)
        running = runner_in(co)
        print(f"{a}: {'full' if full else 'quick'} relist asked ({path})"
              + ("" if running else ": NO RUNNER RUNNING there, taken when one starts"))
        rc = rc or (0 if running else 1)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

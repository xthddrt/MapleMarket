"""A game update tells this PC's Claude session by itself (owner, 2026-12-17: "yes build it").

A game update can renumber the game's messages (2026-11-18, 11-24, 12-09). The displays then read shops from the screen,
slower, and raise the alert "packet_numbers"; until now nothing more came of it until the owner asked a session.
Every 5 minutes (mm-patch-check.timer) this looks for a game version that packet_numbers.py doesn't know, here or on
GitHub, in the displays' alerts and in their game files. One message then goes to the session without the desktop app
(linux/claude_session.sh, NAME-NA): it follows PATCH_UPDATE.md, pushes, and tells the owner. One PC with this is enough:
the others take the new numbers from GitHub.

    patch_check.py               one look (the timer's)
    patch_check.py --status      what it sees and what it has sent; sends nothing
    patch_check.py --install     the timer, kept over a reboot;  --uninstall: gone

The message is typed into the session's keyboard (its "keys" pipe), so only while the session is idle: with a question on
its screen, typed text could answer it. It counts as sent once it is in the conversation's file, else it's typed again at
the next look, TRIES times at most; then the desktop alert "patch_check".
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

import alerts
import packet_numbers

ROOT = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
STATE = os.path.join(ROOT, "logs", "patch_check.json")
KEYS = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "claude-session", "keys")
READ_MIN = 15      # after the first alert: the new numbers are worked out from ~10 shops opened meanwhile
SILENT_MIN = 90    # a new game file and no alert: no display got into the game since, so the sign-in may need a look
OLD_DAYS = 3       # alerts older than this: not looked at
TRIES = 3
UNIT = "mm-patch-check"


def displays():
    """{display: its checkout}: the runners' own checkouts on this PC."""
    out = {}
    for d in glob.glob(os.path.join(HOME, "MapleMarket-*")):
        m = re.fullmatch(r"MapleMarket-(\d+)", os.path.basename(d))
        if m and os.path.exists(os.path.join(d, "config.local.json")):
            out[int(m[1])] = d
    return dict(sorted(out.items()))


def game_file(folder):
    try:
        with open(os.path.join(folder, "config.local.json"), encoding="utf-8") as f:
            prefix = json.load(f).get("wine_prefix") or "~/.wine"
    except (OSError, ValueError):
        return None
    return os.path.join(os.path.expanduser(prefix), "drive_c", "Nexon", "Library", "maplestorycw", "appdata",
                        "MapleStory.exe")


def alerts_of(folder, now):
    """(time, build, misfit) of its "packet_numbers" alerts. misfit: a known build whose messages don't fit its numbers."""
    try:
        with open(os.path.join(folder, "logs", "alerts.jsonl"), encoding="utf-8") as f:
            lines = [x for x in f if '"packet_numbers"' in x]
    except OSError:
        return []
    out = []
    for line in lines[-300:]:
        try:
            r = json.loads(line)
            t, why = float(r["ts"]), r["message"]
        except (ValueError, KeyError, TypeError):
            continue
        m = re.search(r"0x[0-9a-fA-F]{6,8}", why)   # (none: the game's file was being written, nothing known)
        if r.get("kind") == "packet_numbers" and m and now - t < OLD_DAYS * 86400:
            out.append((t, int(m[0], 16), "isn't in packet_numbers.py" not in why))
    return out


def look(now):
    """{key: {"build", "misfit", "alert": the first alert's time or None, "displays"}} of what needs new numbers."""
    out = {}
    for n, folder in displays().items():
        found = [(b, misfit, t) for t, b, misfit in alerts_of(folder, now)]
        build = packet_numbers.game_build(game_file(folder) or "/nonexistent")
        if build is not None:
            found.append((build, False, None))
        for b, misfit, t in found:
            if not misfit and packet_numbers.for_build(b):
                continue   # (known by now: a display on older code still says so until its next start)
            e = out.setdefault(f"0x{b:08x}" + ("-misfit" if misfit else ""),
                               {"build": b, "misfit": misfit, "alert": None, "displays": set()})
            e["displays"].add(n)
            if t is not None:
                e["alert"] = min(t, e["alert"] or t)
    return out


def on_github(build):
    """Another PC's session was first: the build is in GitHub's packet_numbers.py. None: GitHub can't be asked."""
    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, timeout=60)
    try:
        if git("fetch", "-q", "origin", "main").returncode:
            return None
        r = git("show", "origin/main:packet_numbers.py")
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None if r.returncode else re.search(f"0x0*{build:x}\\b", r.stdout, re.I) is not None


def session():
    """(its status, its conversation's file) of the session without the app; None: it doesn't run."""
    names = {os.path.basename(f)[:-3] for f in glob.glob(os.path.join(HOME, ".config", "claude-session", "*.id"))}
    for f in glob.glob(os.path.join(HOME, ".claude", "sessions", "*.json")):
        try:
            with open(f, encoding="utf-8") as h:
                d = json.load(h)
            os.kill(int(d["pid"]), 0)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if d.get("name") in names:
            talk = glob.glob(os.path.join(HOME, ".claude", "projects", "*", f"{d.get('sessionId')}.jsonl"))
            if talk:
                return d.get("status"), talk[0]
    return None


def typed(text):
    """Typed into the session, then Enter. False: nobody reads its keyboard."""
    try:
        fd = os.open(KEYS, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        os.write(fd, text.encode())
        time.sleep(1.5)   # (with the text in one go, the Enter would be a new line of it)
        os.write(fd, b"\r")
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def arrived(sent):
    try:
        with open(sent["file"], "rb") as f:
            f.seek(sent["from"])
            return sent["mark"].encode() in f.read()
    except OSError:
        return False


def message(key, e, mark):
    where = " ".join(f":{n}" for n in sorted(e["displays"]))
    if e["misfit"]:
        what = f"The messages of the game's version 0x{e['build']:08x} don't fit its numbers in packet_numbers.py"
    else:
        what = f"The game was updated: its version 0x{e['build']:08x} is not in packet_numbers.py, here or on GitHub"
    since = (f"shops are read from the screen since {time.strftime('%m-%d %H:%M', time.localtime(e['alert']))}"
             if e["alert"] else f"and no display got into the game in {SILENT_MIN} minutes since: look at the sign-in first")
    return (f"[{mark}: sent by patch_check.py on this PC, not typed by the owner] {what} (on {where}); {since}. "
            "The owner asked on 2026-12-17 that this session then redoes the packet numbers by itself: follow "
            "PATCH_UPDATE.md, run the tests it names, push to main, and tell the owner here in plain words what changed. "
            "Restart no display without the owner's OK: each takes the new code at its next start. First see that no other "
            "session (HOME-1-NA, HOME-2) is on it already.")


def run(now=None):
    now = now or time.time()
    try:
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    before = json.dumps(state, sort_keys=True)
    for key, e in look(now).items():
        s = state.setdefault(key, {"seen": now, "tries": 0})
        if s.get("done"):
            continue
        if s.get("sent") and arrived(s["sent"]):
            s["done"] = "sent"
            print(f"{key}: the session has the message")
            continue
        if now < (e["alert"] + READ_MIN * 60 if e["alert"] else s["seen"] + SILENT_MIN * 60):
            print(f"{key}: a new game version, seen on {sorted(e['displays'])}; the session is told a little later")
            continue
        if not e["misfit"] and on_github(e["build"]):
            s["done"] = "on GitHub"
            print(f"{key}: its numbers are on GitHub already: nothing to send")
            continue
        if s["tries"] >= TRIES:
            s["done"] = "not delivered"
            alerts.record("patch_check", f"the game's new version {key} needs new packet numbers, and the Claude session "
                                         "could not be told: ask one to follow PATCH_UPDATE.md")
            print(f"{key}: {TRIES} messages didn't arrive: the desktop alert instead")
            continue
        who = session()
        if who is None or who[0] != "idle":
            print(f"{key}: the session {'does not run' if who is None else 'is ' + str(who[0])}: at the next look")
            continue
        mark = f"Automatic patch check {key} no. {s['tries'] + 1}"
        sent = {"at": now, "mark": mark, "file": who[1], "from": os.path.getsize(who[1])}
        if typed(message(key, e, mark)):
            s["tries"] += 1
            s["sent"] = sent
            print(f"{key}: message typed into the session")
        else:
            print(f"{key}: nobody reads the session's keyboard: at the next look")
    if json.dumps(state, sort_keys=True) != before:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(STATE + ".tmp", STATE)
    return state


def status():
    for n, folder in displays().items():
        b = packet_numbers.game_build(game_file(folder) or "/nonexistent")
        s = packet_numbers.for_build(b) if b is not None else None
        print(f":{n}  game version {'not read' if b is None else f'0x{b:08x}'}  "
              f"{'numbers of ' + s['name'] if s else 'NO numbers for it' if b is not None else ''}")
    who = session()
    print("the session: " + ("doesn't run" if who is None else str(who[0])) + f"; its keyboard is {'there' if os.path.exists(KEYS) else 'missing'}")
    new = look(time.time())
    print("needs new numbers: " + (", ".join(f"{k} on {sorted(e['displays'])}" for k, e in new.items()) or "nothing"))
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            print("told so far: " + f.read())


def install(on):
    d = os.path.join(HOME, ".config", "systemd", "user")
    files = [os.path.join(d, UNIT + x) for x in (".service", ".timer")]

    def ctl(*a):
        return subprocess.run(["systemctl", "--user", *a], capture_output=True, text=True)
    if not on:
        ctl("disable", "--now", UNIT + ".timer")
        for f in files:
            if os.path.exists(f):
                os.remove(f)
        ctl("daemon-reload")
        print("the patch check is gone")
        return 0
    os.makedirs(d, exist_ok=True)
    with open(files[0], "w", encoding="utf-8") as f:
        f.write("[Unit]\nDescription=MapleMarket: a game update tells this PC's Claude session (patch_check.py)\n\n"
                f"[Service]\nType=oneshot\nWorkingDirectory={ROOT}\nExecStart={ROOT}/.venv/bin/python patch_check.py\n"
                "MemoryMax=400M\nTimeoutStartSec=180\n")
    with open(files[1], "w", encoding="utf-8") as f:
        f.write("[Unit]\nDescription=MapleMarket: the patch check every 5 minutes\n\n"
                "[Timer]\nOnCalendar=*:2/5\n\n[Install]\nWantedBy=timers.target\n")
    ctl("daemon-reload")
    r = ctl("enable", "--now", UNIT + ".timer")
    print("the patch check runs every 5 minutes, kept over a reboot" if r.returncode == 0 else r.stderr.strip())
    return r.returncode


if __name__ == "__main__":
    if sys.argv[1:] in (["--install"], ["--uninstall"]):
        sys.exit(install(sys.argv[1] == "--install"))
    elif sys.argv[1:] == ["--status"]:
        status()
    elif sys.argv[1:]:
        sys.exit(__doc__)
    else:
        run()

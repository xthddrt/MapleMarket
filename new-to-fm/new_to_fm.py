"""A new character from character select to the Free Market, in one go (owner, 2026-11-27 21:1x: "consolidate the entire
flow. from character creation to in fm"). Each stage is its own tool, run in turn; any stage that stops, stops it all
(nothing more pressed), and --from starts again at a stage:

  select  new-to-fm/to_character_select.py    the launcher to character select: the game's download, PLAY, Login, the
                                          WINDIA tab, a channel (owner, 2026-12-06, mini-5 :11: "why didnt you click
                                          play i had to do it myself": create was started on the launcher and stopped)
  create  new-to-fm/create_character.py NAME   12/5/4/4, the name, OK (at character select)
  setup   new-to-fm/setup_character.py --slot N  log in, the owner's first-login set-up (Shift jump, C attack, ...)
  route   new-to-fm/replay_route.py           the tutorial maps 0 -> 40 by the owner's keys
  fm      new-to-fm/maple_island.py to-fm     snails to 150 mesos (level-ups: AP to HP), the ship, the owner's ledges to
                                          each portal, the death on 10001020, the town, the FM's door

    DISPLAY=:9 MM_NESTED=1 python new-to-fm/new_to_fm.py [NAME] [--slot 1] [--from setup]   (no NAME: a random made-up one)

Run it in its own scope: systemd-run --user --scope -p MemoryMax=2G ... (the owner types any password or code).

A VPN exit that changes its address by itself (Mysterium's residential exits do, under a tunnel that stays up; the game
server then hears nothing more from the client) is restarted as the runners do (owner, 2026-11-29: "make new to fm
restart on vpn drift too"): exit_watch looks through the display's tunnel every 20 s. In the fm stage (tens of minutes,
and it plays on from any map from Snail Hunting Ground I to the FM) the stage is stopped, the client restarted on a new
exit (login.restart_client: the sandbox and the tunnel too) and logged back in, and fm started again, up to
DRIFT_RESTARTS times. In create, setup and route (seconds to a minute; they can't take up again half-way) a drift stops
the stage, and the log says how to go on. In create before any name was taken (nothing made) the run ends with
MOVED_UNMADE, and the runner (new_account.py) restarts the client on a new exit and runs create again by itself.
(CobbleCinder on linux-B :6, 2026-11-29: the exit went 50.35.x.x -> 208.85.x.x at ~22:58 mid-fm; the server
silent, its level-2 AP never answered; restarted by hand at 23:02.)

A stage that stops by itself in fm, and an fm stage that still runs but gets nowhere (its position unmoved and nothing
killed, picked up, rested, levelled or died for STALL_S, 5 min), is stuck: the stage stopped, the client and its display (Xwayland)
restarted on the same exit, and fm started again, up to STUCK_RESTARTS times. (BreadBkr168 on mini-8 :5, 2026-12-04
16:37: at the east edge of a Snail Hunting Ground I ledge facing left, a snail 47 px behind it to the right, the attack
held for minutes and nothing hit; the stage's "status:" line every 10 s the same (1960, -205); owner: "it looks like
it got stuck, have reset logic of restarting wayland when it gets stuck in new to fm and resume it".)

A stage that stops by itself on something it doesn't know (its own error: "Shanks: no dialog after the double-click", a
name box it can't read, a Traceback) is not restarted: the run stops there and leaves the game and launcher as they are,
the screen saved (logs/new_to_fm-STAGE-HHMMSS.png), for whoever runs it (a Claude session) to look, put it right, and go
on --from that stage (owner, 2026-12-10: "not just shutdown everything when you run into an unknown. you can just stop
pass it to the claude, let them figure it out and save a restart": the restart it had took ~3 min and changed nothing
the stage didn't know). A stall and a silent server, above, still restart: those are the restart's to clear.

A game server that sends nothing for SILENT_S in fm (the display's packet recording, captures/packets) is a dead
connection: the same restart at once, not after STALL_S. (That same 16:37: the server's last message, then nothing; the
VPN tunnel had died under the same exit IP, so no drift was seen, and the fight swung at a world that no longer moved.
In fm the server is never quiet a second: mobs and other players; 25 s at most on the tutorial's empty maps.)

A game build whose island numbers aren't in packet_numbers.py (a game update; new-to-fm/island_numbers.py) is a run that
can't finish: the fm stage stops at once with maple_island.NO_NUMBERS and the run with it, no restart (a restart can't
bring numbers). So that the run still leaves what's needed to place them (owner, 2026-12-10: "make it robust so future
patches it can still functional or be easily made functional"), the proxy's RECORD_ALL (packet_proxy.py) is on for the
whole run while the game's build lacks any of them, required or optional (looked at before each stage: the build is
known once the game is installed), and the fm stage plays a short probe first when it can't play; then
new-to-fm/place_numbers.py on that recording. (An optional one missing, the fm stage plays on and the recording catches
it where it comes: Shanks's dialog, a level-up's AP.)
"""
import argparse
import fcntl
import glob
import os
import re
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
STAGES = ["select", "create", "setup", "route", "fm"]
# The stage a run is at (logs/new_to_fm.stage) and what --resume runs from character select for each: a run the keeper
# cut short with the whole display (owner, 2026-12-20: Mini-2 :11's GPU hang at 11:12 in fm's snails, then the runner held
# for a look; "fix that in the code. and get new to fm improved so it can deal with this")
STAGE_MARK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "new_to_fm.stage")
RESUME_FROM = {"setup": ["setup", "route", "fm"], "route": ["setup", "route", "fm"], "fm": ["setup", "fm"]}
RESUMABLE = {"fm"}       # stages that start again after a drift restart, from wherever the character is
DRIFT_RESTARTS = 3       # at most this many drift restarts in one run
STUCK_RESTARTS = 3       # at most this many restarts of a stage that stopped by itself (stuck): owner, 2026-12-04, mini-7 :5,
#                          stuck at 10000020's east portal (the client's Up sent the portal packet, the server never took
#                          it): "if its getting stuck then restart the wayland and resume the route to fm"
ROUTE_AGAIN = 2          # a route that stopped by itself (a map that didn't come, off the owner's way) run again this many
#                          times from the map it's on, then once more after a client restart, before it stops for a look
#                          (owner, 2026-12-17, mini-1 :8, stopped on map 30 with map 40's portal right there, and a plain
#                          `--from route` then went through: "make the code smarter so it doesn't just stop for no reason")
LOOK_S = 2.0             # how often the stage is checked for a drift (exit_watch's own look: every 20 s)
STALL_S = 300            # fm with no progress this long is stuck: above every wait of its own that says nothing (a walk
#                          to a portal, maple_island.walk_to, and the death on 10001020, die_and_revive: 180 s each; the
#                          town rest says "resting" every 20 s); a snail fight kills within a minute (49 s at most
#                          without progress in BreadBkr168's fm before it stuck)
MOVED_PX = 5             # a "status:" position this far from the last one is progress
STATUS_AT = re.compile(r"status: .*?, at \((-?\d+), (-?\d+)")
PROGRESS = re.compile(r"killed|level \d|map \d|rest|loot|pick|mesos|portal|die|revive", re.I)
STALLED = "stalled"      # run_stage's answer for a stage stopped here for no progress
SILENT_S = 60            # fm with no message from the game server this long: its connection is dead
SILENT = "silent"        # run_stage's answer for a stage stopped here for a silent server
CAPTURES = os.path.join(ROOT, "captures", "packets")   # (the display's sandbox records the game's messages here)
RECORD_ALL = os.path.join(CAPTURES, "RECORD_ALL")     # (packet_proxy.py: every message of the connections made meanwhile)
NO_NUMBERS = 4           # maple_island.NO_NUMBERS: the game's build has no island numbers
MOVED_UNMADE = 75        # this run's exit code: the exit moved in create before any name was taken (nothing made: the
#                          runner, new_account.py, restarts the client on a new exit and runs create again by itself)
NAME_TAKEN = re.compile(r"is free'?$|^CREATED ")   # create's lines once a name is taken (its are-you-sure box)
MADE = [False]           # this run's create took a name: a character may be made (create never again by itself)


class ServerWatch:
    """When the game server last sent anything: the display's packet recording (packet_proxy.py, the newest
    captures/packets/proxy-*.jsonl), read as it grows from where it was when the stage started. Nothing known (no
    recording): never silent."""

    def __init__(self):
        self.t, self.path, self.pos = time.time(), None, 0
        self.look(start=True)

    def look(self, start=False):
        try:
            newest = max(glob.glob(os.path.join(CAPTURES, "proxy-*.jsonl")), key=os.path.getmtime)
            if newest != self.path:   # (the first, or a new sandbox's: from its start)
                self.path, self.pos = newest, os.path.getsize(newest) if start else 0
            with open(newest, "rb") as f:
                f.seek(self.pos)
                data = f.read()
        except (ValueError, OSError):
            return
        whole = data[:data.rfind(b"\n") + 1]   # (a line still being written: read next time)
        self.pos += len(whole)
        if b'"server_to_client"' in whole:
            self.t = time.time()

    def silent_s(self):
        return time.time() - self.t if self.path else 0.0


class Progress:
    """When the stage last got somewhere, from its log lines (each echoed as it comes): a "status:" line at a new
    position, or any line of a kill, a pick-up, a rest, a level, a map or a portal. Its other lines (a target, a hurt,
    the last keys) come in a stuck fight too and don't count."""

    def __init__(self):
        self.t, self.pos = time.time(), None

    def see(self, line):
        m = STATUS_AT.search(line)
        if m:
            p = (int(m[1]), int(m[2]))
            if self.pos is None or max(abs(p[0] - self.pos[0]), abs(p[1] - self.pos[1])) >= MOVED_PX:
                self.pos, self.t = p, time.time()
        elif PROGRESS.search(line):
            self.t = time.time()


def log(line):
    print(time.strftime("%H:%M:%S"), line, flush=True)


def display_env():
    """The environment linux/own_display.sh gives the runner, set when this was started without it (DISPLAY=:N and
    MM_NESTED=1 alone): the display's sandbox (MM_SANDBOX: exit_watch and the restart need it) and its sign-in Chrome
    (MM_CHROME_DIR; :5 ~/.config/google-chrome-maple, :N its -N folder, as own_display.sh and linux/xdg-open)."""
    d = os.environ.get("DISPLAY", "")
    if not (sys.platform.startswith("linux") and d.startswith(":") and d[1:].isdigit()):
        return
    os.environ.setdefault("MM_NESTED", "1")
    os.environ.setdefault("MM_SANDBOX", os.path.join(ROOT, "linux", "sandbox.sh"))
    chrome = os.path.expanduser("~/.config/google-chrome-maple") + ("" if d == ":5" else f"-{d[1:]}")
    os.environ.setdefault("MM_CHROME_DIR", chrome)


def drift(look=False):
    """(why, force) when the display's VPN exit moved since its sandbox started (login.exit_drift), else None."""
    try:
        import login
        return login.exit_drift(look)
    except Exception as e:   # noqa: BLE001  (no watch here: nothing known)
        log(f"(the exit couldn't be checked: {type(e).__name__}: {e})")
        return None


def let_go():
    """Keys a stopped stage may have left held (replay_route and the fight hold arrows, Shift, C)."""
    try:
        import game_io
        for k in ("left", "right", "up", "down", "shift", "c", "z"):
            game_io.key_up(k)
    except Exception:   # noqa: BLE001
        pass


def restart(why, force, new_exit=True):
    """The client restarted (the sandbox and the display too: fresh) and logged back in (the runners' own restart);
    True when back in the game. new_exit: on a new VPN exit too (a moved exit); a stuck stage restarts on the same."""
    import login
    log(f"=== {why}: restarting the client" + (" on a new VPN exit" if new_exit else ""))
    hwnd = login.restart_client(why, lambda s: log(s.strip()), fresh=True, new_exit=new_exit, force=force)
    if hwnd is None:
        log("the restart couldn't be done (above); stopped")
        return False
    if not login.ensure_in_game(hwnd, lambda s: log(s.strip())):
        log("restarted, but not back in the game; stopped")
        return False
    log("back in the game after the restart")
    return True


STAGE = [None]   # the stage running now, stopped with this run (stop() below)


def stop(signum, frame):
    """This run stopped (its PID killed, Ctrl-C): its stage too, and the keys let go. Was: the stage played on alone,
    and the next run's stage beside it, two fights pressing keys over each other (work-1 :5, 2026-12-03 15:44-15:48:
    every line twice, pick-ups back and forth, an Enter into the chat)."""
    p = STAGE[0]
    record_all(False, quiet=True)
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
    let_go()
    sys.exit(f"stopped (signal {signum})")


def record_all(on, why="", quiet=False):
    """The proxy's RECORD_ALL on or off (its connections made from now on); said when it changes (quiet: the run's own
    end, after its last word)."""
    if on and not os.path.exists(RECORD_ALL):
        os.makedirs(CAPTURES, exist_ok=True)
        open(RECORD_ALL, "w").close()
        log(f"every message recorded from the game's next connection (captures/packets/RECORD_ALL): {why}")
    elif not on and os.path.exists(RECORD_ALL):
        os.remove(RECORD_ALL)
        if not quiet:
            log("RECORD_ALL off: the build's island numbers are all known")


def numbers_check():
    """RECORD_ALL on while the game's build lacks an island number a recording can place (island_numbers.missing: the
    required ones, whose lack stops the fm stage, and the optional ones it does without, npc_talk, ap_up, ..., of those
    place_numbers.py has a shape for: island_numbers.shaped), off once it has them. A run on such a build so records what
    place_numbers.py needs as it plays. (One with no shape, quest, sp_up, use_item, would keep it on every run for
    nothing: each run ~10 MB.)"""
    import island_numbers as isn
    build = isn.build_of_game()
    shaped = isn.shaped()
    lack = isn.missing(build) + [n for n in isn.missing(build, isn.OPTIONAL) if n in shaped]
    record_all(bool(lack), f"build {build:#x} lacks {', '.join(lack)}" if build is not None and lack else
               "the game's build isn't known yet (not installed?)")


def end_stage(p):
    p.terminate()
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
    let_go()


def run_stage(cmd, watch=False):
    """The stage's exit code, or (why, force) when the exit moved while it ran, or, when watch, SILENT when the game
    server sent nothing for SILENT_S or STALLED when it got nowhere for STALL_S (the stage stopped then, all three).
    Its output is echoed line by line, read for progress when watch."""
    server = ServerWatch() if watch else None
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True, bufsize=1, errors="replace",
                         env=dict(os.environ, PYTHONUNBUFFERED="1"))
    STAGE[0] = p
    prog = Progress()

    def echo():
        for line in p.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            prog.see(line)
            if NAME_TAKEN.search(line.strip()):
                MADE[0] = True
    reader = threading.Thread(target=echo, daemon=True)
    reader.start()
    while True:
        try:
            code = p.wait(timeout=LOOK_S)
            reader.join(timeout=5)   # (its last lines out before what this says of it)
            return code
        except subprocess.TimeoutExpired:
            pass
        d = drift()
        if d:
            end_stage(p)
            return d
        if watch:
            server.look()
            if server.silent_s() > SILENT_S:
                log(f"the game server sent nothing for {server.silent_s():.0f} s (its connection is dead): stopping the "
                    "stage")
                end_stage(p)
                return SILENT
        if watch and time.time() - prog.t > STALL_S:
            log(f"no progress for {time.time() - prog.t:.0f} s (last position {prog.pos}): stopping the stage")
            end_stage(p)
            return STALLED


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", help="the new character's name (12 letters at most, no digits; or NAME1,NAME2,...); none: a random "
                    "made-up one (owner, 2026-12-05: \"it always chooses a name for me and its a random one\")")
    ap.add_argument("--slot", type=int, default=1, help="its place at character select (1 on a new account)")
    ap.add_argument("--from", dest="start", default="select", choices=STAGES)
    ap.add_argument("--resume", action="store_true",
                    help="after a restart of the whole display mid-run (the keeper's: a GPU hang, a dead exit), from character "
                         "select: setup (it logs in; each of its steps acts only when not done already), then the stage the run "
                         "was at (logs/new_to_fm.stage, route or fm). Its character is made: never create again")
    a = ap.parse_args()
    if a.resume:
        try:
            last = open(STAGE_MARK).read().split()[0]
        except (OSError, IndexError):
            last = ""
        if last not in RESUME_FROM:
            sys.exit(f"--resume: the run was at '{last or '?'}', not after its character was made (setup, route, fm)")
        a.stages = RESUME_FROM[last]
    else:
        a.stages = STAGES[STAGES.index(a.start):]
    py, tools = sys.executable, os.path.dirname(os.path.abspath(__file__))
    # (refused here, before any stage: a name with a digit, owner 2026-12-05, "can't have any ... numbers")
    if a.name and not all(0 < len(n) <= 12 and n.isascii() and n.isalpha() for n in a.name.split(",")):
        sys.exit("a name of 12 letters at most, no digits (or several, comma-separated); none: a random made-up one")
    cmds = {"select": [py, "-W", "ignore", os.path.join(tools, "to_character_select.py")],
            "create":[py, "-W", "ignore", os.path.join(tools, "create_character.py")] + ([a.name] if a.name else []),
            "setup": [py, "-W", "ignore", os.path.join(tools, "setup_character.py"), "--slot", str(a.slot)],
            "route": [py, "-W", "ignore", os.path.join(tools, "replay_route.py")],
            "fm": [py, "-W", "ignore", os.path.join(tools, "maple_island.py"), "to-fm"]}
    display_env()
    # (one run a display: a second one's fight beside the first's pressed keys over it, work-1 :5 2026-12-03)
    lock = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp",
                             f"maple-new-to-fm-{os.environ.get('DISPLAY', '').lstrip(':')}.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another new_to_fm runs on this display: one at a time")
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    drift()   # (starts the exit watch now, so it has looked by the time the stages run)
    t_all = time.time()
    sys.path.insert(0, tools)
    try:
        run(a, cmds, t_all)
    finally:
        record_all(False, quiet=True)


def snapshot(stage):
    """The display as a stopped stage left it, for the look: ', the screen in PATH' ('' when it can't be taken)."""
    try:
        import mss
        import mss.tools
        path = os.path.join(ROOT, "logs", f"new_to_fm-{stage}-{time.strftime('%H%M%S')}.png")
        with mss.mss() as m:
            img = m.grab(m.monitors[0])
            mss.tools.to_png(img.rgb, img.size, output=path)
        return f", the screen in {path}"
    except Exception:   # (no display, no mss: the log's lines only)
        return ""


def run(a, cmds, t_all):
    restarts = stucks = route_again = 0
    route_restarted = False
    for stage in a.stages:
        numbers_check()
        try:   # (the stage this run is at, for a --resume after the whole display restarted: new_account.py)
            with open(STAGE_MARK, "w") as f:
                f.write(stage + "\n")
        except OSError:
            pass
        while True:
            t0 = time.time()
            log(f"== {stage}")
            code = run_stage(cmds[stage], watch=stage in RESUMABLE)
            if code == 0:
                log(f"== {stage}: done in {time.time() - t0:.0f} s")
                break
            # (a stage that stopped by itself or got nowhere: a moved exit may be why, a look of its own through the
            #  tunnel)
            if code == NO_NUMBERS:   # (the build has no island numbers: no restart brings them)
                sys.exit(f"stopped at {stage}: the game's build has no island numbers (above). Place them "
                         "(new-to-fm/README.md, \"After a game update\"), then --from {stage}")
            d = code if isinstance(code, tuple) else drift(look=True)
            if not d:
                what = {STALLED: f"no progress for {STALL_S} s",
                        SILENT: f"the game server silent for {SILENT_S} s"}.get(code, f"exit {code}")
                log(f"== {stage}: STOPPED ({what}) in {time.time() - t0:.0f} s")
                if stage == "route" and code not in (STALLED, SILENT):
                    # (the route's own stop: run again from the map it's on, as `--from route` does by hand; then once
                    #  after a client restart on the same exit, which clears a portal the server won't take)
                    let_go()
                    if route_again < ROUTE_AGAIN:
                        route_again += 1
                        log(f"== route: again from the map it's on ({route_again}/{ROUTE_AGAIN})")
                        time.sleep(2)
                        continue
                    if not route_restarted:
                        route_restarted = True
                        if restart(f"route stopped {ROUTE_AGAIN + 1} times", True, new_exit=False):
                            continue
                        sys.exit(f"stopped at {stage}; once the game is back: --from {stage}")
                if code not in (STALLED, SILENT):   # (its own stop, on something it doesn't know: for a look, no restart)
                    sys.exit(f"stopped at {stage} for a look ({what}): the game is left as it is{snapshot(stage)}. The "
                             f"stage's last lines above say what it met; once it's put right: --from {stage}")
                if stage in RESUMABLE and stucks < STUCK_RESTARTS:
                    # (stuck: the whole client and its display restarted, then the stage again from wherever the
                    #  character is; a character the server won't move on is what a restart clears)
                    stucks += 1
                    if not restart(f"{stage} stuck ({what}), restart {stucks}/{STUCK_RESTARTS}", True,
                                   new_exit=False):
                        sys.exit(f"stopped at {stage}; once the game is back: --from {stage}")
                    continue
                sys.exit(f"stopped at {stage}; again from there: --from {stage}")
            log(f"== {stage}: {d[0]} ({time.time() - t0:.0f} s in)")
            if stage == "create" and not MADE[0]:
                # (no name taken yet: nothing made, create can start over on a new exit. mini-10 :9, 2026-12-17 18:33:
                #  the exit moved 2 s into create, and the run stopped for a look, the runner holding for the owner,
                #  who saw nothing happen; owner: "what went wrong. what is the fix. upgrade the code and fix this")
                log(f"stopped at create: the VPN exit moved before any name was taken (nothing made): the client is "
                    f"to be restarted on a new exit, then --from create (the runner does both by itself)")
                raise SystemExit(MOVED_UNMADE)
            if stage not in RESUMABLE:
                sys.exit(f"stopped at {stage}: the VPN exit moved. Restart the client on a new exit (as the runner does: "
                         f"login.restart_client(..., fresh=True, new_exit=True)), then --from {stage}")
            if restarts >= DRIFT_RESTARTS:
                sys.exit(f"stopped at {stage}: the exit moved again after {restarts} restarts; again from there: "
                         f"--from {stage}")
            restarts += 1
            if not restart(d[0], d[1]):
                sys.exit(f"stopped at {stage}; once the game is back: --from {stage}")
    log(f"IN THE FREE MARKET: {a.name or 'the name CREATED above'}, {(time.time() - t_all) / 60:.1f} min" +
        (f" ({restarts} restart{'s' if restarts > 1 else ''} for a moved VPN exit)" if restarts else ""))
    import new_account   # (the runner that started this run, or waits for it after a stop, goes on; the mark names the account)
    new_account._stamp(os.path.join(ROOT, "logs", "new_to_fm.done"))


if __name__ == "__main__":
    main()

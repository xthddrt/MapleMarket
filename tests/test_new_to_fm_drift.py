"""new_to_fm on a VPN exit that moves (owner, 2026-11-29: "make new to fm restart on vpn drift too"): in fm the stage is
stopped, the client restarted on a new exit and fm started again (up to DRIFT_RESTARTS); in create, setup and route
it stops with how to go on; a stage that stopped by itself is checked for a drift with a look of its own. The stages
are short scripts here, the drift and the restart stand-ins: no game, no VPN. A stage that stops by itself with no
drift stops the run for a look, no restart (owner, 2026-12-10: "you can just stop pass it to the claude, let them figure it
out and save a restart"); one stalled (or a silent server) is restarted, STUCK_RESTARTS times."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import new_to_fm as nf  # noqa: E402

checks = []
nf.LOOK_S = 1.0   # (a stage that fails by itself ends before the first look)
py = sys.executable
SLOW = [py, "-c", "import time; time.sleep(30)"]
OK = [py, "-c", "pass"]
FAIL = [py, "-c", "import sys; sys.exit(1)"]
log = []
nf.log = log.append


def scenario(stage, cmds, drifts, restart_ok=True):
    """Run main() for one stage with stand-in commands; drifts: what drift() answers, in turn (then None)."""
    answers = list(drifts)
    calls = {"drift_looks": [], "restarts": 0}

    def drift(look=False):
        calls["drift_looks"].append(look)
        return answers.pop(0) if answers else None

    def restart(why, force, **_):   # (new_exit and what else the real one takes)
        calls["restarts"] += 1
        return restart_ok

    runs = iter(cmds)
    nf.drift, nf.restart, nf.display_env, nf.let_go = drift, restart, lambda: None, lambda: None
    nf.snapshot = lambda stage: ""   # (no screenshot of this desktop)
    real_run = nf.run_stage
    # (watch: the stall watch, not wanted here; "STALL" stands for a stage the watch found getting nowhere)
    nf.run_stage = lambda cmd, watch=False: (lambda c: nf.STALLED if c == "STALL" else real_run(c))(next(runs))
    sys.argv = ["new_to_fm.py", "CobbleCinder", "--from", stage]
    del log[:]
    t0 = time.time()
    try:
        nf.main()
        out = "finished"
    except SystemExit as e:
        out = str(e)
    nf.run_stage = real_run
    return out, calls, time.time() - t0


D = ("the VPN exit changed by itself (50.35.x.x -> 208.85.x.x): the game's connection goes with it", True)
# fm: drifts while it runs -> stopped (well before its 30 s), restarted, fm again, which finishes
out, calls, took = scenario("fm", [SLOW, OK], [None, None, D])
checks.append(("fm, the exit moves mid-stage: stopped, one restart, fm again, finished",
               (out, calls["restarts"], took < 10), ("finished", 1, True)))
checks.append(("... logged: the drift, then done, and the restart count at the end",
               (any("exit changed by itself" in l for l in log), any("== fm: done" in l for l in log),
                "(1 restart for a moved VPN exit)" in log[-1]), (True, True, True)))
# route: a drift stops it, no restart, and says how to go on
out, calls, _ = scenario("route", [SLOW, OK], [None, D])
checks.append(("route, the exit moves: stopped, no restart, says to restart the client and go on --from route",
               (calls["restarts"], "--from route" in out and "VPN exit moved" in out), (0, True)))
# create, the exit moves before any name was taken: nothing made, MOVED_UNMADE for the runner (new_account.py) to
# restart on a new exit and run create again (mini-10 :9, 2026-12-17 18:33)
nf.MADE[0] = False
out, calls, _ = scenario("create", [SLOW, OK], [None, D])
checks.append(("create, the exit moves before a name is taken: ends with MOVED_UNMADE, no restart of its own",
               (out, calls["restarts"]), (str(nf.MOVED_UNMADE), 0)))
NAMED = [py, "-c", "import time; print(\"  the are-you-sure box: 'Cobble' is free\", flush=True); time.sleep(30)"]
nf.MADE[0] = False
out, calls, _ = scenario("create", [NAMED, OK], [None, D])
checks.append(("create, the exit moves after a name was taken: stopped as before (--from create), never made again",
               (calls["restarts"], "--from create" in out and "VPN exit moved" in out, nf.MADE[0]), (0, True, True)))
nf.MADE[0] = False
# a stage that fails by itself: a look of its own through the tunnel; a moved exit -> restart and fm again
out, calls, _ = scenario("fm", [FAIL, OK], [None, D])
checks.append(("fm fails by itself and the look finds a moved exit: restarted, fm again, finished",
               (out, calls["restarts"], True in calls["drift_looks"]), ("finished", 1, True)))
# a stage that fails by itself with no drift: stopped for a look, the game left as it is, no restart
out, calls, _ = scenario("fm", [FAIL, OK], [])
checks.append(("fm fails by itself, no drift: stopped for a look, no restart, says --from fm",
               (out.startswith("stopped at fm for a look (exit 1): the game is left as it is"), "--from fm" in out,
                calls["restarts"]), (True, True, 0)))
# route fails by itself, no drift: run again from the map it's on ROUTE_AGAIN times, then once after a client restart, then
# stopped for a look (owner, 2026-12-17: "make the code smarter so it doesn't just stop for no reason")
out, calls, _ = scenario("route", [FAIL] * (nf.ROUTE_AGAIN + 2), [])
checks.append((f"route fails, no drift: {nf.ROUTE_AGAIN} runs again, a restart and one more, then stopped for a look",
               (out.startswith("stopped at route for a look"), calls["restarts"]), (True, 1)))
out, calls, _ = scenario("route", [FAIL, OK, OK], [])
checks.append(("route fails once, its run again goes through: on to fm, finished, no restart",
               (out, calls["restarts"], any("route: again from the map it's on (1/" in l for l in log)), ("finished", 0, True)))
# fm getting nowhere (the stall watch): restarted as stuck, STUCK_RESTARTS times, then stopped
out, calls, _ = scenario("fm", ["STALL"] * (nf.STUCK_RESTARTS + 1), [])
checks.append((f"fm stalls, no drift: {nf.STUCK_RESTARTS} stuck restarts, then stopped",
               (out, calls["restarts"]), ("stopped at fm; again from there: --from fm", nf.STUCK_RESTARTS)))
# the exit keeps moving: at most DRIFT_RESTARTS restarts
out, calls, _ = scenario("fm", [SLOW] * 5, [D] * 20)
checks.append((f"the exit moves every time: {nf.DRIFT_RESTARTS} restarts, then stopped",
               (calls["restarts"], "again after" in out), (nf.DRIFT_RESTARTS, True)))
# the restart itself fails: stopped
out, calls, _ = scenario("fm", [SLOW], [None, D], restart_ok=False)
checks.append(("the restart couldn't be done: stopped, saying --from fm", "--from fm" in out, True))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)

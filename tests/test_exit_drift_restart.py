"""A VPN exit that moved its address under the tunnel is restarted at once, on a new exit, past the restart guard, from
any stall (owner, 2026-11-29: "is there something we can build that can watch for these vpn exit change addresses and
immediately restart rather than stall"; Mini-5 :5 at 20:37 stood a minute at room 19's portal, then was refused,
"restarted less than 5 min ago: stopped for the owner"). exit_watch's own look (poll_once) first. Offline: the exits,
the restart and the tunnel faked.

    python tests/test_exit_drift_restart.py      ends with FAILURES: n
"""
import os
import subprocess
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as arm  # noqa: E402
import exit_watch as ew  # noqa: E402
import game_io as gio  # noqa: E402
import login  # noqa: E402

checks = []
saved_env = os.environ.get("DISPLAY")
saved_ew = (ew.seen_exit, ew.start_exit, ew.drifted, ew.check_now, dict(ew._state))
ew._quality = lambda n, drift: None   # (this PC's real VPN record left alone: vpn_quality)

# -- exit_watch.poll_once: a moved exit reported once, then acknowledged (owner, 2026-11-29: "Yes, build it"; was
#    tests/test_exit_watch.py)
start = lambda n: "70.55.1.2"   # noqa: E731
checks.append(("poll_once: the same address as at the sandbox's start: no change",
               ew.poll_once("5", seen=lambda n: "70.55.1.2", start=start), None))
checks.append(("poll_once: another address (the exit moved, :5 2026-11-29 20:19): (start, seen)",
               ew.poll_once("5", seen=lambda n: "99.240.3.4", start=start), ("70.55.1.2", "99.240.3.4")))
checks.append(("... drifted() reports it", ew._state["drift"], ("70.55.1.2", "99.240.3.4")))
ew.acknowledge("99.240.3.4")
checks.append(("... acknowledged (the restart is under way): not again, even with the record still the old one",
               ew.poll_once("5", seen=lambda n: "99.240.3.4", start=start), None))
checks.append(("... but a further change is reported",
               ew.poll_once("5", seen=lambda n: "173.206.5.6", start=start), ("70.55.1.2", "173.206.5.6")))
checks.append(("poll_once: the address can't be read: no change", ew.poll_once("5", seen=lambda n: None, start=start), None))
checks.append(("poll_once: no record (no sandbox yet, or no VPN): no change",
               ew.poll_once("5", seen=lambda n: "1.2.3.4", start=lambda n: None), None))
checks.append(("masked for the logs", ew.masked("99.240.3.4"), "99.240.x.x"))
os.environ["DISPLAY"] = ":0"
ew._state.update(thread=None, drift=None, ack=None)
checks.append(("the desktop (not a game display): never watched", (ew.drifted(), ew._state["thread"]), (None, None)))

# -- exit_watch.check_now: a look made now, not the watch's last (up to 20 s old)
os.environ["DISPLAY"] = ":5"
ew._state.update(thread=object(), drift=None, ack=None)   # (the watch "running": no real thread started)
ew.start_exit = lambda n: "70.31.31.146"
ew.seen_exit = lambda n: "24.68.170.120"
checks.append(("check_now: a fresh look finds the moved exit", ew.check_now(), ("70.31.31.146", "24.68.170.120")))
ew.seen_exit = lambda n: "70.31.31.146"
checks.append(("... the same exit: None", ew.check_now(), None))
ew._state.update(thread=None)
os.environ["DISPLAY"] = ":0"
checks.append(("... no watch (the desktop): None, nothing looked at", ew.check_now(), None))
ew.seen_exit, ew.start_exit = saved_ew[0], saved_ew[1]

# -- login.exit_drift: the reason, taken as handled, and the guard passed over at most DRIFT_FORCED_MAX times an hour
acked = []
drift = [("70.31.31.146", "24.68.170.120")]
ew.drifted = lambda: drift[0]
ew.check_now = lambda: None
saved_ack = ew.acknowledge
ew.acknowledge = lambda ip: acked.append(ip)
login._drift_forced.clear()
got = login.exit_drift()
checks.append(("exit_drift: why (masked) and force, the seen exit acknowledged",
               (got, list(acked)), (("the VPN exit changed by itself (70.31.x.x -> 24.68.x.x): the game's connection goes "
                               "with it", True), ["24.68.170.120"])))
forces = [login.exit_drift()[1] for _ in range(login.DRIFT_FORCED_MAX)]
checks.append((f"... past the guard {login.DRIFT_FORCED_MAX} times an hour, then the guard as for any restart",
               forces, [True] * (login.DRIFT_FORCED_MAX - 1) + [False]))
drift[0] = None
looked = []
ew.check_now = lambda: looked.append(1)
checks.append(("... the watch saw nothing: a look of its own (a stall)", (login.exit_drift(), len(looked)), (None, 1)))
checks.append(("... look=False (before every room): the watch's last look only", (login.exit_drift(look=False),
               len(looked)), (None, 1)))
checks.append(("restart_on_drift: no drift: None (the caller goes on)", login.restart_on_drift(lambda m: None), None))

# -- login.restart_client: any restart while the exit has moved is done as that one (fresh, new exit, past the guard)
runs = []
fake = types.ModuleType("account_recover_mac")
fake.run = lambda log, why, pause_s=0, **kw: runs.append((why, kw)) and None
saved_rm = login.recover_module
login.recover_module = lambda: fake
login._drift_forced.clear()
logs = []
drift[0] = ("70.31.31.146", "24.68.170.120")
login.restart_or_stop("couldn't get to the Entrance after repeated portal tries", logs.append)
checks.append(("a stall while the exit moved: restarted as the drift, fresh, on a new exit, past the guard",
               runs[-1], ("the VPN exit changed by itself (70.31.x.x -> 24.68.x.x): the game's connection goes with it",
                          {"fresh": True, "new_exit": True, "force": True})))
checks.append(("... the log says what the stall was and why it's restarted this way",
               (logs[0].startswith("  couldn't get to the Entrance after repeated portal tries: the VPN exit changed"),
                "on a new VPN exit" in logs[1]), (True, True)))
drift[0] = None
login.restart_client("the game lost its connection to the server", lambda m: None)
checks.append(("no drift: a restart as before (no fresh, new exit or force)", runs[-1],
               ("the game lost its connection to the server", {})))
login.recover_module = saved_rm
ew.drifted, ew.check_now, ew.acknowledge = saved_ew[2], saved_ew[3], saved_ack
ew._state.clear()
ew._state.update(saved_ew[4])

# -- account_recover_mac.run: force passes the guard; new_exit reaches restart_everything
alerts = []
saved_arm = {k: getattr(arm, k) for k in ("_alert", "GUARD_FILE", "_last_restart", "close_game", "close_launcher",
                                           "restart_everything", "_launch", "close_signin_browser")}
saved_gio = (gio.find_window, gio.input_permission_warning)
try:
    arm._alert = lambda msg, log: alerts.append(msg)
    arm.GUARD_FILE = os.path.join(tempfile.mkdtemp(), "client_restart.json")
    arm._last_restart = lambda: __import__("time").time() - 60   # (restarted a minute ago)
    gio.find_window = lambda title: 1   # (the game open)
    gio.input_permission_warning = lambda: "STOP HERE"
    arm.run(lambda m: None, "stuck", fresh=True)
    checks.append(("run: restarted a minute ago, not forced: the guard stops it", "restarted less than" in alerts[-1],
                   True))
    arm.run(lambda m: None, "drift", fresh=True, new_exit=True, force=True)
    checks.append(("... forced (a moved exit): past the guard", alerts[-1], "drift, but STOP HERE"))
    gio.input_permission_warning = lambda: None
    calls = []
    arm.close_game = lambda log: calls.append("close_game")
    arm.close_launcher = lambda log: calls.append("close_launcher")
    arm.close_signin_browser = lambda log: None
    arm.restart_everything = lambda log, **kw: calls.append(("restart_everything", kw)) or True
    arm._launch = lambda account, log: None
    arm.run(lambda m: None, "drift", fresh=True, new_exit=True, force=True)
    checks.append(("... new_exit: restart_everything takes the tunnel down", calls[2], ("restart_everything",
                                                                                       {"new_exit": True})))
    calls.clear()
    arm.run(lambda m: None, "stuck", fresh=True, force=True)
    checks.append(("... fresh alone: restart_everything as before", calls[2], ("restart_everything", {})))
finally:
    for k, v in saved_arm.items():
        setattr(arm, k, v)
    gio.find_window, gio.input_permission_warning = saved_gio

# -- new_vpn_exit: vpn_netns.sh down <N>, so the sandbox's start connects a new exit
ran = []
real_run, saved_cfg = subprocess.run, arm._cfg
try:
    subprocess.run = lambda cmd, **kw: ran.append(cmd) or types.SimpleNamespace(returncode=0, stderr="")
    arm._cfg = lambda: {}
    logs = []
    got = arm.new_vpn_exit(":5", logs.append)
    checks.append(("new_vpn_exit: the display's tunnel taken down",
                   (got, ran[-1][:2], ran[-1][2].endswith(os.path.join("linux", "vpn_netns.sh")), ran[-1][3:]),
                   (True, ["sudo", "-n"], True, ["down", "5", "new"])))
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(returncode=1, stderr="sudo: a password is required\n")
    checks.append(("... it can't be: False, said, the sandbox starts on it as it is",
                   (arm.new_vpn_exit(":5", logs.append), "couldn't be taken down" in logs[-1]), (False, True)))
    ran.clear()
    arm._cfg = lambda: {"vpn_netns": False, "money_account": True}
    checks.append(("... no VPN of its own (a buyer): nothing done", (arm.new_vpn_exit(":8", logs.append), list(ran)),
                   (False, [])))
    subprocess.run = lambda cmd, **kw: ran.append(cmd) or types.SimpleNamespace(returncode=0, stderr="")
    arm._cfg = lambda: {"vpn_netns": False, "scrape_only": True}
    checks.append(('... a scraper whose config says "vpn_netns": false: its VPN all the same, taken down (home_line.py)',
                   (arm.new_vpn_exit(":5", logs.append), ran[-1][3:] if ran else None), (True, ["down", "5", "new"])))
finally:
    subprocess.run, arm._cfg = real_run, saved_cfg
    if saved_env is None:
        os.environ.pop("DISPLAY", None)
    else:
        os.environ["DISPLAY"] = saved_env

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)

"""account_recover_mac: a game left running without its window is ended before PLAY, and a launch that fails every try
restarts everything (the sandbox and the display) and tries once more (owner, 2026-11-17: "if it gets stuck like this to
restart everything including wayland"; 12:36: the game closed its window after a login-server cut, left only its
"disconnected from the login server" box, and the launcher's PLAY only spun). Offline: no game, display or sandbox.

    python tests/test_restart_everything.py      ends with FAILURES: n
"""
import os
import subprocess
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as arm  # noqa: E402
import game_io as gio  # noqa: E402

checks = []
real_run, real_linux = subprocess.run, arm.LINUX
saved = {k: getattr(arm, k) for k in ("close_game", "close_launcher", "_launch", "restart_everything", "_alert",
                                       "close_signin_browser", "_own_prefix", "GUARD_FILE", "_game_running")}
saved_gio = (gio.find_window, gio.input_permission_warning)
saved_env = {k: os.environ.get(k) for k in ("MM_SANDBOX", "DISPLAY")}
calls, alerts = [], []
try:
    arm.LINUX = True
    # -- the game's processes: by their path in this prefix only
    ps = ("101 C:\\Nexon\\Library\\maplestorycw\\appdata\\MapleStory.exe -nxl x\n"
          "102 C:\\Nexon\\Library\\maplestorycw\\appdata\\grap\\grap-core64.aes 1 2\n"
          "103 C:\\Program Files (x86)\\Nexon\\Nexon Launcher\\nexon_client.exe\n"
          "104 C:\\Nexon\\Library\\maplestorycw\\appdata\\MapleStory.exe (another display's prefix)\n")
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(stdout=ps, returncode=0) if cmd[0] == "ps" else None
    arm._own_prefix = lambda pid: pid != "104"
    checks.append(("the game's processes of this prefix, not the launcher's or another prefix's",
                   arm._game_running(), ["101", "102"]))
    subprocess.run = real_run
    arm._own_prefix = saved["_own_prefix"]

    # -- run(): the launch fails every try, everything restarted, the next launch works
    arm.GUARD_FILE = os.path.join(tempfile.mkdtemp(), "client_restart.json")
    gio.find_window = lambda title: None
    gio.input_permission_warning = lambda: None
    arm.close_game = lambda log: calls.append("close_game")
    arm.close_launcher = lambda log: calls.append("close_launcher")
    arm.close_signin_browser = lambda log: None
    arm._alert = lambda msg, log: alerts.append(msg)
    tries = []

    def launch(account, log):
        tries.append(1)
        if len(tries) == 1:
            raise arm.Stuck("the game didn't start in 240 s (3 tries, the launcher quit and opened again each time)")
        return "new window"
    arm._launch = launch
    arm.restart_everything = lambda log, new_exit=False: calls.append("restart_everything") or True
    got = arm.run(log=lambda m: None, why="test")
    checks.append(("stuck: everything restarted, then the game started", (got, calls[-1], len(tries), list(alerts)),
                   ("new window", "restart_everything", 2, [])))

    # -- stuck again after the restart: alerted, None
    tries.clear()
    arm._launch = lambda account, log: tries.append(1) or (_ for _ in ()).throw(arm.Stuck("no PLAY"))
    got = arm.run(log=lambda m: None, why="test")
    checks.append(("stuck after restarting everything too: alerted once, no window",
                   (got, len(tries), len(alerts), "after restarting everything" in (alerts or [""])[-1]),
                   (None, 2, 1, True)))

    # -- not on a display of its own (the Mac, a plain desktop run): nothing restarted, alerted as before
    alerts.clear()
    tries.clear()
    arm.restart_everything = lambda log, new_exit=False: False
    got = arm.run(log=lambda m: None, why="test")
    checks.append(("no display of its own: one launch round, alerted", (got, len(tries), len(alerts)), (None, 1, 1)))

    # -- fresh (login.drop_in_a_row): everything restarted after the game and launcher close, before the launch;
    #    a game that wouldn't close is ended with the sandbox
    calls.clear(); alerts.clear(); tries.clear()
    arm._launch = lambda account, log: calls.append("launch") or "new window"
    arm.restart_everything = lambda log, new_exit=False: calls.append("restart_everything") or True
    got = arm.run(log=lambda m: None, why="test", fresh=True)
    checks.append(("fresh: close the game, the launcher, restart everything, then launch",
                   (got, list(calls)), ("new window", ["close_game", "close_launcher", "restart_everything", "launch"])))
    calls.clear()

    def stuck_close(log):
        calls.append("close_game")
        raise arm.Stuck("the game didn't close")
    arm.close_game = stuck_close
    got = arm.run(log=lambda m: None, why="test", fresh=True)
    checks.append(("fresh, the game won't close: still restarted and launched", (got, calls[-2:], list(alerts)),
                   ("new window", ["restart_everything", "launch"], [])))
    calls.clear()
    got = arm.run(log=lambda m: None, why="test")
    checks.append(("not fresh, the game won't close: alerted as before, nothing launched", (got, "launch" in calls),
                   (None, False)))
    arm.close_game = lambda log: calls.append("close_game")

    # -- restart_everything itself: the sandbox stopped, the display ended, waited until it's back
    arm.restart_everything = saved["restart_everything"]
    os.environ.update(MM_SANDBOX="/x/linux/sandbox.sh", DISPLAY=":5")
    saved_nested = gio.linux.NESTED
    gio.linux.NESTED = True
    ran, ups = [], iter([True, False, False, True])   # (still up, gone, not back yet, back)

    def fake_run(cmd, **kw):
        ran.append(cmd[0] if cmd[0] != "xdpyinfo" else None)
        rc = (0 if next(ups, True) else 1) if cmd[0] == "xdpyinfo" else 0
        return types.SimpleNamespace(stdout="", returncode=rc)
    subprocess.run = fake_run
    # (its display started for real only through Popen: faked too, with the X reconnect; else every run of the suite
    #  opened a real Xwayland :5 window on the PC's desktop, owner 2026-12-05: "why is wayland 5 constantly popping up")
    saved_popen, subprocess.Popen = subprocess.Popen, lambda *a, **k: ran.append(a[0][1] if a and len(a[0]) > 1 else None)
    saved_reconnect, gio.linux.reconnect = gio.linux.reconnect, lambda *a, **k: None
    saved_sleep, arm.time.sleep = arm.time.sleep, lambda s: None
    try:
        ok = arm.restart_everything(lambda m: None)
    finally:
        arm.time.sleep = saved_sleep
        subprocess.Popen, gio.linux.reconnect = saved_popen, saved_reconnect
        gio.linux.NESTED = saved_nested
    checks.append(("restart_everything: the sandbox stopped, then the display ended, and back",
                   (ok, [c for c in ran if c][:2]), (True, ["/x/linux/sandbox.sh", "pkill"])))
    os.environ.pop("MM_SANDBOX")
    subprocess.run = real_run
    checks.append(("restart_everything without MM_SANDBOX: nothing done", arm.restart_everything(lambda m: None), False))
finally:
    subprocess.run = real_run
    arm.LINUX = real_linux
    for k, v in saved.items():
        setattr(arm, k, v)
    gio.find_window, gio.input_permission_warning = saved_gio
    for k, v in saved_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

# -- after the display restart: this thread's X connection and atoms forgotten (2026-11-17 14:22: the first X call after
#    it failed on the old connection); the F10 listener, dead with the old display, started again
import game_io.linux as gl  # noqa: E402
closed = []
gl._local.d = types.SimpleNamespace(close=lambda: closed.append(1))
gl._atoms["WM_PROTOCOLS"] = 999
gl.reconnect()
checks.append(("reconnect: the old connection closed and dropped, the atoms forgotten",
               (getattr(gl._local, "d", None), closed, gl._atoms), (None, [1], {})))
import room_crawler as rc  # noqa: E402
started = []


class FakeListener:
    def __init__(self, on_press):
        self.daemon, self.alive = False, True

    def start(self):
        started.append(self)

    def is_alive(self):
        return self.alive


import pynput.keyboard as kb  # noqa: E402
saved_listener = kb.Listener
kb.Listener = FakeListener
try:
    rc._F10_LISTENER.clear()
    rc.listen_for_f10()
    rc.listen_for_f10()
    one = len(started)
    rc._F10_LISTENER[0].alive = False   # (its X connection ended with the display)
    rc.listen_for_f10()
    checks.append(("F10 listener: one while alive, a new one once it died", (one, len(started), len(rc._F10_LISTENER)),
                   (1, 2, 1)))
finally:
    kb.Listener = saved_listener
    rc._F10_LISTENER.clear()

# -- login.drop_in_a_row: the 4th drop within 10 min of each other restarts everything; a gap starts the count again
import login  # noqa: E402
login._drops.update(n=0, last=0.0)
t0 = 1_000_000.0
row = [login.drop_in_a_row(t0 + 240 * k) for k in range(5)]   # (13:28, 13:32, 13:37, 13:41 ...: 4-5 min apart)
checks.append(("drops 4 min apart: the 4th restarts, then counted afresh", row, [False, False, False, True, False]))
login._drops.update(n=0, last=0.0)
gap = [login.drop_in_a_row(t) for t in (t0, t0 + 300, t0 + 600, t0 + 600 + 11 * 60, t0 + 1600)]
checks.append(("a drop 11 min after the last starts the count again", gap, [False, False, False, False, False]))
login._drops.update(n=0, last=0.0)

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

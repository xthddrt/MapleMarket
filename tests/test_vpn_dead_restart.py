"""The client restart when the display's VPN exit died (2026-11-27 15:27:52 on :6: the game server went silent, "Up in
the room didn't take us anywhere", and the launcher's 3 tries and a second round ran out before the sandbox, connecting
the VPN again, was up: 8 minutes out): account_recover_mac.vpn_dead looks first, a dead exit restarts everything before
the launcher, and restart_everything brings the sandbox up before it returns. Offline: nothing is run or killed.

    python tests/test_vpn_dead_restart.py      ends with FAILURES: n
"""
import os
import subprocess
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as arm  # noqa: E402

checks = []
quiet = lambda *a, **k: None   # noqa: E731
saved_env, saved_run = dict(os.environ), subprocess.run
saved = {n: getattr(arm, n) for n in ("LINUX", "_cfg", "close_game", "close_launcher", "restart_everything", "_launch",
                                      "close_signin_browser", "_alert", "GUARD_FILE", "vpn_dead")}
saved_gio = (arm.gio.find_window, arm.gio.input_permission_warning, arm.gio.linux.NESTED, arm.gio.linux.note_closing,
             arm.gio.linux.reconnect)
try:
    arm.LINUX = True
    arm._cfg = lambda: {}
    os.environ.update(DISPLAY=":6", MM_SANDBOX="/x/linux/sandbox.sh")

    # vpn_dead: curl's own failure is dead; sudo or ip refusing (1) isn't known
    ran = []
    for rc, want in ((0, False), (1, False), (28, True), (7, True)):
        subprocess.run = lambda cmd, rc=rc, **k: ran.append(cmd) or types.SimpleNamespace(returncode=rc)
        checks.append((f"vpn_dead, the look's exit {rc}: {want}", arm.vpn_dead(), want))
    checks.append(("... asked from inside mm6, as sandbox_exit.py does", ran[0][:6], ["sudo", "-n", "ip", "netns", "exec", "mm6"]))
    arm._cfg = lambda: {"vpn_netns": False, "money_account": True}
    checks.append(("... a display without a VPN namespace (a buyer): False, nothing asked", (arm.vpn_dead(), len(ran)), (False, 4)))
    arm._cfg = lambda: {"vpn_netns": False, "scrape_only": True}
    checks.append(('... a scraper whose config says "vpn_netns": false: its VPN asked all the same (home_line.py)',
                   (arm.vpn_dead(), len(ran)), (True, 5)))
    arm._cfg = lambda: {}
    del os.environ["MM_SANDBOX"]
    checks.append(("... no sandbox: False", arm.vpn_dead(), False))
    os.environ["MM_SANDBOX"] = "/x/linux/sandbox.sh"

    # run: a dead exit restarts everything before the launcher; a live one goes straight to the launcher
    steps = []
    arm.gio.find_window = lambda *a, **k: None
    arm.gio.input_permission_warning = lambda: None
    arm.GUARD_FILE = os.path.join(tempfile.mkdtemp(), "guard.json")
    arm.close_game = lambda log: steps.append("close game")
    arm.close_launcher = lambda log: steps.append("close launcher")
    arm.restart_everything = lambda log: steps.append("restart everything") or True
    arm._launch = lambda account, log: steps.append("launch") or "hwnd"
    arm.close_signin_browser = quiet
    arm._alert = lambda msg, log: steps.append("alert")
    for dead, want in ((True, ["close game", "close launcher", "restart everything", "launch"]),
                       (False, ["close game", "close launcher", "launch"])):
        steps.clear()
        arm.vpn_dead = lambda dead=dead: dead
        got = arm.run(log=quiet, why="couldn't get to the Entrance after repeated portal tries")
        checks.append((f"run, the VPN exit {'dead' if dead else 'fine'}: " + ", ".join(want), (got, steps[:]), ("hwnd", want)))
    arm.vpn_dead = saved["vpn_dead"]
    arm.restart_everything = saved["restart_everything"]

    # restart_everything: the sandbox started and waited for before it returns; its failure is Stuck
    arm.gio.linux.NESTED = True
    arm.gio.linux.note_closing = arm.gio.linux.reconnect = quiet
    for start, want in (("ok", (True, "up")), ("fail", "Stuck: the sandbox didn't start again (sandbox.sh: no VPN)"),
                        ("slow", f"Stuck: the sandbox didn't start again (still starting after {arm.SANDBOX_START_S} s)")):
        calls, shown = [], {"n": 0}

        def fake(cmd, start=start, **k):
            calls.append(cmd[:2])
            if cmd[0] == "xdpyinfo":   # (gone at the first look, back at the next)
                shown["n"] += 1
                return types.SimpleNamespace(returncode=1 if shown["n"] == 1 else 0)
            if cmd[1:] == ["true"]:
                if start == "slow":
                    raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
                return types.SimpleNamespace(returncode=0 if start == "ok" else 1, stderr="x\nsandbox.sh: no VPN\n")
            return types.SimpleNamespace(returncode=0)
        subprocess.run = fake
        logged = []
        try:
            got = (arm.restart_everything(logged.append), "up" if any("sandbox is up" in m for m in logged) else "?")
        except arm.Stuck as e:
            got = f"Stuck: {e}"
        checks.append((f"restart_everything, the sandbox's start {start}", got, want))
    checks.append(("... the display stopped by pkill, the sandbox started after it was back",
                   [c for c in calls if c[0] != "xdpyinfo"], [["/x/linux/sandbox.sh", "--stop"], ["pkill", "-TERM"],
                                                              ["/x/linux/sandbox.sh", "true"]]))
finally:
    subprocess.run = saved_run
    for n, v in saved.items():
        setattr(arm, n, v)
    (arm.gio.find_window, arm.gio.input_permission_warning, arm.gio.linux.NESTED, arm.gio.linux.note_closing,
     arm.gio.linux.reconnect) = saved_gio
    os.environ.clear()
    os.environ.update(saved_env)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)

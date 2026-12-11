"""overlay.close: Nexon's overlay (NxOverlay\\DwarfAxe.exe) of this display's prefix ended once the game is in, at most
once a minute; another prefix's, the game's own processes and the Mac left alone (owner, 2026-12-10: "lets save it in our
wayland logic that we always close the overlay you just did to save memory"). Offline: no game, no process is signalled.

    python tests/test_overlay.py      ends with FAILURES: n
"""
import os
import signal
import subprocess
import sys
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as arm  # noqa: E402
import overlay  # noqa: E402

checks = []
ps = ("101 C:\\Nexon\\Library\\maplestorycw\\appdata\\MapleStory.exe -nxl x\n"
      "102 C:\\Nexon\\Library\\maplestorycw\\appdata\\grap\\grap-core64.aes 1 2\n"
      "103 C:\\Nexon\\Library\\maplestorycw\\appdata\\NxOverlay\\DwarfAxe.exe --dwarf_pid=1404 --volume=0\n"
      "104 C:\\Nexon\\Library\\maplestorycw\\appdata\\NxOverlay\\DwarfAxe.exe --type=gpu-process\n"
      "105 C:\\Nexon\\Library\\maplestorycw\\appdata\\NxOverlay\\DwarfAxe.exe (another display's prefix)\n"
      "106 grep DwarfAxe.exe\n")
saved = (subprocess.run, os.kill, arm.LINUX, arm._own_prefix, overlay._mb, overlay._alive, overlay.WAIT_S)
sent, logs, alive = [], [], set()
saved_md = os.environ.get("MM_DISPLAY")
try:
    os.environ.pop("MM_DISPLAY", None)
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(stdout=ps, returncode=0)
    checks.append(("not a display's runner (no MM_DISPLAY): nothing", overlay.close(logs.append, force=True), 0))
    os.environ["MM_DISPLAY"] = ":99"
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(stdout=ps, returncode=0)
    arm._own_prefix = lambda pid: pid in ("101", "102", "103", "104", "106")
    overlay._mb = lambda pid: 290
    overlay._alive = lambda pid: pid in alive
    overlay.WAIT_S = 0.3

    def kill(pid, sig):
        sent.append((pid, sig))
        if sig == signal.SIGTERM and pid != 104:
            alive.discard(pid)
    os.kill = kill

    arm.LINUX = True
    alive.update({103, 104})
    overlay._LAST[0] = 0.0
    n = overlay.close(logs.append)
    checks.append(("this prefix's overlay ended: its 2 processes, not the game, grap, another prefix's or a grep",
                   (n, sorted({p for p, _ in sent})), (2, [103, 104])))
    checks.append(("SIGTERM first, SIGKILL only for the one left",
                   list(sent), [(103, signal.SIGTERM), (104, signal.SIGTERM), (104, signal.SIGKILL)]))
    checks.append(("logged with its size", logs[-1:] and "2 processes, ~580 MB" in logs[-1], True))

    sent.clear()
    checks.append(("looked at again within a minute: not looked at", (overlay.close(logs.append), list(sent)), (0, [])))
    overlay._LAST[0] -= overlay.CHECK_S + 1
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(stdout="101 C:\\Nexon\\...\\MapleStory.exe\n", returncode=0)
    n_logs = len(logs)
    checks.append(("a minute on, no overlay: nothing ended, nothing logged",
                   (overlay.close(logs.append), list(sent), len(logs)), (0, [], n_logs)))

    overlay.CLOSE = False
    overlay._LAST[0] = 0.0
    checks.append(("off (CLOSE False): nothing", overlay.close(logs.append), 0))
    overlay.CLOSE = True

    arm.LINUX = False
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(stdout=ps, returncode=0)
    overlay._LAST[0] = 0.0
    checks.append(("the Mac: nothing", (overlay.close(logs.append), list(sent)), (0, [])))

    arm.LINUX = True
    subprocess.run = lambda cmd, **kw: (_ for _ in ()).throw(OSError("ps gone"))
    overlay._LAST[0] = 0.0
    checks.append(("an error: logged, not raised", (overlay.close(logs.append), "couldn't close it" in logs[-1]),
                   (0, True)))
    arm.LINUX = True
    subprocess.run = lambda cmd, **kw: types.SimpleNamespace(stdout=ps, returncode=0)
    alive.update({103})
    sent.clear()
    overlay._LAST[0] = time.time()
    checks.append(("the game just started (force): looked at even within the minute",
                   (overlay.close(logs.append, force=True), sorted({p for p, _ in sent})), (2, [103, 104])))

    # an orders-only runner started on a game already in: its loop asks each pass, when = in the game (Brahma, 2026-12-10)
    sent.clear()
    alive.update({103, 104})
    overlay._LAST[0] = 0.0
    asked = []
    checks.append(("not in the game (when False): not looked at, and not asked again within the minute",
                   (overlay.close(logs.append, when=lambda: asked.append(1) or False),
                    overlay.close(logs.append, when=lambda: asked.append(1) or True), list(sent), len(asked)),
                   (0, 0, [], 1)))
    overlay._LAST[0] -= overlay.CHECK_S + 1
    checks.append(("in the game (when True) a minute on: closed",
                   (overlay.close(logs.append, when=lambda: True), sorted({p for p, _ in sent})), (2, [103, 104])))
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "task_runner.py")).read()
    checks.append(("task_runner's orders-only loop asks it each pass, only in the game",
                   "overlay.close(print, when=lambda: not room_mover.LOGGED_OUT[0] and room_mover.server_location() is not None)"
                   in src, True))
finally:
    os.environ.pop("MM_DISPLAY", None)
    if saved_md is not None:
        os.environ["MM_DISPLAY"] = saved_md
    subprocess.run, os.kill, arm.LINUX, arm._own_prefix, overlay._mb, overlay._alive, overlay.WAIT_S = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

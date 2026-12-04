"""A game that shows none of its login screens in a whole login try is restarted at once, everything fresh, past the
restart guard, on any try (linux-home-2 :5, 2026-12-04 17:14: the game's window white after PLAY; the guard had it
"stopped for the owner" and the login loop's tries and wait would have kept it ~17 min; owner: "add logic to code to
restart faster in these kinds of stalled situation"). At most login.NOSHOW_FORCED_MAX an hour, only on a display of its
own; a game that showed a login screen and stuck there is as before. And account_recover_mac.run's look at a dead VPN
exit now comes for a fresh restart too (the dead exit noted, so the sandbox doesn't resume it), not for a new exit.
Offline: screens, the restart and the VPN faked.

    python tests/test_login_noshow.py      ends with FAILURES: n
"""
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as arm  # noqa: E402
import chat_box  # noqa: E402
import login  # noqa: E402
import quick_slots  # noqa: E402
import shop_reader as sr  # noqa: E402
import vpn_quality  # noqa: E402

checks = []
W = {"blank": [], "login": [("Log-In", 600, 300)], "game": [("Lv.", 300, 750)]}
runs = []
own = [True]
fake = types.SimpleNamespace(__name__="account_recover_mac", _own_display=lambda: own[0], _alert=lambda m, log: None,
                             run=lambda log, why, pause_s=0, **kw: runs.append((why, kw)) and None)
saved = (sr.grab, sr.click, sr.bring_to_front, sr.capture_path, login.cv2.imwrite, login.words, login.in_game,
         login._forget_place, login.time.sleep, login._at_login_server, login.LOAD_TIMEOUT_S, login.recover_module,
         login.exit_drift, login.CLICK_AGAIN_S, chat_box.keep_minimized, quick_slots.keep_hidden,
         login._close_launcher)
frame = ["blank"]
try:
    sr.grab = lambda hwnd: frame[0]
    sr.click = sr.bring_to_front = lambda *a, **k: None
    sr.capture_path = lambda *a, **k: os.path.join(tempfile.gettempdir(), "noshow.png")
    login.cv2.imwrite = lambda *a, **k: True
    login.words = lambda f: W[f]
    login.in_game = lambda f: False
    login._forget_place = lambda: None
    login.time.sleep = lambda s: None
    login._at_login_server = lambda: None
    login.LOAD_TIMEOUT_S = 0.05
    login.CLICK_AGAIN_S = 999
    login.recover_module = lambda: fake
    login.exit_drift = lambda *a, **k: None
    chat_box.keep_minimized = quick_slots.keep_hidden = lambda hwnd, log=print, **k: None
    login._close_launcher = lambda log: None
    q = lambda m: None   # noqa: E731

    # a blank window the whole try, on a later try (may_restart False): restarted at once, fresh, past the guard
    login._noshow_forced.clear()
    got = login._login_try(1, log=q, may_restart=False)
    checks.append(("blank all through a later try: restarted (fresh, past the guard)",
                   (got, [(w[:44], kw) for w, kw in runs]),
                   (False, [("the game showed none of its login screens in", {"fresh": True, "force": True})])))
    # at most NOSHOW_FORCED_MAX an hour
    for _ in range(5):
        login._login_try(1, log=q, may_restart=False)
    checks.append((f"... at most {login.NOSHOW_FORCED_MAX} such restarts an hour", len(runs), login.NOSHOW_FORCED_MAX))
    # ... and those of more than an hour ago don't count
    login._noshow_forced[:] = [t - login.NOSHOW_FORCED_S - 1 for t in login._noshow_forced]
    runs.clear()
    login._login_try(1, log=q, may_restart=False)
    checks.append(("... an hour on: again", len(runs), 1))

    # not on a display of its own: as before (a later try doesn't restart; the first one restarts under the guard)
    own[0] = False
    login._noshow_forced.clear()
    runs.clear()
    login._login_try(1, log=q, may_restart=False)
    login._login_try(1, log=q, may_restart=True)
    checks.append(("no display of its own: no restart on a later try, the guarded one on the first",
                   [(w.startswith("not in the game after"), kw) for w, kw in runs], [(True, {})]))
    own[0] = True

    # a login screen seen, then stuck: as before (only may_restart's, under the guard)
    frame[0] = "login"
    login._noshow_forced.clear()
    runs.clear()
    login._login_try(1, log=q, may_restart=False)
    login._login_try(1, log=q, may_restart=True)
    checks.append(("a login screen seen, then stuck: no restart on a later try, the guarded one on the first",
                   [(w.startswith("not in the game after"), kw) for w, kw in runs], [(True, {})]))
    checks.append(("... and no forced restart taken for it", list(login._noshow_forced), []))

    # the restart brings a game that logs in: GameRestarted (the runner's next turn)
    frame[0] = "blank"
    login.in_game = lambda f: f == "game"
    fake.run = lambda log, why, pause_s=0, **kw: frame.__setitem__(0, "game") or "hwnd2"
    try:
        login._login_try(1, log=q, may_restart=False)
        checks.append(("a restart that gets in: GameRestarted", "returned", "GameRestarted"))
    except login.GameRestarted:
        checks.append(("a restart that gets in: GameRestarted", "GameRestarted", "GameRestarted"))
finally:
    (sr.grab, sr.click, sr.bring_to_front, sr.capture_path, login.cv2.imwrite, login.words, login.in_game,
     login._forget_place, login.time.sleep, login._at_login_server, login.LOAD_TIMEOUT_S, login.recover_module,
     login.exit_drift, login.CLICK_AGAIN_S, chat_box.keep_minimized, quick_slots.keep_hidden,
     login._close_launcher) = saved
    login._noshow_forced.clear()

# account_recover_mac.run: the dead-exit look for a fresh restart too, not for a new exit (its tunnel goes down anyway)
asaved = {k: getattr(arm, k) for k in ("close_game", "close_launcher", "restart_everything", "_launch",
                                       "close_signin_browser", "_alert", "GUARD_FILE", "vpn_dead", "_cfg")}
gsaved = (arm.gio.find_window, arm.gio.input_permission_warning, vpn_quality.note_drop)
try:
    looks, noted = [], []
    arm.gio.find_window = lambda *a, **k: None
    arm.gio.input_permission_warning = lambda: None
    arm.GUARD_FILE = os.path.join(tempfile.mkdtemp(), "guard.json")
    arm._cfg = lambda: {}
    arm.close_game = arm.close_launcher = arm.close_signin_browser = lambda log: None
    arm.restart_everything = lambda log, **k: True
    arm._launch = lambda account, log: "hwnd"
    arm._alert = lambda msg, log: None
    arm.vpn_dead = lambda: looks.append(1) or True
    vpn_quality.note_drop = lambda n, why, ip=None: noted.append(why)
    for kw, want in (({}, (1, ["reached nothing"])), ({"fresh": True}, (1, ["reached nothing"])),
                     ({"fresh": True, "new_exit": True}, (0, [])), ({"fresh": True, "force": True}, (1, ["reached nothing"]))):
        looks.clear()
        noted.clear()
        arm.run(log=lambda m: None, why="x", **kw)
        checks.append((f"run({', '.join(kw) or 'plain'}): the dead-exit look {want[0]} time(s), noted {want[1]}",
                       (len(looks), list(noted)), want))
finally:
    for k, v in asaved.items():
        setattr(arm, k, v)
    arm.gio.find_window, arm.gio.input_permission_warning, vpn_quality.note_drop = gsaved

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

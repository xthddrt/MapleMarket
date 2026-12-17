"""A VPN exit that dies while the launcher is used (linux-B :6, 2026-12-04 17:05-17:15: the sandbox's start resumed a
dead exit, it died again within 5 min, the launcher showed "Something went terribly wrong", and PLAY's 240 s ran out
try after try; owner: "see why you are stalled. add logic to code to restart faster in these kinds of stalled situation"):
- after PLAY the exit is looked at every VPN_LOOK_S: dead, ExitDead at once, not the rest of GAME_START_S;
- the launcher's "Something went terribly wrong" page: ExitDead with the exit dead, else Stuck at once;
- _launch tries no more launchers on ExitDead; run's restart then goes onto a new exit (_exit_dead), the drop noted.
Offline: the launcher's words faked, the clock faked, vpn_dead and vpn_quality stand-ins.

    python tests/test_launcher_dead_exit.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402
import vpn_quality  # noqa: E402

W, H = 1024, 720
READY = [("MapleStory", 112, 126), ("Classic World", 201, 233), ("PLAY", 151, 291)]
ERROR = [("NEXON", 512, 14), ("Something went terribly wrong.", 512, 370), ("Please click RESTART to restart the launcher.",
                                                                           512, 418), ("RESTART", 515, 506)]
checks = []


class Clock:
    t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


clock, state = Clock(), {"page": READY, "dead_after": None, "looks": 0}


def vpn_dead():
    state["looks"] += 1
    return state["dead_after"] is not None and state["looks"] > state["dead_after"]


def play():
    """play() from a fresh clock: (what it raised, its class name, seconds it took)."""
    clock.t, state["looks"] = 1000.0, 0
    try:
        got = ar.play(lambda m: None)
        return got, None, clock.t - 1000
    except ar.Stuck as e:
        return str(e), type(e).__name__, clock.t - 1000


NAMES = ("_launcher_windows", "_front", "_grab", "_words", "_nudge_if_blank", "_click", "_shot", "_google_words", "time",
         "vpn_dead", "open_launcher", "sign_in_with_google", "close_launcher", "end_leftover_game", "new_exit",
         "note_signed_in")
saved = {n: getattr(ar, n) for n in NAMES}
saved_find, saved_drop = ar.gio.find_window, vpn_quality.note_drop
import maintenance  # noqa: E402
saved_maint = maintenance.close
try:
    maintenance.close = lambda log: False
    win = {"id": 1, "x": 0, "y": 0, "w": W, "h": H, "owner": "nexon_client.exe", "title": "Nexon Global Launcher"}
    ar._launcher_windows = lambda: [win]
    ar._front = lambda w: None
    ar._grab = lambda ws: (__import__("numpy").zeros((H, W, 3), "uint8"), 0, 0)
    ar._words = lambda img: state["page"]
    ar._nudge_if_blank = lambda *a, **k: None
    ar._click = lambda x, y: None
    ar._shot = lambda *a: None
    ar._google_words = lambda: None
    ar.time = clock
    ar.vpn_dead = vpn_dead
    ar.gio.find_window = lambda title: None   # (the game never comes)

    # PLAY clicked, the exit dies after its 2nd look: ExitDead at the 3rd look, ~90 s, not GAME_START_S
    state.update(page=READY, dead_after=2)
    msg, kind, took = play()
    checks.append(("after PLAY, the exit dead at its 3rd look: ExitDead", kind, "ExitDead"))
    checks.append(("... within 3 looks' time, well before GAME_START_S", took <= 3 * ar.VPN_LOOK_S + 5 < ar.GAME_START_S, True))
    # the exit alive all along: as before, Stuck after GAME_START_S
    state.update(page=READY, dead_after=None)
    msg, kind, took = play()
    checks.append(("after PLAY, the exit alive: Stuck after GAME_START_S, as before", (kind, took >= ar.GAME_START_S),
                   ("Stuck", True)))
    # the launcher's error page instead of PLAY: the exit dead, ExitDead; alive, Stuck at once (the launcher again)
    state.update(page=ERROR, dead_after=0)
    msg, kind, took = play()
    checks.append(("the launcher's error page, the exit dead: ExitDead at once", (kind, took < 5), ("ExitDead", True)))
    state.update(page=ERROR, dead_after=None)
    msg, kind, took = play()
    # (alive: everything restarted too, not the launcher again; owner, 2026-12-16: "if you see that just fully restart
    #  the wayland")
    checks.append(("the launcher's error page, the exit alive: LauncherPageError at once (a full restart)",
                   (kind, took < 5, msg),
                   ("LauncherPageError", True, "the launcher's error page (Something went terribly wrong)")))
    # its "Error 404" window while Google's page is waited for (:9 2026-12-16 06:53): a full restart there too
    saved_list = ar.gio.list_windows
    owner = ar.LAUNCHER_PROCESSES[0]
    ar.gio.list_windows = lambda *a: [{"title": "Error 404", "owner": owner}, {"title": "x", "owner": "chrome"}]
    checks.append(("the launcher's error window found", ar._launcher_error_window() if ar.LINUX else "Error 404", "Error 404"))
    ar.gio.list_windows = lambda *a: [{"title": "Error 404", "owner": "chrome"}]
    checks.append(("... only the launcher's own", ar._launcher_error_window(), None))
    ar.gio.list_windows = saved_list
    src = open(ar.__file__, encoding="utf-8").read()
    checks.append(("... looked for while Google's page is waited for",
                   "while Google's page was waited for" in src.split('raise Stuck("Google\'s sign-in page didn\'t open')[0][-800:],
                   True))

    # _launch: ExitDead isn't another launcher try (they can't work), it goes up to run at once
    opened = []
    ar.new_exit = lambda account: None
    ar.open_launcher = lambda log: opened.append(1)
    ar.sign_in_with_google = lambda account, log: None
    ar.close_launcher = lambda log: None
    ar.end_leftover_game = lambda log: None
    ar.note_signed_in = lambda *a: None
    state.update(page=READY, dead_after=0)
    clock.t = 1000.0
    try:
        ar._launch("someone", lambda m: None)
        kind = None
    except ar.Stuck as e:
        kind = type(e).__name__
    checks.append(("_launch: ExitDead raised on the first try, the launcher opened once", (kind, len(opened)),
                   ("ExitDead", 1)))

    # the game's popup after PLAY (maintenance, a banned IP or a bad connection): the launcher quit and opened again; its
    # "under maintenance" then ends it at once (owner, 2026-12-17: "retry launcher")
    MAINT = [("The game is currently under maintenance. Please try again later.", 300, 200)]
    opened.clear()
    popups = iter([True])
    maintenance.close = lambda log: next(popups, False)
    ar.open_launcher = lambda log: (opened.append(1), state.update(page=READY if len(opened) == 1 else READY + MAINT))
    state.update(dead_after=None)
    clock.t, was = 1000.0, maintenance.LAST_SEEN[0]
    maintenance.LAST_SEEN[0] = 0.0
    try:
        ar._launch("someone", lambda m: None)
        kind = None
    except ar.Stuck as e:
        kind = type(e).__name__
    checks.append(("the popup after PLAY: the launcher opened again, its words a maintenance, noted",
                   (kind, len(opened), maintenance.LAST_SEEN[0] > 0), ("Maintenance", 2, True)))
    maintenance.LAST_SEEN[0] = was
    maintenance.close = lambda log: False

    # run's choice: a new exit for ExitDead, or a launcher page that didn't load with the exit dead now; the drop noted
    drops = []
    vpn_quality.note_drop = lambda n, why, ip=None: drops.append((n, why))
    os.environ["DISPLAY"] = ":6"
    state.update(dead_after=None)
    checks.append(("_exit_dead: ExitDead, its drop noted", (ar._exit_dead(ar.ExitDead("x")), drops), (True, [("6", "reached nothing")])))
    drops.clear()
    state.update(dead_after=0)
    checks.append(("_exit_dead: a page that didn't load, the exit dead now", ar._exit_dead(ar.LauncherPageError("x")), True))
    state.update(dead_after=None, looks=0)
    checks.append(("_exit_dead: a page that didn't load, the exit alive: the same exit", ar._exit_dead(ar.LauncherPageError("x")), False))
    state.update(dead_after=0, looks=0)
    checks.append(("_exit_dead: any other Stuck: the same exit, the exit not even looked at",
                   (ar._exit_dead(ar.Stuck("x")), state["looks"]), (False, 0)))
finally:
    for n, v in saved.items():
        setattr(ar, n, v)
    ar.gio.find_window, vpn_quality.note_drop, maintenance.close = saved_find, saved_drop, saved_maint

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

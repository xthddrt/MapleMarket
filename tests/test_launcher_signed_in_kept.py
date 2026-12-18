"""A launcher signed in already is kept, and the sign-in's Chrome closed as soon as the launcher shows it signed in
(account_recover_mac run, _launch and play, on a display of its own). mini-10 :9, 2026-12-17 18:24: the owner had
signed the launcher in; the runner's first fix quit it and went through Google again, then, all through the game's first
download, each 5 s look at Google's page brought Chrome in front of the launcher and back. Owner: "i'm seeing constant
toggling between launcher and the chrome that seems incorrect to me. especailly when the launcher is already loaded and
logged in. you should just close the crhome. fix it". Offline: the launcher's words faked (as
test_launcher_first_install), the clock faked.

    python tests/test_launcher_signed_in_kept.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

FAILURES = 0


def check(name, got, want):
    global FAILURES
    ok = got == want
    FAILURES += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n     got  {got!r}\n     want {want!r}"))


W, H = 1024, 720
BAR = [("All Games", 58, 695), ("MapleStory", 199, 696), ("MapleStory M", 306, 696)]
GAMES = [("NEXON", 512, 14), ("GAMES", 158, 51), ("MapleStory", 81, 260), ("Activate Game", 942, 675)] + BAR
LOADING = [("MapleStory", 112, 126), ("Classic World", 201, 233), ("37%", 166, 291), ("Activate Game", 942, 675)] + BAR
READY = [("MapleStory", 112, 126), ("Classic World", 201, 233), ("PLAY", 151, 291), ("Activate Game", 942, 675)] + BAR
LOGIN = [("NEXON", 512, 14), ("LOG IN", 190, 118), ("Continue with Google", 720, 213), ("CONTINUE", 321, 326)]

check("the launcher's games page reads as signed in", ar._launcher_signed_in_words(GAMES), True)
check("its download page too", ar._launcher_signed_in_words(LOADING), True)
check("its login page doesn't", ar._launcher_signed_in_words(LOGIN), False)


class Clock:
    t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


NAMES = ("_launcher_windows", "_front", "_grab", "_words", "_nudge_if_blank", "_click", "_shot", "_google_words",
         "close_signin_browser", "time", "LINUX", "_launcher_next", "_close_popup", "_launcher_error",
         "_launcher_signed_in", "new_exit", "play", "note_signed_in", "close_launcher", "end_leftover_game",
         "open_launcher", "sign_in_with_google", "_state")
saved = {n: getattr(ar, n) for n in NAMES}
saved_find, saved_activate, saved_nested = ar.gio.find_window, ar.gio.activate, ar.gio.linux.NESTED
try:
    import maintenance
    saved_maint = maintenance.close
    maintenance.close = lambda log: False
    # -- play(): the download, then PLAY; Chrome closed at the first look that shows the launcher signed in
    clock, state, calls = Clock(), {"polls": 0, "page": "loading"}, {"google": 0, "closed": 0, "clicks": []}

    def words(img):
        state["polls"] += 1
        if state["page"] == "loading" and state["polls"] > 8:
            state["page"] = "play"
        return {"loading": LOADING, "play": READY}.get(state["page"], [])

    def google():
        calls["google"] += 1
        return "returning to the launcher"   # (Chrome's page still open)

    def click(x, y):
        calls["clicks"].append((x, y))
        if (x, y) == (151, 291):
            state["page"] = "started"

    win = {"id": 1, "x": 0, "y": 0, "w": W, "h": H, "owner": "nexon_client.exe", "title": "Nexon Global Launcher"}
    ar.LINUX, ar.gio.linux.NESTED = True, True
    ar._launcher_windows = lambda: [win]
    ar._front = lambda w: None
    ar._grab = lambda ws: (__import__("numpy").zeros((H, W, 3), "uint8"), 0, 0)
    ar._words = words
    ar._nudge_if_blank = lambda *a, **k: None
    ar._launcher_error = lambda *a, **k: None
    ar._close_popup = lambda *a, **k: False
    ar._launcher_next = lambda ws, w, h, pick_classic=False: ("wait", None) if ws is LOADING else None
    ar._click = click
    ar._shot = lambda *a: None
    ar._google_words = google
    ar.close_signin_browser = lambda log: calls.__setitem__("closed", calls["closed"] + 1)
    ar.time = clock
    ar.gio.find_window = lambda title: 99 if state["page"] == "started" else None
    ar.gio.activate = lambda hwnd: None
    logs = []
    got = ar.play(logs.append)
    check("play(): the download waited for, then PLAY, the game", (got, calls["clicks"]), (99, [(151, 291)]))
    check("  the sign-in's Chrome closed once, at the first look that showed the launcher signed in", calls["closed"], 1)
    check("  Google's page looked at (Chrome brought in front) at most once, not every 5 s of the download",
          calls["google"] <= 1, True)

    # -- _launch(): a launcher run() kept (signed in already): PLAY from it; no quit, no Google
    play = saved["play"]
    seen = {"signin": 0, "quit": 0, "noted": None}
    ar._state = dict(saved["_state"], launcher_kept=True)
    ar._launcher_signed_in = lambda: True
    ar.new_exit = lambda account: "184.144.1.2"
    ar.play = lambda log: 77
    ar.note_signed_in = lambda account, ip=None: seen.__setitem__("noted", ip)
    ar.close_launcher = lambda log: seen.__setitem__("quit", seen["quit"] + 1)
    ar.end_leftover_game = lambda log: None
    ar.open_launcher = lambda log: None
    ar.sign_in_with_google = lambda account, log: seen.__setitem__("signin", seen["signin"] + 1)
    got = ar._launch("someone@example.com", logs.append)
    check("_launch(): the kept launcher's PLAY, on its new exit too; not quit, no Google sign-in",
          (got, seen["quit"], seen["signin"], seen["noted"]), (77, 0, 0, "184.144.1.2"))
    check("  the kept mark used up", "launcher_kept" in ar._state, False)

    # ... and a kept launcher whose PLAY doesn't come: quit, then the usual way
    seen.update(signin=0, quit=0, noted=None)
    ar._state = dict(saved["_state"], launcher_kept=True)
    ar.new_exit = lambda account: None
    tries = {"n": 0}

    def play_then(log):
        tries["n"] += 1
        if tries["n"] == 1:
            raise ar.Stuck("no PLAY")
        return 78
    ar.play = play_then
    got = ar._launch("someone@example.com", logs.append)
    check("_launch(): the kept launcher stuck: quit, Google's sign-in, PLAY", (got, seen["quit"], seen["signin"]), (78, 1, 1))

    # ... and not kept (run() quit it, or no launcher): the usual way, as before
    seen.update(signin=0, quit=0, noted=None)
    ar._state = dict(saved["_state"])
    ar.play = lambda log: 79
    got = ar._launch("someone@example.com", logs.append)
    check("_launch(): not kept: Google's sign-in, then PLAY, as before", (got, seen["signin"]), (79, 1))
finally:
    for n, v in saved.items():
        setattr(ar, n, v)
    ar.gio.find_window, ar.gio.activate, ar.gio.linux.NESTED = saved_find, saved_activate, saved_nested
    maintenance.close = saved_maint

print(f"FAILURES: {FAILURES}")
sys.exit(1 if FAILURES else 0)

"""The browser's hand-back ("Returning to the Launcher") while the owner's sign-in is waited for
(account_recover_mac._await_owner): the launcher read first (_launcher_page). Signed in (its games page, What's New over
it, PLAY still loading): the wait is over, play takes it. Its "Please log in on your browser" page: RETURN_STUCK_S, then
CANCEL and Continue with Google again, as before. Blank (white, or its page empty): everything restarted
(SigninStalled) RETURN_LOST_S after the hand-back, not 120 s and a CANCEL that isn't there (owner, 2026-11-30:
"reccommend the single best fix. and then do that one"; of 7 missed hand-backs on linux-home-2, 11-28 to 30, CANCEL was
there none of the times, and twice the launcher had signed in). Offline: the launcher's words (as OCR read the real
screens), the browser and the clock faked.

    python tests/test_launcher_handback.py      ends with FAILURES: n
"""
import os
import sys
import time as real_time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

# What OCR read on the launcher in the runners' own screenshots (missing_CANCEL.png) and on :7 at 23:28, 2026-11-29
SEEN = {
    "games page, What's New over it (:8 11-29 14:52)": "NEXON GAMES BUY NX SUPPORT diabolicalldeal #3364 What's New PC "
                                                     "GA MapleStory Learn more Settings Close Activate Game All Games",
    "MapleStory page, PLAY loading (:8 11-29 15:03)": "NEXON GAMES BUY NX SUPPORT diabolicalldeal #3364 MapleStory "
                                                     "Subscribe OFFICIAL WEBSITE COMMUNITY SUPPORT TERMS OF USE",
    "its browser page (:7 11-29 23:28)": "NEXON Please log in on your browser. You will be headed to your browser to "
                                         "complete login. CANCEL ©2026 NEXON America Inc. All Rights Reserved. English",
    "its page empty (:7 11-28 19:50)": "NEXON Global - English NEWSROOM INVESTOR RELATIONS PRIVACY POLICY LEGAL "
                                       "DOCUMENTATION NEXON ©2026 NEXON America Inc. All Rights Reserved.",
    "white (:5 11-30 00:11)": "",
}
WANT = {"games page, What's New over it (:8 11-29 14:52)": "signed in",
        "MapleStory page, PLAY loading (:8 11-29 15:03)": "signed in",
        "its browser page (:7 11-29 23:28)": "waiting", "its page empty (:7 11-28 19:50)": "lost",
        "white (:5 11-30 00:11)": "lost"}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


NAMES = ("_launcher_windows", "_grab", "_words", "_launcher_page", "_browser_says_returning", "_launcher_shows_play",
         "_find_and_click", "sign_in_with_google", "_signin_page_open", "time", "open_launcher", "play",
         "restart_everything", "new_exit", "note_signed_in")
saved = {n: getattr(ar, n) for n in NAMES}
saved_find, saved_alerts = ar.gio.find_window, sys.modules.get("alerts")
saved_state = dict(ar._state)
checks = []


def wait(pages, wait_s=3600):
    """_await_owner with the browser saying "Returning" all along and the launcher's page going as `pages` says, one
    per look (the last kept). Returns (outcome, seconds after the hand-back, what was clicked, log lines)."""
    clock, clicks, lines, it = Clock(), [], [], iter(pages)
    last = {"page": pages[0]}

    def page():
        last["page"] = next(it, last["page"])
        return last["page"]
    ar.time = clock
    ar._launcher_page = page
    ar._browser_says_returning = lambda: True
    ar._launcher_shows_play = lambda: False
    ar._signin_page_open = lambda: True
    ar._find_and_click = lambda get, test, what, log, **k: clicks.append(what)
    ar.sign_in_with_google = lambda account, log: clicks.append("Continue with Google")
    start = clock.t
    try:
        ar._await_owner("a@x", lines.append, "msg", "new_vpn_exit", "on the new exit", "a new VPN exit", wait_s, 600)
        got = "returned"
    except ar.SigninStalled:
        got = "SigninStalled"
    except ar.Stuck as e:
        got = f"Stuck: {e}"
    return got, clock.t - start, clicks, lines


try:
    sys.modules["alerts"] = types.SimpleNamespace(record=lambda *a, **k: None)
    ar.gio.find_window = lambda title: None
    ar._state["email_restarts_left"] = 0

    # _launcher_page: each launcher window read by itself (a second, smaller window alongside: its tray helper)
    for name, words in SEEN.items():
        ar._launcher_windows = lambda: [{"title": "Nexon Global Launcher"}, {"title": "NexonLauncher"}]
        ar._grab = lambda wins: (wins[0]["title"], 0, 0)
        ar._words = lambda img, w=words: [(x, 0, 0) for x in w.split()] if img == "Nexon Global Launcher" else []
        checks.append((f"_launcher_page: {name}", saved["_launcher_page"](), WANT[name]))

    got, took, clicks, lines = wait(["signed in"])
    checks.append(("signed in under What's New / PLAY loading: the wait is over at once (play takes it), nothing clicked",
                   (got, took, clicks), ("returned", 0, [])))
    checks.append(("... the log says so ('signed in on the new exit': the PCs tab's sign-in done)",
                   any("account fix: signed in on the new exit (the launcher shows its games" in x for x in lines), True))

    got, took, clicks, lines = wait(["lost"])
    checks.append(("its page blank: everything restarted (SigninStalled) RETURN_LOST_S after the hand-back, no CANCEL "
                   "looked for", (got, ar.RETURN_LOST_S <= took < ar.RETURN_LOST_S + 10, clicks),
                   ("SigninStalled", True, [])))
    checks.append(("... sooner than the old 120 s and CANCEL's 15 s", took < ar.RETURN_STUCK_S, True))
    checks.append(("RETURN_LOST_S: above the slowest hand-back seen (59 s, Mini-5 on a slow exit)",
                   ar.RETURN_LOST_S > 59, True))

    got, took, clicks, lines = wait(["lost"] * 6 + ["signed in"])
    checks.append(("blank for 30 s, then signed in (a slow page): no restart, the wait is over",
                   (got, took, clicks), ("returned", 30, [])))

    got, took, clicks, lines = wait(["waiting"] * 30 + ["signed in"])
    checks.append(("its browser page (CANCEL on it): RETURN_STUCK_S, then CANCEL and Continue with Google, as before",
                   (got, clicks[:2], took >= ar.RETURN_STUCK_S), ("returned", ["CANCEL", "Continue with Google"], True)))

    got, took, clicks, lines = wait(["waiting"] * 20 + ["lost"])
    checks.append(("its browser page, then blank: restarted RETURN_LOST_S after the hand-back, no CANCEL",
                   (got, clicks), ("SigninStalled", [])))

    # through _launch_restarting on a new exit (wait_for_owner_signin): the blank launcher restarts everything on the
    # same exit, then the sign-in goes through
    restarts, n = [], {"wait": 0}
    real_await = ar._await_owner

    def await_owner(*a, **k):
        n["wait"] += 1
        ar._launcher_page = (lambda: "lost") if n["wait"] == 1 else (lambda: "signed in")
        return real_await(*a, **k)
    ar._await_owner = await_owner
    ar.time = Clock()
    ar.open_launcher = lambda log: None
    ar.sign_in_with_google = lambda account, log: None
    ar.play = lambda log: "game window"
    ar.restart_everything = lambda log, new_exit=False: restarts.append(new_exit) or True
    ar.new_exit = lambda account, ip=None: "99.244.1.2"
    ar.note_signed_in = lambda *a, **k: None
    ar._state["stall_restarts_left"] = ar.STALL_RESTARTS
    lines = []
    try:
        hwnd = ar._launch_restarting("a@x", lines.append)
    finally:
        ar._await_owner = real_await
    checks.append(("on a new exit, the launcher blank after the hand-back: one full restart on the same exit, then in",
                   (hwnd, restarts, any("restart 1 of 5" in x for x in lines)), ("game window", [False], True)))

    # signed in with no hand-back page and no sign-in page, the launcher on its games page with DOWNLOAD (no PLAY: the
    # game never installed): taken as signed in at once, for play() to download, never Stuck after LAUNCHER_STALL_S
    # (mini-3 :8, 2026-12-13: three full restarts onto new exits, each asking the owner to sign in again)
    clock, lines = Clock(), []
    ar.time = clock
    ar._browser_says_returning = lambda: False
    ar._signin_page_open = lambda: False
    ar._launcher_shows_play = lambda: False
    ar._launcher_page = lambda: "signed in"
    try:
        ar._await_owner("a@x", lines.append, "msg", "new_vpn_exit", "on the new exit", "a new VPN exit", 3600, 600)
        got = "returned"
    except ar.Stuck as e:
        got = f"Stuck: {e}"
    checks.append(("signed in, its games page with DOWNLOAD and no sign-in page: returned at once for play()",
                   (got, clock.t - 1000.0 < 10), ("returned", True)))
    ar._launcher_page = lambda: "lost"
    try:
        ar._await_owner("a@x", lines.append, "msg", "new_vpn_exit", "on the new exit", "a new VPN exit", 3600, 600)
        got = "returned"
    except ar.Stuck as e:
        got = "Stuck" if "no PLAY and no sign-in page" in str(e) else f"Stuck: {e}"
    checks.append(("no games page, no PLAY, no sign-in page: still Stuck after LAUNCHER_STALL_S", got, "Stuck"))
finally:
    for k, v in saved.items():
        setattr(ar, k, v)
    ar.gio.find_window = saved_find
    ar._state.clear()
    ar._state.update(saved_state)
    if saved_alerts is None:
        sys.modules.pop("alerts", None)
    else:
        sys.modules["alerts"] = saved_alerts
    assert ar.time is real_time

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

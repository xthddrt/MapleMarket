"""A sign-in step's wait ends once it's signed in meanwhile (account_recover_mac._signed_in_meanwhile: the game open, or
the launcher's games page). mini-5 :8, 2026-12-04 15:48: Google signed in by itself, the launcher took the hand-back,
the owner pressed PLAY; the account's choice was waited for 90 s, then the launcher quit and the owner's game ended
(owner: "why did launcher shut down when i pressed play. fix it"). Offline: windows, screens and the clock faked.

    python tests/test_signin_meanwhile.py      ends with FAILURES: n
"""
import os
import sys
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

checks = []
clock = [1000.0]
real_time = ar.time
saved = (ar._launcher_windows, ar._chrome_signin, ar._grab, ar._words, ar._front, ar._nudge_if_blank, ar._click,
         ar._shot, ar._account_profile_in_front, ar._launcher_page, ar.gio.find_window, ar._launcher_shows_play)
ar.time = types.SimpleNamespace(time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s),
                                strftime=time.strftime)
try:
    state = {"game": None, "page": "waiting"}
    clicks = []
    ar._launcher_windows = lambda: [{"id": "launcher", "title": "Nexon Launcher"}]
    ar._chrome_signin = lambda: [{"id": "chrome", "title": "Nexon Account"}]   # (the callback page: no chooser on it)
    ar._grab = lambda wins: (wins[0]["id"], 0, 0)
    ar._words = lambda img: [("Continue with Google", 100, 100)] if img == "launcher" else [("Nexon", 50, 50)]
    ar._front = ar._nudge_if_blank = ar._shot = ar._account_profile_in_front = lambda *a, **k: None
    ar._click = lambda x, y: clicks.append((x, y))
    ar._launcher_page = lambda: state["page"]
    ar._launcher_shows_play = lambda: False
    ar.gio.find_window = lambda title: state["game"] if title == ar.GAME_TITLE else None

    # -- the game opened by the owner's PLAY while the account's choice is waited for: done in a few s, no Stuck
    t0, lines = clock[0], []
    real_sleep = ar.time.sleep

    def sleep_then_play(s):
        real_sleep(s)
        if clock[0] - t0 > 10:
            state["game"] = 4242   # (the owner's PLAY, 10 s in)
    ar.time.sleep = sleep_then_play
    try:
        ar.sign_in_with_google("a@x", lines.append)
        got = ("returned", clock[0] - t0 < 20)
    except ar.Stuck as e:
        got = (f"Stuck: {e}", clock[0] - t0 < 20)
    checks.append(("the owner's PLAY during the account's wait: returned within 20 s, not Stuck", got, ("returned", True)))
    checks.append(("... said why", any("not needed, signed in (the game is open)" in m for m in lines), True))
    checks.append(("... only Continue with Google clicked", list(clicks), [(100, 100)]))

    # -- the launcher's games page (hand-back taken, PLAY spinning or not read): the same
    ar.time.sleep = real_sleep
    state.update(game=None, page="signed in")
    clicks.clear()
    lines.clear()
    t0 = clock[0]
    try:
        ar.sign_in_with_google("a@x", lines.append)
        got = "returned"
    except ar.Stuck as e:
        got = f"Stuck: {e}"
    checks.append(("the launcher's games page: Continue with Google not waited for, returned", (got, list(clicks)),
                   ("returned", [])))

    # -- nothing signed in: the account's choice still waited for its full time, then Stuck as before
    state.update(game=None, page="waiting")
    ar._words = lambda img: [("Continue with Google", 100, 100)] if img == "launcher" else [("Nexon", 50, 50)]
    clicks.clear()
    t0 = clock[0]
    try:
        ar.sign_in_with_google("a@x", lambda m: None)
        got = "returned"
    except ar.Stuck as e:
        got = "Stuck" if "not seen in" in str(e) else f"Stuck: {e}"
    checks.append(("not signed in: Stuck after the account's full wait", (got, clock[0] - t0 >= ar.STEP_TIMEOUT_S),
                   ("Stuck", True)))
finally:
    ar.time = real_time
    (ar._launcher_windows, ar._chrome_signin, ar._grab, ar._words, ar._front, ar._nudge_if_blank, ar._click,
     ar._shot, ar._account_profile_in_front, ar._launcher_page, ar.gio.find_window, ar._launcher_shows_play) = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

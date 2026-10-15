"""account_recover (owner, 2026-10-14: the game's "This account has not been verified" box: close the game and launcher,
sign in with Google, PLAY): the box told apart from other login boxes on the real screenshots, and the launcher's and
Google's buttons found as OCR reads them (the owner's recorded frames, captures/desktop_20261014_175739/). Nothing in
the game. Prints each case and ends with "FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover as a

BOX = ("This account has not been verified. Please follow the instructions in your email to complete verification "
       "before playing MapleStory.")
checks = [
    ("the box's text is the unverified box", a.says_unverified(BOX), True),
    ("...as OCR joins it (no spaces)", a.says_unverified(BOX.replace(" ", "")), True),
    ("'That ID is already logged in' isn't", a.says_unverified("That ID is already logged in. Please try again later"),
     False),
    ("the launcher's Google button as read ('Continue with Googie')", a.is_google_button("Continue with Googie"), True),
    ("...not Facebook's", a.is_google_button("Continue with Facebook"), False),
    ("the account's line as read ('richardzhangggmal.com')",
     a.is_account("richardzhangggmal.com", "richardzhangg@gmail.com"), True),
    ("...not the name above it, nor 'Use another account'",
     (a.is_account("Richard Zhang", "richardzhangg@gmail.com"), a.is_account("Use anotheraccount",
                                                                               "richardzhangg@gmail.com")), (False, False)),
    ("a page asking for a password stops it", any(w in "enter your password" for w in a.STOP_WORDS), True),
]
# The restart at most once per GUARD_S, kept across runner restarts (GUARD_FILE); "stuck" anywhere uses the same one
# (owner, 2026-10-14: "run this protocol anytime you just get stuck and nothing is fixing it").
import json  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import login  # noqa: E402
tmp = tempfile.mkdtemp()
a.GUARD_FILE = os.path.join(tmp, "client_restart.json")
a._cfg = lambda: {"google_account": "someone@example.com"}
a._alert = lambda msg, log: log(f"  account fix: {msg}")   # (no real alert from a test)
json.dump({"at": time.time() - 60, "why": "test"}, open(a.GUARD_FILE, "w"))
a._state["last"] = 0.0
said = []
checks.append(("restarted a minute ago (another run): not again, alerted", (a.run(said.append, "stuck"), any(
    "less than" in x for x in said)), (None, True)))
steps = []
a.close_game = lambda log: steps.append("close game")
a.close_launcher = lambda log: steps.append("close launcher")
a.open_launcher = lambda log: steps.append("open launcher") or 1
a.sign_in_with_google = lambda launcher, account, log: steps.append(f"google {account}")
a.play = lambda launcher, log: steps.append("play") or 99
a._windows = lambda test: []
json.dump({"at": time.time() - 31 * 60, "why": "test"}, open(a.GUARD_FILE, "w"))
got = a.run(lambda *x: None, "couldn't change channel 3 times in a row")
checks.append(("31 min later: the owner's steps in order, the new window", (got, list(steps)),
               (99, ["close game", "close launcher", "open launcher", "google someone@example.com", "play"])))
checks.append(("...and the time kept for the next run", time.time() - json.load(open(a.GUARD_FILE))["at"] < 5, True))
# The launcher stuck (its page blank after the sign-in, live test 4): closed and opened again, up to LAUNCH_TRIES; a page
# that wants the owner (a password) stops at once (owner, 2026-10-14)
plays = []


def _play_twice_stuck(launcher, log):
    plays.append(1)
    if len(plays) < 3:
        raise a.Stuck("the launcher's PLAY button didn't show (its page didn't load)")
    return 77


steps.clear()
a.play = _play_twice_stuck
json.dump({"at": 0, "why": "test"}, open(a.GUARD_FILE, "w"))
a._state["last"] = 0.0
got = a.run(lambda *x: None, "stuck in a test")
checks.append(("the launcher stuck twice: closed and opened again, the third try plays",
               (got, steps.count("open launcher"), steps.count("close launcher")), (77, 3, 3)))
a.play = lambda launcher, log: (_ for _ in ()).throw(a.OwnersTurn("Google asks for a password"))
steps.clear()
json.dump({"at": 0, "why": "test"}, open(a.GUARD_FILE, "w"))
a._state["last"] = 0.0
got = a.run(lambda *x: None, "stuck in a test")
checks.append(("a page for the owner (a password): stopped at once, no retry", (got, steps.count("open launcher")),
               (None, 1)))
a.play = lambda launcher, log: steps.append("play") or 99
json.dump({"at": 0, "why": "test"}, open(a.GUARD_FILE, "w"))
a._state["last"] = 0.0
login.ensure_in_game = lambda hwnd, log=print: True
json.dump({"at": 0, "why": "test"}, open(a.GUARD_FILE, "w"))
a._state["last"] = 0.0
try:
    login.restart_or_stop("stuck in a test", lambda *x: None)
    got = "no GameRestarted"
except login.GameRestarted:
    got = "GameRestarted"
checks.append(("stuck anywhere: restarted, logged in, GameRestarted (the runner's next turn)", got, "GameRestarted"))
checks.append(("...within the 30 min: False (the caller stops as before)",
               login.restart_or_stop("stuck again", lambda *x: None), False))

# Closing the client interrupted: tried again, CLOSE_TRIES in all (owner, 2026-10-14: "try to close the client 2 more
# times")
import importlib  # noqa: E402
b = importlib.reload(a)
tries = []
b._windows = lambda test: [5]
b._close_once = lambda h, log: tries.append(1) or len(tries) >= 3
b.sr.grab = lambda h: None
b._shot = lambda img, what: None
b.close_game(lambda *x: None)
checks.append(("closing interrupted twice: closed on the third try", len(tries), 3))
tries.clear()
b._close_once = lambda h, log: tries.append(1) and False
try:
    b.close_game(lambda *x: None)
    got = "no Stuck"
except b.Stuck:
    got = "Stuck"
checks.append(("...never closing: 3 tries, then Stuck (the launcher's not touched)", (len(tries), got), (3, "Stuck")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

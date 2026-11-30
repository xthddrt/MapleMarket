"""A new VPN exit needs the owner's sign-in (account_recover_mac: new_exit, note_signed_in, wait_for_owner_signin, and
_launch using them; owner, 2026-11-23). Offline: the launcher, the alerts and the exit faked.

    python tests/test_new_vpn_exit.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402
import alerts  # noqa: E402

checks = []
ar.SIGNED_EXITS_FILE = os.path.join(tempfile.mkdtemp(), "signed_in_exits.json")
ar.current_exit = lambda: "24.64.249.97"
checks.append(("new_exit: an account with no signed-in exits: the current exit is new", ar.new_exit("a@x"), "24.64.249.97"))
ar.note_signed_in("a@x", "68.147.125.83")
checks.append(("... signed in on another exit only: still new", ar.new_exit("a@x"), "24.64.249.97"))
ar.note_signed_in("a@x")
checks.append(("... signed in on it: not new; kept per account", (ar.new_exit("a@x"), ar.new_exit("b@x"),
               sorted(ar._signed_exits()["a@x"])), (None, "24.64.249.97", ["24.64.249.97", "68.147.125.83"])))
_cur, ar.current_exit = ar.current_exit, lambda: None
checks.append(("... no exit known or no account: nothing to wait for", (ar.new_exit(None), ar.new_exit("c@x")), (None, None)))
ar.current_exit = _cur

# PLAY under the launcher's What's New popup (2026-11-27 21:31 on :5): each window read by itself finds it. Faked: a
# window's picture is its id; read together, the popup on top hides the page's PLAY.
WORDS = {("main",): [("PLAY", 10, 10)], ("popup",): [("What'sNew", 5, 5), ("Close", 50, 50)],
         ("popup", "main"): [("What'sNew", 5, 5), ("Close", 50, 50)]}
saved_w = (ar._launcher_windows, ar._grab, ar._words, ar._front, ar._nudge_if_blank, ar._find_and_click,
           ar._account_profile_in_front, ar.LAUNCHER_WAIT_S)
ar._grab = lambda wins: (tuple(w["id"] for w in wins), 0, 0)
ar._words = lambda img: WORDS.get(img, [])
ar._front = ar._nudge_if_blank = ar._account_profile_in_front = lambda *a: None
ar.LAUNCHER_WAIT_S = 0.5


def no_button(*a, **kw):
    raise ar.Stuck("Continue with Google: not seen")


ar._find_and_click = no_button
try:
    ar._launcher_windows = lambda: [{"id": "popup"}, {"id": "main"}]
    checks.append(("_launcher_shows_play: PLAY under the What's New popup", ar._launcher_shows_play(), True))
    logs = []
    try:
        ar.sign_in_with_google("a@x", logs.append)
        got = logs[-1:]
    except ar.Stuck as e:
        got = str(e)
    checks.append(("sign_in_with_google: signed in already, PLAY under What's New: no Google sign-in", got,
                   ["  account fix: the launcher is signed in already"]))
    ar._launcher_windows = lambda: [{"id": "popup"}]
    checks.append(("... the popup alone, no PLAY anywhere: not signed in", ar._launcher_shows_play(), False))
finally:
    (ar._launcher_windows, ar._grab, ar._words, ar._front, ar._nudge_if_blank, ar._find_and_click,
     ar._account_profile_in_front, ar.LAUNCHER_WAIT_S) = saved_w

# wait_for_owner_signin: the launcher opened, Google's verification left to the owner, PLAY waited for
events, plays = [], iter([False, False, True])
recorded = []
saved = (ar.open_launcher, ar.sign_in_with_google, ar._launcher_shows_play, ar.time.sleep, alerts.record, ar.play,
         ar._browser_says_returning, ar._find_and_click, ar.RETURN_STUCK_S, ar.gio.find_window, ar.gio.activate,
         ar._signin_page_open, ar.LAUNCHER_STALL_S, ar._launcher_page)
ar.gio.find_window = lambda title: None
# (the launcher's own page while the browser hands back: its "Please log in on your browser", CANCEL on it; its games
#  page or a blank one: tests/test_launcher_handback.py)
ar._launcher_page = lambda: "waiting"
ar.gio.activate = lambda hwnd: None
ar._browser_says_returning = lambda: False
ar._signin_page_open = lambda: True   # (Google's page open: the owner's to finish; the cases below change it)
ar.open_launcher = lambda log: events.append("open")


def verify(account, log):
    events.append("google")
    raise ar.OwnersTurn("the page asks for something only the owner can give ('verify it')")


ar.sign_in_with_google = verify
ar._launcher_shows_play = lambda: next(plays)
ar.time.sleep = lambda s: None
alerts.record = lambda kind, msg: recorded.append((kind, msg))
try:
    logs = []
    ar.wait_for_owner_signin("a@x", "24.64.249.97", logs.append, wait_s=60, alert_s=3600)
    checks.append(("wait_for_owner_signin: alerted once (the exit masked), launcher opened once, Google's check left to "
                   "the owner, returns on PLAY", (list(events), [k for k, _ in recorded], "24.64.x.x" in recorded[0][1],
                                                  "24.64.249.97" in recorded[0][1]), (["open", "google"], ["new_vpn_exit"],
                                                                                       True, False)))
    ar._launcher_shows_play = lambda: False
    try:
        ar.wait_for_owner_signin("a@x", "24.64.249.97", logs.append, wait_s=0, alert_s=3600)
        got = "returned"
    except ar.OwnersTurn as e:
        got = "OwnersTurn" if "no sign-in" in str(e) else str(e)
    checks.append(("... no sign-in in time: OwnersTurn (the login loop's wait, alerted)", got, "OwnersTurn"))
    # the browser handed back ("Returning to the Launcher") but the launcher missed it: CANCEL, Continue with Google again
    events.clear()
    ar.RETURN_STUCK_S = 0
    ar._browser_says_returning = lambda: True
    ar._find_and_click = lambda get, test, what, log, **kw: events.append(what)
    ar.sign_in_with_google = lambda account, log: events.append("google again")
    plays = iter([False, False, True])
    ar._launcher_shows_play = lambda: next(plays)
    ar.wait_for_owner_signin("a@x", "24.64.249.97", logs.append, wait_s=60, alert_s=3600)
    checks.append(("... the launcher missed the hand-back: CANCEL and Continue with Google again, then PLAY",
                   list(events), ["open", "google again", "CANCEL", "google again", "CANCEL", "google again"]))
    # a hand-back the launcher takes its time over (Mini-5, 2026-11-29: 39 s and 59 s after "Returning to the
    # Launcher"; at 30 s the CANCEL cut one short) is waited for, and the log says how long it took
    events.clear()
    logs.clear()
    ar.RETURN_STUCK_S = saved[8]
    plays = iter([False, False, True])
    ar._launcher_shows_play = lambda: next(plays)
    ar.wait_for_owner_signin("a@x", "24.64.249.97", logs.append, wait_s=60, alert_s=3600)
    checks.append(("... a slow hand-back (under RETURN_STUCK_S): no CANCEL, PLAY, its time in the log",
                   (list(events), "s after the browser's hand-back)" in logs[-1]), (["open", "google again"], True)))
    checks.append(("RETURN_STUCK_S: longer than the slowest hand-back seen (59 s), with room", saved[8] >= 90, True))
    ar.RETURN_STUCK_S = 0   # (the missed hand-backs below: redone at once)
    # the owner signed in and PLAY started the game: the launcher's PLAY only spins now, so the open game ends the wait
    # (2026-11-25 on :6: it waited for PLAY with the game open)
    ar._browser_says_returning = lambda: False
    ar._launcher_shows_play = lambda: False
    ar.gio.find_window = lambda title: 55
    logs.clear()
    ar.wait_for_owner_signin("a@x", "24.64.249.97", logs.append, wait_s=60, alert_s=3600)
    real_play = saved[5]
    checks.append(("... the game opened (PLAY spinning): the wait ends, and play takes the open game",
                   ("the game is open" in logs[-1], real_play(logs.append)), (True, 55)))
    ar.gio.find_window = lambda title: None

    # A launcher that isn't going as expected is started again at once, not waited on for the owner (owner, 2026-11-28:
    # "for these situations just restart yourself. and don't waste time"): Stuck, which run turns into a restart
    def outcome(**kw):
        try:
            ar.wait_for_owner_signin("a@x", "24.64.249.97", logs.append, alert_s=3600, **kw)
            return "returned"
        except ar.OwnersTurn as e:
            return f"OwnersTurn: {e}"
        except ar.Stuck as e:
            return "Stuck" if "isn't going as expected" in str(e) else f"Stuck: {e}"

    ar.LAUNCHER_STALL_S = 0
    ar._browser_says_returning = lambda: False
    ar._launcher_shows_play = lambda: False
    ar.sign_in_with_google = lambda account, log: None
    ar._signin_page_open = lambda: False
    checks.append(("no PLAY, no game, no sign-in page for the owner (the launcher's page blank, :7 2026-11-28): Stuck",
                   outcome(wait_s=60), "Stuck"))
    ar._signin_page_open = lambda: True
    checks.append(("... but Google's page open (the owner may be signing in): waited for, OwnersTurn only at the end",
                   outcome(wait_s=0), "OwnersTurn: a new VPN exit (24.64.x.x): no sign-in within 0 h"))

    def no_account(account, log):
        raise ar.Stuck("the account a@x: not seen in 30 s")

    ar.sign_in_with_google = no_account
    ar._signin_page_open = lambda: False
    checks.append(("a sign-in step fails with no sign-in page open: Stuck at once", outcome(wait_s=60), "Stuck"))
    ar._signin_page_open = lambda: True
    checks.append(("... with Google's page open: the owner's to finish there, waited for", outcome(wait_s=0),
                   "OwnersTurn: a new VPN exit (24.64.x.x): no sign-in within 0 h"))
    # the hand-back missed and CANCEL isn't there (:7, 2026-11-28 19:52, "CANCEL: not seen in 15 s; waiting for the owner")
    ar.sign_in_with_google = lambda account, log: None
    ar._browser_says_returning = lambda: True

    def no_cancel(get, test, what, log, **kw):
        raise ar.Stuck(f"{what}: not seen in 15 s")

    ar._find_and_click = no_cancel
    checks.append(("the hand-back missed and CANCEL not there: Stuck (was: waiting for the owner)", outcome(wait_s=60),
                   "Stuck"))
    events.clear()
    ar._find_and_click = lambda get, test, what, log, **kw: events.append(what)
    checks.append(("the hand-back missed again and again: CANCEL tried RETURN_REDO_MAX times, then Stuck",
                   (outcome(wait_s=60), events.count("CANCEL")), ("Stuck", ar.RETURN_REDO_MAX)))
    ar._browser_says_returning = lambda: False
    ar._signin_page_open = lambda: True
    ar.LAUNCHER_STALL_S = 60
    ar.sign_in_with_google = verify
    # _launch on a new exit: waits for the owner, plays, records the exit
    ar.SIGNED_EXITS_FILE = os.path.join(tempfile.mkdtemp(), "signed_in_exits.json")
    events.clear()
    ar._launcher_shows_play = lambda: True
    ar.play = lambda log: events.append("play") or 77
    got = ar._launch("a@x", logs.append)
    checks.append(("_launch on a new exit: the owner's sign-in waited for, PLAY, the exit kept as signed in",
                   (got, list(events), ar.new_exit("a@x")), (77, ["open", "google", "play"], None)))
    # Google's own check on a known exit (linux-B, 2026-11-28: "Verify it's you" on 3 of 4 restarts): the owner
    # alerted and waited for, then PLAY, instead of OwnersTurn and the login's rounds
    events.clear()
    recorded.clear()
    plays = iter([False, False, True])
    ar._launcher_shows_play = lambda: next(plays)
    got = ar._launch("a@x", logs.append)
    checks.append(("_launch, Google's check on a known exit: alerted, waited for the owner, then PLAY",
                   (got, list(events), [k for k, _ in recorded]), (77, ["open", "google", "play"], ["google_verify"])))
    ar._signin_page_open = lambda: False
    try:
        ar._launch("a@x", logs.append)
        got = "returned"
    except ar.OwnersTurn as e:
        got = "OwnersTurn"
    checks.append(("... no sign-in page open (nothing for the owner to finish): OwnersTurn as before", got, "OwnersTurn"))
    ar._signin_page_open = lambda: True

    def down(account, log):
        raise ar.Maintenance("the game is under maintenance")

    ar.sign_in_with_google = down
    try:
        ar._launch("a@x", logs.append)
        got = "returned"
    except ar.Maintenance:
        got = "Maintenance"
    checks.append(("... maintenance: never waited for the owner, Maintenance as before", got, "Maintenance"))
    ar.sign_in_with_google = verify
finally:
    (ar.open_launcher, ar.sign_in_with_google, ar._launcher_shows_play, ar.time.sleep, alerts.record, ar.play,
     ar._browser_says_returning, ar._find_and_click, ar.RETURN_STUCK_S, ar.gio.find_window, ar.gio.activate,
     ar._signin_page_open, ar.LAUNCHER_STALL_S, ar._launcher_page) = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)

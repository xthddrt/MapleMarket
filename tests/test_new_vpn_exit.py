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

# wait_for_owner_signin: the launcher opened, Google's verification left to the owner, PLAY waited for
events, plays = [], iter([False, False, True])
recorded = []
saved = (ar.open_launcher, ar.sign_in_with_google, ar._launcher_shows_play, ar.time.sleep, alerts.record, ar.play,
         ar._browser_says_returning, ar._find_and_click, ar.RETURN_STUCK_S, ar.gio.find_window, ar.gio.activate)
ar.gio.find_window = lambda title: None
ar.gio.activate = lambda hwnd: None
ar._browser_says_returning = lambda: False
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
    ar.sign_in_with_google = verify
    # _launch on a new exit: waits for the owner, plays, records the exit
    ar.SIGNED_EXITS_FILE = os.path.join(tempfile.mkdtemp(), "signed_in_exits.json")
    events.clear()
    ar._launcher_shows_play = lambda: True
    ar.play = lambda log: events.append("play") or 77
    got = ar._launch("a@x", logs.append)
    checks.append(("_launch on a new exit: the owner's sign-in waited for, PLAY, the exit kept as signed in",
                   (got, list(events), ar.new_exit("a@x")), (77, ["open", "google", "play"], None)))
finally:
    (ar.open_launcher, ar.sign_in_with_google, ar._launcher_shows_play, ar.time.sleep, alerts.record, ar.play,
     ar._browser_says_returning, ar._find_and_click, ar.RETURN_STUCK_S, ar.gio.find_window, ar.gio.activate) = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)

"""Google's "Email or phone" page after the account choice (account_recover_mac.run): everything restarted (the display,
the sandbox, a new VPN exit) and the sign-in tried again, up to EMAIL_RESTARTS times, before it's the owner's (owner,
2026-11-29: "you completely restart the wayland and try again. not just the client. and i say you should try this 3
times before showing account input needed blue dot on the pc tab for me to manually intervene"); the PCs tab's "needs
sign-in" (central_server.pc_signin_wait, on the log lines run wrote) only after the last. Offline: the launcher, Google's
pages and the restarts faked.

    python tests/test_email_restarts.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402
import central_server as cs  # noqa: E402

ACCOUNT = "someone@gmail.com"
NAMES = ("_cfg", "close_game", "close_launcher", "open_launcher", "end_leftover_game", "vpn_dead", "_own_display",
         "restart_everything", "new_exit", "sign_in_with_google", "play", "note_signed_in", "_signin_page_open",
         "_await_owner", "close_signin_browser", "GUARD_FILE", "LINUX")
saved = {n: getattr(ar, n) for n in NAMES}
saved_gio = (ar.gio.find_window, ar.gio.input_permission_warning)
saved_alerts, saved_hwnd = sys.modules.get("alerts"), ar.sr.GAME_HWND
tmp = tempfile.mkdtemp()


def fix(emails, own_display=True, exit_is_new=False, emails_in_play=0):
    """run() with Google's email page shown on the first `emails` sign-ins (sign_in_with_google), or on the first
    `emails_in_play` PLAY waits (play). Returns (hwnd, full restarts, owner waits, log lines)."""
    lines, n = [], {"sign": 0, "play": 0, "restarts": 0, "owner": 0}

    def sign_in(account, log):
        n["sign"] += 1
        if n["sign"] <= emails:
            raise ar.EmailAsked(ar.EMAIL_ASKED)

    def play(log):
        n["play"] += 1
        if n["play"] <= emails_in_play:
            raise ar.EmailAsked(ar.EMAIL_ASKED)
        return "game window"

    def restart(log, new_exit=False):
        n["restarts"] += 1
        assert new_exit, "each retry on a new VPN exit"
        return True

    def owner(*a, **k):
        n["owner"] += 1   # (the owner signs in: _await_owner returns)

    ar._cfg = lambda: {"google_account": ACCOUNT}
    ar.close_game = ar.close_launcher = ar.open_launcher = ar.end_leftover_game = lambda log: None
    ar.close_signin_browser = ar.note_signed_in = lambda *a, **k: None
    ar.vpn_dead = lambda: False
    ar._own_display = lambda: own_display
    ar.restart_everything = restart
    ar.new_exit = lambda account, ip=None: "99.240.1.2" if exit_is_new else None
    ar.sign_in_with_google, ar.play = sign_in, play
    ar._signin_page_open = lambda: True
    ar._await_owner = owner
    ar.GUARD_FILE = os.path.join(tmp, "client_restart.json")
    ar.LINUX = True
    ar.gio.find_window = lambda title: None
    ar.gio.input_permission_warning = lambda: None
    hwnd = ar.run(lines.append, why="the VPN exit changed by itself", fresh=False)
    return hwnd, n["restarts"], n["owner"], lines


def flagged(lines):
    """The PCs tab's "needs sign-in" on these log lines (central_server.pc_signin_wait)."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE pc_log (id INTEGER PRIMARY KEY, machine TEXT, at TEXT, line TEXT)")
    db.executemany("INSERT INTO pc_log (machine, at, line) VALUES ('pc', '2026-11-30T05:00:00Z', ?)",
                   [(x,) for x in lines])
    return cs.pc_signin_wait(db, "pc", 0) is not None


checks = []
try:
    sys.modules["alerts"] = types.SimpleNamespace(record=lambda *a, **k: None)
    hwnd, restarts, owner, lines = fix(emails=1)
    checks.append(("email page once: one full restart, signed in by itself, the owner not asked",
                   (hwnd, restarts, owner), ("game window", 1, 0)))
    checks.append(("... the restart's line names it (restart 1 of 3)",
                   any("restart 1 of 3" in x for x in lines), True))
    checks.append(("... and the PCs tab doesn't show 'needs sign-in' for it", flagged(lines), False))

    hwnd, restarts, owner, lines = fix(emails=3)
    checks.append(("email page 3 times: 3 full restarts, the 4th sign-in through, the owner not asked",
                   (hwnd, restarts, owner), ("game window", 3, 0)))
    checks.append(("... the PCs tab never flags it", flagged(lines), False))

    hwnd, restarts, owner, lines = fix(emails=10)
    checks.append(("email page every time: 3 full restarts, then the owner's (alerted, waited for)",
                   (hwnd, restarts, owner), ("game window", 3, 1)))
    before = lines[:next(i for i, x in enumerate(lines) if "ALERT google_verify" in x)]
    checks.append(("... the PCs tab: not flagged during the 3 restarts, flagged at the hand-over",
                   (flagged(before), flagged(before + ["ALERT google_verify: Google asks ...: the owner enters it"]),
                    flagged(lines[:len(before) + 1])), (False, True, True)))

    hwnd, restarts, owner, lines = fix(emails=10, exit_is_new=True)
    checks.append(("on a new VPN exit each time (wait_for_owner_signin): 3 restarts, then the owner waited for",
                   (hwnd, restarts, owner, sum("; waiting for the owner" in x for x in lines)),
                   ("game window", 3, 1, 1)))

    hwnd, restarts, owner, lines = fix(emails=0, emails_in_play=2)
    checks.append(("the email page seen while PLAY is waited for: restarted the same way",
                   (hwnd, restarts, owner), ("game window", 2, 0)))

    hwnd, restarts, owner, lines = fix(emails=1, own_display=False)
    checks.append(("not on a display of its own (nothing to restart): the owner's at once, as before",
                   (hwnd, restarts, owner), ("game window", 0, 1)))

    hwnd, restarts, owner, lines = fix(emails=0)
    checks.append(("no email page: no restart, no owner", (hwnd, restarts, owner), ("game window", 0, 0)))
finally:
    for k, v in saved.items():
        setattr(ar, k, v)
    ar.gio.find_window, ar.gio.input_permission_warning = saved_gio
    ar.sr.GAME_HWND = saved_hwnd
    if saved_alerts is None:
        sys.modules.pop("alerts", None)
    else:
        sys.modules["alerts"] = saved_alerts

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

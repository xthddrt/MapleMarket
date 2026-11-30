"""The sign-in retried by restarting everything (account_recover_mac.run), on a display of its own:
- Google's "Email or phone" page after the account choice: everything restarted onto a new VPN exit and the sign-in
  tried again, up to EMAIL_RESTARTS (3, was 5) times, before it's the owner's (owner, 2026-11-29: "you completely restart the
  wayland and try again. not just the client. and i say you should try this 3 times before showing account input needed
  blue dot on the pc tab for me to manually intervene"; then "restarting wayland 5 times", "any verification you restart
  it"); the PCs tab's "needs sign-in" (central_server.pc_signin_wait, on the log lines run wrote) only after the last.
- Google's own check ("Verify it's you", a code) the same way.
- Google's page never handing back (the account clicked, the page not moving on: SigninStalled): everything restarted
  at once on the same exit, not the launcher opened again, up to STALL_RESTARTS times, then given up (owner, 2026-11-29:
  "yes lets do that full restart and instead of 3 tries lets make it 5 until you give up").
Offline: the launcher, Google's pages and the restarts faked.

    python tests/test_signin_restarts.py      ends with FAILURES: n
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
STALL = ar.SigninStalled("Google's sign-in page still open after 40 s, no hand-back to the launcher")
CHECK = "Google asks for more than the account choice: stopped, nothing typed"   # (sign_in_with_google's, a check)


def fix(emails=0, own_display=True, exit_is_new=False, plays=(), ask=ar.EMAIL_ASKED):
    """run() with Google's email page shown on the first `emails` sign-ins (sign_in_with_google), and the PLAY waits
    (play) going as `plays` says, in turn: "email" (Google's email page seen), "stall" (Google's page never handing
    back), then the game. Returns {hwnd, restarts (new_exit of each), launchers opened, owner waits, lines}."""
    lines, n = [], {"sign": 0, "play": 0, "owner": 0, "launcher": 0}
    restarts = []

    def sign_in(account, log):
        n["sign"] += 1
        if n["sign"] <= emails:
            raise (ar.CheckAsked if ask == CHECK else ar.EmailAsked)(ask)

    def play(log):
        n["play"] += 1
        what = plays[n["play"] - 1] if n["play"] <= len(plays) else "game"
        if what == "email":
            raise ar.EmailAsked(ar.EMAIL_ASKED)
        if what == "stall":
            raise STALL
        return "game window"

    def restart(log, new_exit=False):
        restarts.append(new_exit)
        return True

    def owner(*a, **k):
        n["owner"] += 1   # (the owner signs in: _await_owner returns)

    def launcher(log):
        n["launcher"] += 1

    ar._cfg = lambda: {"google_account": ACCOUNT}
    ar.close_game = ar.close_launcher = ar.end_leftover_game = lambda log: None
    ar.open_launcher = launcher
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
    return {"hwnd": hwnd, "restarts": restarts, "launchers": n["launcher"], "owner": n["owner"], "lines": lines}


def flagged(lines):
    """The PCs tab's "needs sign-in" on these log lines (central_server.pc_signin_wait)."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE pc_log (id INTEGER PRIMARY KEY, machine TEXT, at TEXT, line TEXT)")
    db.executemany("INSERT INTO pc_log (machine, at, line) VALUES ('pc', '2026-11-30T05:00:00Z', ?)",
                   [(x,) for x in lines])
    return cs.pc_signin_wait(db, "pc", 0) is not None


def pick(r, *keys):
    return tuple(len(r[k]) if k == "restarts" else r[k] for k in keys)


checks = []
try:
    sys.modules["alerts"] = types.SimpleNamespace(record=lambda *a, **k: None)

    # -- Google's "Email or phone" page
    r = fix(emails=1)
    checks.append(("email page once: one full restart onto a new exit, signed in by itself, the owner not asked",
                   (r["hwnd"], r["restarts"], r["owner"]), ("game window", [True], 0)))
    checks.append(("... the restart's line names it (restart 1 of 3)",
                   any("restart 1 of 3" in x for x in r["lines"]), True))
    checks.append(("... and the PCs tab doesn't show 'needs sign-in' for it", flagged(r["lines"]), False))

    r = fix(emails=3)
    checks.append(("email page 3 times: 3 full restarts, the 4th sign-in through, the owner not asked",
                   pick(r, "hwnd", "restarts", "owner"), ("game window", 3, 0)))
    checks.append(("... the PCs tab never flags it", flagged(r["lines"]), False))

    r = fix(emails=10)
    checks.append(("email page every time: 3 full restarts, then the owner's (alerted, waited for)",
                   pick(r, "hwnd", "restarts", "owner"), ("game window", 3, 1)))
    before = r["lines"][:next(i for i, x in enumerate(r["lines"]) if "ALERT google_verify" in x)]
    checks.append(("... the PCs tab: not flagged during the 3 restarts, flagged at the hand-over",
                   (flagged(before), flagged(r["lines"][:len(before) + 1])), (False, True)))

    r = fix(emails=10, exit_is_new=True)
    checks.append(("on a new VPN exit each time (wait_for_owner_signin): 3 restarts, then the owner waited for",
                   pick(r, "hwnd", "restarts", "owner") + (sum("; waiting for the owner" in x for x in r["lines"]),),
                   ("game window", 3, 1, 1)))

    # -- Google's own check ("Verify it's you", two factor, a phone): ONE full restart, then the owner's at that step
    #    (owner, 2026-11-30: "for those just do at most 1 restart and if still same outcome, immediately stop at that
    #    step blue pc manual intervention request")
    r = fix(emails=1, ask=CHECK)
    checks.append(("a check once: 1 full restart onto a new exit, the 2nd sign-in through, the owner not asked",
                   pick(r, "hwnd", "owner") + (r["restarts"],), ("game window", 0, [True])))
    checks.append(("... its line says a check (restart 1 of 1), and the PCs tab doesn't flag it",
                   (any("Google asked for a check of its own" in x and "restart 1 of 1" in x for x in r["lines"]),
                    flagged(r["lines"])), (True, False)))
    r = fix(emails=2, ask=CHECK)
    before = r["lines"][:next(i for i, x in enumerate(r["lines"]) if "ALERT google_verify" in x)]
    checks.append(("a check twice: 1 restart, then the owner's at once (alerted), flagged at the hand-over, not before",
                   pick(r, "hwnd", "owner") + (r["restarts"], flagged(before), flagged(r["lines"][:len(before) + 1])),
                   ("game window", 1, [True], False, True)))
    r = fix(emails=1, ask=CHECK, exit_is_new=True)
    checks.append(("a check, then the email page on the new exit: each kind its own restarts (1 + up to 3)",
                   pick(r, "hwnd") + (r["restarts"],), ("game window", [True])))
    # (the check already up when the account is to be clicked: _find_and_click's stop word, the same kind)
    saved_fc = {n: getattr(ar, n) for n in ("_front", "_grab", "_words", "_shot")}
    ar._front, ar._shot = (lambda *a: None), (lambda *a: None)
    ar._grab = lambda wins: (None, 0, 0)
    ar._words = lambda img: [("Verify", 0, 0), ("it's", 0, 0), ("you", 0, 0), ("verification", 0, 0), ("code", 0, 0)]
    try:
        ar._find_and_click(lambda: [{"title": "Sign in"}], lambda w: False, "the account x", print,
                           stop_words=ar.STOP_WORDS, timeout=1)
        got = None
    except ar.OwnersTurn as e:
        got = type(e).__name__
    for k, v in saved_fc.items():
        setattr(ar, k, v)
    checks.append(("a check already up at the account's choice: CheckAsked (one restart), not the owner's at once",
                   got, "CheckAsked"))

    # (the page showing only while the owner is waited for, after sign_in_with_google's 20 s look: home-1-B :5 23:43)
    names = ("_google_words", "_launcher_shows_play", "_browser_says_returning", "_signin_page_open", "LINUX")
    saved_aw = {k: getattr(ar, k) for k in names}
    saved_sleep, looks = ar.time.sleep, []
    ar.gio.find_window = lambda title: None
    ar._launcher_shows_play = ar._browser_says_returning = lambda *a: False
    ar._signin_page_open, ar.LINUX, ar.time.sleep = (lambda: True), True, (lambda s: None)
    got, check_flag = [], None
    saved_od0 = ar._own_display
    ar._own_display = lambda: True
    for email_left, check_left, page in ((2, 1, "sign in email or phone forgot email?"), (2, 1, "verify it's you get code"),
                                         (2, 0, "verify it's you get code"), (0, 0, "email or phone")):
        ar._state["email_restarts_left"], ar._state["check_restarts_left"] = email_left, check_left
        ar._google_words = lambda page=page: looks.append(page) or page
        waited = []
        try:
            saved["_await_owner"](ACCOUNT, waited.append, "msg", "new_vpn_exit", "on the new exit", "why", 0.2, 3600)
            got.append(None)
        except ar.OwnersTurn as e:
            got.append(type(e).__name__ + ("" if type(e) is not ar.OwnersTurn else ""))
        if (email_left, check_left) == (2, 0):
            check_flag = (flagged(waited), sum("waiting for the owner" in x for x in waited))
    ar._own_display = saved_od0
    checks.append(("the owner's wait, the check's restart used (email restarts left): flagged once, the owner waited for",
                   check_flag, (True, 1)))
    # (the account's click lost: "Choose an account" stays; clicked again once, then a restart onto a new exit)
    clicks, saved_fc2 = [], (ar._find_and_click, ar.CHOOSER_RECLICK_S, ar.GOOGLE_STALL_S)
    ar._find_and_click = lambda *a, **k: clicks.append(a[2])
    ar.CHOOSER_RECLICK_S, ar.GOOGLE_STALL_S = 0, 0.05
    ar._state["email_restarts_left"] = 2
    ar._google_words = lambda: "sign in with google choose an account bob someone@gmail.com use another account"
    try:
        saved["_await_owner"](ACCOUNT, print, "msg", "new_vpn_exit", "on the new exit", "why", 5, 3600)
        chooser = None
    except ar.OwnersTurn as e:
        chooser = (type(e).__name__, str(e)[:40])
    ar._find_and_click, ar.CHOOSER_RECLICK_S, ar.GOOGLE_STALL_S = saved_fc2
    checks.append(("'Choose an account' still up in the owner's wait: the account clicked again once, then EmailAsked",
                   (len(clicks), chooser), (1, ("EmailAsked", "Google's account choice didn't go throug"))))
    # (no full restart left: the wait says it's the owner's, and the PCs tab shows "needs sign-in")
    saved_od = ar._own_display
    ar._own_display = lambda: True
    for left in (0, 2):
        ar._state["email_restarts_left"] = left
        ar._google_words = lambda: "sign in with google choose an account"
        waited = []
        try:
            saved["_await_owner"](ACCOUNT, waited.append, "msg", "new_vpn_exit", "on the new exit", "why", 0.05, 3600)
        except ar.OwnersTurn:
            pass
        checks.append((f"the owner's wait with {left} full restarts left: the PCs tab's 'needs sign-in'",
                       flagged(waited), left == 0))
    ar._own_display = saved_od
    ar.time.sleep = saved_sleep
    for k, v in saved_aw.items():
        setattr(ar, k, v)
    checks.append(("the owner's wait: the email page EmailAsked, a check CheckAsked while their restarts are left; "
                   "a check with none: the owner's (no sign-in in the wait); no email restart left: Google's page not read",
                   (got, looks.count("email or phone")), (["EmailAsked", "CheckAsked", "OwnersTurn", "OwnersTurn"], 0)))

    r = fix(emails=10, ask=CHECK)
    before = r["lines"][:next(i for i, x in enumerate(r["lines"]) if "ALERT google_verify" in x)]
    checks.append(("a check every time: 1 restart, then the owner's, flagged only at the hand-over",
                   pick(r, "hwnd", "restarts", "owner") + (flagged(before), flagged(r["lines"][:len(before) + 1])),
                   ("game window", 1, 1, False, True)))

    r = fix(plays=["email", "email"])
    checks.append(("the email page seen while PLAY is waited for: restarted the same way",
                   pick(r, "hwnd", "restarts", "owner"), ("game window", 2, 0)))

    r = fix(emails=1, own_display=False)
    checks.append(("not on a display of its own (nothing to restart): the owner's at once, as before",
                   pick(r, "hwnd", "restarts", "owner"), ("game window", 0, 1)))

    r = fix()
    checks.append(("no email page, no stall: no restart, no owner, the launcher opened once",
                   pick(r, "hwnd", "restarts", "owner", "launchers"), ("game window", 0, 0, 1)))

    # -- Google's page never handing back (SigninStalled)
    r = fix(plays=["stall"])
    checks.append(("a stalled sign-in: everything restarted at once on the same exit, not the launcher again; through",
                   (r["hwnd"], r["restarts"], r["launchers"]), ("game window", [False], 2)))
    checks.append(("... its line names it (restart 1 of 5), and the PCs tab doesn't flag it",
                   (any("restart 1 of 5" in x for x in r["lines"]), flagged(r["lines"])), (True, False)))

    r = fix(plays=["stall"] * 5)
    checks.append(("stalled 5 times: 5 full restarts, the 6th through",
                   pick(r, "hwnd", "restarts", "launchers"), ("game window", 5, 6)))

    r = fix(plays=["stall"] * 6)
    checks.append(("stalled 6 times: 5 full restarts, then given up (alerted), no 6th restart and no launcher tries",
                   pick(r, "hwnd", "restarts", "launchers") + (any("5 full restarts: given up" in x for x in r["lines"]),),
                   (None, 5, 6, True)))

    r = fix(plays=["stall", "email", "stall"])
    checks.append(("stall, email page, stall: each answered by its own kind of restart (same exit, new exit, same)",
                   (r["hwnd"], r["restarts"]), ("game window", [False, True, False])))

    r = fix(plays=["stall"], own_display=False)
    checks.append(("not on a display of its own: a stall is the launcher's try again, as before (no restart)",
                   pick(r, "hwnd", "restarts", "launchers"), ("game window", 0, 2)))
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

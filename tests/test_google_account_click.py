"""Google's "Choose an account" (account_recover_mac.sign_in_with_google): the account clicked only once it has stayed
at one place STEADY_S, and Google's "Email or phone" page after the click (the click in the "Use another account" row)
answered with Back and the account again, once (owner, 2026-12-03, :6: "click use anotehr account instaed of the email
to use and it lead you to enter new email ... i pressed back and pressed the account and it got you signed in"). The
page as it was on :6 at 12:55:16 while loading (the account 32 px lower) and once loaded. Offline: windows, OCR, clicks,
keys and the clock faked.

    python tests/test_google_account_click.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

ACCT = "someone.test@gmail.com"
LOADING = [("Choose an account", 297, 470), ("XP J", 605, 423), (ACCT, 677, 445), ("Use another account", 667, 494)]
LOADED = [("Choose an account", 297, 438), ("XP J", 605, 392), (ACCT, 677, 413), ("Use another account", 662, 463)]
EMAIL = [("Sign in", 300, 300), ("Email or phone", 500, 400), ("Forgot email?", 500, 450)]
RETURNING = [("Returning to the Launcher.", 545, 437)]
WIN = {"id": 2, "x": 0, "y": 0, "w": 1050, "h": 880, "owner": "Google-chrome", "title": "Sign in - Google Accounts"}


class Clock:
    t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


def run(pages, after_click):
    """sign_in_with_google with the launcher past "Continue with Google" and Google's page going through `pages` (one
    per look, the last kept), then after each account click the page after_click(n) gives (n: the click's number).
    Returns (clicks, keys, outcome)."""
    clicks, keys, state = [], [], {"i": 0, "page": None}

    def words(img):
        if state["page"] is None:
            state["i"] += 1
            return pages[min(state["i"] - 1, len(pages) - 1)]
        return state["page"]

    def click(x, y):
        clicks.append((x, y))
        state["page"] = after_click(len(clicks))

    def key_down(k):
        keys.append(k)
        if k == "left":   # (Back: "Choose an account" again, loaded)
            state["page"] = LOADED

    real_find = saved["_find_and_click"]
    ar.time, ar._words, ar._click, ar.gio.key_down, ar.gio.key_up = Clock(), words, click, key_down, lambda k: None
    ar._grab, ar._front, ar._shot = (lambda ws: (None, 0, 0)), (lambda w: None), (lambda *a: None)
    ar._launcher_windows, ar._launcher_shows_play, ar._account_profile_in_front = (lambda: []), (lambda: False), (lambda *a: None)
    ar._chrome_signin = lambda: [WIN] if state["page"] in (None, LOADED, LOADING) else []
    ar._signin_page = lambda: [WIN]
    ar._find_and_click = lambda get_wins, test, what, log, **k: True if what == "Continue with Google" else \
        real_find(get_wins, test, what, log, **k)
    try:
        ar.sign_in_with_google(ACCT, lambda m: None)
        return clicks, keys, "signed in"
    except ar.EmailAsked:
        return clicks, keys, "EmailAsked"


NAMES = ("time", "_words", "_click", "_grab", "_front", "_shot", "_chrome_signin", "_signin_page", "_launcher_windows",
         "_launcher_shows_play", "_account_profile_in_front", "_find_and_click", "LAUNCHER_WAIT_S")
saved = {n: getattr(ar, n) for n in NAMES}
saved_keys = (ar.gio.key_down, ar.gio.key_up)
checks = []
try:
    ar.LAUNCHER_WAIT_S = 0   # (the launcher's own page: not looked at here)
    clicks, keys, out = run([LOADING, LOADING, LOADED], lambda n: RETURNING)
    checks.append(("read while loading, then loaded: one click, where it is once loaded", (clicks, keys, out),
                   ([(677, 413)], [], "signed in")))
    clicks, keys, out = run([LOADED], lambda n: EMAIL if n == 1 else RETURNING)
    checks.append(("Email or phone after the click: Back (alt+left), the account again, signed in",
                   (len(clicks), keys, out), (2, ["alt", "left"], "signed in")))
    clicks, keys, out = run([LOADED], lambda n: EMAIL)
    checks.append(("Email or phone after both clicks: the owner's (EmailAsked), one Back only", (len(clicks), keys, out),
                   (2, ["alt", "left"], "EmailAsked")))
finally:
    for k, v in saved.items():
        setattr(ar, k, v)
    ar.gio.key_down, ar.gio.key_up = saved_keys

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

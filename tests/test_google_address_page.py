"""Google's sign-in after the account choice (account_recover_mac.sign_in_with_google, play): asked for the address
again, the owner's (owner, 2026-11-29: "when it asks for email that is when you prompt me to enter it"), nothing typed;
Google's "Sign in to continue to Nexon account" title not taken for the hand-back; while PLAY is waited for, Google's
page looked at in front: the address asked, the owner's; open GOOGLE_STALL_S asking nothing, started again. Offline: the
pages faked.

    python tests/test_google_address_page.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

ACCOUNT = "someone@gmail.com"
saved = {n: getattr(ar, n) for n in ("_launcher_windows", "_windows", "_chrome_signin", "_find_and_click", "_grab",
                                     "_words", "_shot", "_front", "_nudge_if_blank", "_launcher_shows_play",
                                     "_google_words", "GOOGLE_STALL_S")}
saved["sleep"], saved["LINUX"] = ar.time.sleep, ar.LINUX
saved_keys = (ar.gio.key_down, ar.gio.key_up)


def run(pages):
    """pages: the words Google's page shows at each look after the account choice. Returns (clicks, outcome)."""
    clicks, it = [], iter(pages)
    ar.LINUX = False
    ar._launcher_windows = lambda: [{"title": "Nexon Launcher"}]
    ar._front = ar._shot = ar._nudge_if_blank = lambda *a, **k: None
    ar._grab = lambda wins: (None, 0, 0)
    ar._launcher_shows_play = lambda: False
    ar.time.sleep = lambda s: None
    ar._chrome_signin = lambda: [{"title": "Sign in - Google Accounts - Google Chrome"}]
    ar._windows = lambda owner, title=lambda t: True, **k: [{"title": "Sign in to continue to Nexon account - Google Chrome"}]
    words = {"n": 0}

    def look(img):
        words["n"] += 1
        if words["n"] == 1:
            return [("Continue with Google", 0, 0)]   # (the launcher's page)
        try:
            return [(w, 0, 0) for w in next(it).split()]
        except StopIteration:
            ar._windows = lambda *a, **k: []   # (the browser gone: the loop ends)
            return []
    ar._words = look
    ar._find_and_click = lambda get, test, what, log, **k: clicks.append(what)
    ar.gio.key_down = lambda k: clicks.append(f"key {k}")   # (Back: never a real key from a test)
    ar.gio.key_up = lambda k: None
    try:
        ar.sign_in_with_google(ACCOUNT, lambda m: None)
        return clicks, "returned"
    except ar.OwnersTurn:
        return clicks, "owner's turn"


checks = []
try:
    # (asked for the address after the account's click: Back and the account again first, once; owner, 2026-12-03:
    #  "i pressed back and pressed the account and it got you signed in")
    got = run(["Sign in Email or phone Forgot email? Next", "Sign in Email or phone Forgot email? Next"])
    checks.append(("asked for the address again, after Back and the account again too: the owner's (alerted and "
                   "waited for by _launch), nothing typed", got,
                   (["Continue with Google", f"the account {ACCOUNT}", "key alt", "key left", f"the account {ACCOUNT}"],
                    "owner's turn")))
    got = run(["Sign in Email or phone Forgot email? Next", "Returning to the Launcher."])
    checks.append(("asked for the address once: Back, the account again, handed back", got,
                   (["Continue with Google", f"the account {ACCOUNT}", "key alt", "key left", f"the account {ACCOUNT}"],
                    "returned")))
    got = run(["Sign in to continue to Nexon account Email or phone Next"] * 2)
    checks.append(("... Google's page whose title names Nexon is not the hand-back: still the owner's", got[1],
                   "owner's turn"))
    got = run(["Welcome Enter your password Next"])
    checks.append(("a password asked: the owner's", got[1], "owner's turn"))
    got = run(["Returning to the Launcher."])
    checks.append(("Nexon's 'Returning to the Launcher': done, nothing more clicked", got,
                   (["Continue with Google", f"the account {ACCOUNT}"], "returned")))

    # play(): Google's page still open while PLAY is waited for (the launcher raised over it hid it, :5 2026-11-29)
    def play_with(page_words, stall_s=40):
        ar.LINUX = True
        ar.GOOGLE_STALL_S = stall_s
        ar.gio.find_window = lambda title: None
        ar._launcher_windows = lambda: [{"title": "Nexon Global Launcher"}]
        ar._google_words = lambda: page_words
        ar._words = lambda img: []   # (the launcher's page: no PLAY)
        ar.LAUNCHER_WAIT_S = 0.5
        try:
            ar.play(lambda m: None)
            return "returned"
        except ar.OwnersTurn as e:
            return f"owner's turn: {e}"
        except ar.Stuck as e:
            return "Stuck: started again" if "still open" in str(e) else f"Stuck: {e}"

    real_find, real_wait = ar.gio.find_window, ar.LAUNCHER_WAIT_S
    try:
        checks.append(("play: Google's page asks for the address: the owner's, at once (not 180 s of no PLAY)",
                       play_with("sign in email or phone forgot email? next"), f"owner's turn: {ar.EMAIL_ASKED}"))
        checks.append(("play: Google's page asks nothing of the owner and stays: started again after GOOGLE_STALL_S",
                       play_with("sign in to continue to nexon account choose an account", stall_s=0),
                       "Stuck: started again"))
        checks.append(("play: the browser handing back ('Returning'): no early stop, the PLAY wait as before",
                       play_with("returning to the launcher"),
                       "Stuck: the launcher's PLAY button didn't show (its page didn't load)"))
    finally:
        ar.gio.find_window, ar.LAUNCHER_WAIT_S = real_find, real_wait
finally:
    ar.gio.key_down, ar.gio.key_up = saved_keys
    for n, v in saved.items():
        if n == "sleep":
            ar.time.sleep = v
        else:
            setattr(ar, n, v)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

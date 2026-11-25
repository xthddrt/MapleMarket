"""Google's sign-in after the account choice (account_recover_mac.sign_in_with_google; owner, 2026-11-23 on :7): asked
for the address again, the address from Chrome's suggestion and Next; the password after it left to the owner; Google's
"Sign in to continue to Nexon account" title not taken for the hand-back. Offline: the pages faked.

    python tests/test_google_address_page.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

ACCOUNT = "someone@gmail.com"
saved = {n: getattr(ar, n) for n in ("_launcher_windows", "_windows", "_chrome_signin", "_find_and_click", "_grab",
                                     "_words", "_shot", "_front", "_nudge_if_blank", "_launcher_shows_play")}
saved["sleep"], saved["LINUX"] = ar.time.sleep, ar.LINUX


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
    try:
        ar.sign_in_with_google(ACCOUNT, lambda m: None)
        return clicks, "returned"
    except ar.OwnersTurn:
        return clicks, "owner's turn"


checks = []
try:
    got = run(["Sign in Email or phone Forgot email? Next", "Welcome Enter your password Next"])
    checks.append(("asked for the address: the field, the suggested address, Next; then the password: the owner's",
                   got, (["Continue with Google", f"the account {ACCOUNT}", "the address field",
                          f"the suggested address {ACCOUNT}", "Next"], "owner's turn")))
    got = run(["Sign in to continue to Nexon account Email or phone Next"])
    checks.append(("... Google's page whose title names Nexon is not the hand-back: the address given",
                   got[0][-1], "Next"))
    got = run(["Returning to the Launcher."])
    checks.append(("Nexon's 'Returning to the Launcher': done, nothing more clicked", got,
                   (["Continue with Google", f"the account {ACCOUNT}"], "returned")))
finally:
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

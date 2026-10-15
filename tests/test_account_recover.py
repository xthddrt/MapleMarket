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
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

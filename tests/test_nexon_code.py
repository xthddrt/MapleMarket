"""Nexon's emailed sign-in code ("Verify Your Account") in the launcher (account_recover_mac._code_page; owner, 2026-12-24:
"add a section which is blue on PC tab when I get that verification code for sign in sent to Gmail as a different popup
and when you see that say 3 times in a row you just stop and show that"): read off the launcher's words, counted in a row
across the runner's restarts (logs/nexon_code.json); the 1st and 2nd go on with the usual fix (Stuck), the 3rd stops
every retry and waits for the owner with ALERT nexon_code; PLAY starts the count again. Offline: the words as OCR read
work-1 :7's launcher (2026-12-24 02:54), the files in a temp folder, the waits faked.

    python tests/test_nexon_code.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402
import alerts  # noqa: E402

checks = []
words = lambda t: [(w, 0, 0) for w in t.split()]  # noqa: E731
CODE = ("NEXON NEXON Verify Your Account A verification code has been sent to your email address. When received please "
        "enter it below,it will only be valid for the next 30 minutes. assg**@gmail.com Resend Remember this device. Use "
        "this option for your personal devices. 000 0 0 VERIFY or Cancel")
WAITING = "NEXON Please log in on your browser. You will be headed to your browser to complete login. CANCEL"
GAMES = "NEXON GAMES BUY NX SUPPORT MapleStory Subscribe OFFICIAL WEBSITE"
checks.append(("the code page read as one; the browser page and the games page not",
               [ar._code_words(words(t)) for t in (CODE, WAITING, GAMES)], [True, False, False]))

tmp = tempfile.mkdtemp()
ar._code_file = lambda: os.path.join(tmp, "nexon_code.json")
ar._account = lambda: "k@gmail.com"
recorded, lines = [], []
alerts.record = lambda kind, msg: recorded.append(kind)
log = lines.append


def once():
    try:
        ar._code_page(log)
        return "waited"
    except ar.Stuck:
        return "stuck"


looks = iter([])
ar.time = type("T", (), {"time": staticmethod(lambda: 0.0), "sleep": staticmethod(lambda s: None),
                         "strftime": staticmethod(lambda f: "2026-12-24 03:00:00")})
ar.gio = type("G", (), {"find_window": staticmethod(lambda t: None)})
ar._launcher_shows_play = lambda: False
ar._launcher_windows = lambda: [{"id": 1}]
ar._grab = lambda wins: (None, 0, 0)
ar._words = lambda img: words(next(looks))
looks = iter([CODE, CODE, GAMES])   # (the 3rd's wait: the page twice more, then the games page: the code entered)
got = [once(), once()]
checks.append(("the 1st and 2nd in a row: the usual fix goes on (Stuck), no alert yet", (got, list(recorded)), (["stuck", "stuck"], [])))
got = once()
checks.append(("the 3rd in a row: nothing pressed, waited until the page goes, ALERT nexon_code said with 'waiting for the owner'",
               (got, list(recorded), any(ln.startswith("ALERT nexon_code") and "3 times in a row" in ln
                                   and "waiting for the owner" in ln for ln in lines)), ("waited", ["nexon_code"], True)))
looks = iter([GAMES])
got = once()
checks.append(("a 4th before any PLAY: waited for again at once (the count kept across restarts)", (got, recorded[-1]),
               ("waited", "nexon_code")))
ar.code_reset()
checks.append(("PLAY pressed: the count starts again (the next one is the 1st again: Stuck)", once(), "stuck"))
ar._account = lambda: "other@gmail.com"
checks.append(("another account on the display: its own count", (ar._code_count("other@gmail.com"), once()), (0, "stuck")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)

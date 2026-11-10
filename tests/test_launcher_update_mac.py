"""account_recover_mac.play after PLAY (as tests/test_launcher_update.py for Windows; owner, 2026-10-15, after the
maintenance: PLAY downloaded the patch first, then a second PLAY started the game): the download waited for, PLAY
clicked again once it's back, then the game window taken; "under maintenance" ends the start at once (Maintenance); no
second PLAY within PLAY_AGAIN_S when no update was seen. Offline: the launcher's words, windows, clicks and clock stubbed.

    python tests/test_launcher_update_mac.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as a  # noqa: E402
import maintenance  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


clock = [1000.0]
a.time.time = lambda: clock[0]
a.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
a._launcher_windows = lambda: [{"id": 1, "x": 0, "y": 0, "w": 1024, "h": 720, "title": "Nexon Global Launcher"}]
a._front = lambda w: None
a._grab = lambda wins: ("img", 0, 0)
a._shot = lambda img, what: None
maintenance.close = lambda log=print: False
a.gio.activate = lambda h: True


def run(screens, game_after_clicks):
    """screens: the launcher's words at each look (the last one repeats); the game window shows once PLAY was clicked
    game_after_clicks times. Returns (result or exception name, clicks, log)."""
    seq, clicks, lines = list(screens), [], []
    a._words = lambda img: [(w, 100, 200) for w in (seq.pop(0) if len(seq) > 1 else seq[0])]
    a._click = lambda x, y: clicks.append((x, y))
    a.gio.find_window = lambda title: 77 if len(clicks) >= game_after_clicks else None
    try:
        got = a.play(lines.append)
    except a.Maintenance:
        got = "Maintenance"
    except a.Stuck:
        got = "Stuck"
    return got, len(clicks), lines


got, n, lines = run([["PLAY"], ["12%"], ["61%"], ["Downloaded"], ["PLAY"]], game_after_clicks=2)
check("patch: the game window after the second PLAY", got, 77)
check("patch: PLAY clicked twice", n, 2)
check("patch: the progress logged", any("61%" in l for l in lines), True)
got, n, _ = run([["PLAY"], ["Under", "maintenance"]], game_after_clicks=9)
check("maintenance: ends the start at once", got, "Maintenance")
got, n, _ = run([["PLAY"]], game_after_clicks=2)
check("no update seen: PLAY again only after PLAY_AGAIN_S", (got, n), (77, 2))
got, n, _ = run([["PLAY"]], game_after_clicks=1)
check("the game starts after the first PLAY: one click", (got, n), (77, 1))

if a.LINUX:   # (2026-11-09: the launcher gone after Google's "Returning to the Launcher": opened again at once, once)
    shown, opened = {"n": 0}, []
    win = {"id": 1, "x": 0, "y": 0, "w": 1024, "h": 720, "title": "Nexon Global Launcher"}
    saved = a._launcher_windows, a._launcher_running, a.open_launcher
    a._launcher_windows = lambda: [win] if opened else []
    a._launcher_running = lambda: []
    a.open_launcher = lambda log: opened.append(1)
    got, n, lines = run([["PLAY"]], game_after_clicks=1)
    check("launcher gone after the sign-in: opened again once, then PLAY", (got, n, len(opened)), (77, 1, 1))
    check("...and said so", any("opening it again" in l for l in lines), True)
    a._launcher_windows, a._launcher_running, a.open_launcher = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

"""The login never gives up (owner, 2026-10-15, the 9 AM maintenance): after TRIES_BEFORE_WAIT failed tries in a row,
WAIT_AFTER_TRIES_S, then again; the client restart only on the first try of each round. Offline: the tries, the window
and the sleeps stubbed."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


import money_swap  # noqa: E402
money_swap._alert = lambda *a, **k: None   # (a test: no alert to the server)
saved = (login._login_try, login.time.sleep, sr.grab, sr.find_game_window)
sleeps, tries = [], []
login.time.sleep = lambda s: sleeps.append(s)
sr.grab = lambda hwnd: "frame"
sr.find_game_window = lambda: 1
outcomes = iter([False] * 7 + [True])
login._login_try = lambda hwnd, log=print, may_restart=True: tries.append(may_restart) or next(outcomes)
got = login.ensure_in_game(1, log=lambda *a: None)
check("7 failed tries, the 8th in: True", got, True)
check("waits: 30 s between tries, 30 min after the 5th, then 30 s again",
      list(sleeps), [30, 30, 30, 30, 1800, 30, 30])
check("the client restart allowed on the 1st try of each round only (tries 1 and 6)",
      list(tries), [True, False, False, False, False, True, False, False])

sleeps.clear()
tries.clear()
login._login_try = lambda hwnd, log=print, may_restart=True: True
check("in the game at once: no wait", (login.ensure_in_game(1, log=lambda *a: None), list(sleeps)), (True, []))


def gone(hwnd):
    raise OSError("no window")


sleeps.clear()
calls = []
sr.grab = gone
sr.find_game_window = lambda: None
outcomes2 = iter([True])
login._login_try = lambda hwnd, log=print, may_restart=True: calls.append(hwnd) or next(outcomes2)
state = {"n": 0}


def appears():
    state["n"] += 1
    return 7 if state["n"] >= 2 else None


sr.find_game_window = appears
sr.grab = lambda hwnd: None if hwnd is None else "frame"
check("no game window at first: tried again until one is found", login.ensure_in_game(None, log=lambda *a: None), True)
check("...then logged in on the new window", list(calls), [7])

login._login_try, login.time.sleep, sr.grab, sr.find_game_window = saved
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

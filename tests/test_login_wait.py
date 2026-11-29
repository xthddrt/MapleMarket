"""The login never gives up (owner, 2026-10-15, the 9 AM maintenance): after TRIES_BEFORE_WAIT failed tries in a row,
WAIT_AFTER_TRIES_S if the round saw maintenance, WAIT_NO_MAINTENANCE_S if not (owner, 2026-11-28), then again; the client restart only on the first try of each round. Offline: the tries, the window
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
saved = (login._login_try, login.time.sleep, sr.grab, sr.find_game_window, login.restart_client)
import maintenance  # noqa: E402
maintenance.close = lambda log=print: False   # (never the real popup here: it may be up while the tests run)
restarts = []
login.restart_client = lambda why, log=print, pause_s=0: restarts.append(why) and None   # (never the real one here)
sleeps, tries = [], []
login.time.sleep = lambda s: sleeps.append(s)
sr.grab = lambda hwnd: "frame"
sr.find_game_window = lambda: 1
outcomes = iter([False] * 7 + [True])
login._login_try = lambda hwnd, log=print, may_restart=True: tries.append(may_restart) or next(outcomes)
got = login.ensure_in_game(1, log=lambda *a: None)
check("7 failed tries, the 8th in: True", got, True)
check("no maintenance seen: 30 s between tries, 5 min after the 5th (not 30), then 30 s again",
      list(sleeps), [30, 30, 30, 30, 300, 30, 30])
check("the client restart allowed on the 1st try of each round only (tries 1 and 6)",
      list(tries), [True, False, False, False, False, True, False, False])

# the game's maintenance popup in the first round only: 30 min after it; the next round saw none: 5 min
sleeps.clear()
tries.clear()
popups = iter([True] + [False] * 20)
maintenance.close = lambda log=print: (maintenance.seen() or True) if next(popups) else False
outcomes = iter([False] * 10 + [True])
login._login_try = lambda hwnd, log=print, may_restart=True: tries.append(may_restart) or next(outcomes)
login.ensure_in_game(1, log=lambda *a: None)
check("maintenance seen in round 1: 30 min after it; round 2 saw none: 5 min",
      [s for s in sleeps if s > 30], [1800, 300])
maintenance.close = lambda log=print: False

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

check("...the game started through the launcher on that first try (the window missing)", len(restarts), 1)

# No game at all and the launcher can't start it (a maintenance): a restart on the 1st try of each round, 30 min
# between rounds, a window search that raises never ends it; in once the game is back
sleeps.clear()
restarts.clear()
calls.clear()
state["n"] = 0


def missing():
    state["n"] += 1
    if state["n"] < 12:
        raise RuntimeError("No window titled 'MapleStory' found")
    return 9


sr.find_game_window = missing
login._login_try = lambda hwnd, log=print, may_restart=True: calls.append(hwnd) or True
login.restart_client = lambda why, log=print, pause_s=0: maintenance.seen() or restarts.append(why) and None   # (the
# launcher says "under maintenance": account_recover_mac.play notes it)
check("maintenance: in the game once a window is back", login.ensure_in_game(None, log=lambda *a: None), True)
check("maintenance: the launcher tried on the 1st try of rounds 1 and 2 (back before round 3 needs it)", len(restarts), 2)
check("maintenance: 30 min after each round of 5", sleeps.count(1800), 2)

# No game, and the launcher starts it: logged in on the new window, then GameRestarted (the runner's next turn)
restarts.clear()
sr.find_game_window = lambda: None
login.restart_client = lambda why, log=print, pause_s=0: restarts.append(why) or 11
login._login_try = lambda hwnd, log=print, may_restart=True: calls.append(("new", hwnd, may_restart)) or True
try:
    login.ensure_in_game(None, log=lambda *a: None)
    check("game started by the launcher: GameRestarted", False, True)
except login.GameRestarted:
    check("game started by the launcher: GameRestarted", True, True)
check("...logged in on the new window, no second restart", calls[-1], ("new", 11, False))

login._login_try, login.time.sleep, sr.grab, sr.find_game_window, login.restart_client = saved
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

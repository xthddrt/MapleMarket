"""The login never gives up (owner, 2026-10-15, the 9 AM maintenance): after TRIES_BEFORE_WAIT failed tries in a row,
until the next :10 or :40 if the round saw maintenance (owner, 2026-12-17), WAIT_NO_MAINTENANCE_S if not (owner, 2026-11-28), then again; the client restart only on the first try of each round. Offline: the tries, the window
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
real_close = maintenance.close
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

# the next try in a maintenance (owner, 2026-12-17: "at the :10 and :40 time ... 7:40 next, then 8:10 next")
at_ = lambda h, m, s=0: login.time.mktime((2026, 12, 17, h, m, s, 0, 0, -1))  # noqa: E731
check("maintenance: the next :10 or :40 after now", [maintenance.next_try(at_(*t)) for t in (
    (7, 12), (7, 39, 59), (7, 40), (7, 40, 1), (7, 55), (8, 10), (23, 45))],
      [at_(7, 40), at_(7, 40), at_(8, 10), at_(8, 10), at_(8, 10), at_(8, 40), at_(24, 10)])
real_next, MARK = maintenance.next_try, 1111.0
maintenance.next_try = lambda now=None: login.time.time() + MARK   # (its wait told from the others)
marks = lambda: sum(abs(s - MARK) < 5 for s in sleeps)  # noqa: E731

# the launcher saying "under maintenance" in the first round only: the next :10 or :40 after it; the next round: 5 min
sleeps.clear()
tries.clear()
popups = iter([True] + [False] * 20)
maintenance.close = lambda log=print: bool(next(popups) and maintenance.seen())   # (said; a game window still up)
outcomes = iter([False] * 10 + [True])
login._login_try = lambda hwnd, log=print, may_restart=True: tries.append(may_restart) or next(outcomes)
login.ensure_in_game(1, log=lambda *a: None)
check("maintenance seen in round 1, a game window still up: its 5 tries, then :10 or :40; round 2 saw none: 5 min",
      ([round(s, -1) for s in sleeps if s > 30], len(tries)), ([1110, 300], 11))
maintenance.close = lambda log=print: False

# the game's white popup (maintenance, a banned IP or a bad connection: it doesn't say which): closed, the launcher opened
# at once whichever try it is, and no maintenance unless the launcher says so (owner, 2026-12-17: "what does white popup do
# then. retry launcher? then how come it didnt do that and is staying at white popup. fix it")
sleeps.clear()
restarts.clear()
popups = iter([False, False, True] + [False] * 20)
maintenance.close = lambda log=print: next(popups)
wins = iter([5, 5])
sr.find_game_window = lambda: next(wins, None)
login._login_try = lambda hwnd, log=print, may_restart=True: False
real_sleep, login.time.sleep = login.time.sleep, lambda s: sleeps.append(s) or (_ for _ in ()).throw(KeyboardInterrupt) \
    if s > 30 else sleeps.append(s)
try:
    login.ensure_in_game(5, log=lambda *a: None)
except KeyboardInterrupt:
    pass
check("the popup on a round's 3rd try: the launcher opened there; the launcher doesn't say maintenance: 5 min, not :10 or :40",
      (list(restarts), list(sleeps)), (["the game showed its popup"], [30, 30, 30, 30, 300]))
restarts.clear()
login.time.sleep, sr.find_game_window = real_sleep, lambda: 1
maintenance.close = lambda log=print: False
import alerts  # noqa: E402
import tempfile  # noqa: E402
import types  # noqa: E402
import game_io as gio  # noqa: E402
import numpy as np  # noqa: E402
said, was = [], maintenance.LAST_SEEN[0]
keep = (maintenance.find, sr.CAPTURE_DIR, alerts.record, gio.window_info)
maintenance.find = lambda: ({"id": 1, "x": 0, "y": 0}, [("Website", 60, 119), ("close", 220, 119)], np.zeros((140, 344, 3), "uint8"))
sr.CAPTURE_DIR, alerts.record, gio.window_info = tempfile.mkdtemp(), lambda kind, msg: said.append(kind), lambda w: None
import account_recover_mac  # noqa: E402
keep2 = account_recover_mac._front, account_recover_mac._click
account_recover_mac._front, account_recover_mac._click = lambda w: None, lambda x, y: said.append((x, y))
check("the popup itself: closed by its close button, alerted, not noted as a maintenance",
      (real_close(lambda m: None), said, maintenance.LAST_SEEN[0] == was), (True, ["game_popup", (220, 119)], True))
maintenance.find, sr.CAPTURE_DIR, alerts.record, gio.window_info = keep
account_recover_mac._front, account_recover_mac._click = keep2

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

# No game at all and the launcher can't start it (a maintenance): one try with its restart each round, :10 or :40 the next,
# a window search that raises never ends it; in once the game is back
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
check("maintenance, no game window: one try a round, each with its launcher restart, no 30 s tries between",
      (len(restarts) >= 2, marks() == len(restarts), len(sleeps) == marks()), (True, True, True))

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

# a buyer/seller whose game closed under it (the 2026-12-17 07:01 maintenance: Counterfeits read the missing window every
# 40 s, Brahma's store was taken for standing, neither signed in again): the loop's own lines, taken out of task_runner.py
import ast  # noqa: E402
source = open(os.path.join(sr.ROOT, "task_runner.py"), encoding="utf-8").read()
found = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.If) and "login.window_gone(hwnd)" in
         (ast.get_source_segment(source, n.test) or "")]
check("the buyer/seller loop looks for a closed game window", len(found), 1)


def pass_of_loop(gone_, logged_out=False, again=None):
    """One pass of that check with a standing store: what was done, in order, and the state after it."""
    did = []
    T = types.SimpleNamespace(STATUS={"store_open": True, "in_game": True, "available": True}, account=lambda: "A",
                              beat_now=lambda: did.append(("beat", dict(T.STATUS))))
    ns = {"hwnd": 5, "own_store": True, "next_store": 99.0, "last_trader": 9.0, "print": lambda *a, **k: None, "traders": T,
          "room_mover": types.SimpleNamespace(LOGGED_OUT=[logged_out]), "sr": types.SimpleNamespace(GAME_HWND=5),
          "login": types.SimpleNamespace(window_gone=lambda h: gone_, _game_window=lambda: again,
                                         ensure_in_game=lambda h, log: did.append(("login", h))),
          "money_swap": types.SimpleNamespace(dual=lambda: False),
          "online": types.SimpleNamespace(note=lambda on: did.append(("in" if on else "out",))),
          "store_policy": types.SimpleNamespace(record_packet_sales=lambda log: did.append(("sales",)))}
    loop = ast.Module([ast.For(target=ast.Name("_", ast.Store()), iter=ast.parse("range(1)", mode="eval").body,
                               body=[found[0]], orelse=[])], [])
    exec(compile(ast.fix_missing_locations(loop), "loop", "exec"), ns)
    return did, (ns["own_store"], ns["next_store"], ns["hwnd"], ns["sr"].GAME_HWND, ns["last_trader"])


OUT = {"store_open": False, "in_game": False, "available": False}
check("... gone: out of the game and no orders at once, its last sales logged, then signed in again, its store set up anew",
      pass_of_loop(True, again=8), ([("out",), ("beat", OUT), ("sales",), ("login", None), ("in",)], (False, 0.0, 8, 8, 0.0)))
check("... there: nothing done", pass_of_loop(False), ([], (True, 99.0, 5, 5, 9.0)))
check("... gone while logged out on purpose: nothing done", pass_of_loop(True, logged_out=True)[0], [])
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

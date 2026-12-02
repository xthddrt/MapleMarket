"""The login brings the game's window to the front while it sees nothing of the game's (2026-12-01 02:38 on :6: the
game at its login server under the Nexon launcher, every look read the launcher for 16 min). Offline: screens, OCR and
clicks stubbed.

    python tests/test_login_front.py      ends with FAILURES: 0
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chat_box  # noqa: E402
import login  # noqa: E402
import quick_slots  # noqa: E402
import shop_reader as sr  # noqa: E402

W = {"launcher": [("NEXON", 790, 70), ("PLAY", 430, 350), ("Currently in-game", 620, 346)],
     "login": [("Log-In", 600, 300), ("Login", 900, 400)], "world": [("World/Channel", 600, 100), ("Windia", 500, 300)],
     "channels": [("CH.18", 400, 300)], "character": [("Character", 300, 100), ("Select a", 900, 500)],
     "game": [("Lv.", 300, 750)]}
saved = (sr.grab, sr.click, sr.bring_to_front, login.words, login.in_game, login.channel_lit, login._forget_place,
         login.time.sleep, login._at_login_server, chat_box.keep_minimized, login.LOAD_TIMEOUT_S, quick_slots.keep_hidden)
fronted = []
screens = iter(["login", "world", "channels", "character", "game"])
try:
    sr.grab = lambda hwnd: next(screens) if fronted else "launcher"   # (the launcher's picture till the game is raised)
    sr.click = lambda *a, **k: None
    sr.bring_to_front = lambda hwnd: fronted.append(hwnd)
    login.words = lambda frame: W[frame]
    login.in_game = lambda frame: frame == "game"
    login.channel_lit = lambda frame, x, y: True
    login._forget_place = lambda: None
    login.time.sleep = lambda s: None
    login._at_login_server = lambda: None
    chat_box.keep_minimized = lambda hwnd, log=print, **k: None
    quick_slots.keep_hidden = lambda hwnd, log=print, **k: None
    login.LOAD_TIMEOUT_S = 5   # (never raised: 5 s of launcher, not 120)
    got = login._login_try(7, log=lambda m: None, may_restart=False)
finally:
    (sr.grab, sr.click, sr.bring_to_front, login.words, login.in_game, login.channel_lit, login._forget_place,
     login.time.sleep, login._at_login_server, chat_box.keep_minimized, login.LOAD_TIMEOUT_S, quick_slots.keep_hidden) = saved
assert (got, fronted) == (True, [7]), (got, fronted)
print("ok  the launcher over the game: the game brought to the front, then logged in")
print("FAILURES: 0")

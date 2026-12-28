"""The login's look at each screen without the status-bar OCR when it's not needed (owner, 2026-11-17: the sign-in was
slow, 4-6 s a look for the status bar on the busy PC). packet_shop.at_login_server: the recording's latest login-server
connection recent and no map load since. Also the launcher over the game, the channel and world picked, the Login
button unread, and logout with our store open. Offline: screens, OCR and clicks stubbed.

    python tests/test_login_fast.py      ends with FAILURES: n
"""
import os
import sys
import time
import types
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login  # noqa: E402
import packet_shop  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
saved_feed = packet_shop.FEED
saved = (sr.grab, sr.click, login.words, login.in_game, login._forget_place, login.time.sleep, login._at_login_server)
try:
    # -- packet_shop.at_login_server
    now_ns = time.time_ns()
    feed = types.SimpleNamespace(poll=lambda: None, numbers_ok=lambda: True, login_at=now_ns - 20 * 10**9, room_at=None)
    packet_shop.FEED = feed
    a = packet_shop.at_login_server()
    feed.room_at = now_ns - 60 * 10**9                    # (a map load before the login server: still at the login)
    b = packet_shop.at_login_server()
    feed.room_at = now_ns - 5 * 10**9                     # (a map load since: in the game)
    c = packet_shop.at_login_server()
    feed.login_at, feed.room_at = now_ns - 400 * 10**9, None   # (a login-server connection long ago: not known)
    d = packet_shop.at_login_server()
    checks.append(("at the login server: recent, a map load before, a map load since, long ago",
                   (a, b, c, d), (True, True, False, None)))

    # -- _login_try: login, world, channels, character, then the game; the status bar looked for only on the game frame
    W = {"login": [("Log-In", 600, 300), ("Login", 900, 400)], "world": [("World/Channel", 600, 100), ("Windia", 500, 300)],
         "channels": [("CH.18", 400, 300)], "character": [("Character", 300, 100), ("Select a", 900, 500)],
         "game": [("Lv.", 300, 750)]}
    status_looks = []
    sr.grab = lambda hwnd: next(frames)
    sr.click = lambda *a, **k: None
    login.words = lambda frame: W[frame]
    login.in_game = lambda frame: status_looks.append(frame) or frame == "game"
    login.channel_lit = lambda frame, x, y: True
    login._forget_place = lambda: None
    login.time.sleep = lambda s: None
    import chat_box
    import quick_slots
    saved_chat = (chat_box.keep_minimized, quick_slots.keep_hidden)
    chat_box.keep_minimized = lambda hwnd, log=print, **k: None
    quick_slots.keep_hidden = lambda hwnd, log=print, **k: None
    for known, want in ((True, ["game"]), (None, ["login", "world", "channels", "character", "game"])):
        frames = iter(["login", "world", "channels", "character", "game"])
        status_looks.clear()
        login._at_login_server = lambda k=known: k
        got = login._login_try(1, log=lambda m: None, may_restart=False)
        checks.append((f"at the login server {known}: the status bar looked for on {want}", (got, list(status_looks)),
                       (True, want)))
    # -- the launcher over the game (:6, 2026-12-01: every look read the launcher for 16 min): the game's window brought to
    #    the front, then logged in
    W["launcher"] = [("NEXON", 790, 70), ("PLAY", 430, 350), ("Currently in-game", 620, 346)]
    fronted, frames = [], iter(["login", "world", "channels", "character", "game"])
    saved_front, saved_load = sr.bring_to_front, login.LOAD_TIMEOUT_S
    sr.grab = lambda hwnd: next(frames) if fronted else "launcher"   # (the launcher's picture till the game is raised)
    sr.bring_to_front = lambda hwnd: fronted.append(hwnd)
    login._at_login_server = lambda: None
    login.LOAD_TIMEOUT_S = 5   # (never raised: 5 s of launcher, not 120)
    try:
        got = login._login_try(7, log=lambda m: None, may_restart=False)
    finally:
        sr.bring_to_front, login.LOAD_TIMEOUT_S = saved_front, saved_load
    checks.append(("the launcher over the game: the game brought to the front, then logged in", (got, fronted),
                   (True, [7])))
    # -- the channel a login picks: LOGIN_CHANNEL, or for a buy order its channel (TARGET_CHANNEL), a random other one
    #    when that can't be picked (owner, 2026-11-25)
    W["channels"] = [("CH.5", 100, 300), ("CH.18", 400, 300), ("CH.23", 700, 300)]
    picks = []
    sr.click = lambda hwnd, x, y, **k: picks.append(x) if k.get("double") else None
    sr.grab = lambda hwnd: next(frames)
    for target, lit, want, what in ((None, {100, 400, 700}, {400}, "no order: channel 18"),
                                    (23, {100, 400, 700}, {700}, "an order in channel 23: channel 23"),
                                    (23, {100, 400}, {100, 400}, "channel 23 can't be picked: another one that can")):
        frames = iter(["login", "world", "channels", "character", "game"])
        picks.clear()
        login.TARGET_CHANNEL[0] = target
        login.channel_lit = lambda frame, x, y, lit=lit: x in lit
        login._login_try(1, log=lambda m: None, may_restart=False)
        checks.append((f"the login's channel, {what}", len(picks) == 1 and picks[0] in want, True))
    login.TARGET_CHANNEL[0] = None
    # -- another world's channels shown (a new account's client: ZENITH's, work-1 :5 2026-12-03): the WINDIA tab first
    W["zenith"] = [("Selecta", 254, 115), ("world/channel", 279, 140), ("ZENITH", 480, 185), ("WINDIA", 588, 185),
                   ("ZENITH", 510, 372), ("Gototheselectedworld", 889, 374), ("CH.1", 442, 416), ("CH.2", 511, 416)]
    W["windia"] = [("ZENITH", 480, 185), ("WINDIA", 588, 185), ("WINDIA", 510, 372), ("CH.18", 442, 416)]
    clicks = []
    sr.click = lambda hwnd, x, y, **k: clicks.append((x, y, bool(k.get("double"))))
    login.channel_lit = lambda frame, x, y: True
    frames = iter(["login", "zenith", "windia", "character", "game"])
    login._login_try(1, log=lambda m: None, may_restart=False)
    checks.append(("ZENITH's channels shown: the WINDIA tab, then a WINDIA channel (not ZENITH's CH.1)",
                   [c for c in clicks if c[:2] in ((588, 185), (442, 416))], [(588, 185, False), (442, 416, True)]))
    checks.append(("the world shown: read from the name over the channels", (login.selected_world(W["zenith"]),
                   login.selected_world(W["windia"]), login.selected_world(W["login"])), ("zenith", "windia", None)))
    # -- stop_at="character" (new-to-fm/to_character_select.py: a new account has no character to pick): True there,
    #    the WINDIA tab still taken on the way, "Select a character" not clicked
    clicks.clear()
    frames = iter(["login", "zenith", "windia", "character", "game"])
    got = login._login_try(1, log=lambda m: None, may_restart=False, stop_at="character")
    checks.append(("stop_at character: True at character select, WINDIA picked on the way, nothing clicked there",
                   (got, (588, 185, False) in clicks, [c for c in clicks if c[:2] == (900, 508)]), (True, True, [])))
    # -- the Login button's word unread, the cursor left on it (mini-5 :8, 2026-12-04: "Losin"): clicked at once at its
    #    known spot, again after LOGIN_AGAIN_S, not every look
    W["hover"] = [("Log-In", 600, 300), ("Losin", 984, 345)]
    real_time, clock = login.time, [1000.0]
    login.time = types.SimpleNamespace(time=lambda: clock[0], strftime=time.strftime,
                                       sleep=lambda s: clock.__setitem__(0, clock[0] + s))
    try:
        for first, at, what in (("hover", login.LOGIN_BUTTON, "a pass begun with the cursor on it: its known spot"),
                                ("login", (900, 400), "read once, then hidden: where it was read")):
            clicks.clear()
            sr.click = lambda hwnd, x, y, **k: clicks.append((clock[0], x, y))
            frames = iter([first] + ["hover"] * 40 + ["world", "channels", "character", "game"])
            t0 = clock[0]
            login._login_try(1, log=lambda m: None, may_restart=False)
            logins = [(round(t - t0), x, y) for t, x, y in clicks if (x, y) == at]
            checks.append((f"Login unread, {what}: clicked at 0 s and after {login.LOGIN_AGAIN_S} s",
                           [t for t, _, _ in logins], [0, login.LOGIN_AGAIN_S]))
    finally:
        login.time = real_time
    chat_box.keep_minimized, quick_slots.keep_hidden = saved_chat

    # -- logout with our own store open: no Esc (Esc there asks to close the store; :8, 2026-11-25 11:03)
    import channel, store  # noqa: E401,E402
    keys, saved_k = [], (channel._key, channel.cursor_off_menu, sr.find_anchor, store.is_own_store)
    channel._key, channel.cursor_off_menu = keys.append, (lambda h: None)
    sr.grab, sr.find_anchor, store.is_own_store = (lambda h: "frame"), (lambda f: (100, 100)), (lambda f, a: True)
    checks.append(("logout: our store open: not logged out, no Esc pressed", (login.logout(0, log=lambda *a: None), keys),
                   (False, [])))
    channel._key, channel.cursor_off_menu, sr.find_anchor, store.is_own_store = saved_k
finally:
    packet_shop.FEED = saved_feed
    (sr.grab, sr.click, login.words, login.in_game, login._forget_place, login.time.sleep, login._at_login_server) = saved

conclude(checks)

"""The game's lost-connection box at the login ("Unable to connect to the game server.", 2026-11-15, after the channel
connection was cut): login._login_try clicks its OK and signs in again; the box up more than LOST_BOX_OK_TRIES times:
the client restarted through the launcher (login.restart_client). The words are what OCR read from that screenshot
(captures/2026-11-15/failed/132214_open_shop22_fm6.png). Offline: no game, no clicks.

    python tests/test_lost_connection.py      ends with FAILURES: n
"""
import os
import sys
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402

import login  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


BOX = [("LOG-IN", 245, 121), ("Unable to connect to the game", 675, 332), ("Login", 986, 348), ("server.", 600, 350),
       ("Please try again later.", 640, 365), ("OK", 683, 410), ("Quit", 982, 495)]
LOGIN = [("LOG-IN", 245, 121), ("Login", 986, 348), ("Quit", 982, 495)]


def run(screens, restart_returns="new-window"):
    """_login_try over these OCR screens in turn ("game" = in the game); returns (result, clicks, restarts)."""
    seq, clicks, restarts = list(screens), [], []
    state = {"now": None}

    def fake_words(frame):
        state["now"] = seq.pop(0) if len(seq) > 1 else seq[0]
        if state["now"] == "game-with-ch18":
            return [("CH.18", 333, 163)]
        return [] if state["now"] == "game" else state["now"]

    saved = (login.words, login.in_game, sr.grab, sr.click, login.restart_client, login.time.sleep)
    login.words = fake_words
    login.in_game = lambda frame: state["now"] in ("game", "game-with-ch18")
    sr.grab = lambda hwnd: np.zeros((768, 1366, 3), np.uint8)
    sr.click = lambda hwnd, x, y, **kw: clicks.append((x, y))
    login.restart_client = lambda why, log=print, pause_s=0: restarts.append(why) or restart_returns
    login.time.sleep = lambda s: None
    try:
        import chat_box
        import quick_slots
        chat_box.keep_minimized = lambda hwnd, log, **k: None
        quick_slots.keep_hidden = lambda hwnd, log, **k: None
        result = login._login_try("hwnd", log=lambda *a: None)
    except login.GameRestarted:
        result = "restarted"
    finally:
        login.words, login.in_game, sr.grab, sr.click, login.restart_client, login.time.sleep = saved
    return result, clicks, restarts


check("the box is a lost connection", login.connection_lost(" ".join(w for w, _, _ in BOX)), True)
LOG_ON = [("LOG-IN", 245, 121), ("Unable to log on to the game server.", 682, 340), ("Please try again later.", 638, 356),
          ("OK", 682, 410), ("Quit", 982, 495)]   # (as read off home-1-B's screen, 2026-12-31: Login under the cursor, unread)
check("its other wording is one too", login.connection_lost(" ".join(w for w, _, _ in LOG_ON)), True)
check("the plain login screen isn't", login.connection_lost(" ".join(w for w, _, _ in LOGIN)), False)

result, clicks, restarts = run([BOX, LOGIN, "game"])
check("box once: back in the game", result, True)
check("box once: OK clicked first", clicks[0], (683, 410))
check("box once: then Login", clicks[1], (986, 348))
check("box once: no restart", restarts, [])

result, clicks, restarts = run([LOG_ON, LOGIN, "game"])
check("the other wording: OK, then Login, no restart", (result, clicks[:2], restarts), (True, [(682, 410), (986, 348)], []))

result, clicks, restarts = run([BOX, LOGIN, BOX, LOGIN, BOX, LOGIN, "game"])
check("box three times: the client restarted once", len(restarts), 1)
check("box three times: in the new game, GameRestarted", result, "restarted")
check("box three times: OK clicked twice before the restart", clicks.count((683, 410)), login.LOST_BOX_OK_TRIES)

result, clicks, restarts = run([BOX, BOX, BOX], restart_returns=None)
check("the restart failing: False", result, False)

result, clicks, restarts = run(["game-with-ch18"])
check("a CH.18 shop title in the game is not the channel screen", (result, clicks, restarts), (True, [], []))

conclude(checks)

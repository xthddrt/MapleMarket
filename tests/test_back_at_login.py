"""A cut-off game is noticed at once from the recording (owner, 2026-11-17: "no time wasted just get back in asap"):
packet_proxy writes "login_server" when the game connects to the login server (its 52-byte greeting), packet_shop.
back_at_login() is True when that came after the latest map load, and login.check_connected() raises Disconnected.
A channel change (a new map load, no login server) and a login (a map load after it) are not a cut. With no recording,
room_mover.map_name_now's screen look does it (was tests/test_disconnect.py). Offline.

    python tests/test_back_at_login.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login  # noqa: E402
import packet_shop as ps  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
folder = tempfile.mkdtemp()
path = os.path.join(folder, "proxy-20261117-075800.jsonl")
t = time.time_ns()


def add(*records):
    with open(path, "a") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def room(conn, at):
    return {"kind": "message", "direction": "server_to_client", "conn": conn, "time_ns": at,
            "opcode": hex(ps.packet_numbers.for_time(at)["server"]["set_field"]),   # (the build of its time)
            "body_hex": "a901" + "00" * 101}


def cut():
    try:
        login.check_connected()
        return False
    except login.Disconnected:
        return True


add(room(1, t))
ps.FEED = ps.Feed(folder)
checks.append(("in a room: not cut", (ps.back_at_login(), cut()), (False, False)))
checks.append(("in a room: in the game by the messages, no screen read (frame None)", login.in_game(None), True))
add(room(2, t + 10 ** 9))   # (a channel change: a new channel connection's map load)
checks.append(("a channel change: not cut", ps.back_at_login(), False))
add({"kind": "login_server", "direction": "server_to_client", "conn": 3, "time_ns": t + 2 * 10 ** 9})
checks.append(("back at the login server: cut, Disconnected", (ps.back_at_login(), cut()), (True, True)))
checks.append(("back at the login server: not in the game, no screen read", login.in_game(None), False))
add(room(4, t + 3 * 10 ** 9))   # (logged back in: the channel's map load)
checks.append(("logged back in: not cut", ps.back_at_login(), False))
ps.FEED = None
checks.append(("no recording: not known, no Disconnected", (ps.back_at_login(), cut()), (None, False)))

# -- no recording, the screen's way (room_mover.map_name_now): no map name and no game status bar (twice, 0.5 s apart) is
#    the login screens, Disconnected at once (owner, 2026-11-15: "it should automatically fix that and go right back to
#    scraping"; the mover read map names on the login screen for 1.5 min)
frame = np.full((768, 1366, 3), 90, np.uint8)
saved = (sr.grab, rm.read_map_text, login.in_game, rm.time.sleep, sr.capture_path, rm.cv2.imwrite)
sr.grab = lambda hwnd: frame
rm.read_map_text = lambda f: (None, "")
rm.time.sleep = lambda s: None
sr.capture_path = lambda *a, **k: "/dev/null"
rm.cv2.imwrite = lambda *a: True
try:
    login.in_game = lambda f: False
    try:
        rm.map_name_now(None, expect="entrance", log=lambda *a: None)
        got = "no exception"
    except login.Disconnected:
        got = "Disconnected"
    checks.append(("screen: no map name, no status bar: Disconnected at once", got, "Disconnected"))
    login.in_game = lambda f: True
    checks.append(("screen: no map name but in the game (the announcement over the title): None as before",
                   rm.map_name_now(None, expect="entrance", log=lambda *a: None), None))
finally:
    sr.grab, rm.read_map_text, login.in_game, rm.time.sleep, sr.capture_path, rm.cv2.imwrite = saved

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)

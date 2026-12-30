"""room_mover.rush_through_portal by the packets alone (PACKET_FADES; owner, 2026-12-30: "why the fuck do we have so many
screenshots ... fix it"): a rush at a room's portal from the Entrance takes no screenshot while our move messages tell where
we are (packet_dot) and the client's "enter portal" says we're through (arrived.by_packets); the moment they stop, the
screen's way, as before. Off (the default), or a floor's rush (no by_packets): the screen's way. Offline: a made-up game as
in tests/test_rush_taps.py.

    python tests/test_rush_by_packets.py      ends with FAILURES: n
"""
import os
import sys
import types
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

SPEED, ZONE, IGNORE = 10.0, 1.9, 0.3


def run(start, target, on=True, packets_until=99.0, by_packets=True):
    """packets_until: from this game time on the move messages stop (packet_dot None)."""
    g = {"t": 0.0, "x": start, "dir": 0, "in": False, "ups": 0, "looks": 0}

    def advance(s):
        g["t"] += max(s, 0.0)
        g["x"] += g["dir"] * SPEED * max(s, 0.0)

    def key_down(k):
        if k == "up":
            g["ups"] += 1
            if g["t"] >= IGNORE and abs(g["x"] - target) <= ZONE:
                g["in"], g["dir"] = True, 0
        elif k in ("left", "right"):
            g["dir"] = 1 if k == "right" else -1

    def key_up(k):
        if k in ("left", "right"):
            g["dir"] = 0

    def grab(hwnd):
        advance(0.03)
        g["looks"] += 1
        return g["looks"]

    arrived = (lambda f: g["in"])
    if by_packets:
        arrived.by_packets = lambda: g["in"]
    saved = (sr.grab, sr.key_down, sr.key_up, sr.press_key, rm.time, rm.packet_dot, rm.my_dot, rm.await_landing,
             rm.PACKET_FADES)
    sr.grab, sr.key_down, sr.key_up = grab, key_down, key_up
    sr.press_key = lambda k: (key_down(k), advance(0.05), key_up(k))
    rm.time = types.SimpleNamespace(time=lambda: g["t"], sleep=advance)
    rm.packet_dot = lambda held=None: (round(g["x"] * 2) / 2, 3) if g["t"] < packets_until else None
    rm.my_dot = lambda f: (round(g["x"] * 2) / 2, 3)
    rm.await_landing = lambda: None
    rm.PACKET_FADES = on
    try:
        got = rm.rush_through_portal(None, target, arrived, lambda *a: None, floor=3, packets=True)
    finally:
        (sr.grab, sr.key_down, sr.key_up, sr.press_key, rm.time, rm.packet_dot, rm.my_dot, rm.await_landing,
         rm.PACKET_FADES) = saved
    return got, g["looks"], g["ups"] <= rm.RUSH_TAPS


checks = [
    ("from 31 px off by the packets: in, no screenshot, 3 Ups at most", run(40.0, 71.5), (True, 0, True)),
    ("on the portal already by the packets: in, no screenshot", run(73.5, 73.0), (True, 0, True)),
    ("from the left by the packets: in, no screenshot", run(95.0, 71.5), (True, 0, True)),
    ("the setting off: the screen's way (screenshots)", run(40.0, 71.5, on=False)[:2] != (True, 0), True),
    ("the move messages stop half way: in by the screen's looks from then", run(40.0, 71.5, packets_until=1.0)[0], True),
    ("... and screenshots only after they stopped", 0 < run(40.0, 71.5, packets_until=1.0)[1] < run(40.0, 71.5, on=False)[1],
     True),
    ("a rush whose arrived() can't tell by the packets (a floor's): the screen's way", run(40.0, 71.5, by_packets=False)[1] > 0,
     True),
]
conclude(checks)

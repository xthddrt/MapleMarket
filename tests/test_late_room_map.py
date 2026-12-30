"""Room entries by the packets (2026-11-17). Offline.
- A missed rush whose late Up took us into the room after all (20:52, room 5: the set field came just after the map was
  asked; the server's map still said "entrance" and the careful way walked inside the room): room_mover._await_late_map
  waits for it, so _rush_into_room goes on in the room and presses nothing.
- The client's "enter portal" (C 0xd3, packet_proxy's client side): its name read (real bodies); a rush counts as through
  the moment it's sent (before the fade); a neighbour's portal ('in04' for room 5) isn't taken for the room.

    python tests/test_late_room_map.py      ends with FAILURES: n
"""
import os
import sys
import time

import numpy as np
from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_shop  # noqa: E402
import room_mover as rm  # noqa: E402

IN15 = bytes.fromhex("f042640000006c2100000000000000000001ffffffff0400696e3135f20324fe000000")    # (recorded)
OUT00 = bytes.fromhex("f042640000007a0800000000000000000002ffffffff05006f7574303019032200000000")


class Feed:
    """The recording: the Entrance's set field, then room `late_room`'s `delay` s after the first poll (None: never);
    portal: the client's "enter portal" name, sent at the first poll (None: none)."""
    def __init__(self, late_room, delay, portal=None):
        self.room_at, self.map, self.login_at = time.time_ns() - 10**9, packet_shop.FM_MAP, None
        self.late_room, self.delay, self.t0 = late_room, delay, None
        self.portal_at, self.portal, self.send = None, None, portal

    def fresh(self):
        return True

    def poll(self):
        self.t0 = self.t0 or time.time()
        if self.send is not None:
            self.portal_at, self.portal, self.send = time.time_ns(), self.send, None
        if self.late_room is not None and time.time() - self.t0 >= self.delay:
            self.room_at, self.map, self.late_room = time.time_ns(), packet_shop.FM_MAP + self.late_room, None


BRIGHT = np.full((768, 1366, 3), 200, np.uint8)
rm.sr.grab = lambda hwnd: BRIGHT   # (the screen never seen to fade: only the packets tell)
rm.set_minimap = lambda *a, **k: True
rm.find_dot = lambda *a, **k: (103.5, 1)


def run(late_room, delay):
    packet_shop.FEED = Feed(late_room, delay)
    careful = []
    rm.rush_through_portal = lambda *a, **k: False   # (the fade not seen)
    rm.go_through_portal = lambda *a, **k: careful.append(1) or False
    out = rm._rush_into_room(None, 5, 1, log=lambda *a: None)
    return out, careful == []


def arrived_by_portal(portal, room):
    """_through_portal says through on a bright frame once the client sent `portal`; then _new_map_after_rush."""
    packet_shop.FEED = Feed(int(portal[2:]), 0.1, portal)
    t0 = time.time() - 0.01
    arrived = rm._through_portal(t0)(BRIGHT)
    return arrived, rm._new_map_after_rush(None, room, t0, lambda *a: None, settle=0.0)


class Client(Feed):
    """The recording of a client whose side is read: `takes`: the Up that takes the portal (1 the first; None: none does);
    the set field 0.05 s after its "enter portal" (server False: never), the first move on the new map 0.1 s after that
    (moves False: never)."""
    def __init__(self, takes=1, portal="out00", to=0, server=True, moves=True, fresh=True):
        super().__init__(None, 0)
        self.moved, self.takes, self.name, self.to = (time.time_ns() - 10**8, 1, 2, 3), takes, portal, to
        self.server, self.moves, self.is_fresh, self.ups = server, moves, fresh, 0

    def fresh(self):
        return self.is_fresh

    def up(self):
        self.ups += 1
        if self.ups == self.takes:
            self.portal_at, self.portal = time.time_ns(), self.name

    def poll(self):
        now = time.time_ns()
        if self.portal_at and self.server and self.room_at < self.portal_at and now - self.portal_at > 5 * 10**7:
            self.room_at, self.map, self.moved = now, packet_shop.FM_MAP + self.to, None
        if self.moves and self.moved is None and now - self.room_at > 10**8:
            self.moved = (now, 1, 2, 3)


def by_packets(feed, act, on=True):
    """(act()'s answer, Ups pressed, whether a screenshot was taken) with PACKET_FADES on (or off) and `feed`; the screen
    goes dark for 0.1 s from 0.1 s after the first Up."""
    packet_shop.FEED, shots, t0 = feed, [], time.time()
    old = rm.sr.grab, rm.sr.press_key, rm.PACKET_FADES, rm.PORTAL_MAP_S, rm.FIRST_MOVE_S
    rm.sr.grab = lambda hwnd: shots.append(1) or (BRIGHT * 0 if 0.1 < time.time() - t0 < 0.2 else BRIGHT)
    rm.sr.press_key = lambda key, *a, **k: feed.up()
    rm.PACKET_FADES, rm.PORTAL_MAP_S, rm.FIRST_MOVE_S = on, 0.3, 0.3
    try:
        return act(), feed.ups, bool(shots)
    finally:
        rm.sr.grab, rm.sr.press_key, rm.PACKET_FADES, rm.PORTAL_MAP_S, rm.FIRST_MOVE_S = old


def up(again_s=None, wait=0.6):
    return lambda: rm._up_into_new_map(None, wait, again_s, True)


def entered(feed, on=True):
    feed.up()
    return by_packets(feed, lambda: rm._new_map_after_rush(None, 5, time.time() - 0.01, lambda *a: None, 0.0), on)


packet_shop.FEED = Feed(None, 0)
nothing_sent = rm._through_portal(time.time())(BRIGHT)
real = packet_shop.Feed("/nonexistent")
real._take({"kind": "message", "direction": "client_to_server", "opcode": "0xd3", "time_ns": 5, "body_hex": IN15.hex()})
checks = [
    ("room 5's set field 0.3 s late: in the room, nothing pressed", run(5, 0.3), (True, True)),
    ("no set field: the careful way from the Entrance", run(None, 0), (False, False)),
    ("portal names from recorded bodies", (packet_shop.portal_name(IN15), packet_shop.portal_name(OUT00),
                                           packet_shop.portal_name(b"\x00" * 30), packet_shop.portal_name(b"")),
     ("in15", "out00", None, None)),
    ("the recording's client line: the portal and its time kept", (real.portal, real.portal_at), ("in15", 5)),
    ("no portal message, no fade: not through", nothing_sent, False),
    ("'in05' sent for room 5: through before any fade, and in the room", arrived_by_portal("in05", 5), (True, True)),
    ("'in04' sent for room 5: through, but not taken for room 5", arrived_by_portal("in04", 5), (True, False)),
    # packet_fades (2026-12-30): no screenshot of a fade while the recording tells of the map change
    ("leaving by the packets: no screenshot", by_packets(Client(), up()), (True, 1, False)),
    ("... Up again till the client takes the portal, none after", by_packets(Client(takes=3), up(0.05)), (True, 3, False)),
    ("... no portal there: not through, no screenshot", by_packets(Client(takes=None), up()), (False, 1, False)),
    ("... the server never sends the map: not through", by_packets(Client(server=False), up()), (False, 1, False)),
    ("... no move message on the new map: the screen looked at", by_packets(Client(moves=False), up()), (True, 1, True)),
    ("the recording not fresh: the screen watched as before", by_packets(Client(fresh=False), up()), (True, 1, True)),
    ("the setting off: the screen watched as before", by_packets(Client(), up(), on=False), (True, 1, True)),
    ("entering by the packets: no screenshot", entered(Client(portal="in05", to=5)), (True, 1, False)),
    ("... a neighbour's portal: not taken for the room", entered(Client(portal="in04", to=4)), (False, 1, False)),
    ("... the setting off: the screen watched", entered(Client(portal="in05", to=5), on=False), (True, 1, True)),
]
conclude(checks)

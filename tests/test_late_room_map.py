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
    packet_shop.FEED = Feed(room if portal == f"in{room:02d}" else int(portal[2:]), 0.1, portal)
    t0 = time.time() - 0.01
    arrived = rm._through_portal(t0)(BRIGHT)
    return arrived, rm._new_map_after_rush(None, room, t0, lambda *a: None, settle=0.0)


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
]
fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)

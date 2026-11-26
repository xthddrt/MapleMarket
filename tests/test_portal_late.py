"""A portal the game server answers late (2026-11-26 11:40 on :6: room 13's new map came 3.9 s after Up; the careful
way's 4 s wait ran out first, Up was pressed twice more inside the room and the game was restarted). up_into_new_map:
when the client's "enter portal" went out, the server's new map is awaited (PORTAL_MAP_S) before it says no;
go_through_portal: never another Up, nor a restart, once the server's map is the room. Clock, screen and recording
stubbed, no game. Ends with "FAILURES: n"."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import packet_shop  # noqa: E402
import login  # noqa: E402

clock = [1000.0]
rm.time.time = lambda: clock[0]
rm.time.sleep = lambda s: clock.__setitem__(0, clock[0] + max(s, 0.001))
BRIGHT, DARK = np.full((720, 1280, 3), 120, np.uint8), np.zeros((720, 1280, 3), np.uint8)
ups, restarts = [], []


def world(entered_at=None, map_at=None, fade=(0.1, 0.5)):
    """The screen and recording: Up's "enter portal" at entered_at s after the press (None: never), the server's new map
    at map_at s, the screen dark from map_at + fade[0] to map_at + fade[1]."""
    t0 = [None]

    def press(k):
        ups.append(k)
        t0[0] = clock[0] if t0[0] is None else t0[0]
    rm.sr.press_key = press
    ago = lambda: clock[0] - t0[0] if t0[0] is not None else -1   # noqa: E731
    rm.sr.grab = lambda h: DARK if map_at is not None and map_at + fade[0] <= ago() < map_at + fade[1] else BRIGHT
    packet_shop.position = lambda *a, **k: (700, -476, 40)
    packet_shop.portal_since = lambda t: "in13" if entered_at is not None and ago() >= entered_at else None

    def map_now(since=0.0, wait_s=0.0):
        end = clock[0] + wait_s
        while True:
            if map_at is not None and ago() >= map_at:
                return packet_shop.FM_MAP + 13
            if clock[0] >= end:
                return None
            clock[0] += 0.05
    packet_shop.map_now = map_now


checks = []
world(entered_at=0.02, map_at=0.2)
clock[0] = 1000.0
checks.append(("the usual: the new map in 0.2 s", rm.up_into_new_map(None, wait=4.0), True))
world(entered_at=0.02, map_at=3.9)
t = clock[0] = 2000.0
got = rm.up_into_new_map(None, wait=4.0)
checks.append(("the server 3.9 s late (room 13, 11:40): through, after its fade", (got, clock[0] - t < 6.0), (True, True)))
world(entered_at=0.02, map_at=7.5)
clock[0] = 3000.0
checks.append(("7.5 s late (the longest seen 8.4 s): through", rm.up_into_new_map(None, wait=4.0), True))
world(entered_at=None, map_at=None)
t = clock[0] = 4000.0
got = rm.up_into_new_map(None, wait=4.0)
checks.append(("Up took no portal: no, within NO_PORTAL_S as before", (got, clock[0] - t < 1.0), (False, True)))
world(entered_at=0.02, map_at=None)
t = clock[0] = 5000.0
got = rm.up_into_new_map(None, wait=4.0)
checks.append(("the portal taken but no new map ever: no, after PORTAL_MAP_S more",
               (got, 4.0 + rm.PORTAL_MAP_S - 0.5 <= clock[0] - t <= 4.0 + rm.PORTAL_MAP_S + 1.0), (False, True)))

# go_through_portal: the first Up said no, the server's map then says room 13: no second Up, no restart
where = ["entrance"]
rm.server_location = lambda: where[0]
rm.back_into_market = lambda h, log: False
rm.walk_to_dot = lambda h, d, log: True
rm.record_portal = lambda key, dot, ok: None
rm.portal_dots = lambda key: [73.0, 74.0, 72.0]
login.restart_or_stop = lambda why, log: restarts.append(why)
tries = []


def went():
    tries.append(1)
    where[0] = 13   # (the late answer: in the room after this Up)
    return False
got = rm.go_through_portal(None, 13, went, log=lambda *a: None)
checks.append(("go_through_portal: in the room after all: True, one Up, no restart", (got, len(tries), list(restarts)), (True, 1, [])))
where[0], tries[:] = "entrance", []
got = rm.go_through_portal(None, 13, lambda: tries.append(1) or False, log=lambda *a: None)
checks.append(("...still in the Entrance after 3 tries: the restart as before", (got, len(tries), len(restarts)), (False, 3, 1)))

bad = 0
for name, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

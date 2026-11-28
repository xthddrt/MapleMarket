"""Our position from our own move messages (C 0xdb), and walking by it outside the Free Market (owner, 2026-11-25: "when
you are on a ladder, the only inputs you can have is up or down. so you need to hold down until not on ladder"; the
NPC trip's Up by the clock climbed Henesys' ladder at x 1770). Offline: real bodies from :6's recording, a made-up feed.

    python tests/test_own_move.py      ends with FAILURES: n
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_shop  # noqa: E402
import room_mover as rm  # noqa: E402

# (recorded on :6, 2026-11-25: on Henesys' ladder at 14:45:59; walking right on its ground at 14:12:13)
LADDER = bytes.fromhex("2b710134be72bca314d4000000000000ea06bf0000000000010000ea06b10000000000fcff00000000ffff0efe"
                       "010011444466444444644604")
GROUND = bytes.fromhex("d6ef2234be72bc0c63ad0000000000006f05d60096000000020000a005d60096000000750000000000ffff024601"
                       "0000bc05d60096000000760000000000ffff02b8000011444444444444444404")
checks = [("own_move: on the ladder, no foothold", packet_shop.own_move(LADDER), (1770, 177, packet_shop.NO_FOOTHOLD)),
          ("own_move: on the ground, where its last fragment ends", packet_shop.own_move(GROUND), (1468, 214, 118))]


class Feed:
    """A recording whose moves are `spots`, one more each poll after a key was let go (the last one stays)."""
    def __init__(self, spots):
        self.spots, self.moved = list(spots), (0,) + spots[0]

    def fresh(self):
        return True

    def poll(self):
        pass

    def step(self):
        if len(self.spots) > 1:
            self.spots.pop(0)
        self.moved = (time.time_ns() + 10 ** 7,) + self.spots[0]   # (the client's message as it stops: after the release)


class Clock:
    """room_mover's clock: a sleep moves it on (nothing waits for real)."""
    t = 1_000_000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


keys = []
rm.time = Clock()
packet_shop.map_now = lambda *a, **k: 10001040   # (Henesys: its step up, walking left, at x 1208)
rm.sr.hold_key = lambda k, s: (keys.append(k), packet_shop.FEED.step())
rm.sr.key_down = lambda k: keys.append(k + " down")
rm.sr.key_up = lambda k: packet_shop.FEED.step()
rm.sr.press_key = lambda k: keys.append(k)
quiet = lambda *a: None


def walk(spots, target):
    keys.clear()
    packet_shop.FEED = Feed(spots)
    return rm.walk_to_map_x(None, target, quiet), list(keys)


L, G = packet_shop.NO_FOOTHOLD, 109
checks.append(("on the ladder: Down until a foothold, then to the door, nothing else pressed",
               walk([(1770, 116, L), (1770, 214, G), (1879, 214, G)], 1884), (True, ["down", "right down"])))
# (this made-up feed moves only when a key is let go: within a hold our x stays, as against a step)
checks.append(("a hold whose x doesn't change for 0.8 s (a step up): a jump at once, not after the whole hold",
               walk([(1889, 214, G), (838, 154, G)], 838)[1][:2], ["left down", "shift"]))
checks.append(("... and while it stays: one jump each 0.8 s, not more", walk([(1889, 214, G), (838, 154, G)], 838)[1].count("shift"),
               int((1889 - 838) / rm.OUT_WALK / rm.STALL_S)))
checks.append(("a known step 40 px or nearer ahead (Henesys 1208, walking left from 1240): the jump at once, not into it",
               walk([(1240, 214, G), (838, 154, G)], 838)[1][:2], ["left down", "shift"]))
checks.append(("walking right on that map (down the step): no jump in a hold under 0.8 s",
               walk([(1100, 154, G), (1200, 154, G)], 1200), (True, ["right down"])))
packet_shop.FEED = Feed([(0, 0, G)])
packet_shop.FEED.moved = None
checks.append(("no move in the recording: not walked", walk.__call__ and rm.walk_to_map_x(None, 838, quiet), False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)

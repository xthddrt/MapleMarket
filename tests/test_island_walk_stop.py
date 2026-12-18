"""A walk to a precise spot (a straight-up jump's, a ladder's) stops on it, not a fight tick past it (new-to-fm/
maple_island.py, Player._travel_step, TICK_WALK_PX). mini-10 :9, 2026-12-17 18:46, map 40: off the rope at x 2270 onto
platform 12, a walk to 2331 for the straight-up jump to 13; ticks ~0.3 s apart (~46 px of walking each) let it pass the
spot by a tick and slide off 12's end at 2379, onto 15, three times in 30 s (owner: "on the platform above the middle
right you don't jump to the second platform to get to the snails. fix it"). Offline: the game stood in for by a walk
at WALK_PX_S while an arrow is held, its position told every 0.5 s.

    python tests/test_island_walk_stop.py      ends with FAILURES: n
"""
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402


class Game:
    """x moves at WALK_PX_S while Right or Left is down, SLIDE on after it goes up; the position told every TELL_S."""
    TELL_S, SLIDE = 0.5, 12

    def __init__(self, x):
        self.x, self.d, self.t = float(x), 0, time.time()

    def now_x(self):
        return self.x + self.d * mi.WALK_PX_S * (time.time() - self.t)

    def key(self, key, down):
        if key not in ("left", "right"):
            return
        self.x, self.t = self.now_x(), time.time()
        if down:
            self.d = 1 if key == "right" else -1
        elif self.d == (1 if key == "right" else -1):
            self.x += self.d * self.SLIDE
            self.d = 0


class St:
    def __init__(self, game, x):
        self.game, self.map, self.hurt, self.told = game, None, [], 0.0
        self.pos = (x, -205, 116, time.time())

    def poll(self):
        if time.time() - self.told >= Game.TELL_S:
            self.told = time.time()
            self.pos = (self.game.now_x(), -205, 116, time.time())

    x_now = mi.State.x_now


def walk(x0, spot, tick):
    game = Game(x0)
    st = St(game, x0)

    class Gio:
        key_down = staticmethod(lambda k: game.key(k, True))
        key_up = staticmethod(lambda k: game.key(k, False))
    p = mi.Player.__new__(mi.Player)
    p.gio, p.st, p.keylog, p.facing, p.walking, p.keys, p.hold_since = Gio, st, None, 1, 0, set(), {}
    p.init_hands()
    p.keylog, p.failed, p.doing, p.log = None, {}, "travel walk", lambda s: None
    plan = [("walk", (12, x0), (12, spot), None), ("jump", (12, spot), (13, spot), 0)]
    leg_t, leg_x0, jumped, settle = time.time(), None, False, 0.0
    end = time.time() + 3
    while plan and plan[0][0] == "walk" and time.time() < end:
        st.poll()
        plan, leg_t, leg_x0, jumped, settle = p._travel_step(plan, 12, p.me_x(), time.time(), leg_t, leg_x0, jumped,
                                                             settle)
        p.wait(tick)
    p.only()
    return round(game.now_x())


checks = []
for tick in (0.3, 0.45):
    got = [walk(2270, 2331, tick) for _ in range(3)]
    checks.append((f"off the rope at 2270, the jump's spot 2331, ticks {tick} s: stopped within 20 px of it every time "
                   f"(12's end at 2379)", [abs(x - 2331) <= 20 for x in got], [True] * 3))
got = walk(2230, 2331, 0.3)
checks.append(("from 101 px away, ticks 0.3 s: the same", abs(got - 2331) <= 20, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

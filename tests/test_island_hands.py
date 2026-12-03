"""new-to-fm/maple_island.py's hands (owner, 2026-12-03: "i want humanized inputs. so one thing that is unhuman is when
you move towards a snail or move in general with twitches of keyboard arrows"): Player.steer() and step() on a clock of
their own and keys that are only written down (no game), and a snail approach with the screen's jitter as on mini-4 :8;
input_review's numbers on a made-up key log. Prints each check and ends with "FAILURES: n"."""
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import input_review as ir  # noqa: E402
import maple_island as mi  # noqa: E402

TICK = 0.05   # (the fight's ~20 looks a second)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Keys:
    """game_io's key_down / key_up, written down with the clock's time."""

    def __init__(self, clock):
        self.clock, self.events = clock, []

    def key_down(self, k):
        self.events.append((self.clock.t, k, True))

    def key_up(self, k):
        self.events.append((self.clock.t, k, False))


class NoGame:
    def poll(self):
        return self


def player():
    clock = Clock()
    p = mi.Player.__new__(mi.Player)
    p.st, p.keys, p.hold_since, p.facing, p.walking = NoGame(), set(), {}, 1, 0
    p.init_hands(clock)
    p.gio = Keys(clock)

    def wait(s):
        clock.t += max(0.0, s)
    p.wait = wait
    return p, clock


def run(p, clock, wishes, urgent=False):
    """steer() each look with the wishes in turn (one a TICK)."""
    for w in wishes:
        p.steer(w, urgent)
        clock.t += TICK


def arrows(p):
    """[(key, down, up)] of the arrows pressed; one still down: up now."""
    done = ir.presses(p.gio.events)
    still = [(k, p.hold_since[k], p.clock()) for k in sorted(p.keys) if k in ("left", "right")]
    return sorted([q for q in done if q[0] in ("left", "right")] + still, key=lambda q: q[1])


random.seed(7)
checks = []

# --- a wish that flips every look (the screen's jitter, the old "coming" / stop-at-100 edge): the hands don't follow it
p, clock = player()
run(p, clock, [1, 0] * 50)
checks.append(("walk / stand flipping every look for 5 s: no arrow pressed", arrows(p), []))
p, clock = player()
run(p, clock, [1, -1] * 50)
checks.append(("right / left flipping every look: no arrow pressed", arrows(p), []))

# --- a steady wish: one press after a person's reaction, held, let go a reaction after the wish to stand
p, clock = player()
t0 = clock.t
run(p, clock, [1] * 20 + [0] * 20)
a = arrows(p)
checks.append(("1 s of right, then stand: one press", len(a), 1))
checks.append(("... pressed REACT_S after the wish (0.14-0.26 s)",
               mi.REACT_S[0] - TICK <= a[0][1] - t0 <= mi.REACT_S[1] + TICK, True))
checks.append(("... let go STOP_REACT_S after the wish to stand", 0.0 <= a[0][2] - (t0 + 1.0) <= mi.STOP_REACT_S[1] + TICK,
               True))

# --- a wish that comes and goes in 0.1 s: nothing; one that goes right after the press: held MIN_WALK_S anyway
p, clock = player()
run(p, clock, [1, 1, 0, 0, 0, 0, 0, 0])
checks.append(("right wanted 0.1 s: not pressed", arrows(p), []))
p, clock = player()
run(p, clock, [1] * 6)   # (pressed at ~0.15-0.3 s)
run(p, clock, [0] * 30)
a = arrows(p)
checks.append(("let go at once after the press: held MIN_WALK_S (0.28 s) at least", a[0][2] - a[0][1] >= mi.MIN_WALK_S[0],
               True))

# --- turning around: up, a gap, then the other
p, clock = player()
run(p, clock, [1] * 20 + [-1] * 30)
a = arrows(p)
checks.append(("right, then left: two presses", [k for k, _, _ in a], ["right", "left"]))
checks.append(("... left down REVERSE_GAP_S (0.22 s) or more after right went up", a[1][1] - a[0][2] >= mi.REVERSE_GAP_S[0],
               True))

# --- urgent stop (the swing, a platform's end): at once, but never a flick
p, clock = player()
run(p, clock, [1] * 6)
press = arrows(p)
run(p, clock, [0] * 10, urgent=True)
a = arrows(p)
checks.append(("urgent stop right after the press: up at ARROW_MIN_S (0.1 s) after it, not MIN_WALK_S",
               mi.ARROW_MIN_S <= a[0][2] - a[0][1] < mi.MIN_WALK_S[0], True))
checks.append(("... pressed once before it", len(press), 1))

# --- someone else's hold (a travel step) takes the arrows: no steering after it
p, clock = player()
run(p, clock, [1] * 20)
p.hold("right", False)
p.hold("left", True)
run(p, clock, [])
for _ in range(20):
    if p.steering:
        p.steer(p.wish, p.wish_urgent)
    clock.t += TICK
checks.append(("a travel step's own Left: kept (steering off)", ("left" in p.keys, p.steering), (True, False)))

# --- step() and turn(): a person's tap, after the other arrow's gap
p, clock = player()
run(p, clock, [1] * 12 + [0] * 12)
p.turn(-1)
a = arrows(p)
checks.append(("a turn after walking right: left, TURN_S long, REVERSE_GAP_S after right went up",
               (a[-1][0], mi.TURN_S[0] - 1e-9 <= a[-1][2] - a[-1][1] <= mi.TURN_S[1] * 1.15 + 1e-9,
                a[-1][1] - a[-2][2] >= mi.REVERSE_GAP_S[0] - 1e-9), ("left", True, True)))
p, clock = player()
p.step(1, 0.01)
a = arrows(p)
checks.append(("a step of 0.01 s: STEP_MIN_S (0.09 s) held", a[0][2] - a[0][1] >= mi.STEP_MIN_S - 1e-9, True))
taps = []
for _ in range(30):
    p, clock = player()
    p.tap("shift", 0.1)
    e = p.gio.events
    taps.append(round(e[1][0] - e[0][0], 3))
checks.append(("taps of 0.1 s: never all alike, 0.085-0.13 s", (len(set(taps)) > 20, min(taps) >= 0.085,
                                                                max(taps) <= 0.13 + 1e-9), (True, True, True)))

# --- a snail approach as on mini-4 :8: it comes at 40 px/s from 400 px, the screen's place for it jitters +-6 px each
#     look; the fight's wish each look is approach_go's; we walk 154 px/s while an arrow is down. The attack takes over
#     at START_PX (the fight's "ahead"): the run ends there.
for seed in range(5):
    random.seed(seed)
    p, clock = player()
    me, mob, vx, t_end = 0.0, 400.0, -40.0, clock.t + 20
    while clock.t < t_end:
        seen = mob - me + random.uniform(-6, 6)
        if 0 <= seen <= mi.START_PX:
            break
        go = mi.approach_go(seen, vx, p.walk_dir() == 1, p.stood_s(), p.patience)
        p.steer(1 if go else 0)
        me += mi.WALK_PX_S * TICK if "right" in p.keys else 0
        mob += vx * TICK
        clock.t += TICK
    a = arrows(p)
    checks.append((f"snail coming, seed {seed}: one walk to it, then stand and let it in (presses {len(a)}, the walk "
                   f"{a[0][2] - a[0][1] if a else 0:.2f} s, reached at {mob - me:.0f} px)",
                   (len(a), mob - me > 0), (1, True)))
for seed in range(5):   # (a snail that stays put 130 px off: stand a moment, then one walk in)
    random.seed(seed)
    p, clock = player()
    me, mob, t_end = 0.0, 130.0, clock.t + 20
    p.up_since["right"] = clock.t   # (we just stopped walking)
    while clock.t < t_end:
        seen = mob - me + random.uniform(-6, 6)
        if 0 <= seen <= mi.START_PX:
            break
        p.steer(1 if mi.approach_go(seen, 0, p.walk_dir() == 1, p.stood_s(), p.patience) else 0)
        me += mi.WALK_PX_S * TICK if "right" in p.keys else 0
        clock.t += TICK
    a = arrows(p)
    checks.append((f"snail standing 130 px off, seed {seed}: one walk in after PATIENCE_S, to the attack's reach "
                   f"({mob - me:.0f} px)", (len(a), mob - me <= mi.START_PX + 6), (1, True)))

# --- input_review on a made-up key log
ev = [(0.0, "right", True), (1.2, "right", False), (1.25, "left", True), (1.3, "left", False), (1.35, "left", True),
      (1.4, "left", False), (2.0, "c", True), (2.05, "c", False), (60.0, "z", True), (60.1, "z", False)]
r = ir.key_review(ev)
checks.append(("input_review: arrows, short ones, turn-arounds, stutters",
               (r["arrow presses"], r["arrows under 0.15 s"], r["turn-arounds within 0.5 s"],
                r["stutters (same arrow within 0.2 s)"]), (3, 2, 1, 1)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

"""new-to-fm/maple_island.py's pick-up (owner, 2026-12-03: "sometimes the coins aren't picked up. maybe due to lag";
"lets have the logic to pick everything up"; "i see you walking way past the item then walking back way past the
item"): Player.loot() walks onto the drop by a timed hold, then Z standing; our_drops() is every drop we may take.
Offline: a game of its own (walking at WALK_PX_S while an arrow is down; a pick-up only standing, Z down, within
PICK_RANGE px, as this client does: 4 crossings with Z held sent no pick-up on work-1 :5); our position from move
messages (every 0.5 s walking, one as we stop) read LAG_S late. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402

PICK_RANGE = 15   # (the game: no pick-up at 16 px, 2026-12-03 15:56:59)
TICK = 0.02


def game(drop_x, start_x, lag_s):
    """(player, state, game) with our true x walking by the keys and the move messages read lag_s late."""
    clock = types.SimpleNamespace(t=1000.0)
    st = types.SimpleNamespace(pos=(start_x, 0, 1, 1000.0), drops={7: {"x": drop_x, "y": 0, "mesos": True, "what": 5,
                                                                         "owner": 1, "t": 1000.0}},
                               hurt=[], mobs={}, me=1, poll=lambda: st)
    g = {"x": float(start_x), "msgs": [(1000.0, float(start_x))], "walking": False, "stops": []}
    p = mi.Player.__new__(mi.Player)
    p.st, p.keys, p.hold_since, p.facing, p.walking = st, set(), {}, 1, 0
    p.init_hands(lambda: clock.t)
    p.gio = types.SimpleNamespace(key_down=lambda k: None, key_up=lambda k: None)
    p.log, p.sent = (lambda m: None), (lambda op, t: [])

    def wait(s):
        end = clock.t + max(0.0, s)
        while clock.t < end:
            clock.t += TICK
            d = ("right" in p.keys) - ("left" in p.keys)
            g["x"] += d * mi.WALK_PX_S * TICK
            if d and clock.t - g["msgs"][-1][0] >= 0.5:   # (a move message every 0.5 s walking...)
                g["msgs"].append((clock.t, g["x"]))
            if g["walking"] and not d:                     # (... and one as we stop)
                g["msgs"].append((clock.t, g["x"]))
                g["stops"].append(g["x"])
            g["walking"] = bool(d)
            if not d and "z" in p.keys and 7 in st.drops and abs(g["x"] - drop_x) <= PICK_RANGE:
                st.drops.pop(7)
            sent, x = max((m for m in g["msgs"] if m[0] <= clock.t - lag_s), default=(1000.0, start_x))
            st.pos = (round(x), 0, 1, sent)
    p.wait = wait
    p.me_x = lambda: st.pos[0]
    mi.time.time = lambda: clock.t
    return p, st, g


checks = []
real_time = mi.time.time
try:
    for start, lag in ((900, 0.0), (900, 0.5), (1400, 0.5), (1240, 0.5), (1200, 0.5)):
        p, st, g = game(1235, start, lag)
        p.loot(7)
        far = max((abs(x - 1235) for x in g["stops"]), default=0)
        checks.append((f"from x {start}, position read {lag} s late: picked up, every stop within 20 px of it",
                       (7 not in st.drops, far <= 20), (True, True)))
    p, st, g = game(1235, 900, 0.5)
    st.mobs = {1: {"x": 905, "y": 0}}
    st.mob_x = lambda m: m["x"]
    p.loot(7)
    checks.append(("a snail at us before we're on it: left, and kept to try again", 7 in st.drops, True))
    # our_drops: ours, nobody's, anyone's after FFA_S; not another's fresh one
    p, st, g = game(0, 0, 0)
    now = mi.time.time()
    st.drops = {1: {"owner": 1, "t": now, "mesos": False}, 2: {"owner": 0, "t": now, "mesos": True},
                3: {"owner": 99, "t": now, "mesos": True}, 4: {"owner": 99, "t": now - mi.FFA_S - 1, "mesos": False}}
    checks.append(("every drop we may take: ours (an item too), nobody's, another's once free",
                   sorted(d for d, _ in p.our_drops()), [1, 2, 4]))
finally:
    mi.time.time = real_time

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

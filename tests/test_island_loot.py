"""new-to-fm/maple_island.py's pick-up (owner, 2026-12-03: "sometimes the coins aren't picked up. maybe due to lag. can
you fix the logic there"; "lets have the logic to pick everything up"): Player.loot() walks over the drop with Z held
and back if it's still there, so a position read late doesn't matter; our_drops() is every drop we may take. Offline:
a game of its own (walking at WALK_PX_S while an arrow is down, a pick-up when Z is down within PICK_RANGE px), the
position we read LAG_S behind it. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402

PICK_RANGE = 15   # (the game: no pick-up at 16 px, 2026-12-03 15:56:59)
TICK = 0.02


def game(drop_x, start_x, lag_s):
    """(player, state, game) with our true x walking by the keys and the x we read lag_s behind it."""
    clock = types.SimpleNamespace(t=1000.0)
    st = types.SimpleNamespace(pos=(start_x, 0, 1, 1000.0), drops={7: {"x": drop_x, "y": 0, "mesos": True, "what": 5,
                                                                         "owner": 1, "t": 1000.0}},
                               hurt=[], mobs={}, me=1, poll=lambda: st)
    g = {"x": float(start_x), "trail": [(1000.0, float(start_x))], "z_downs": 0}
    p = mi.Player.__new__(mi.Player)
    p.st, p.keys, p.hold_since, p.facing, p.walking = st, set(), {}, 1, 0
    p.init_hands(lambda: clock.t)

    def key_down(k):
        g["z_downs"] += k == "z"
    p.gio = types.SimpleNamespace(key_down=key_down, key_up=lambda k: None)
    p.log, p.sent = (lambda m: None), (lambda op, t: [])

    def wait(s):
        end = clock.t + max(0.0, s)
        while clock.t < end:
            clock.t += TICK
            d = ("right" in p.keys) - ("left" in p.keys)
            g["x"] += d * mi.WALK_PX_S * TICK
            g["trail"].append((clock.t, g["x"]))
            if "z" in p.keys and 7 in st.drops and abs(g["x"] - drop_x) <= PICK_RANGE:
                st.drops.pop(7)
            seen = next(x for t, x in reversed(g["trail"]) if t <= clock.t - lag_s) if clock.t - lag_s > 1000 else start_x
            st.pos = (round(seen), 0, 1, clock.t)
    p.wait = wait
    p.me_x = lambda: st.pos[0]
    mi.time.time = lambda: clock.t
    return p, st, g


checks = []
real_time = mi.time.time
try:
    for start, lag in ((900, 0.0), (900, 0.5), (1400, 0.5), (1240, 0.5)):
        p, st, g = game(1235, start, lag)
        p.loot(7)
        checks.append((f"from x {start}, position read {lag} s late: picked up", 7 not in st.drops, True))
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

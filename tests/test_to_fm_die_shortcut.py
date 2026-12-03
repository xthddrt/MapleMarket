"""maple_island.Player.die_and_revive, the owner's shortcut to the town on 10001020 (walk into the mobs until HP is 0,
REVIVE IN TOWN): a mob up a ledge is reached by the terrain first, then walked into (owner, 2026-12-03, mini-4 :8 under
the map's first ledge for 2 min while the pigs walked above: "there are ledges why isn't it jumping. fix that"). The
terrain, the keys and the packets are stand-ins: no game. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402

TOWN = 100000000


class Terrain:
    """Two platforms: 1 on the ground (footholds 10-19), 2 a ledge above it (20-29); each reaches the other."""
    plat_of = {**{f: 1 for f in range(10, 20)}, **{f: 2 for f in range(20, 30)}}

    def platform_at(self, x, y, below=True, tol=3):
        return None

    def path(self, start, goal, penalty=None):
        return [("walk", goal[1])]

    def seconds(self, steps):
        return 1.0


def run(mob_fh, mob_x=600, mob_y=-60):
    """The shortcut with us on the ground at x 200 and one mob on foothold mob_fh: what it did, what it said, its map."""
    mob = {"x": mob_x, "y": mob_y, "fh": mob_fh, "t": time.time()}

    class State:
        map, top_hp = 10001020, 248
        stats = {"hp": 68, "max_hp": 248}
        pos = (200, 0, 11, time.time())
        mobs = {7: mob}
        hurt = []

        def poll(self):
            return self

        def mob_x(self, m):
            return m["x"]
    st, did, said = State(), [], []
    p = object.__new__(mi.Player)   # (no game: no keys let go, no signal handler)
    p.st, p.log = st, said.append
    p.keys, p.hold_since = set(), {}
    p.init_hands()   # (the steering's state: the walk into the mob is steer()'s)
    for name in ("release_all", "only", "tap"):
        setattr(p, name, lambda *a, **k: None)
    p.wait = lambda s: None
    p.me_x = lambda: st.pos[0]

    def walk_to(pid, tx, near=12, limit_s=120, via=(), up_px=0):
        did.append(("walk_to", pid, tx))
        st.pos = (tx - 20, -60, 21, time.time())   # (on the ledge, short of the mob: walk_to stops within near)
        return True
    p.walk_to = walk_to

    def hold(key, on):   # (into the mob on our platform: hurt, then dead)
        here = Terrain.plat_of.get(st.pos[2])
        if on and here == Terrain.plat_of.get(mob_fh):
            did.append(("into the mob", key))
            st.stats["hp"] = 0
    p.hold = p._hold = hold   # (_hold: steer()'s own presses)

    def click(point):   # (REVIVE IN TOWN)
        st.map = TOWN
    p.click = click
    p.wait_map = lambda old, s=0: st.map if st.map != old else None
    real, mi.terrain.terrain = mi.terrain.terrain, lambda m: Terrain()
    try:
        new = p.die_and_revive(limit_s=5)
    finally:
        mi.terrain.terrain = real
    return did, said, new


checks = []
did, said, new = run(mob_fh=21)
checks.append(("a pig on the ledge above: onto its ledge by the terrain, then into it, dead, revived in town",
               (did, new), ([("walk_to", 2, 600), ("into the mob", "right")], TOWN)))
checks.append(("... and it says where it's going", any("platform 2" in s for s in said), True))
did, said, new = run(mob_fh=12, mob_x=100, mob_y=0)
checks.append(("a mob on our own platform, to the left: straight into it, no walk_to",
               (did, new), ([("into the mob", "left")], TOWN)))
did, said, new = run(mob_fh=25, mob_x=150)
checks.append(("a mob on the ledge though nearly overhead: onto the ledge first all the same",
               did[0], ("walk_to", 2, 150)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

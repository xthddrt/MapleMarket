"""maple_island.Player.to_fm after a death on the way (owner, 2026-12-03: "it should never heal while in southperry. it
should always go straight to shanks if it is in southperry"): revived in Southperry, Shanks at once and the rest to full
HP in Lith Harbor; revived anywhere else, the rest there first (owner, 2026-11-28: "when you die immediately press
revive and wait for hp to heal up before going again"). The player's keys, clicks and the packets are stand-ins: no game.
Prints each check and ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402

FM = 80002000


def run(died_on, revived_on):
    """to_fm from a death on map died_on, revived on map revived_on: what it did, in order, and its result."""
    class State:
        map, top_hp = died_on, 248
        stats = {"hp": 0, "max_hp": 248, "mesos": 200, "ap": 0}

        def poll(self):
            return self
    st, did = State(), []
    p = object.__new__(mi.Player)   # (no game: no keys let go, no signal handler)
    p.st, p.log = st, lambda s: did.append(("log", s))
    p.release_all = lambda: None
    p.wait = lambda s: None
    p.npc_button = lambda which: None   # (no NPC box open: to_fm's close_npc_box has nothing to do)

    def click(point):   # (REVIVE IN TOWN)
        st.map, st.stats["hp"] = revived_on, 50
    p.click = click
    p.wait_map = lambda old, s=0: st.map if st.map != old else None

    def heal_full(limit_s=300):
        did.append(("rest", st.map))
        st.stats["hp"] = st.stats["max_hp"]
        return True
    p.heal_full = heal_full

    def talk_shanks():
        did.append(("shanks", st.map, st.stats["hp"]))
        st.map = mi.HEAL_TOWN   # (the ship to Lith Harbor)
        return st.map
    p.talk_shanks = talk_shanks

    def go_portal(name):
        did.append(("portal", st.map, name))
        st.map = FM   # (the rest of the way, in one)
        return st.map
    p.go_portal = go_portal
    result = p.to_fm()
    return [d for d in did if d[0] != "log"], [d[1] for d in did if d[0] == "log"], result


checks = []
did, said, result = run(50, mi.SOUTHPERRY)
checks.append(("died on map 50, revived in Southperry: Shanks at once (50 HP), the rest in Lith Harbor, then on to the FM",
               (did, result), ([("shanks", mi.SOUTHPERRY, 50), ("rest", mi.HEAL_TOWN), ("portal", mi.HEAL_TOWN, "east00")],
                               "fm")))
checks.append(("... no rest in Southperry", ("rest", mi.SOUTHPERRY) in did, False))
checks.append(("... and it says so", any("straight to Shanks" in s for s in said), True))
did, said, result = run(10000010, mi.HEAL_TOWN)
checks.append(("died past Lith Harbor, revived there: the rest first, then on",
               (did[:1], result), ([("rest", mi.HEAL_TOWN)], "fm")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

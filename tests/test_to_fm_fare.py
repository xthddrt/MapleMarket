"""maple_island.Player.to_fm without Shanks's fare, an NPC box left open, and our name tag's picture checked
(mini-9 :5, 2026-12-04). A reconnect put a new character in Southperry with ~0 mesos and the Maple Administrator's
controls guide open: the walk to Shanks went nowhere three times (owner: "theres a popup? ... add that to new to fm logic
for those popups"; "if it has too few mesos for shanks it should run back to the map in the portal to its left and keep
going until it reaches snails map and gets the 150 mesos ... or you can just go 1 map back and attack those red and blue
snails and shrooms"). Its name tag's picture was the minimap's edge, so the fight stood among snails it didn't see
(owner: "make sure the screenvision works on the pcs going forward"). And to_fm after a death on the way (owner,
2026-12-03: "it should never heal while in southperry. it should always go straight to shanks if it is in southperry"):
revived in Southperry, Shanks at once and the rest to full HP in Lith Harbor; in Henesys, no rest (no mobs from there to the
FM); revived anywhere else, the rest there first
(owner, 2026-11-28: "when you die immediately press revive and wait for hp to heal up before going again"). The player's
keys, clicks and the packets are stand-ins: no game. Prints each check and ends with "FAILURES: n"."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402

FM = 80002000
PORTALS = {(60, "west00"): 50, (50, "west00"): 42, (42, "east00"): 50, (50, "east01"): 60}


def run(start_map, mesos, fare_on=(), shanks_takes=None, box_open=0):
    """to_fm from start_map with mesos (None: unknown, as after a reconnect's login). fare_on: the maps where a fight
    earns the fare. shanks_takes: whether Shanks's talk works (default: when the mesos are known and >= 150).
    box_open: how many looks an NPC box stays open (closed by a click). What it did, its log, its result."""
    class State:
        map, top_hp = start_map, 50
        stats = {"hp": 50, "max_hp": 50, "ap": 0}
        if mesos is not None:
            stats["mesos"] = mesos

        def poll(self):
            return self
    st, did, box = State(), [], [box_open]
    p = object.__new__(mi.Player)   # (no game: no keys let go, no signal handler)
    p.st, p.log = st, lambda s: did.append(("log", s))
    p.release_all = lambda: None
    p.wait = lambda s: None
    p.tap = lambda key, hold=0.08: did.append(("key", key))
    p.npc_button = lambda which: (920, 523) if box[0] > 0 else None

    def click(point):
        did.append(("click", point))
        box[0] = max(0, box[0] - 1)
    p.click = click
    p.heal_full = lambda limit_s=300: True

    def fight(minutes=10.0, until_mesos=None, **kw):
        did.append(("fight", st.map, minutes))
        if st.map in fare_on:
            st.stats["mesos"] = 160
            return True
        return False
    p.fight = fight

    def talk_shanks():
        did.append(("shanks", st.map))
        ok = shanks_takes if shanks_takes is not None else st.stats.get("mesos", 0) >= mi.SHIP_MESOS
        if not ok:
            return None
        st.map = mi.HEAL_TOWN
        return st.map
    p.talk_shanks = talk_shanks

    def go_portal(name):
        did.append(("portal", st.map, name))
        st.map = PORTALS.get((st.map, name), FM)   # (past Lith Harbor: the rest of the way, in one)
        return st.map
    p.go_portal = go_portal
    result = p.to_fm()
    return [d for d in did if d[0] != "log"], [d[1] for d in did if d[0] == "log"], result


checks = []

# --- a popup: closed first, then on
did, said, result = run(mi.SOUTHPERRY, 200, box_open=1)
checks.append(("an NPC box open at the start: OK clicked where it stands, then Shanks", (did[:2], result),
               ([("click", (920, 523)), ("shanks", mi.SOUTHPERRY)], "fm")))
checks.append(("... and it says so", any("NPC box was open" in s for s in said), True))
did, said, result = run(mi.SOUTHPERRY, 200, box_open=5)
checks.append(("an NPC box two clicks don't close: Esc", ("key", "esc") in did, True))

# --- Southperry short of the fare, mesos known: one map back first, its mobs, then Shanks
did, said, result = run(mi.SOUTHPERRY, 40, fare_on=(50,))
checks.append(("Southperry with 40 mesos: west to map 50, the fare there, back east to Shanks, on to the FM",
               (did, result),
               ([("portal", 60, "west00"), ("fight", 50, mi.FARE_MINUTES[50]), ("portal", 50, "east01"),
                 ("shanks", 60), ("portal", mi.HEAL_TOWN, "east00")], "fm")))

# --- mesos unknown (a reconnect): Shanks tried, then back; map 50 short of it: on west to the snails
did, said, result = run(mi.SOUTHPERRY, None, fare_on=(42,))
checks.append(("Southperry, mesos unknown, Shanks says no: map 50 then the snails (42), back east to Shanks",
               (did, result),
               ([("shanks", 60), ("portal", 60, "west00"), ("fight", 50, mi.FARE_MINUTES[50]), ("portal", 50, "west00"),
                 ("fight", 42, 40), ("portal", 42, "east00"), ("portal", 50, "east01"), ("shanks", 60),
                 ("portal", mi.HEAL_TOWN, "east00")], "fm")))
did, said, result = run(mi.SOUTHPERRY, 200, shanks_takes=False)
checks.append(("Shanks says no with the fare known in hand: stuck, not back for it", result, "stuck on map 60 (shanks)"))
did, said, result = run(mi.SOUTHPERRY, None)
checks.append(("no fare anywhere: 'not enough mesos', after map 50 and the snails", (did[-1], result),
               (("fight", 42, 40), "not enough mesos")))

# --- started on a snail map other than 40 (the owner brought it there): the fare first
did, said, result = run(42, None, fare_on=(42,))
checks.append(("started on snail map 42, mesos unknown: the fare there first", did[0], ("fight", 42, 40)))

# --- our name tag's picture
def tag(h, w, white_rows=(), text=True):
    t = np.full((h, w), 40, np.uint8)
    if text:
        t[3:h - 3, 2:w - 2:3] = 255   # (letters' strokes)
    for r in white_rows:
        t[r, :] = 255
    return t


checks.append(("a name tag, 16 x 43 ('Mini9A'): kept", mi.tag_ok(tag(16, 43)), True))
checks.append(("a 4-letter name's tag, 14 x 28: kept", mi.tag_ok(tag(14, 28)), True))
checks.append(("a chat line, 12 x 191: not a tag", mi.tag_ok(tag(12, 191)), False))
checks.append(("the minimap's dark map over its white frame, 12 x 60: not a tag",
               mi.tag_ok(tag(12, 60, white_rows=(10, 11), text=False)), False))
checks.append(("all dark (a fading screen): not a tag", mi.tag_ok(tag(12, 45, text=False)), False))
checks.append(("learn_tag reads a strip narrower than the shortest name's tag (~30 px)", 2 * mi.TAG_STRIP_PX < 30, True))


# --- a death on the way (was tests/test_to_fm_revive.py)
def revive(died_on, revived_on):
    """to_fm from a death on map died_on, revived on map revived_on: what it did, in order, its log and its result."""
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


did, said, result = revive(50, mi.SOUTHPERRY)
checks.append(("died on map 50, revived in Southperry: Shanks at once (50 HP), the rest in Lith Harbor, then on to the FM",
               (did, result), ([("shanks", mi.SOUTHPERRY, 50), ("rest", mi.HEAL_TOWN), ("portal", mi.HEAL_TOWN, "east00")],
                               "fm")))
checks.append(("... no rest in Southperry", ("rest", mi.SOUTHPERRY) in did, False))
checks.append(("... and it says so", any("straight to Shanks" in s for s in said), True))
did, said, result = revive(10000010, mi.HEAL_TOWN)
checks.append(("died past Lith Harbor, revived there: the rest first, then on",
               (did[:1], result), ([("rest", mi.HEAL_TOWN)], "fm")))
did, said, result = revive(10001030, mi.HENESYS)
checks.append(("died on 10001030, revived in Henesys: no rest, straight in (no mobs from there to the FM; owner 2026-12-11)",
               (did, result), ([("portal", mi.HENESYS, "in00")], "fm")))
checks.append(("... and it says so", any("revived in Henesys" in s and "no rest" in s for s in said), True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got}\n       want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

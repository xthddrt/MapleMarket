"""Where in a Free Market room one more store fits, from the game's own map and the stores standing in it (owner,
2026-11-25).

The rule, read off 35,906 looks at rooms 1-20 in the packet recordings of 2026-11-18..25 (620,348 store sightings, each
with its owner's exact place on the map; research/spotfind/V3_NOTES.md): a store's owner stands
  - on one of the map's floors (research/spotfind/results/fm_maps.json, from the game's map file: 99.99%),
  - EDGE px or more inside the map's left and right limits (no store ever past it),
  - PORTAL px or more sideways from every portal and arrow landing within REACH in height (13,044 stores at exactly
    70 px, 171 sightings nearer: 0.03%),
  - GAP px or more sideways from every other store within REACH in height (4,184 neighbours at exactly 120 px, 20
    nearer of 360,574 pairs; floors 60, 90 and 120 px apart keep it, floors 180 px apart or more don't).
Balloons and booths alike, every room, every channel. Nothing else is in it: no screen, no learned places.

A free stretch is a run of places on one floor where a store could open now; how many stores fit in a room altogether:
research/spotfind/v3_draft/room_space.py. Pure Python, about 0.1 ms a room."""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
MAPS = os.path.join(ROOT, "research", "spotfind", "results", "fm_maps.json")
GAP = 120      # two stores within REACH in height: this far apart sideways at least
PORTAL = 70    # a store and a portal within REACH in height: this far apart sideways at least
EDGE = 20      # a store: this far inside the map's left and right limits at least
REACH = 150    # "within reach in height": under this (anything from 121 to 179 says the same in these maps)
WIDTH = 16     # a spot: a free stretch at least this long (store.NARROW_PX: the walk lands within about +-8 px)
_M = {}


def rooms():
    if not _M:
        _M.update({int(k): v for k, v in json.load(open(MAPS, encoding="utf-8")).items()})
    return _M


def _cut(runs, lo, hi):
    """The runs [(a, b)] (whole px, both ends in) without lo..hi."""
    out = []
    for a, b in runs:
        if hi < a or lo > b:
            out.append((a, b))
            continue
        if a < lo:
            out.append((a, lo - 1))
        if hi < b:
            out.append((hi + 1, b))
    return out


def standable(room):
    """{floor y: [(x from, x to)]} where a store can stand in the room when it is empty."""
    m = rooms()[room]
    out = {}
    for y, a, b in m["floors"]:
        runs = [(max(a, m["limits"][0] + EDGE), min(b, m["limits"][1] - EDGE))]
        for px, py in m["portals"]:
            if abs(py - y) < REACH:
                runs = _cut(runs, px - PORTAL + 1, px + PORTAL - 1)
        out[y] = [r for r in runs if r[0] <= r[1]]
    return out


def free(room, stores):
    """[(floor y, x from, x to)]: the free stretches with the stores [(x, y), ...] standing, floors from the top, each
    from the left."""
    out = []
    for y, runs in sorted(standable(room).items()):
        for sx, sy in stores:
            if abs(sy - y) < REACH:
                runs = _cut(runs, sx - GAP + 1, sx + GAP - 1)
        out += [(y, a, b) for a, b in runs]
    return out


DOOR_NEAR = 200   # a door spot: on the door's floor, this near the door sideways (the 2 store places nearest it on
#                   either side: 70 and 190 px away; owner, 2026-11-26)
# The channels by the people found inside their stores (1.00: the average channel): 8,998 sightings in the 243,299
# stores our scrapers opened 2026-11-18..26, the store's size and floor and the room held (V3_NOTES.md, "traffic").
# "Best channels" in the store search (store.door_places) is this order.
CHANNEL_TRAFFIC = {
    1: 1.36, 2: 1.69, 3: 1.02, 4: 1.06, 5: 1.04, 6: 0.95, 7: 0.88, 8: 0.94, 9: 0.97, 10: 0.94, 11: 0.96,
    12: 0.94, 13: 0.98, 14: 0.97, 15: 0.87, 16: 1.01, 17: 0.94, 18: 0.89, 19: 0.98, 20: 1.03, 21: 0.95, 22: 1.04,
    23: 0.92, 24: 0.93, 25: 1.04, 26: 0.88, 27: 0.99, 28: 0.97, 29: 1.03, 30: 1.11, 31: 0.99, 32: 0.98, 33: 0.88,
    34: 0.99, 35: 1.08, 36: 1.00, 37: 0.92, 38: 1.06, 39: 0.97, 40: 1.05}


def door_spot(room, stores):
    """How far from the door (px sideways) the nearest free door spot is, with the stores [(x, y), ...] standing: a
    place on the door's floor within DOOR_NEAR of the door, in a free stretch at least WIDTH long. None: no door
    spot is free (or the map file doesn't have the room)."""
    if room not in rooms():
        return None
    dx, dy = rooms()[room]["door"]
    far = [max(a - dx, dx - b, 0) for y, a, b in free(room, stores) if y == dy and b - a >= WIDTH]
    return min((d for d in far if d <= DOOR_NEAR), default=None)


def self_check():
    s = standable(7)
    assert s[975] == [(-290, 391)] and s[1185] == [(-346, 421), (561, 563)], s          # (as the stores stand: V3_NOTES.md)
    assert s[1425] == [(-113, -20), (120, 203)] and s[1515][0] == (-668, -508) and s[1515][-1] == (600, 758), s
    assert (1515, -19, 119) not in free(7, []) and all(a > 119 or b < -19 for y, a, b in free(7, []) if y == 1515)
    full = [(x, 975) for x in range(-290, 392, 120)]
    assert not [r for r in free(7, full) if r[0] == 975] and len([r for r in free(7, full[:-1]) if r[0] == 975]) == 1
    assert (975, -170, -170) in free(7, [(-290, 975), (-50, 975)])                      # (240 px between two: one place)
    assert not [r for r in free(7, [(-290, 975), (-51, 975)]) if r[0] == 975 and r[2] < -51]   # (239: none)
    assert rooms()[1]["door"] == [793, 34] and rooms()[7]["door"] == [50, 1425]
    assert door_spot(1, []) == 70 and door_spot(7, []) == 70 and door_spot(21, []) is None
    assert door_spot(1, [(723, 34), (863, 34)]) == 190                       # (the nearest two taken: the next two)
    assert door_spot(1, [(603, 34), (723, 34), (863, 34), (983, 34)]) is None   # (all four taken)
    assert door_spot(1, [(603, 34), (863, 34), (793, -146)]) is None         # (the tree's step above is 180 px up: no matter;
    assert door_spot(1, [(483, 34), (863, 34), (640, -86)]) is None          #  the step 120 px up blocks 521..759)
    assert door_spot(7, [(120, 1425)]) == 70 and door_spot(7, [(120, 1425), (-60, 1515)]) is None   # (the floor below blocks)
    assert len(CHANNEL_TRAFFIC) == 40 and max(CHANNEL_TRAFFIC, key=CHANNEL_TRAFFIC.get) == 2
    print("room_space self-check ok")


if __name__ == "__main__":
    self_check()

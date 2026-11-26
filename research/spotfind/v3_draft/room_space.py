"""How many more stores fit in a Free Market room, from the game's own map and the stores standing in it (owner,
2026-11-25: "improve your algorithm of deciding what is the number of free spots in a room based on real data of all
people in rooms. and what can be a space ... a simple fast tunable model").

The rule, read off 35,906 looks at rooms 1-20 in the packet recordings of 2026-11-18..25 (620,348 store sightings, each
with its owner's exact place on the map; research/spotfind/packet_looks.py, README "v3"): a store's owner stands
  - on one of the map's floors (research/spotfind/results/fm_maps.json, from the game's map file: 99.99%),
  - EDGE px or more inside the map's left and right limits (no store ever past it),
  - PORTAL px or more sideways from every portal and arrow landing within REACH in height (13,044 stores at exactly
    70 px, 171 sightings nearer: 0.03%),
  - GAP px or more sideways from every other store within REACH in height (4,184 neighbours at exactly 120 px, 20
    nearer of 360,574 pairs; floors 60, 90 and 120 px apart keep it, floors 180 px apart or more don't).
Balloons and booths alike, every room, every channel. Nothing else is in it: no screen, no learned places.

A free stretch is a run of places on one floor where a store could open now. It holds 1 + (its length - WIDTH) //
(GAP + WIDTH) stores: WIDTH is the room each store is given to land in (the walk to a spot ends a few px off; 0: the
most that fit to the pixel). Pure Python, about 0.1 ms a room."""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
MAPS = os.path.join(ROOT, "research", "spotfind", "results", "fm_maps.json")
GAP = 120      # two stores within REACH in height: this far apart sideways at least
PORTAL = 70    # a store and a portal within REACH in height: this far apart sideways at least
EDGE = 20      # a store: this far inside the map's left and right limits at least
REACH = 150    # "within reach in height": under this (anything from 121 to 180 says the same in these maps)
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


def standable(room, portal=None, edge=None, reach=None):
    """{floor y: [(x from, x to)]} where a store can stand in the room when it is empty."""
    portal, edge, reach = (PORTAL if portal is None else portal, EDGE if edge is None else edge,
                           REACH if reach is None else reach)
    m = rooms()[room]
    out = {}
    for y, a, b in m["floors"]:
        runs = [(max(a, m["limits"][0] + edge), min(b, m["limits"][1] - edge))]
        for px, py in m["portals"]:
            if abs(py - y) < reach:
                runs = _cut(runs, px - portal + 1, px + portal - 1)
        out[y] = [r for r in runs if r[0] <= r[1]]
    return out


def free(room, stores, gap=None, reach=None, **kw):
    """[(floor y, x from, x to)]: the free stretches with the stores [(x, y), ...] standing, floors from the top, each
    from the left."""
    gap, reach_ = GAP if gap is None else gap, REACH if reach is None else reach
    out = []
    for y, runs in sorted(standable(room, reach=reach, **kw).items()):
        for sx, sy in stores:
            if abs(sy - y) < reach_:
                runs = _cut(runs, sx - gap + 1, sx + gap - 1)
        out += [(y, a, b) for a, b in runs]
    return out


def spots(room, stores, width=None, gap=None, reach=None, **kw):
    """[(x, floor y, the stretch's length)]: the stores that fit in the room now, together: placed from the left,
    each given `width` px to land in, each then keeping the next ones away like any store."""
    width, gap_, reach_ = (WIDTH if width is None else width, GAP if gap is None else gap,
                           REACH if reach is None else reach)
    runs = [r for r in free(room, stores, gap=gap, reach=reach, **kw) if r[2] - r[1] >= width]
    out = []
    while runs:
        y, a, b = min(runs, key=lambda r: (r[1], r[0]))
        out.append((a + width // 2, y, b - a))
        nxt = []
        for fy, fa, fb in runs:
            for ra, rb in (_cut([(fa, fb)], a - gap_ + 1, a + width + gap_ - 1) if abs(fy - y) < reach_ else [(fa, fb)]):
                if rb - ra >= width:
                    nxt.append((fy, ra, rb))
        runs = nxt
    return out


def count(room, stores, **kw):
    """The free store spots of the room, or None for a room the map file doesn't have."""
    return len(spots(room, stores, **kw)) if room in rooms() else None


# How fast a row sells at a spot, against the average spot (1.00), from what sold in 205,205 packet-read stores of
# 2026-11-18..25 (each row against its item, its price and the store's age; fitted on the first 60% of the days, on the
# later 40% its fifths came out 0.94, 0.97, 0.99, 1.01, 1.08 for 0.94, 0.96, 0.99, 1.02, 1.07 predicted):
# crowding is what counts (about 1% a store), then the floor; how near the door a spot is counts for nothing, and
# room 1 and channels 1-9 sell slowest (the fullest). research/spotfind README "v3: what a spot is worth".
VALUE = (1.305, -0.0084, -0.0080)   # 1 + ... x the channel's usual stores a room + ... x the stores in the room now
FLOOR_VALUE = {975: 0.98, -416: 0.98, -445: 0.98, 1185: 1.0, -206: 1.0}   # the top floor, one floor up; the others:
DOOR_FLOOR_VALUE = 1.013                                                    # the door's floor and the ones beside it


def value(floor_y, stores, channel_usual):
    """A spot's worth (1.00: the average spot): on the floor at floor_y, in a room of `stores` stores now, on a
    channel whose rooms hold channel_usual stores on average."""
    return (VALUE[0] + VALUE[1] * channel_usual + VALUE[2] * stores) * FLOOR_VALUE.get(floor_y, DOOR_FLOOR_VALUE)


def self_check():
    assert 0.93 < value(1515, 22, 22) < 0.97 < 1.03 < value(1515, 16, 15) < 1.07 and value(975, 16, 15) < value(1185, 16, 15)
    s = standable(7)
    assert s[975] == [(-290, 391)] and s[1185] == [(-346, 421), (561, 563)], s          # (as the stores stand: README v3)
    assert s[1425] == [(-113, -20), (120, 203)] and s[1515][0] == (-668, -508) and s[1515][-1] == (600, 758), s
    assert (1515, -19, 119) not in free(7, []) and all(a > 119 or b < -19 for y, a, b in free(7, []) if y == 1515)
    assert count(7, [], width=0) == sum(1 + (b - a) // GAP for runs in s.values() for a, b in runs) - 2   # (the rock's
    # two stretches and the bottom floor's under them are one place each: 90 px apart in height)
    full = [(x, 975) for x in range(-290, 392, 120)]
    assert not [r for r in free(7, full) if r[0] == 975] and len([r for r in free(7, full[:-1]) if r[0] == 975]) == 1
    assert (975, -170, -170) in free(7, [(-290, 975), (-50, 975)])                      # (240 px between two: one place)
    assert not [r for r in free(7, [(-290, 975), (-51, 975)]) if r[0] == 975 and r[2] < -51]   # (239: none)
    assert [x for x, y, _ in spots(7, [], width=0) if y == 975] == [-290, -170, -50, 70, 190, 310]
    assert count(21, []) is None and count(1, [], width=0) > count(1, [], width=16) > 20
    print("room_space self-check ok")


if __name__ == "__main__":
    self_check()

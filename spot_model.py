"""The v2 store-spot model in the live store search (owner, 2026-10-13: "use the v2 model in the live store search").
Everything here comes from research/spotfind (results/spot_model_v2_2026-10-13.json: learned from 5,162 complete
crawls, no hand-made spot rules; README there):
  - the spacing: a place is blocked by a store whose sign is within exclusion(|dy|) sideways: 120 px for stores under
    ~150 px apart in height, none beyond (booths and balloons alike);
  - each room's floors: where a store can stand at all: from the room's first store sign to its last on that floor,
    outside the no-store zones (portals, their landing spots, the entrance: no owner within ~69 px), at a place stores
    have stood (ever_stood), taken at least take_rate_threshold of the times it was free.
Coordinates are the room's entrance view, as the crawls see it (sign points; our own sign = our name tag + store.
SIGN_FROM_TAG). Places are scored where the model was learned: x 130-1236 (stores just past the screen's edge can't
be seen).
"""
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(ROOT, "research", "spotfind", "results", "spot_model_v2_2026-10-13.json")
FLOOR_TOL = 30   # px: a sign this close in height to a floor's is on it
_M = {}


def model():
    if "m" not in _M:
        _M["m"] = json.load(open(MODEL, encoding="utf-8"))
        _M["mask"] = {}
    return _M["m"]


def layout(room):
    return "A" if room <= 6 else "B"


def floor_index(room, sign_y):
    """The model's floor (index) for a sign height in room's entrance view, or None."""
    ys = model()["floors_sign_y"][layout(room)]
    b = int(np.argmin([abs(y - sign_y) for y in ys]))
    return b if abs(ys[b] - sign_y) <= FLOOR_TOL else None


def censored(room, b):
    return f"{layout(room)}{b}" in model()["censored_floors"]


def exclusion(dy):
    """The learned sideways spacing for two stores |dy| apart in height."""
    ex = model()["exclusion_dx_by_dy_10px"]
    return float(ex[min(int(abs(dy)) // 10, len(ex) - 1)])


def _allowed_mask(room, b):
    """[x 0..1365] -> True where a store can stand on that floor of that room (span, zones, support, take rate)."""
    key = (room, b)
    if key in _M.get("mask", {}):
        return _M["mask"][key]
    m = model()
    fk = f"{layout(room)}{b}"
    mask = np.zeros(1366, bool)
    z = m["zones"].get(fk)
    grid = np.array(m["grid_x"])
    tr, ever = m["take_rate"].get(fk), m["ever_stood"].get(fk)
    if z and tr is not None and ever is not None:
        lo, hi = z.get("rooms_from_to", {}).get(str(room), z["stores_from_to"])
        xs = np.arange(1366)
        i = np.clip(np.round((xs - grid[0]) / (grid[1] - grid[0])).astype(int), 0, len(grid) - 1)
        mask = (xs >= lo) & (xs <= hi) & (xs >= grid[0]) & (xs <= grid[-1] + 1) \
            & (np.array(ever)[i] > 0) & (np.array(tr)[i] >= m["take_rate_threshold"])
        for zone in z["zones"]:
            z0, z1 = zone.get("by_room", {}).get(str(room), (zone["x0"], zone["x1"]))
            mask[max(0, z0):z1 + 1] = False
    _M["mask"][key] = mask
    return mask


def allowed(room, sign_y, x):
    """True if a store can stand with its sign at x on the floor at sign_y in room (no other store considered)."""
    b = floor_index(room, sign_y)
    if b is None or not 0 <= int(round(x)) < 1366:
        return False
    return bool(_allowed_mask(room, b)[int(round(x))])


def take_rate(room, sign_y, x):
    b = floor_index(room, sign_y)
    if b is None:
        return 0.0
    m = model()
    grid = m["grid_x"]
    tr = m["take_rate"].get(f"{layout(room)}{b}")
    if tr is None:
        return 0.0
    i = int(min(max(round((x - grid[0]) / (grid[1] - grid[0])), 0), len(grid) - 1))
    return float(tr[i])


def free_spots(room, sign_y, signs, slack=0, bad=(), bad_tol=10):
    """The places a store could open on the floor at sign_y now: allowed (allowed_mask) and no sign within the learned
    exclusion (+ slack px). One place per free stretch, its middle; [(sign x, take rate, stretch width px)], most often
    taken first. signs: [(x, y)] seen now (entrance view, camera-corrected); bad: sign x positions the game refused
    before (skipped within bad_tol)."""
    b = floor_index(room, sign_y)
    if b is None:
        return []
    free = _allowed_mask(room, b).copy()
    xs = np.arange(1366)
    for sx, sy in signs:
        lim = exclusion(sign_y - sy)
        if lim > 0:
            free &= np.abs(xs - sx) >= lim + slack
    for bx in bad:
        free[max(0, int(bx) - bad_tol):int(bx) + bad_tol + 1] = False
    idx = np.nonzero(free)[0]
    if not len(idx):
        return []
    runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
    out = [(int(r[len(r) // 2]), take_rate(room, sign_y, r[len(r) // 2]), int(r[-1] - r[0] + 1)) for r in runs]
    return sorted(out, key=lambda t: -t[1])


def near_stores(stores_dx_dy):
    """Of the stores measured from where we stand ([dx, dy] from our sign), those inside the learned exclusion."""
    return [(dx, dy) for dx, dy in stores_dx_dy if abs(dx) < exclusion(dy)]

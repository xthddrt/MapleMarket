"""A map's ground from the game's own map file, and the quickest way across it for a walking, jumping and climbing
character (owner, 2026-11-27: "to optimally find mobs to attack you should read packet to see where its at and see the
terrain leading to it and then making an optimal path towards it"; the first maple_island.py).

The map file (Data/Map/Map/Map<first digit>/Map<d>_000.wz, image <map id, 9 digits>.img): footholds (segments joined by
prev/next; a vertical one is a wall), ladders and ropes (x, top y1, bottom y2), portals, the map's limits. Our move
messages name the foothold we stand on (the file's ids: y within 0.7 px on all 646 of the owner's Maple Island
readings); 65520 and up are ladders, ropes and the air, 0 the air.

A platform: footholds joined end to end without a wall between. The ways from one to another, each with its time:
walk along it; walk off an end and fall to what's below; jump up onto a platform at most JUMP_UP px higher that
overlaps or lies within JUMP_ACROSS px sideways; climb a ladder or rope up or down; drop through (Down + jump). The
quickest path: Dijkstra over the platforms' ends, the ladders' feet and tops, the jump spots, start and goal.

    python new-to-fm/terrain.py --show 40            (map 40's platforms, ladders, portals)
"""
import heapq
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import packet_numbers   # noqa: E402  (the game's folder: config.local.json's wine_prefix)

WZ = os.path.join(os.path.dirname(packet_numbers.game_exe()), "Data", "Map", "Map", "Map{d}", "Map{d}_000.wz")
WALK_PX_S = 150       # the owner's walking speed on Maple Island (vx 150 in 894 of their move fragments)
CLIMB_PX_S = 118      # up or down a ladder or rope (measured on map 40, 2026-11-27)
JUMP_UP = 70          # highest platform a jump reaches (the game's 555 px/s jump against 2000 px/s2: ~77 px)
JUMP_ACROSS = 70      # ... and how far sideways past an end it still lands
FALL_S = 0.5          # a fall or a drop, about
JUMP_S = 0.8
GRAB_PX = 12
ROPE_GRAB_PX = 15     # a rope or ladder is caught in the air this near its line (the owner: -287 -> -270 at 10000020)
LADDER_JUMP_PX = 60  # a ladder's foot up to this far above the floor: jump onto it, Up held (10000012's at x 539 is
                     # 41 px up, the only way off its bottom; the owner jumped to it, 2026-11-27 20:45)
TAKE_OFF_PX = 12      # a jump to a step or across a gap leaves this far from the edge
EDGE_KEEP = 40        # a straight-up jump: at least this far inside both ledges' ends (25: map 40's 12 -> 13 overshot
                      # to 12 px from the end and the jump carried past it, twice, 2026-11-28)
STRAIGHT_UP = 62      # a straight-up jump's highest rise that lands (map 42's 60 px steps always; map 40's 1 -> 11 at
                      # 63-66 px onto a slope failed 4 of 4, 2026-11-28)
MAX_DROP_PX = 560     # a drop through (Down + jump) this far down at most (map 40's 14 -> 8, 600 px, and 18 -> 8,
                      # 720 px, never dropped: 5 of 5 failed, 2026-11-28)
RUN_UP_PX = 45        # a jump that also goes sideways needs this much running first (13 -> 18 on map 40: a few px of
                      # walking fell short, ~60 px of running landed it, 19:5x)
JUMP_V, GRAVITY = 555, 2000   # the game's jump speed (px/s up) and gravity (px/s2)


def jump_reach(rise):
    """How far sideways a running jump carries while rising `rise` px and coming down onto it: walking speed times the
    time until it's back down to that height (a 60 px step: ~61 px)."""
    disc = JUMP_V * JUMP_V - 2 * GRAVITY * rise
    if disc < 0:
        return -1
    return WALK_PX_S * (JUMP_V + disc ** 0.5) / GRAVITY          # a ladder's foot or top: a platform within this of its end


def take_off_px(rise, gap):
    """How far before a ledge's end a running jump onto a higher ledge `gap` px beyond it leaves: far enough from that
    ledge's wall to be over its top by then (5 px spare, 8 px for the key's delay); TAKE_OFF_PX at least. Map 42's steps
    (60 px up, no gap): 12 px ran into the next step's wall twice, 2026-11-28 18:58."""
    disc = JUMP_V * JUMP_V - 2 * GRAVITY * (max(0, rise) + 5)
    up = WALK_PX_S * (JUMP_V - disc ** 0.5) / GRAVITY if disc >= 0 else 0
    return max(TAKE_OFF_PX, up + 8 - max(0, gap))


_FILES, _CACHE = {}, {}


def _image(map_id):
    from wz_reader import WzFile
    d = str(map_id).zfill(9)[0]
    path = os.path.expanduser(WZ.format(d=d))
    if path not in _FILES:
        _FILES[path] = WzFile(path)
    name = f"{map_id:09d}.img"
    tree = _FILES[path].read_image(name)
    return tree.get(name, tree)


def has_map(map_id):
    """The map file has this map (a check for a map id read from a message)."""
    try:
        from wz_reader import WzFile
        path = os.path.expanduser(WZ.format(d=str(map_id).zfill(9)[0]))
        if path not in _FILES:
            _FILES[path] = WzFile(path)
        return f"{map_id:09d}.img" in _FILES[path].images
    except (OSError, ValueError, KeyError):
        return False


class Terrain:
    def __init__(self, map_id):
        t = _image(map_id)
        self.map = map_id
        self.fh = {int(k): s for layer in t["foothold"].values() for g in layer.values() for k, s in g.items()}
        self.ladders = [(s["x"], s["y1"], s["y2"], bool(s.get("l"))) for s in (t.get("ladderRope") or {}).values()]
        self.portals = {p.get("pn"): p for p in t["portal"].values()}
        self.limits = (t["info"].get("VRLeft"), t["info"].get("VRRight"))
        self._platforms()

    def _platforms(self):
        """platform id per foothold; per platform its footholds left to right and its span."""
        self.plat_of, self.plats = {}, []
        floor = {k for k, s in self.fh.items() if s["x1"] != s["x2"]}
        for k in sorted(floor):
            if k in self.plat_of:
                continue
            chain, a = [k], k
            while self.fh[a].get("prev") in floor and self.fh[a]["prev"] not in chain:   # (back to its first)
                a = self.fh[a]["prev"]
                chain.insert(0, a)
            a = k
            while self.fh[a].get("next") in floor and self.fh[a]["next"] not in chain:
                a = self.fh[a]["next"]
                chain.append(a)
            pid = len(self.plats)
            for f in chain:
                self.plat_of[f] = pid
            segs = sorted(chain, key=lambda f: min(self.fh[f]["x1"], self.fh[f]["x2"]))
            xs = [v for f in segs for v in (self.fh[f]["x1"], self.fh[f]["x2"])]
            self.plats.append({"fh": segs, "x0": min(xs), "x1": max(xs)})

    def y_at(self, pid, x):
        """The platform's height at x (None off it)."""
        for f in self.plats[pid]["fh"]:
            s = self.fh[f]
            a, b = sorted((s["x1"], s["x2"]))
            if a <= x <= b:
                return s["y1"] + (s["y2"] - s["y1"]) * (x - s["x1"]) / (s["x2"] - s["x1"])
        return None

    def platform_at(self, x, y, below=True, tol=3):
        """The platform under (x, y): at y (within tol), or the first one below it (below=True)."""
        best = None
        for pid, p in enumerate(self.plats):
            if not p["x0"] <= x <= p["x1"]:
                continue
            gy = self.y_at(pid, x)
            if gy is None or gy < y - tol or (not below and gy > y + tol):
                continue
            if best is None or gy < best[1]:
                best = (pid, gy)
        return best and best[0]

    def platform_of(self, fh, x=None, y=None):
        if fh in self.plat_of:
            return self.plat_of[fh]
        return self.platform_at(x, y) if x is not None else None

    # ---- the quickest way ----
    def _edges(self):
        if "edges" in self.__dict__:
            return self.edges
        e = []   # (from (pid, x), to (pid, x), seconds, how, detail)
        n = len(self.plats)
        for pid, p in enumerate(self.plats):   # walk off each end
            for x, side in ((p["x0"], -1), (p["x1"], 1)):
                y = self.y_at(pid, x)
                land_x = x + side * 15
                below = self.platform_at(land_x, y + 10)   # (lower only: 10000020's 37 -> 18 is a 12 px gap at the same
                if below is not None and below != pid:        #  height; walked off, it dropped through to 19, 20:55)
                    e.append(((pid, x), (below, land_x), FALL_S, "fall", side))
            for x in range(int(p["x0"]) + 20, int(p["x1"]) - 19, 40):   # drop through (Down + jump), every 40 px
                y = self.y_at(pid, x)
                below = self.platform_at(x, y + 10) if y is not None else None   # (y + 1 found the platform itself:
                if below is not None and below != pid and 20 < self.y_at(below, x) - y <= MAX_DROP_PX \
                        and not any(abs(lx - x) < 20 and abs(top - y) < 30 for lx, top, _, _ in self.ladders):
                    # (no drop at a ladder's top: Down there takes the ladder; 14 -> 8 at x 1871, its ladder at 1867)
                    e.append(((pid, x), (below, x), FALL_S + 0.3, "drop", 0))
        for a in range(n):   # jump up: take-off points from the jump's own reach, never just anywhere on the platform
            pa = self.plats[a]   # (owner, 2026-11-27: "you keep trying a jump but you werent jump near the edge")
            for b in range(n):
                pb = self.plats[b]
                if a == b:
                    continue
                spots = []
                lo0, hi0 = max(pa["x0"], pb["x0"]), min(pa["x1"], pb["x1"])
                # (b over a: straight up through it, only where the rise lands, 8-STRAIGHT_UP px, well inside both
                #  ledges: one 10 px from a ledge's end was overshot and we fell off, three times, 19:43; owner: "its not
                #  jumping from the highest ledge it can closest"; and not under a slope's high part: map 40's 11)
                ok = [xx for xx in range(int(lo0) + 8, int(hi0) - 7, 4)
                      if self.y_at(a, xx) is not None and self.y_at(b, xx) is not None
                      and 8 < self.y_at(a, xx) - self.y_at(b, xx) <= STRAIGHT_UP]
                if ok:
                    keep = min(EDGE_KEEP, (ok[-1] - ok[0]) / 2)
                    xs = {ok[0] + keep, ok[-1] - keep, (ok[0] + ok[-1]) / 2}   # (not from a rope's line: 19:47)
                    spots += [(x, x, 0) for x in sorted(xs)]
                elif pb["x0"] >= pa["x1"] - 2 and pa["x1"] - pa["x0"] >= TAKE_OFF_PX + RUN_UP_PX:
                    off = take_off_px(self.y_at(a, pa["x1"]) - self.y_at(b, pb["x0"]), pb["x0"] - pa["x1"]) \
                        if self.y_at(a, pa["x1"]) is not None and self.y_at(b, pb["x0"]) is not None else TAKE_OFF_PX
                    spots.append((pa["x1"] - off, pb["x0"] + 15, 1))   # (b to the right: off a's right end, or
                elif pb["x1"] <= pa["x0"] + 2 and pa["x1"] - pa["x0"] >= TAKE_OFF_PX + RUN_UP_PX:   # a step's foot,
                    off = take_off_px(self.y_at(a, pa["x0"]) - self.y_at(b, pb["x1"]), pa["x0"] - pb["x1"]) \
                        if self.y_at(a, pa["x0"]) is not None and self.y_at(b, pb["x1"]) is not None else TAKE_OFF_PX
                    spots.append((pa["x0"] + off, pb["x1"] - 15, -1))   # with room behind for the run-up)
                for x, tx, d in spots:
                    ya, yb = self.y_at(a, x), self.y_at(b, tx)
                    if ya is None or yb is None or not (8 if d == 0 else -40) < ya - yb <= (STRAIGHT_UP if d == 0 else JUMP_UP):
                        continue   # (sideways: also across a gap to the same height or a bit lower, 10000020's 37 -> 18)
                    if abs(tx - x) <= jump_reach(ya - yb):
                        e.append(((a, x), (b, tx), JUMP_S, "jump", d))
        for x, top, bottom, ladder in self.ladders:   # climb
            foot = self.platform_at(x, bottom - GRAB_PX)
            head = self.platform_at(x, top - GRAB_PX)
            fy, hy = foot is not None and self.y_at(foot, x), head is not None and self.y_at(head, x)
            if foot is None or fy - bottom > LADDER_JUMP_PX:
                continue
            secs = (bottom - top) / CLIMB_PX_S + 0.6 + (30 if fy - bottom > 40 else 0)   # (a jump onto a high foot: a
            # last resort only; taken freely, Lith Harbor's 2114/2166 ladders bounced it about for 2 min, 20:51)
            if head is not None and abs(hy - top) <= 25 and head != foot:
                e.append(((foot, x), (head, x), secs, "climb", (top, bottom, fy - bottom)))   # (gap: > GRAB_PX, jump onto it)
                e.append(((head, x), (foot, x), secs, "climb_down", (top, bottom)))
        e += self._rope_hops()
        e += self._jumps_off()
        self.edges = e
        return e

    def arc_landing(self, a, x0, side):
        """Where a running jump from (platform a, x0) going `side` (1 right, -1 left) comes down: (platform, x) of the
        first ledge its arc meets on the way down (JUMP_V up, GRAVITY, WALK_PX_S across), or None (nothing within
        1000 px below). Ledges are passed through going up, as in the game."""
        ya = self.y_at(a, x0)
        if ya is None:
            return None

        def arc_y(x):
            t = (x - x0) * side / WALK_PX_S
            return ya - JUMP_V * t + GRAVITY / 2 * t * t
        # (only the arc's way down, peak to 1000 px below, and only the ledges under it: every ledge at every 5 ms took
        #  minutes for 10000020's 200 ledges)
        x_top = x0 + side * WALK_PX_S * JUMP_V / GRAVITY
        x_end = x0 + side * WALK_PX_S * (JUMP_V + (JUMP_V * JUMP_V + 2 * GRAVITY * 1000) ** 0.5) / GRAVITY
        lo, hi = sorted((x_top, x_end))
        best = None
        for q, Q in enumerate(self.plats):
            if Q["x1"] < lo or Q["x0"] > hi:
                continue
            s0, s1 = max(lo, Q["x0"]), min(hi, Q["x1"])
            n = int((s1 - s0) / 3) + 1
            above = False   # (the arc over the ledge first, then at or under it: it comes down on it)
            for i in range(n + 1):
                x = (s0 + (s1 - s0) * i / n) if side > 0 else (s1 - (s1 - s0) * i / n)
                yq = self.y_at(q, x)
                if yq is None:
                    above = False
                    continue
                if arc_y(x) < yq:
                    above = True
                elif above:
                    if best is None or (x - x0) * side < (best[1] - x0) * side:
                        best = (q, x)
                    break
        return best

    def _jumps_off(self):
        """A running jump off a ledge's end onto a lower ledge further on: where its arc comes down (owner, 2026-12-04, a
        higher ledge on the way to a portal: "make sure you jump to get more distance. you aren't jumping"; 10000013's 4,
        walked off its end, fell past its 90 px ledge 2 to the floor, while a jump off it comes down on 3, the portal's).
        Only more than 40 px down (up to that, jump edges above), with room for a run-up, landing 15 px inside."""
        e = []
        for a, pa in enumerate(self.plats):
            if pa["x1"] - pa["x0"] < TAKE_OFF_PX + RUN_UP_PX:
                continue
            for x_end, side in ((pa["x1"], 1), (pa["x0"], -1)):
                x0 = x_end - side * TAKE_OFF_PX
                ya, land = self.y_at(a, x0), self.arc_landing(a, x0, side)
                if ya is None or land is None:
                    continue
                q, lx = land
                Q, yq = self.plats[q], self.y_at(q, lx)
                if q == a or yq is None or yq - ya <= 40 or not Q["x0"] + 15 <= lx <= Q["x1"] - 15:
                    continue
                e.append(((a, x0), (q, lx), JUMP_S, "jump", side))
        return e

    def _rope_hops(self):
        """A running jump off a ledge's end onto a rope hanging in a gap (Up held), then off it (arrow + jump) onto the
        nearest ledge beyond, the owner's way across 10000020's 102 px gap from 35 to 33 by the rope at -270 (segfm,
        19:25:22). The grab: within ROPE_GRAB_PX of its line at a height on it, by the jump's own arc."""
        e = []
        for rx, top, bottom, _ in self.ladders:
            for a, pa in enumerate(self.plats):
                for x_end, d in ((pa["x1"], 1), (pa["x0"], -1)):
                    if not 0 < (rx - x_end) * d <= 110:
                        continue
                    x0 = x_end - d * TAKE_OFF_PX
                    ya = self.y_at(a, x0)
                    if ya is None:
                        continue
                    t = max(0.0, (abs(rx - x0) - ROPE_GRAB_PX) / WALK_PX_S)
                    yg = ya - JUMP_V * t + GRAVITY / 2 * t * t
                    if not top + 5 <= yg <= bottom - 5:
                        continue
                    land = []
                    for b, pb in enumerate(self.plats):
                        near = pb["x0"] if d > 0 else pb["x1"]
                        lx = near + d * 20
                        yb = self.y_at(b, lx)
                        if b != a and 10 <= (near - rx) * d <= 150 and yb is not None and yg - 20 <= yb <= yg + 150:
                            land.append(((near - rx) * d, yb, b, lx))
                    if land:
                        _, _, b, lx = min(land)
                        e.append(((a, x0), (b, lx), 2 * JUMP_S + 2.0, "ropehop", (d, rx, top)))
        return e

    def path(self, start, goal, penalty=None):
        """[(how, (pid, x) from, (pid, x) to, detail)] the quickest way from start (pid, x) to goal (pid, x), or None.
        how: walk, fall, drop, jump, climb, climb_down, ropehop."""
        edges = self._edges()
        points = {start, goal} | {a for a, _, _, _, _ in edges} | {b for _, b, _, _, _ in edges}
        by_plat = {}
        for pid, x in points:
            by_plat.setdefault(pid, []).append(x)
        out = {}
        for a, b, secs, how, detail in edges:   # (penalty: {(from pid, to pid, how): seconds}, ways that failed)
            out.setdefault(a, []).append((b, secs + (penalty or {}).get((a[0], b[0], how), 0), how, detail))
        for pid, xs in by_plat.items():   # walking between any two points of a platform
            xs = sorted(set(xs))
            for i, x in enumerate(xs):
                for j in (i - 1, i + 1):
                    if 0 <= j < len(xs):
                        out.setdefault((pid, x), []).append(((pid, xs[j]), abs(xs[j] - x) / WALK_PX_S, "walk", None))
        best, prev, todo = {start: 0.0}, {}, [(0.0, start)]
        while todo:
            d, p = heapq.heappop(todo)
            if p == goal:
                break
            if d > best.get(p, 1e9):
                continue
            for q, secs, how, detail in out.get(p, []):
                if d + secs < best.get(q, 1e9):
                    best[q], prev[q] = d + secs, (p, how, detail)
                    heapq.heappush(todo, (d + secs, q))
        if goal not in best:
            return None
        steps, p = [], goal
        while p != start:
            q, how, detail = prev[p]
            steps.append((how, q, p, detail))
            p = q
        steps.reverse()
        merged = []   # (one walk per platform stretch)
        for s in steps:
            if merged and s[0] == "walk" and merged[-1][0] == "walk":
                merged[-1] = ("walk", merged[-1][1], s[2], None)
            else:
                merged.append(s)
        return merged

    def seconds(self, steps):
        return sum(abs(b[1] - a[1]) / WALK_PX_S if h == "walk" else JUMP_S if h == "jump" else FALL_S
                   for h, a, b, _ in steps)


def terrain(map_id):
    if map_id not in _CACHE:
        _CACHE[map_id] = Terrain(map_id)
    return _CACHE[map_id]


if __name__ == "__main__":
    if sys.argv[1:2] == ["--show"]:
        t = terrain(int(sys.argv[2]))
        for pid, p in enumerate(t.plats):
            print(f"platform {pid}: x {p['x0']}..{p['x1']}, y {t.y_at(pid, p['x0']):.0f}..{t.y_at(pid, p['x1']):.0f}")
        print("ladders/ropes:", t.ladders)
        print("portals:", {k: (v["x"], v["y"], v.get("tm")) for k, v in t.portals.items() if v.get("pt")})
        print("edges:", len(t._edges()))
    else:
        sys.exit("python new-to-fm/terrain.py --show MAP_ID")

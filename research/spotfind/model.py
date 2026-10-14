"""Store-spot research, the models: everything learned from the crawls (data.py), nothing from store.py's rules.

What the data shows (pair_ratio below; data.py's floors and camera shift first):
  - spacing: two stores under ~150 px apart in height are never closer than ~120 px sideways (pairs seen together at
    under 0.1-0.2 x what chance alone would give); from ~160 px apart in height, no spacing at all (stores stack
    freely). The same 120 px for booths and balloon shops, whichever kind stands next to which (pair_ratio(kinds=)).
    (v1's "0.7% of same-height pairs 40-80 px apart" were nearly all signs cut off at the screen's left edge, whose
    point is not the sign: data.CUT_X.)
  - where: on each floor, stores stand only along stretches of x, some places taken almost every time they're free,
    others never.
  - no-store zones (v2, owner 2026-10-13: "there is space that counts as can't overlap as well. where it is not just
    the other store. it includes portals"): between the stretches, gaps ~139 px wide where no store has ever stood
    although nothing blocked them in hundreds of crawls (Zones). Each is centred on a portal, the room's entrance or
    a landing spot (the game's map file says which; it isn't used here). Booths and balloons keep out of the same
    gaps.

The models, each `score(L, crawl stores, floor b, candidate x, room) -> score` (higher: more likely a store can open):
  Spacing   the learned exclusion (exclusion_dx(|dy|)) against every store seen now, times the place's take rate:
            how often a store stood within +-BIN of x when nothing blocked it (Laplace-smoothed). Score 0 when blocked
            or where no store has stood (v1: within +-BIN, rooms of a layout pooled).
  Spacing v2  the same, plus Zones: a candidate only inside the room's own stretches (between its first and last
            store on that floor, outside every no-store zone with that room's own edges, and within +-BIN of a real
            store sign); data.py v2's floors (the two small floors by the cave of rooms 1-6 now count). Scored at
            every px of a GRID cell (narrow slots such as rooms 7-11's middle floor x 1151-1154 fall between grid
            points).
  SeenIt    "a store has stood here with neighbours at least as close": free if some store in the training crawls
            stood within +-BIN of x on that floor while every other floor's nearest store sideways was no farther
            than now (a dominance test on the clearance profile); score: how many such cases, log-scaled.
  Support   (a baseline) the take rate only, nothing about the stores seen now.
"""
import numpy as np
import pandas as pd

BIN = 6          # px: a "place" on a floor (sign x within +-BIN)
GRID = 5         # px between the candidate places scored along a floor
EDGE = 130       # px kept from the screen's sides: a store just past the edge isn't seen (the exclusion's width)
CAP = 300        # px: a nearest store farther sideways than this is as good as none (past any spacing the pairs show)
SCREEN_W = 1366
STRAY_GAP = 20   # px with no store sign on either side that set a small group of signs apart
STRAY_N = 10     # such a group with fewer signs than this is a stray, not a place: a double or false detection, or
                 # one odd store (e.g. one booth seen once 29 px from rooms 1-6's entrance); every real place
                 # set apart like that has hundreds (the narrowest: rooms 7-11's middle floor x 1151-1154, 1,899)
ZONE_CHANCES = 30  # a gap between stretches is a no-store zone when its places had a chance (no store inside the
                   # learned spacing) in at least this many crawls (median over its px) and no store ever took one:
                   # at a take rate of 0.15 (the dead-place floor) that happens by luck 0.85^30 = 0.8% of the time.
                   # Gaps with fewer chances are "never free", not zones; no store has stood there either, so a
                   # candidate isn't allowed there both ways.


# ---------------------------------------------------------------- the spacing, learned from pairs
def pair_ratio(P, rng=0, dx_bin=5, dy_bin=10, max_d=300, kinds=None):
    """{(dy bin, dx bin): pairs seen together / pairs by chance} over every crawl (chance: a crawl's stores against
    another crawl's of the same layout). kinds=(k1, k2): only pairs of a k1 and a k2 store (P's `kind` column)."""
    rng = np.random.default_rng(rng)
    O, E = [], []
    cols = ["x", "yc"] + (["kind"] if kinds else [])
    for L in sorted(P.layout.unique()):
        g = {cid: d[cols].values for cid, d in P[P.layout == L].groupby("crawl_id")}
        ids = list(g)
        for cid in ids:
            a = g[cid]
            b = g[ids[rng.integers(len(ids))]]
            pa, pb = a[:, :2].astype(float), b[:, :2].astype(float)
            d = np.abs(pa[:, None, :] - pa[None, :, :])
            iu = np.triu_indices(len(a), 1)
            d2 = np.abs(pa[:, None, :] - pb[None, :, :])
            if kinds:
                k1, k2 = kinds
                ka, kb = a[:, 2], b[:, 2]
                mo = ((ka[:, None] == k1) & (ka[None, :] == k2)) | ((ka[:, None] == k2) & (ka[None, :] == k1))
                me = ((ka[:, None] == k1) & (kb[None, :] == k2)) | ((ka[:, None] == k2) & (kb[None, :] == k1))
                O.append(np.c_[d[..., 0][iu], d[..., 1][iu]][mo[iu]])
                E.append(d2[me])
            else:
                O.append(np.c_[d[..., 0][iu], d[..., 1][iu]])
                E.append(d2.reshape(-1, 2))
    O, E = np.vstack(O), np.vstack(E)
    scale = len(O) / max(1, len(E))
    ho = np.histogram2d(O[:, 1], O[:, 0], bins=[np.arange(0, max_d + dy_bin, dy_bin), np.arange(0, max_d + dx_bin, dx_bin)])[0]
    he = np.histogram2d(E[:, 1], E[:, 0], bins=[np.arange(0, max_d + dy_bin, dy_bin), np.arange(0, max_d + dx_bin, dx_bin)])[0] * scale
    return ho, he, dy_bin, dx_bin


def learn_exclusion(P, level=0.25, min_expected=200, kinds=None):
    """exclusion_dx[dy bin]: the |dx| below which two stores that far apart in height (almost) never stand: the first
    dx bin from which the ratio stays at or above `level`; 0 where pairs that far apart in height stack freely; None
    where there are too few pairs to tell (filled from the nearest bins: the larger)."""
    ho, he, dyb, dxb = pair_ratio(P, kinds=kinds)
    out = []
    for i in range(ho.shape[0]):
        if he[i].sum() < min_expected:
            out.append(None)
            continue
        r = np.where(he[i] > 2, ho[i] / np.maximum(he[i], 1e-9), np.nan)
        start = 0
        for j in range(len(r)):
            if np.isfinite(r[j]) and r[j] >= level and np.nanmean(r[j:j + 3]) >= level:
                start = j
                break
        out.append(start * dxb)
    for i, v in enumerate(out):   # (no data for that height gap: the larger of the nearest known)
        if v is None:
            lo = next((out[k] for k in range(i - 1, -1, -1) if out[k] is not None), 0)
            hi = next((out[k] for k in range(i + 1, len(out)) if out[k] is not None), 0)
            out[i] = max(lo, hi)
    return np.array(out, float), dyb


class Exclusion:
    def __init__(self, P):
        self.dx, self.dyb = learn_exclusion(P)

    def blocked(self, x, y, stores):
        """True for each candidate (x, y) with a store (rows x, y) inside the learned exclusion."""
        if len(stores) == 0:
            return np.zeros(len(x), bool)
        dy = np.abs(y[:, None] - stores[None, :, 1])
        dx = np.abs(x[:, None] - stores[None, :, 0])
        lim = self.dx[np.minimum((dy // self.dyb).astype(int), len(self.dx) - 1)]
        return (dx < lim).any(axis=1)


# ---------------------------------------------------------------- where stores stand, and how readily
class Places:
    """Per (layout, floor): along x (GRID steps), how often a store stood within +-BIN, and how often that place was
    free (no store inside the exclusion) - the take rate = stood / (stood + free), Laplace-smoothed."""
    def __init__(self, P, bands, excl):
        self.bands, self.excl = bands, excl
        self.grid = np.arange(EDGE, SCREEN_W - EDGE + 1, GRID).astype(float)
        self.stood, self.free = {}, {}
        for (L, b), Q in P.groupby(["layout", "band"]):
            yb = bands[L][b]
            stood, free = np.zeros(len(self.grid)), np.zeros(len(self.grid))
            for cid, d in P[P.layout == L].groupby("crawl_id"):
                on = d[d.band == b]
                s = (np.abs(self.grid[:, None] - on.x.values[None, :]) <= BIN).any(axis=1) if len(on) else np.zeros(len(self.grid), bool)
                f = ~self.excl.blocked(self.grid, np.full(len(self.grid), yb), d[["x", "yc"]].values)
                stood += s
                free += f & ~s
            self.stood[(L, b)], self.free[(L, b)] = stood, free

    def take_rate(self, L, b, x):
        i = np.clip(np.round((np.asarray(x, float) - EDGE) / GRID).astype(int), 0, len(self.grid) - 1)
        s, f = self.stood[(L, b)][i], self.free[(L, b)][i]
        return (s + 0.5) / (s + f + 2.0)

    def ever_stood(self, L, b, x):
        i = np.clip(np.round((np.asarray(x, float) - EDGE) / GRID).astype(int), 0, len(self.grid) - 1)
        return self.stood[(L, b)][i]


class Zones:
    """Where a store can stand at all (v2), learned from where stores have stood, per room and floor.

    On each floor, the layout's real store signs (not cut off at the screen's edge, data.CUT_X) at 1 px:
      - strays: a group of fewer than STRAY_N signs with STRAY_GAP px of nothing on both sides - not a place;
      - stretches: the rest, split wherever STRAY_GAP px have no sign;
      - between two stretches, a gap: a no-store zone if its places had a chance (nothing in the learned spacing
        blocking them) in at least ZONE_CHANCES crawls and no store ever stood there; else "never free" (stores next
        to it always block it, so the data can't tell).
    Rooms 1-6's portals sit a few px apart from room to room (the zone edges move by up to 13 px), so each room gets
    its own: a zone runs from that room's nearest sign on the left to its nearest sign on the right, and the room's
    floor from its own first sign to its last.
    allowed(room, b, x): inside the room's floor, outside its zones, within +-BIN of a real (non-stray) sign of the
    layout (as v1 asked of every place)."""
    def __init__(self, P, bands, excl, blockers=None):
        """blockers: the sightings that can block a place when counting its chances (default: P itself; give all of
        them when P is only some of the stores, e.g. one kind)."""
        self.bands = bands
        B = P if blockers is None else blockers
        self.mask, self.span, self.zones, self.unseen, self.strays, self.layout_span = {}, {}, {}, {}, {}, {}
        for (L, b), Q in P.groupby(["layout", "band"]):
            R = Q[~Q.cut]
            if not len(R):
                continue
            cnt = np.bincount(R.x.round().astype(int).clip(0, SCREEN_W - 1).values, minlength=SCREEN_W)
            xs = np.nonzero(cnt)[0]
            groups = np.split(xs, np.nonzero(np.diff(xs) >= STRAY_GAP)[0] + 1)
            keep = [k for k in groups if cnt[k].sum() >= STRAY_N]
            self.strays[(L, b)] = [(int(k[0]), int(k[-1]), int(cnt[k].sum())) for k in groups if cnt[k].sum() < STRAY_N]
            real = np.zeros(SCREEN_W, bool)
            for k in keep:
                real[k] = True
            if not keep:
                continue
            self.layout_span[(L, b)] = (int(keep[0][0]), int(keep[-1][-1]))
            gaps = [(int(a[-1]) + 1, int(z[0]) - 1) for a, z in zip(keep[:-1], keep[1:])]
            chances = self._chances(B[B.layout == L], bands[L][b], gaps, excl)
            zones, unseen = [], []
            for (g0, g1), c in zip(gaps, chances):
                (zones if c >= ZONE_CHANCES else unseen).append(dict(x0=g0, x1=g1, chances=int(c), by_room={}))
            support = np.convolve(real.astype(float), np.ones(2 * BIN + 1), mode="same") > 0
            for room, Rr in R.groupby("room"):
                rx = np.unique(Rr.x.round().astype(int).clip(0, SCREEN_W - 1).values)
                rx = rx[real[rx]]
                if not len(rx):
                    continue
                m = support.copy()
                m[:rx[0]] = False
                m[rx[-1] + 1:] = False
                for z in zones:
                    lo, hi = rx[rx < z["x0"]], rx[rx > z["x1"]]
                    z0 = int(lo.max()) + 1 if len(lo) else 0
                    z1 = int(hi.min()) - 1 if len(hi) else SCREEN_W - 1
                    m[z0:z1 + 1] = False
                    z["by_room"][int(room)] = (z0, z1)
                self.mask[(int(room), b)] = m
                self.span[(int(room), b)] = (int(rx[0]), int(rx[-1]))
            self.zones[(L, b)], self.unseen[(L, b)] = zones, unseen

    @staticmethod
    def _chances(PL, yb, gaps, excl):
        """Per gap: the median over its px of the crawls in which the px was free (no store inside the exclusion)."""
        if not gaps:
            return []
        px = np.concatenate([np.arange(g0, g1 + 1) for g0, g1 in gaps]).astype(float)
        free = np.zeros(len(px))
        y = np.full(len(px), yb)
        for _, d in PL.groupby("crawl_id"):
            free += ~excl.blocked(px, y, d[["x", "yc"]].values)
        out, i = [], 0
        for g0, g1 in gaps:
            n = g1 - g0 + 1
            out.append(float(np.median(free[i:i + n])))
            i += n
        return out

    def allowed(self, room, b, x):
        x = np.round(np.asarray(x, float)).astype(int)
        m = self.mask.get((int(room), int(b))) if room is not None else None
        if m is None:
            return np.zeros(len(x), bool)
        ok = (x >= 0) & (x < SCREEN_W)
        out = np.zeros(len(x), bool)
        out[ok] = m[x[ok]]
        return out

    def why_not(self, L, room, b, x):
        """In words, why x isn't allowed (or None if it is)."""
        x = int(round(x))
        if self.allowed(room, b, [x])[0]:
            return None
        sp = self.span.get((int(room), int(b)))
        if sp is None:
            return "no store ever on this floor in this room"
        if x < sp[0] or x > sp[1]:
            return "past the floor's end (no store ever stood further out in this room)"
        for z in self.zones.get((L, b), []):
            z0, z1 = z["by_room"].get(int(room), (z["x0"], z["x1"]))
            if z0 <= x <= z1:
                return f"no-store zone {z['x0']}-{z['x1']}"
        for z in self.unseen.get((L, b), []):
            if z["x0"] <= x <= z["x1"]:
                return "never free (always blocked by its neighbours), no store ever there"
        return "no real store sign within +-6 px (strays only)"


class Spacing:
    def __init__(self, P, bands, zones=False, excl=None):
        self.excl = excl if excl is not None else Exclusion(P)
        self.places = Places(P, bands, self.excl)
        self.bands = bands
        self.zones = Zones(P, bands, self.excl) if zones else None
        self.name = ("Spacing v2 (exclusion x take rate, + no-store zones per room)" if zones
                     else "Spacing (learned exclusion x take rate)")

    def score(self, L, stores, b, x, room=None):
        x = np.asarray(x, float)
        if (L, b) not in self.places.stood:   # (a floor this model wasn't trained on: v1 and rooms 1-6's small floors)
            return np.zeros(len(x))
        y = np.full(len(x), self.bands[L][b])
        ok = ~self.excl.blocked(x, y, stores)
        if self.zones is None:
            ok &= self.places.ever_stood(L, b, x) > 0
        else:
            ok &= self.zones.allowed(room, b, x)
        return np.where(ok, self.places.take_rate(L, b, x), 0.0)

    def score_grid(self, L, stores, b, grid, room=None):
        """Scores of the GRID places; with zones, each place is its whole cell (the best of its GRID px)."""
        grid = np.asarray(grid, float)
        if self.zones is None:
            return self.score(L, stores, b, grid, room)
        h = GRID // 2
        return np.max([self.score(L, stores, b, grid + o, room) for o in range(-h, GRID - h)], axis=0)


class Support:
    name = "Support only (take rate, ignores the stores now)"

    def __init__(self, spacing):
        self.places = spacing.places

    def score(self, L, stores, b, x, room=None):
        if (L, b) not in self.places.stood:
            return np.zeros(len(np.asarray(x)))
        return self.places.take_rate(L, b, np.asarray(x, float))

    score_grid = score


class SeenIt:
    """Dominance on the clearance profile: for every store in training, per floor the nearest other store's |dx|
    (inf: none on that floor within the view). A candidate is free if some training store within +-BIN of it on the
    same floor had every floor's nearest store no farther than the candidate's has now."""
    name = "SeenIt (a store stood here with neighbours as close)"

    def __init__(self, P, bands):
        self.bands = bands
        self.ev = {}
        for (L, b), _ in P.groupby(["layout", "band"]):
            self.ev[(L, b)] = []
        for cid, d in P.groupby("crawl_id"):
            L = d.layout.iloc[0]
            a = d[["x", "band"]].values
            nb = len(bands[L])
            for i in range(len(a)):
                prof = np.full(nb, np.inf)
                for j in range(len(a)):
                    if j != i:
                        bb = int(a[j, 1])
                        prof[bb] = min(prof[bb], abs(a[j, 0] - a[i, 0]))
                self.ev[(L, int(a[i, 1]))].append((a[i, 0], np.minimum(prof, CAP)))
        self.arr = {k: (np.array([e[0] for e in v]), np.array([e[1] for e in v])) for k, v in self.ev.items() if v}

    def profile(self, L, stores_xb, x):
        nb = len(self.bands[L])
        prof = np.full((len(x), nb), np.inf)
        for sx, sb in stores_xb:
            prof[:, int(sb)] = np.minimum(prof[:, int(sb)], np.abs(np.asarray(x, float) - sx))
        return np.minimum(prof, CAP)

    def score(self, L, stores_xb, b, x, room=None):
        if (L, b) not in self.arr:
            return np.zeros(len(x))
        ex, ep = self.arr[(L, b)]
        prof = self.profile(L, stores_xb, x)
        out = np.zeros(len(x))
        for k, xx in enumerate(np.asarray(x, float)):
            m = np.abs(ex - xx) <= BIN
            if m.any():
                dom = (ep[m] <= prof[k][None, :]).all(axis=1)   # (its neighbours were as close or closer on every floor)
                out[k] = np.log1p(dom.sum())
        return out

    score_grid = score

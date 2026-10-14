"""Store-spot research, the models: everything learned from the crawls (data.py), nothing from store.py's rules.

What the data shows (pair_ratio below; data.py's floors and camera shift first):
  - spacing: two stores under ~120 px apart in height are never closer than ~118 px sideways (pairs seen together at
    under 0.1-0.2 x what chance alone would give; 0.7% of same-height pairs, 40-80 px apart, are an exception: likely
    another kind of store); from ~150 px apart in height, no spacing at all (stores stack freely);
  - where: on each floor, stores stand only along stretches of x (the support), some places taken almost every time
    they're free, others never.

The models, each `free(crawl stores, candidate (band, x)) -> score` (higher: more likely a store can open there):
  Spacing   the learned exclusion (exclusion_dx(|dy|)) against every store seen now, times the place's take rate:
            how often a store stood within +-BIN of x when nothing blocked it (Laplace-smoothed). Score 0 when blocked.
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


# ---------------------------------------------------------------- the spacing, learned from pairs
def pair_ratio(P, rng=0, dx_bin=5, dy_bin=10, max_d=300):
    """{(dy bin, dx bin): pairs seen together / pairs by chance} over every crawl (chance: a crawl's stores against
    another crawl's of the same layout)."""
    rng = np.random.default_rng(rng)
    O, E = [], []
    for L in sorted(P.layout.unique()):
        g = {cid: d[["x", "yc"]].values for cid, d in P[P.layout == L].groupby("crawl_id")}
        ids = list(g)
        for cid in ids:
            a = g[cid]
            d = np.abs(a[:, None, :] - a[None, :, :])
            iu = np.triu_indices(len(a), 1)
            O.append(np.c_[d[..., 0][iu], d[..., 1][iu]])
            b = g[ids[rng.integers(len(ids))]]
            d2 = np.abs(a[:, None, :] - b[None, :, :]).reshape(-1, 2)
            E.append(d2)
    O, E = np.vstack(O), np.vstack(E)
    scale = len(O) / len(E)
    ho = np.histogram2d(O[:, 1], O[:, 0], bins=[np.arange(0, max_d + dy_bin, dy_bin), np.arange(0, max_d + dx_bin, dx_bin)])[0]
    he = np.histogram2d(E[:, 1], E[:, 0], bins=[np.arange(0, max_d + dy_bin, dy_bin), np.arange(0, max_d + dx_bin, dx_bin)])[0] * scale
    return ho, he, dy_bin, dx_bin


def learn_exclusion(P, level=0.25, min_expected=200):
    """exclusion_dx[dy bin]: the |dx| below which two stores that far apart in height (almost) never stand: the first
    dx bin from which the ratio stays at or above `level`; 0 where pairs that far apart in height stack freely; None
    where there are too few pairs to tell (filled from the nearest bins: the larger)."""
    ho, he, dyb, dxb = pair_ratio(P)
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
        self.grid = np.arange(EDGE, 1366 - EDGE + 1, GRID).astype(float)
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


class Spacing:
    name = "Spacing (learned exclusion x take rate)"

    def __init__(self, P, bands):
        self.excl = Exclusion(P)
        self.places = Places(P, bands, self.excl)
        self.bands = bands

    def score(self, L, stores, b, x):
        x = np.asarray(x, float)
        y = np.full(len(x), self.bands[L][b])
        ok = ~self.excl.blocked(x, y, stores)
        return np.where(ok & (self.places.ever_stood(L, b, x) > 0), self.places.take_rate(L, b, x), 0.0)


class Support:
    name = "Support only (take rate, ignores the stores now)"

    def __init__(self, spacing):
        self.places = spacing.places

    def score(self, L, stores, b, x):
        return self.places.take_rate(L, b, np.asarray(x, float))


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

    def score(self, L, stores_xb, b, x):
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

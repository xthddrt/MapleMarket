"""Store-spot research, the data (owner, 2026-10-13: "learn it all from the data itself ... no rules to start"): every
complete room crawl's store sign points, as the crawler saw them from the room's entrance (crawl_shops x, y: the
game-window pixels of each store's sign). Nothing here comes from store.py's spot rules.

    import data
    P, C, bands = data.load()   # P: one row per store seen (crawl_id, layout, room, channel, t, x, y, band, yc, cut)
                                # C: one row per complete crawl (crawl_id, layout, room, channel, t, dy, n)
Layouts: rooms 1-6 share one map, rooms 7-11 another (their x occupancy correlates 0.86 / 0.94 room to room), so
"A" (1-6) and "B" (7-11). Floors ("bands") are found from the data: the peaks of the sign heights (a kernel density),
each crawl's small camera shift (dy: the median offset of its signs from their nearest peak) taken out first. A band
whose signs pile up against the screen's top edge is marked censored (signs above the screen aren't seen).

v2 (2026-10-13, the owner: "there is space that counts as can't overlap as well ... it includes portals"): a floor
needs only 0.3% of the layout's signs (v1: 3%). The 3% cut missed two small floors of rooms 1-6 by the cave, the
ledge at the cave mouth (sign y ~429, a store there in 59% of crawls) and the step above it (y ~368), and threw their
1,874 signs away as misreads, so the model never saw the stores standing there and called the ground under them free.
0.1% gives the same floors. Every sign's floor is still the nearest one; a sign more than 30 px from every floor (30
of 104,757) is left out as a misread.
"""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mm_paths  # noqa: E402

LAYOUT = {r: ("A" if r <= 6 else "B") for r in range(1, 12)}
SCREEN_W, SCREEN_H = 1366, 768
MIN_SHARE = 0.003   # a floor: a sign-height peak holding at least this share of the layout's signs (v1: 0.03)
CUT_X = 30          # a sign point left of this is a store cut off at the screen's left edge: the crawler's point is
                    # then its slot icon or a click point, 66-86 px right of the store's real sign (seen on the room
                    # shots, 2026-10-13); it still blocks, but it is not a place a store stood (cut = True)


def _peaks(y, bw=6.0, lo=-20, hi=720, min_share=MIN_SHARE):
    """The heights where signs pile up: local maxima of a Gaussian kernel density of y holding at least min_share of
    the points within +-20 px."""
    grid = np.arange(lo, hi, 1.0)
    hist = np.histogram(y, bins=np.append(grid, hi))[0].astype(float)
    k = np.exp(-0.5 * (np.arange(-30, 31) / bw) ** 2)
    dens = np.convolve(hist, k / k.sum(), mode="same")
    out = []
    for i in range(1, len(grid) - 1):
        if dens[i] >= dens[i - 1] and dens[i] > dens[i + 1]:
            share = ((y > grid[i] - 20) & (y < grid[i] + 20)).mean()
            if share >= min_share:
                out.append(float(grid[i]))
    merged = []
    for p in out:   # (two maxima closer than 25 px: one floor, its signs' two heights: balloon signs sit 8 px above booths')
        if merged and p - merged[-1][-1] < 25:
            merged[-1].append(p)
        else:
            merged.append([p])
    return [float(np.mean(m)) for m in merged]


def load(db=None, min_t=None, min_share=MIN_SHARE):
    db = db or mm_paths.DB
    con = sqlite3.connect(mm_paths.ro_uri(db), uri=True)
    P = pd.read_sql("SELECT cs.crawl_id, cs.x, cs.y, c.room, c.channel, julianday(c.started_at) AS t "
                    "FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id "
                    "WHERE c.finished_all = 1 AND c.room BETWEEN 1 AND 11", con)
    con.close()
    if min_t is not None:
        P = P[P.t >= min_t]
    P["layout"] = P.room.map(LAYOUT)
    P["x"], P["y"] = P.x.astype(float), P.y.astype(float)
    peaks = lambda v: np.array(_peaks(v, min_share=min_share))
    # each crawl's camera shift: its signs' median offset from the nearest floor peak (two rounds)
    P["yc"] = P.y
    for _ in range(2):
        bands = {L: peaks(P.yc[P.layout == L].values) for L in ("A", "B")}
        near = np.array([bands[L][np.abs(bands[L] - y).argmin()] for L, y in zip(P.layout, P.y)])
        dy = (P.y - near).groupby(P.crawl_id).median().clip(-25, 25)
        P["yc"] = P.y - P.crawl_id.map(dy)
    bands = {L: peaks(P.yc[P.layout == L].values) for L in ("A", "B")}
    P["band"] = [int(np.abs(bands[L] - y).argmin()) for L, y in zip(P.layout, P.yc)]
    P["band_y"] = [bands[L][b] for L, b in zip(P.layout, P.band)]
    P = P[(P.yc - P.band_y).abs() <= 30].copy()   # (a sign far from every floor: a misread, left out)
    P["cut"] = P.x < CUT_X
    C = (P.groupby("crawl_id").agg(layout=("layout", "first"), room=("room", "first"), channel=("channel", "first"),
                                   t=("t", "first"), n=("x", "size")).reset_index())
    C["dy"] = C.crawl_id.map(dy).fillna(0.0)
    return P.reset_index(drop=True), C, bands


def censored_bands(P, bands, edge=12):
    """Bands whose signs sit against the screen's top edge (their median height under `edge` px): stores there whose
    signs are above the screen aren't recorded at all."""
    out = set()
    for L, ys in bands.items():
        for b, y0 in enumerate(ys):
            if y0 < edge:
                out.add((L, b))
    return out


if __name__ == "__main__":
    P, C, bands = load()
    print(f"{len(P):,} store sightings in {len(C):,} complete crawls; {P.t.min():.2f}..{P.t.max():.2f}")
    for L in ("A", "B"):
        n = P[P.layout == L].band.value_counts().sort_index()
        print(L, "floors (sign height):", [round(b) for b in bands[L]], "sightings per floor:", n.to_dict(),
              "share:", (n / n.sum()).round(3).to_dict())
    print("camera shift per crawl (px): median |dy|", round(C.dy.abs().median(), 1), "max", round(C.dy.abs().max(), 1))
    print("censored (top edge):", censored_bands(P, bands), "; cut off at the left edge:", int(P.cut.sum()))

"""Store-spot research, the data (owner, 2026-10-13: "learn it all from the data itself ... no rules to start"): every
complete room crawl's store sign points, as the crawler saw them from the room's entrance (crawl_shops x, y: the
game-window pixels of each store's sign). Nothing here comes from store.py's spot rules.

    import data
    P, C = data.load()          # P: one row per store seen (crawl_id, layout, room, channel, t, x, y, band, yc)
                                # C: one row per complete crawl (crawl_id, layout, room, channel, t, dy, n)
Layouts: rooms 1-6 share one map, rooms 7-11 another (their x occupancy correlates 0.86 / 0.94 room to room), so
"A" (1-6) and "B" (7-11). Floors ("bands") are found from the data: the peaks of the sign heights (a kernel density),
each crawl's small camera shift (dy: the median offset of its signs from their nearest peak) taken out first. A band
whose signs pile up against the screen's top edge is marked censored (signs above the screen aren't seen).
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


def _peaks(y, bw=6.0, lo=-20, hi=720, min_share=0.03):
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
    for p in out:   # (two maxima closer than 25 px: one floor, its signs' two heights)
        if merged and p - merged[-1][-1] < 25:
            merged[-1].append(p)
        else:
            merged.append([p])
    return [float(np.mean(m)) for m in merged]


def load(db=None, min_t=None):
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
    # each crawl's camera shift: its signs' median offset from the nearest floor peak (two rounds)
    P["yc"] = P.y
    for _ in range(2):
        bands = {L: np.array(_peaks(P.yc[P.layout == L].values)) for L in ("A", "B")}
        near = np.array([bands[L][np.abs(bands[L] - y).argmin()] for L, y in zip(P.layout, P.y)])
        dy = (P.y - near).groupby(P.crawl_id).median().clip(-25, 25)
        P["yc"] = P.y - P.crawl_id.map(dy)
    bands = {L: np.array(_peaks(P.yc[P.layout == L].values)) for L in ("A", "B")}
    P["band"] = [int(np.abs(bands[L] - y).argmin()) for L, y in zip(P.layout, P.yc)]
    P["band_y"] = [bands[L][b] for L, b in zip(P.layout, P.band)]
    P = P[(P.yc - P.band_y).abs() <= 30].copy()   # (a sign far from every floor: a misread, left out)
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
        print(L, "floors (sign height):", [round(b) for b in bands[L]],
              "sightings per floor:", P[P.layout == L].band.value_counts().sort_index().to_dict())
    print("camera shift per crawl (px): median |dy|", round(C.dy.abs().median(), 1), "max", round(C.dy.abs().max(), 1))
    print("censored (top edge):", censored_bands(P, bands))

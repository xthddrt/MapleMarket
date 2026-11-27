"""The owner's "subpar" equipment (2026-11-27): a clean copy (every slot left) worth less than the item's clean normal copy;
a scrolled copy whose stats above the normal copy, in the scroll stats of its type, are under what its used slots would
give on average with the 60% scrolls (0.6 x the 60% scroll's gain a slot).
    load() -> classify(item, cell, L, N, fair, base, seg): (subpar?, ratio) ; ratio: scrolled, points / the 60% expectation"""
import json, sqlite3, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/equip_scrolled")
import data as ED

ROOT = "/home/bob/MapleMarket/"


def load():
    st = sqlite3.connect(f"file:{ROOT}central/lean/state.db?mode=ro", uri=True)
    db = sqlite3.connect(f"file:{ROOT}central/central.db?mode=ro", uri=True)
    fam = ED.families(db)
    items = {i: (t, json.loads(typ) if typ else None) for i, t, typ in st.execute("SELECT item, itype, typ FROM e_item")}
    cells = {(i, c): json.loads(k) for i, c, k in st.execute("SELECT item, cell, key FROM e_cell")}
    g60 = {}
    for t in {v[0] for v in items.values()}:
        pre = ED.ARMOR_PREFIX.get(t, (t or "").lower())
        for name, f in fam.items():
            if name.startswith(pre + " "):
                g = [x[2] for x in f["tiers"] if x[1] == 0.6]
                if g:
                    g60.setdefault(t, {})[f["stat"]] = g[0]
    return {"items": items, "cells": cells, "g60": g60}


def points(M, item, final, L, N):
    """(points above the normal copy in units of the 60% scroll's gain, the 60% expectation 0.6 x used slots)."""
    t, typ = M["items"][item]
    g = M["g60"].get(t, {})
    final = dict(final)
    E = sum((final.get(s, 0) - (typ or {}).get(s, 0)) / v for s, v in g.items())
    return E, 0.6 * (N - L)


def classify(M, item, c, L, N, fair, base, seg):
    """(subpar: True / False / None unknown, ratio of points to the 60% expectation for a scrolled copy)."""
    if L == N:
        if seg == 0:
            return False, None
        if fair is None or base is None:
            return None, None
        return fair < base, None
    final, _ = M["cells"][(item, c)]
    E, want = points(M, item, final, L, N)
    return E < want - 1e-9, (E / want if want else None)

"""The owner's check (2026-11-17): a copy is priced as if no identical or similar copy of its item had ever been seen.
Similar = same item, within reach 0.5 by stats and slots (the website's "nearby sales": sum over the 16 stats and the
slots left of |difference| / the item's range of that stat over all its copies, sold and listed)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import std  # noqa: E402

REACH = 0.5


def vectors(T, Q):
    """[n, 17] each sale's stats and slots left, divided by its item's range of each (so distances add up)."""
    n_items = len(T.ITEM["id"])
    lo, hi = np.full((n_items, 17), np.inf), np.full((n_items, 17), -np.inf)
    for X in (T, Q):
        V = np.hstack([X.final, X.L[:, None].astype(float)])
        np.minimum.at(lo, X.item_ix, V)
        np.maximum.at(hi, X.item_ix, V)
    rng = np.maximum(hi - lo, 1)
    return np.hstack([T.final, T.L[:, None].astype(float)]) / rng[T.item_ix]


def by_item(T, mask=None):
    """{item_ix: row indices} of the rows in mask."""
    idx = np.arange(T.n) if mask is None else np.where(mask)[0]
    o = idx[np.argsort(T.item_ix[idx], kind="stable")]
    cut = np.flatnonzero(np.diff(T.item_ix[o])) + 1
    return {int(T.item_ix[g[0]]): g for g in np.split(o, cut) if len(g)}


def far(V, rows, target):
    """Of `rows` (same item as target), those NOT identical or similar to the target row."""
    return rows[np.abs(V[rows] - V[target]).sum(1) > REACH]


def wmedian(v, w):
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return v[o][np.searchsorted(c, c[-1] / 2)]

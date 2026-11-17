"""REFERENCE: today's tree, and a clean copy's roll priced as clean price x a measured multiplier per point of each
stat, on the items the market doesn't scroll in that stat (under 5% of the item's copies seen before)."""
import numpy as np

N_PARAMS = 2 + 12 + 1 + 18     # the tree's, the 5% switch, the roll table (2 weapon stats + 16 armor stats)
DESCRIPTION = "today's tree + clean rolls by a measured per-stat table where the market doesn't scroll the item"
SWITCH = 0.05


def lad(A, y):
    """Least absolute deviations by reweighting (each sale equal)."""
    w = np.ones(len(y))
    for _ in range(30):
        beta = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(y - A @ beta), 0.02))
    return beta


def fit(T, train):
    table = {}
    m0 = train & (T.seg == 1) & T.ok & (T.share_scr_stat < SWITCH) & np.isfinite(T.y)
    for wpn in (True, False):
        m = m0 & (T.weapon == wpn)
        cols = [j for j in range(len(T.STATS)) if (T.x[m][:, j] != 0).sum() >= 25]
        beta = lad(T.x[m][:, cols], (T.y - T.b)[m])
        table[wpn] = np.zeros(len(T.STATS))
        table[wpn][cols] = beta
    return table


def predict(T, table):
    F = T.F_tree.copy()
    m = (T.seg == 1) & T.ok & (T.share_scr_stat < SWITCH)
    roll = np.where(T.weapon[:, None], table[True][None, :], table[False][None, :])
    F[m] = T.b[m] + (T.x[m] * roll[m]).sum(1)
    return F

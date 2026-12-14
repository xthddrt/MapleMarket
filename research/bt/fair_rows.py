"""One row per sale with the four numbers as they stood just before it, from the pulled market data (tools/market_tape.py)
instead of the 7 GB database (owner, 2026-12-14: "pull all the data and run the backtest ... across all history").

The live fair's numbers (research/four_metrics/fair_table.py's recipe, its code below, made self-contained):
  S, Q    the weighted median (log10 price each) of the group's sales / quotes strictly before the sale, each point
          counting half as much as the one H newer, H = N / 8 inside 3-20 (sales) and 3-50 (quotes), the last
          max(6H, 20) points
  Ns, Nq  the group's points, each 1 when new and halving every 4 days, faded to the sale's time
  ks, kq  how many sales / quotes came before; qage: days since the group's first quote
Groups: an item; an equipment copy its item + equip_feed.copy_key (a copy whose slots weren't read is left out).
Quotes: unsold listings of each shop session's first read, our stores' left out (market_tape.quotes).

    .venv/bin/python research/bt/fair_rows.py <out folder> [--window n]
Writes <out>/fair_{items,equip}.npz: g, item, kind (0 other stackable, 1 scroll, 2 NX, 3 equipment), t (julian day),
lp, m (the sale's mesos), S, Ns, ks, Q, Nq, kq, qage (S / Q NaN when none): research/premium/*.py read them.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
import market_tape as T  # noqa: E402

HALF_D, N_PER = 4.0, 8.0                    # (research/four_metrics/build.py: the champion settings, live)
SALES, QUOTES = (3.0, 20.0), (3.0, 50.0)
ELEMS = 1_500_000                           # a chunk's rows x window (memory)
BIG = 1000.0                                # days: more than the data's span
WINDOW = "live"                             # the points a median reads: "live" max(6H, 20); "n" max(3, N) (--window n)


def window(cnt, H, N):
    """How many of the newest points the median reads: live max(6H, 20); "n" (owner, 2026-12-14: "why isn't it just N
    and why isn't it just N's minimum of 3") max(3, N), cut at 20 H (a point 20 half-lives back weighs under a
    millionth: the same median, a bounded window)."""
    if WINDOW == "live":
        n = np.floor(np.maximum(6 * H, 20))
    else:
        n = np.minimum(np.maximum(3, np.round(N)), np.ceil(20 * H))
    return np.minimum(cnt, n).astype(np.int64)


def side(g, t, lp):
    """Sorted by (group, time): the order, the arrays and N right after each row (itself and the earlier, as of it)."""
    o = np.lexsort((t, g))
    g, t, lp = g[o], t[o], lp[o].astype(np.float64)
    n = len(g)
    new = np.ones(n, bool)
    new[1:] = g[1:] != g[:-1]
    starts = np.flatnonzero(new)
    ends = np.append(starts[1:], n)
    N = np.ones(n)
    for a, b in zip(starts[ends - starts > 1], ends[ends - starts > 1]):   # a sum per group: one sum over all groups
        e = np.exp2((t[a:b] - t[a]) / HALF_D)                              # loses the small ones to rounding at a
        N[a:b] = np.cumsum(e) / e                                          # short half-life (2026-12-14)
    return o, g, t, lp, N


def wmed_rows(lp, r, n, w):
    """The weighted median of lp[r - 1], lp[r - 2], ... (n of them, rank j weighing w[:, j]) for each row r."""
    j = np.arange(w.shape[1])
    valid = j[None, :] < n[:, None]
    vals = np.where(valid, lp[np.maximum(r[:, None] - 1 - j[None, :], 0)], np.inf)
    o = np.argsort(vals, axis=1, kind="stable")
    c = np.cumsum(np.take_along_axis(np.where(valid, w, 0.0), o, 1), axis=1)
    pos = (c >= 0.5 * c[:, -1:]).argmax(1)
    rows = np.arange(len(r))
    return vals[rows, o[rows, pos]]


def line_at(lp, rows, H, cnt, N, win=None):
    """The median before each of `rows` (positions in lp's order) at its own half-life H, over (win or window)(cnt, H, N)
    points."""
    n = (win or window)(cnt, H, N)
    o = np.argsort(n, kind="stable")
    out = np.empty(len(rows), np.float32)
    a = 0
    while a < len(o):
        b = a + 1 + int(np.searchsorted(n[o[a + 1:]], max(n[o[a]] * 1.25, n[o[a]] + 8), side="right"))
        b = min(b, a + max(1, ELEMS // int(n[o[min(b, len(o)) - 1]])))
        i = o[a:b]
        W = int(n[i].max())
        out[i] = wmed_rows(lp, rows[i], n[i], 0.5 ** (np.arange(W)[None, :] / H[i, None].astype(np.float64)))
        a = b
    return out


def asof(g, t, lp, N, qg, qt, limits, t0, per=N_PER, win=None):
    """Per query (group, time), from the side's rows strictly before it: (median, N faded to the time, count, days
    since the group's first row). per: H = N / per inside limits; win: line_at's window (None: window)."""
    ug = np.unique(g)
    gi = np.searchsorted(ug, g)
    key = gi * BIG + (t - t0)
    qi = np.searchsorted(ug, qg)
    has = (qi < len(ug)) & (ug[np.minimum(qi, len(ug) - 1)] == qg)
    pos = np.searchsorted(key, qi * BIG + (qt - t0), "left")
    first = np.searchsorted(gi, qi, "left")
    cnt = np.where(has, pos - first, 0)
    med, Nn, age = np.full(len(qg), np.nan, np.float32), np.zeros(len(qg), np.float32), np.zeros(len(qg), np.float32)
    r = np.nonzero(cnt >= 1)[0]
    last = pos[r] - 1
    H = np.clip(N[last] / per, *limits)
    med[r] = line_at(lp, pos[r], H, cnt[r], N[last], win)
    Nn[r] = N[last] * 0.5 ** ((qt[r] - t[last]) / HALF_D)
    age[r] = qt[r] - t[first[r]]
    return med, Nn, cnt.astype(np.int32), age


def main(folder):
    os.makedirs(folder, exist_ok=True)
    q = T.quotes()
    qs = {"items": ~q["equip"], "equip": q["equip"] & (q["group"] != 0)}
    qs = {n: (q["group"][sel], q["t"][sel], q["lp"][sel].astype(np.float32)) for n, sel in qs.items()}   # (memory: the
    del q                                                                                                  #  rest goes)
    s = T.sales()
    with T.meta() as db:
        cash = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE COALESCE(is_cash, 0) != 0")}
    for name, ss in (("items", ~s["equip"]), ("equip", s["equip"] & (s["group"] != 0))):
        g, item, t, lp, m = s["group"][ss], s["item"][ss], s["t"][ss], s["lp"][ss], s["m"][ss]
        kind = (np.full(len(g), 3) if name == "equip" else
                np.where(np.isin(item, list(cash)), 2, np.where(item // 10000 == 204, 1, 0)))
        qg0, qt0, qlp0 = qs.pop(name)
        t0 = min(t.min(), qt0.min()) - 1
        o, sg, stt, slp, sN = side(g, t, lp)
        item, kind, m = item[o], kind[o], m[o]
        S, Ns, ks, _ = asof(sg, stt, slp, sN, sg, stt, SALES, t0)
        _, qg, qt, qlp, qN = side(qg0, qt0, qlp0)
        del qg0, qt0, qlp0
        Q, Nq, kq, qage = asof(qg, qt, qlp, qN, sg, stt, QUOTES, t0)
        np.savez(os.path.join(folder, f"fair_{name}.npz"), g=sg, item=item, kind=kind, t=stt, lp=slp.astype(np.float32),
                 m=m, S=S, Ns=Ns, ks=ks, Q=Q, Nq=Nq, kq=kq, qage=qage)
        print(f"{name}: {len(sg):,} sales, {len(qg):,} quotes; with a quote median before the sale "
              f"{int((kq >= 1).sum()):,}", flush=True)


def self_check():
    """fair_table.py's check: strictly-earlier rows only, the median and N."""
    g = np.array([7, 7, 7, 7, 9], np.int64)
    t = np.array([1.0, 2.0, 2.0, 5.0, 3.0])
    lp = np.array([1.0, 3.0, 2.0, 9.0, 4.0])
    _, sg, st, slp, N = side(g, t, lp)
    assert abs(N[3] - (1 + 2 * 0.5 ** (3 / 4) + 0.5 ** (4 / 4))) < 1e-12
    med, Nn, cnt, age = asof(sg, st, slp, N, np.array([7, 7, 7, 8, 9]), np.array([2.0, 6.0, 1.0, 4.0, 9.0]), SALES, 0.0)
    assert cnt.tolist() == [1, 4, 0, 0, 1] and med[0] == 1.0 and np.isnan(med[2]) and np.isnan(med[3])
    assert abs(Nn[1] - N[3] * 0.5 ** (1 / 4)) < 1e-6 and abs(age[1] - 5.0) < 1e-6
    global HALF_D
    old, HALF_D = HALF_D, 0.25          # a group after a long one at a short half-life: exact (was rounded away)
    _, _, _, _, N2 = side(np.array([1] * 400 + [2, 2]), np.append(np.linspace(0, 35, 400), [10.0, 10.25]), np.zeros(402))
    HALF_D = old
    assert abs(N2[-1] - 1.5) < 1e-9 and abs(N2[-2] - 1.0) < 1e-12, N2[-2:]
    print("ok")


if __name__ == "__main__":
    if "--window" in sys.argv:
        WINDOW = sys.argv.pop(sys.argv.index("--window") + 1)
        sys.argv.remove("--window")
    self_check() if sys.argv[1] == "--check" else main(sys.argv[1])

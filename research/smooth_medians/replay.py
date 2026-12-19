"""Smoothed medians vs the smoothed blend (owner, 2026-12-18: "construct a sales median smoothed and quotes median /
premium smoothed with the same design and then get fair blend smoothed from those instead of directly from last fair
blend ... see if smoothed has similar minimal loss in miss metric but a lot less level change").

Every group (an item; an equipment copy group) replayed refresh by refresh (STEP apart) over the whole tape
(tools/market_tape.py pull). At each refresh with new points, from the same two medians (fair_formula's S and Q, N's,
premium), four fairs:
  raw   the blend, unsmoothed (before OWNER_DECISIONS 290)
  live  the blend smoothed (fair_formula.smooth, k = 1, n = sales + quotes x Q_SAY, never under the lower median): live
  med   each median smoothed the same way (S by its sales, Q by its quotes x Q_SAY), then blended; the same floor
  med1  as med, Q's n its quote count (a quote counts 1, not Q_SAY)
Each sale scored against each fair as it stood at the refresh before it: miss |price / fair - 1| (mean, median). Travel:
per group and day, the sum of |fair / fair before - 1| over its refreshes (mean over the group-days with one).
Not modelled (the same for all four): the 3x ask cap, PRICE_MAX, the glove's fixed H, our own stores' quotes as anyone's.

    .venv/bin/python research/smooth_medians/replay.py [--step-min 30] [--since 2026-11-10]
"""
import argparse
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import fair_formula as F  # noqa: E402
import market_tape as T  # noqa: E402

VARIANTS = ("raw", "live", "med", "med1")
HALF = F.HALF_D   # days


def wmed(vals, half):
    n = len(vals)
    if n == 1:
        return vals[0]
    v = np.asarray(vals)
    w = 0.5 ** ((n - 1 - np.arange(n)) / half)
    o = np.argsort(v, kind="stable")
    c = np.cumsum(w[o])
    return float(v[o][np.searchsorted(c, c[-1] / 2)])


def fade(n, nt, now):
    return 0.0 if nt is None or not n else n * 0.5 ** (max(0.0, now - nt) / HALF)


def replay(g_s, t_s, lp_s, g_q, t_q, lp_q, prem_of, step, t_from):
    """Per variant: misses (list of |p/f - 1| with the sale's kind) and travel per group-day."""
    miss = {v: [] for v in VARIANTS}
    kinds = []
    travel = {v: {} for v in VARIANTS}
    o_s, o_q = np.lexsort((t_s, g_s)), np.lexsort((t_q, g_q))
    g_s, t_s, lp_s = g_s[o_s], t_s[o_s], lp_s[o_s]
    g_q, t_q, lp_q = g_q[o_q], t_q[o_q], lp_q[o_q]
    groups = np.union1d(g_s, g_q)
    ss, se = np.searchsorted(g_s, groups, "left"), np.searchsorted(g_s, groups, "right")
    qs, qe = np.searchsorted(g_q, groups, "left"), np.searchsorted(g_q, groups, "right")
    ks, kq = F.keep(F.SALES), F.keep(F.QUOTES)
    for gi, g in enumerate(groups.tolist()):
        if se[gi] == ss[gi]:
            continue   # (no sale: nothing to score)
        prem = math.log10(prem_of(g))
        st, sl = t_s[ss[gi]:se[gi]], lp_s[ss[gi]:se[gi]]
        qt, ql = t_q[qs[gi]:qe[gi]], lp_q[qs[gi]:qe[gi]]
        bs, bq = np.floor(st / step).astype(np.int64), np.floor(qt / step).astype(np.int64)
        buckets = np.union1d(bs, bq)
        i = j = 0
        sales, quotes = [], []
        Ns = Nq = 0.0
        Nst = Nqt = None
        cur = {v: None for v in VARIANTS}
        Ssm = {"med": None, "med1": None}
        Qsm = {"med": None, "med1": None}
        prev_b, prev_n, prev_ns, prev_nq = None, 0.0, 0.0, 0.0
        for b in buckets.tolist():
            i2, j2 = i, j
            while i2 < len(bs) and bs[i2] == b:
                i2 += 1
            while j2 < len(bq) and bq[j2] == b:
                j2 += 1
            # the bucket's sales scored against the fairs as the refresh before them left them
            for k in range(i, i2):
                if st[k] >= t_from and cur["raw"] is not None:
                    for v in VARIANTS:
                        miss[v].append(abs(10 ** (sl[k] - cur[v]) - 1))
                    kinds.append(g)
            # the bucket's points in
            for k in range(i, i2):
                Ns, Nst = fade(Ns, Nst, st[k]) + 1.0, st[k]
            for k in range(j, j2):
                Nq, Nqt = fade(Nq, Nqt, qt[k]) + 1.0, qt[k]
            sales.extend(sl[i:i2].tolist())
            quotes.extend(ql[j:j2].tolist())
            del sales[:-ks], quotes[:-kq]
            nsb, nqb = i2 - i, j2 - j
            i, j = i2, j2
            now = (b + 1) * step
            ns, nq = fade(Ns, Nst, now), fade(Nq, Nqt, now)
            S = wmed(sales, F.half_n(ns, F.SALES)) if sales else None
            Q = wmed(quotes, F.half_n(nq, F.QUOTES)) if quotes else None
            consec = prev_b == b - 1
            n = nsb + F.Q_SAY * nqb
            n_prev = prev_n if consec else 0.0
            p_ns, p_nq = (prev_ns, prev_nq) if consec else (0.0, 0.0)
            raw = F.fair(S, ns, Q, nq, 10 ** prem)
            floor = F.fair_min(S, Q, 10 ** prem)
            new = {"raw": raw, "live": F.smooth(cur["live"], raw, n, n_prev, floor)}
            for v, c in (("med", F.Q_SAY), ("med1", 1.0)):
                if S is not None:
                    Ssm[v] = F.smooth(Ssm[v], S, nsb, p_ns, None)
                if Q is not None:
                    Qsm[v] = F.smooth(Qsm[v], Q, c * nqb, c * p_nq, None)
                f = F.fair(Ssm[v], ns, Qsm[v], nq, 10 ** prem)
                new[v] = None if f is None else (f if floor is None else max(f, floor))
            day = int(now)
            for v in VARIANTS:
                if cur[v] is not None and new[v] is not None and now >= t_from:
                    d = travel[v]
                    d[(g, day)] = d.get((g, day), 0.0) + abs(10 ** (new[v] - cur[v]) - 1)
                if new[v] is not None:
                    cur[v] = new[v]
            prev_b, prev_n, prev_ns, prev_nq = b, n, nsb, nqb
    return miss, np.asarray(kinds), travel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--step-min", type=float, default=30.0)
    ap.add_argument("--since", default="2026-11-10")
    ap.add_argument("--limit-groups", type=int, default=0)
    a = ap.parse_args()
    from datetime import datetime, timezone
    t_from = datetime.fromisoformat(a.since).replace(tzinfo=timezone.utc).timestamp() / 86400 + 2440587.5
    s, q = T.sales(), T.quotes()
    with T.meta() as db:
        info = {i: F.kind(i, c, x) for i, c, x in db.execute("SELECT item_id, category, is_cash FROM game_items")}
    eq_groups = set(s["group"][s["equip"]].tolist())
    def prem_of(g):
        return F.PREMIUM["equipment"] if g in eq_groups else F.PREMIUM[info.get(g, "NX")]
    out = {}
    for name, sel_s, sel_q in (("items", ~s["equip"], ~q["equip"]),
                               ("equipment", s["equip"] & (s["group"] != 0), q["equip"] & (q["group"] != 0))):
        args = [s["group"][sel_s], s["t"][sel_s], s["lp"][sel_s], q["group"][sel_q], q["t"][sel_q], q["lp"][sel_q]]
        if a.limit_groups:
            keep = np.unique(args[0])[:a.limit_groups]
            m_s, m_q = np.isin(args[0], keep), np.isin(args[3], keep)
            args = [x[m_s] for x in args[:3]] + [x[m_q] for x in args[3:]]
        miss, _, travel = replay(*args, prem_of, a.step_min / 1440.0, t_from)
        out[name] = (miss, travel)
        print(f"\n{name}: {len(miss['raw']):,} sales scored, {len(travel['raw']):,} group-days")
        print(f"  {'fair':6} {'miss mean':>10} {'miss median':>12} {'travel/day mean':>16} {'median':>8}")
        for v in VARIANTS:
            m, tr = np.asarray(miss[v]), np.asarray(list(travel[v].values()))
            print(f"  {v:6} {m.mean():10.2%} {np.median(m):12.2%} {tr.mean():16.2%} {np.median(tr):8.2%}", flush=True)
    for v in VARIANTS:
        m = np.concatenate([np.asarray(out[n][0][v]) for n in out])
        tr = np.concatenate([np.asarray(list(out[n][1][v].values())) for n in out])
        print(f"all {v:6} miss {m.mean():.2%} (median {np.median(m):.2%}), travel/day {tr.mean():.2%}")


if __name__ == "__main__":
    main()

"""Regime-change rules for the fair, replayed on every traded non-equipment item (owner, 2026-12-08: "findable from price
and quotes themselves that a regime change happens the moment it happens"; the stars after Nexon's patch notes).

    .venv/bin/python replay.py <repo> <feed items.json> <pts.npz> <out.json>

The live fair (fair_formula.py) is rebuilt as the refresh builds it, at refreshes every 10 / 30 / 60 min (the fair a PC
holds: the last refresh's, LAG later). A rule is one test at each refresh on an item with new points; when it fires, the
item's medians and N's count only the points since the break (nothing is deleted).

  fresh     the last K points of a side, all within H hours (and since the last break)
  shift     the fresh median is past the 10th (down) / 90th (up) percentile of the up to REF points before them, by
            FLOOR or more against their median; the fresh points from MIN_SELLERS sellers or more
  R1 sales  a shift of the sales, either way
  R2 asks down, sales up    a shift down of the quotes, or a shift up of the sales
  R3 both   a shift of the quotes and the last 3 sales' median FLOOR past the fair the same way
  R4 sales, or asks down    a shift of the sales either way, or a shift down of the quotes
  R5 offer burst            no test at the refresh: the moment 3 sellers' asks or sales of the item in 30 min are at or
                            under our bid (the bid on the fair of the last 10 min refresh), the break is at the first of them
  R6 burst both ways        R5, and the same for 3 sellers' sales in 30 min at 1.25 x fair or over

Judged on every sale: the miss |log(price / fair held)|, weighted by its units x the item's median price; and the buys
the live rule would make at that fair (the sale as the offer; tonight's 0.60 star cap off), each worth 0.97 x our list
price at the median of the item's next 5 sales 30+ min later, less the price (none later in the data: at its last 5 sales). Brake: an item's buys stop while 3+ of its
would-be buys from 3+ sellers came in the last 30 min.
"""
import bisect
import json
import math
import sys
import time
from collections import defaultdict
from statistics import median

import numpy as np

repo, feed_path, pts_path, out_path = sys.argv[1:5]
sys.path.insert(0, repo)
import buy_rule as BR  # noqa: E402
import fair_formula as F  # noqa: E402
import trade_items  # noqa: E402

BR.STAR_CEILING = BR.S_CEILING      # (the rules are judged without tonight's star cap)
MIN = 60_000
CADS = (10 * MIN, 30 * MIN, 60 * MIN)
OFF, LAG = 20 * MIN, 3 * MIN        # refreshes at :20 (+ every cadence); a PC holds the new fair LAG later
H = 6 * 3600_000
FLOOR = math.log10(1.10)
KS, KQ, REF_S, REF_Q, MIN_REF, PCT = 5, 8, 40, 100, 10, 0.10
RULES = ("live", "R1 sales", "R2 asks down, sales up", "R3 both", "R4 sales, or asks down", "R5 offer burst", "R6 burst both ways")
import os
FAST = os.environ.get("FAIR_PATH")   # only the live fair, its hourly path of every item saved to this .npz
TICK_RULES = () if FAST else range(1, 5)
ALLPATH = []
UP = math.log10(1.25)
BRAKE_MS, BRAKE_N = 30 * MIN, 3
STAR_NIGHT = int(np.datetime64("2026-12-09T00:20:00").astype("datetime64[ms]").astype(np.int64))
HALF = F.HALF_MS


class St:
    __slots__ = ("cut", "ns", "nst", "nq", "nqt", "S", "Q", "sd", "qd")

    def __init__(self):
        self.cut, self.ns, self.nst, self.nq, self.nqt, self.S, self.Q, self.sd, self.qd = -1, 0.0, None, 0.0, None, None, None, True, True

    def copy(self):
        c = St()
        for k in St.__slots__:
            setattr(c, k, getattr(self, k))
        return c


def shift(ts, vals, sks, cut, B, K, ref_n, min_sellers):
    """(direction, the fresh points' first time) when the side's last K points shifted, else None."""
    n = len(ts)
    i0 = bisect.bisect_left(ts, max(cut, B - H))
    if n - i0 < K:
        return None
    j = n - K
    lo = max(bisect.bisect_left(ts, cut), j - ref_n)
    if j - lo < MIN_REF or len(set(sks[j:])) < min_sellers:
        return None
    m, ref = median(vals[j:]), sorted(vals[lo:j])
    mr = ref[len(ref) // 2]
    if m < ref[int(PCT * (len(ref) - 1))] and m < mr - FLOOR:
        return -1, ts[j]
    if m > ref[int(round((1 - PCT) * (len(ref) - 1)))] and m > mr + FLOOR:
        return 1, ts[j]
    return None


def run_item(iid, s_t, s_lp, s_qty, s_sk, s_slot, q_t, q_lp, q_sk, row, acc, buys, breaks, paths):
    prem = math.log10(F.PREMIUM["scroll" if iid // 10000 == 204 else "NX" if row.get("group", "NX") in ("NX", "Pet") else "stackable"])
    stack = row["kind"] == "stackable"
    star = iid // 10000 == 207
    kind = "stars" if star else "stackable" if stack else "NX"
    newnx = row["kind"] == "NX piece" and row.get("group", "NX") == "NX"
    first_seen = row.get("first_seen_ms")
    wprice = 10 ** float(np.median(s_lp))
    units_of = (lambda q: 1) if iid // 10000 in trade_items.RECHARGE else (lambda q: max(int(q), 1))
    ST, SL, SK, SLOT = [], [], [], []       # the item's sales so far (time order), shared by every rule
    QT, QL, QK = [], [], []
    base = St()
    states = [base] + [None] * (len(RULES) - 1)   # None: the rule never fired here, its state is live's
    dirty = [False] * len(RULES)
    last_k = [-1] * len(CADS)
    cur = [(0, None)] * len(CADS)           # (held from, each rule's fair)
    prev = [None] * len(CADS)
    path = paths.get(iid)

    def med_s(st):
        if st.sd:
            i0 = max(bisect.bisect_left(ST, st.cut), len(ST) - 120)
            st.S = F.wmedian(SL[i0:], F.half_n(st.ns, F.SALES)) if i0 < len(ST) else None
            st.sd = False
        return st.S

    def med_q(st):
        if st.qd:
            i0 = max(bisect.bisect_left(QT, st.cut), len(QT) - 300)
            st.Q = F.wmedian(QL[i0:], F.half_n(st.nq, F.QUOTES)) if i0 < len(QT) else None
            st.qd = False
        return st.Q

    def fair(st, B):
        s, q = med_s(st), med_q(st)
        if s is None and q is None:
            return None
        return F.fair(s, F.n_at(st.ns, st.nst, B), q, F.n_at(st.nq, st.nqt, B), 10 ** prem)

    def cut_at(st, t0):
        st.cut = t0
        i = bisect.bisect_left(ST, t0)
        st.nst = ST[-1] if i < len(ST) else None
        st.ns = sum(0.5 ** ((st.nst - t) / HALF) for t in ST[i:]) if st.nst else 0.0
        i = bisect.bisect_left(QT, t0)
        st.nqt = QT[-1] if i < len(QT) else None
        st.nq = sum(0.5 ** ((st.nqt - t) / HALF) for t in QT[i:]) if st.nqt else 0.0
        st.sd = st.qd = True

    def test(ri, st, B):
        ss = shift(ST, SL, SK, st.cut, B, KS, REF_S, 2) if ri != 3 else None
        qs = shift(QT, QL, QK, st.cut, B, KQ, REF_Q, 3) if ri != 1 else None
        if ri == 1:
            return ss
        if ri == 2:
            return qs if qs and qs[0] < 0 else ss if ss and ss[0] > 0 else None
        if ri == 3:
            if not qs:
                return None
            i0 = bisect.bisect_left(ST, max(st.cut, B - H))
            if len(ST) - i0 < 3:
                return None
            f = fair(st, B)
            d = median(SL[-3:]) - f
            return (qs[0], min(qs[1], ST[-3])) if d * qs[0] >= FLOOR else None
        return ss or (qs if qs and qs[0] < 0 else None)

    def advance(t):
        k = (t - OFF) // CADS[0]
        if k <= last_k[0]:
            return
        B = k * CADS[0] + OFF
        for ri in TICK_RULES:
            if not dirty[ri]:
                continue
            dirty[ri] = False
            st = states[ri] or base
            got = test(ri, st, B)
            if got:
                fb = fair(st, B)
                if states[ri] is None:
                    st = states[ri] = base.copy()
                    live.append(st)
                cut_at(st, got[1])
                breaks.append((ri, iid, B, got[0], fb, fair(st, B)))
        for ci, c in enumerate(CADS):
            kc = (t - OFF) // c
            if kc > last_k[ci]:
                last_k[ci] = kc
                Bc = kc * c + OFF
                fb = fair(base, Bc)
                fs = [fb] + [fair(states[ri], Bc) if states[ri] else fb for ri in range(1, len(RULES))]
                prev[ci], cur[ci] = cur[ci][1], (Bc + LAG, fs)
                if FAST and ci == 2 and fb is not None:
                    ALLPATH.append((iid, Bc, fb))
                if ci == 0 and not FAST:
                    for ri in (5, 6):
                        bid[ri] = None if fs[ri] is None else fs[ri] + math.log10(BR.s_share(stack, 10 ** fs[ri], iid) or 1e-9)
                    top[0] = None if fs[6] is None else fs[6] + UP
                if path is not None and ci == 0:
                    path.append([Bc] + [None if f is None else round(10 ** f) for f in fs])

    live = [base]

    def add_n(st, t, side):
        if side:
            st.ns, st.nst = F.add_n(st.ns, st.nst, t)
            st.sd = True
        else:
            st.nq, st.nqt = F.add_n(st.nq, st.nqt, t)
            st.qd = True

    bid, top, under, over = {5: None, 6: None}, [None], {5: [], 6: []}, []

    def burst(ri, L, t, sk, d):
        L[:] = [(tt, s) for tt, s in L if tt > t - BRAKE_MS]
        L.append((t, sk))
        if len({s for _, s in L}) < BRAKE_N:
            return
        st = states[ri] or base
        fb = fair(st, t)
        if states[ri] is None:
            st = states[ri] = base.copy()
            live.append(st)
        cut_at(st, L[0][0])
        breaks.append((ri, iid, t, d, fb, fair(st, t)))
        del L[:]

    nq, n_sales = len(q_t), 0
    iq = [0]

    def quotes_to(t):                       # (a sale meets the quotes there were before it)
        while iq[0] < nq and q_t[iq[0]] < t:
            tq = int(q_t[iq[0]])
            advance(tq)
            QT.append(tq), QL.append(float(q_lp[iq[0]])), QK.append(int(q_sk[iq[0]]))
            for st in live:
                add_n(st, tq, 0)
            for ri in TICK_RULES:
                dirty[ri] = True
            for ri in (5, 6):
                if bid[ri] is not None and QL[-1] <= bid[ri]:
                    burst(ri, under[ri], tq, QK[-1], -1)
            iq[0] += 1

    for i in range(len(s_t)):
        t = int(s_t[i])
        quotes_to(t)
        advance(t)
        lp, qty, slot = float(s_lp[i]), units_of(s_qty[i]), int(s_slot[i])
        pe = 10 ** lp
        # judged against the fair each PC held
        for ci in range(len(CADS)):
            fs = cur[ci][1] if t >= cur[ci][0] else prev[ci]
            if not fs or fs[0] is None:
                continue
            done = {}
            for ri, f in enumerate(fs):
                if f is None:
                    continue
                if f not in done:
                    fv = 10 ** f
                    ft = fv * BR.new_nx_share(first_seen, t) if newnx else fv
                    buy = (n_sales >= BR.MIN_SALES and BR.is_buy(None, stack, ft, pe, None, item_id=iid)
                           and (stack or fv >= BR.PIECE_MIN_FAIR) and BR.lot_pays(stack, fv, pe, qty, iid))
                    done[f] = (abs(lp - f), buy)
                m, buy = done[f]
                a = acc[(ci, ri, kind)]
                w = qty * wprice
                a[0] += w
                a[1] += w * m
                a[2][min(int(m / 0.005), 399)] += w
                if buy:
                    buys[(ci, ri)].append((i, t, pe, qty if stack else 1, int(s_sk[i])))
        # the sale into the item (the same slot read again replaces the kept one)
        if slot:
            for j in range(len(ST) - 1, max(len(ST) - 121, -1), -1):
                if SLOT[j] == slot:
                    for st in live:
                        if ST[j] >= st.cut:
                            st.ns = max(0.0, st.ns - 0.5 ** (max(0.0, st.nst - ST[j]) / HALF))
                    del ST[j], SL[j], SK[j], SLOT[j]
                    break
        ST.append(t), SL.append(lp), SK.append(int(s_sk[i])), SLOT.append(slot)
        n_sales += 1
        for st in live:
            add_n(st, t, 1)
        for ri in TICK_RULES:
            dirty[ri] = True
        for ri in (5, 6):
            if bid[ri] is not None and lp <= bid[ri]:
                burst(ri, under[ri], t, SK[-1], -1)
        if top[0] is not None and lp >= top[0]:
            burst(6, over, t, SK[-1], 1)
    if path is not None or FAST:            # (the chart's path, and the saved one, run on through the asks after the last sale)
        quotes_to(float("inf"))
        advance((QT[-1] if QT else t) + CADS[0])
    return kind


def main():
    t0 = time.time()
    feed = {r["item_id"]: r for r in json.load(open(feed_path))["items"]}
    Z = np.load(pts_path)
    s_item, q_item = Z["s_item"], Z["q_item"]
    S = {k: Z[k] for k in ("s_t", "s_lp", "s_qty", "s_sk", "s_slot")}
    Q = {k: Z[k] for k in ("q_t", "q_lp", "q_sk")}
    ids, s0 = np.unique(s_item, return_index=True)
    s1 = np.r_[s0[1:], len(s_item)]
    acc = defaultdict(lambda: [0.0, 0.0, np.zeros(400)])
    breaks, tot = [], defaultdict(lambda: defaultdict(float))
    paths = {i: [] for i in (2070002, 2070003, 2070004, 2070005, 2070009, 2070010)}
    night = defaultdict(lambda: defaultdict(float))
    fut = {}
    only = {int(x) for x in sys.argv[5].split(",")} if len(sys.argv) > 5 else None
    for n, (iid, a, b) in enumerate(zip(ids.tolist(), s0.tolist(), s1.tolist())):
        if only and iid not in only:
            continue
        qa, qb = np.searchsorted(q_item, iid), np.searchsorted(q_item, iid, "right")
        buys = defaultdict(list)
        st, slp = S["s_t"][a:b], S["s_lp"][a:b]
        nb = len(breaks)
        kind = run_item(iid, st, slp, S["s_qty"][a:b], S["s_sk"][a:b], S["s_slot"][a:b],
                        Q["q_t"][qa:qb], Q["q_lp"][qa:qb], Q["q_sk"][qa:qb], feed[iid], acc, buys, breaks, paths)
        for bi in range(nb, len(breaks)):   # was the break right: the sales 1-48 h later nearer the fair after it
            ri, _, B, d, fb, fa = breaks[bi]
            j0, j1 = np.searchsorted(st, B + 3600_000), np.searchsorted(st, B + 48 * 3600_000)
            fut[bi] = float(np.median(slp[j0:j1])) if j1 - j0 >= 3 else None
        for (ci, ri), L in buys.items():
            recent = []
            for i, t, pe, units, sk in L:
                recent = [(tt, s) for tt, s in recent if tt > t - BRAKE_MS]
                braked = len(recent) >= BRAKE_N and len({s for _, s in recent}) >= BRAKE_N
                recent.append((t, sk))
                j = np.searchsorted(st, t + 30 * MIN)
                nxt = slp[j:j + 5]
                if not len(nxt):     # (none later in the data: at the item's last 5 sales)
                    nxt = slp[-5:]
                profit = units * ((1 - BR.SAVED["fee"]) * BR.store_price(10 ** float(np.median(nxt)), BR.LIST_AT) - pe)
                for key in [(ci, ri, kind, 0)] + ([] if braked else [(ci, ri, kind, 1)]):
                    T = tot[key]
                    T["n"] += 1
                    T["spent"] += units * pe
                    T["profit"] += profit
                    T["losers"] += profit < 0
                    T["loss"] += min(profit, 0)
                    if kind == "stars" and t >= STAR_NIGHT:
                        N = night[key[:2] + key[3:]]
                        N["n"] += 1
                        N["spent"] += units * pe
                        N["profit"] += profit
        if n % 100 == 0:
            print(f"{n}/{len(ids)} items, {len(breaks)} breaks ({time.time() - t0:.0f} s)", flush=True)

    def pctl(h, p):
        c = np.cumsum(h)
        return float(np.searchsorted(c, p * c[-1]) * 0.005)
    out = {"rules": RULES, "cads": [c // MIN for c in CADS], "miss": {}, "buys": {}, "night": {}, "breaks": {}, "paths": paths}
    for (ci, ri, kind), (w, wm, h) in acc.items():
        out["miss"][f"{ci}|{ri}|{kind}"] = [w, wm, h.tolist()]
    for key, T in tot.items():
        out["buys"]["|".join(map(str, key))] = dict(T)
    for key, T in night.items():
        out["night"]["|".join(map(str, key))] = dict(T)
    if FAST:
        np.savez(FAST, item=np.array([a[0] for a in ALLPATH], "i8"), t=np.array([a[1] for a in ALLPATH], "i8"), lf=np.array([a[2] for a in ALLPATH], "f8"))
    out["break_list"] = [[ri, iid, int(B), d, fb, fa, fut.get(bi)] for bi, (ri, iid, B, d, fb, fa) in enumerate(breaks)]
    json.dump(out, open(out_path, "w"))
    print(f"done in {time.time() - t0:.0f} s; {len(breaks)} breaks")


if __name__ == "__main__":
    main()

"""A simpler equipment copy fair (owner, 2026-12-01: "i want equipment copy fair to be much simpler. im good with sales
used, weight, but check what is the best ask blend in weight. and is the 3+ seller list it a good metric or should it be
more needed ... fit the best fair for equipments with previous identical sales meso weighted").

    fair = (1 - w) x S + w x A        (on log prices)
    S = the weighted middle of the group's last 20 identical sales, each weighing half as much every 5 sales back
    A = the q-th percentile of the identical copies other sellers list now (seen in the last 6 h, not sold), when at least
        m of them; else fair = S
No demand discount, no cheapest-ask cap, no unsold-copy cap. Scored on every identical sale: its fair from what was known
before it (the sale's own seller and copy left out, as equip_feed.price leaves out the offering seller's), against the
price it sold at; the error |log10(fair / price)| averaged with each sale weighing its price (meso-weighted).

    <repo>/.venv-research/bin/python equip_fair_fit.py <lean state.db folder> <events.pkl>
"""
import bisect, pickle, sqlite3, sys
from collections import defaultdict
import numpy as np

LAST_N, HL_SALES, LIVE_MS, ASK_MAX = 20, 5, 6 * 3600e3, 10
WS = (0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8)
QS = (0, 5, 10, 25, 50)
MS = (1, 2, 3, 5, 8)


def wmed(y, w):
    o = np.argsort(y, kind="stable"); c = np.cumsum(w[o]); return float(y[o][np.searchsorted(c, 0.5 * c[-1])])


def points(st_path, ev_path):
    """Per sale with 3+ earlier identical sales: (S, the asks' log prices sorted, the sale's log price, its price, n3)."""
    st = sqlite3.connect(f"file:{st_path}?mode=ro", uri=True); sales = defaultdict(list); sold = {}
    for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale WHERE price > 0 ORDER BY t, sid"):
        sales[(item, c)].append((t, p, s, ser))
        if ser: sold.setdefault((item, ser, s), t)
    copies = pickle.load(open(ev_path, "rb")); out = []
    for (item, c), G in sales.items():
        if len(G) < 4: continue
        cl = copies.get((item, c), [])
        first = np.array([x[2] for x in cl]); last = np.array([x[3] for x in cl]); sold_t = np.array([sold.get((item, x[0], x[1]), np.inf) for x in cl])
        T = [g[0] for g in G]
        for j, (t, p, s, ser) in enumerate(G):
            pr = [(q, tt) for tt, q, s2, ser2 in G[:j] if s2 != s and ser2 != ser][-LAST_N:]
            if len(pr) < 3: continue
            y = np.log10([q for q, _ in pr]); n = len(y); S = wmed(y, 0.5 ** ((n - 1 - np.arange(n)) / HL_SALES))
            asks = []
            if cl:
                for i in np.flatnonzero((first <= t) & (last >= t - LIVE_MS) & (sold_t >= t)).tolist():
                    o = cl[i]
                    if o[0] == ser or o[1] == s: continue
                    q = o[4][0][1]
                    for tt, pp in o[4]:
                        if tt > t: break
                        q = pp
                    if q > 0 and np.log10(q) <= S + np.log10(ASK_MAX): asks.append(np.log10(q))
            n3 = sum(tt > t - 3 * 86400e3 for _, tt in pr)
            out.append((S, np.log10(p), p, n3, len(asks), t) + tuple(float(np.percentile(asks, q)) if asks else np.nan for q in QS))
    return np.array(out)


def score(P, w, q, m, clamp=None, demand=False):
    """(meso-weighted mean |log10 error|, meso-weighted mean log10 error, share of sales with an ask blend) of one setting.
    P: points()'s rows (S, log price, price, n3, asks, t, then the asks' QS percentiles)."""
    S, y, p, n3, na = P[:, 0], P[:, 1], P[:, 2], P[:, 3], P[:, 4]; A = P[:, 6 + QS.index(q)]
    if clamp is not None: A = np.clip(A, S - clamp, S + clamp)
    use = (na >= m) & (w > 0); f = np.where(use, (1 - w) * S + w * np.nan_to_num(A), S)
    if demand: f = f + np.log10(1 - 0.14 / np.sqrt(1 + n3))
    e = f - y
    return float((p * np.abs(e)).sum() / p.sum()), float((p * e).sum() / p.sum()), float(use.mean())


if __name__ == "__main__":
    # self-check: a sale between two earlier ones' prices is scored against the middle; an ask blend moves the fair toward the ask
    P0 = np.array([[np.log10(100.0), np.log10(90.0), 90.0, 0, 3, 0] + [np.log10(80.0)] * len(QS)])
    assert abs(score(P0, 0.5, 10, 3)[1] - (np.log10(np.sqrt(100 * 80)) - np.log10(90))) < 1e-9 and score(P0, 0.5, 10, 4)[2] == 0
    P = points(sys.argv[1], sys.argv[2]); pr, na = P[:, 2], P[:, 4]
    print(f"{len(P):,} identical sales with 3+ earlier ones ({pr.sum() / 1e9:.1f}B mesos); asks from other sellers at the sale: none {np.mean(na == 0):.0%}, 1-2 {np.mean((na >= 1) & (na <= 2)):.0%}, 3-4 {np.mean((na >= 3) & (na <= 4)):.0%}, 5+ {np.mean(na >= 5):.0%}")
    for lab, keep in (("every sale", pr > 0), ("sales of 60,000+", pr >= 60_000)):
        Q = P[keep]
        print(f"\n===== {lab} ({len(Q):,}): mean |error| in % of the price, meso-weighted (log scale: 1% = 0.0043), and the bias")
        base = score(Q, 0, 10, 3); print(f"  sales only (w 0): {100 * (10 ** base[0] - 1):.2f}%, bias {100 * (10 ** base[1] - 1):+.2f}%")
        cur = score(Q, 0.5, 10, 3, demand=True); print(f"  today's (w 0.5, 10th, 3 asks, with the demand discount): {100 * (10 ** cur[0] - 1):.2f}%, bias {100 * (10 ** cur[1] - 1):+.2f}%")
        print("  w | ask percentile | asks needed: mean |error|, bias, sales with a blend")
        best = []
        for q in QS:
            for m in MS:
                for w in WS[1:]:
                    r = score(Q, w, q, m); best.append((r[0], w, q, m, r))
        best.sort()
        for e, w, q, m, r in best[:12]:
            print(f"   {w:.1f} | {q:2d}th | {m}: {100 * (10 ** r[0] - 1):.2f}%, bias {100 * (10 ** r[1] - 1):+.2f}%, {r[2]:.0%}")
        _, w0, q0, m0, _ = best[0]
        print(f"  the best's neighbours: w " + ", ".join(f"{w}: {100 * (10 ** score(Q, w, q0, m0)[0] - 1):.2f}%" for w in WS)
              + f" | asks needed " + ", ".join(f"{m}: {100 * (10 ** score(Q, w0, q0, m)[0] - 1):.2f}%" for m in MS)
              + f" | clamped to +-50% of S like the Fair tab: {100 * (10 ** score(Q, w0, q0, m0, clamp=np.log10(1.5))[0] - 1):.2f}%")

    # steady? the two halves of the period, a few settings (sales of 60,000+)
    half = np.median(P[:, 5]); Q = P[pr >= 60_000]
    for lab, k in (("first half", Q[:, 5] < half), ("second half", Q[:, 5] >= half)):
        print(f"  {lab} ({int(k.sum()):,}): " + "; ".join(f"w {w} {q}th {m} ask(s) {100 * (10 ** score(Q[k], w, q, m)[0] - 1):.2f}%" for w, q, m in ((0, 10, 3), (0.5, 10, 3), (0.5, 10, 2), (0.6, 10, 1), (0.6, 5, 1), (0.6, 0, 1))))

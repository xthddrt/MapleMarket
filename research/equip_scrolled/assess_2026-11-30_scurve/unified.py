"""The unified fair (the current champion, owner 2026-12-01: "lets save this as the fair pricing current champion";
research/fairprice/unified/README.md) for the fits here. With UNIFIED=<parts folder> set, lean_offers.py and
market_tts.py take each item's fair line from it, and the equipment rows and market rows are priced by equip_fair().

    fair = 0.5 x S + 0.5 x A  (log prices) when 1+ ask, else S;  S = the weighted middle of the last 20 sales, half weight
    every 5 sales back, 3+ sales needed;  A = the 10th percentile of the asks up (the priced copy left out), held within
    S / 1.5 .. S x 1.5
"""
import os
import pickle

import numpy as np

W, LAST_N, HL, MIN_SALES, BAND, LIVE_MS = 0.5, 20, 5.0, 3, np.log10(1.5), 6 * 3600e3
DIR = os.environ.get("UNIFIED")
S_MODE = os.environ.get("UNIFIED_S", "S5")   # S5: the last 20 sales, half every 5; Sa: half every H = max(5, a tenth of the 24 h's sales), the last max(6 H, 20)
_lines = None


def fair_log(sales_lp, asks_lp, sales_t=None, t=None):
    """The unified fair (log10) from the earlier sales' log prices (oldest first; their times in ms for Sa) and the asks'
    log prices; NaN under 3 sales."""
    y = np.asarray(sales_lp, float); hl, n = HL, LAST_N
    if S_MODE == "Sa" and sales_t is not None:
        hl = max(HL, 0.1 * int((np.asarray(sales_t) > t - 86400e3).sum())); n = int(max(6 * hl, LAST_N))
    y = y[-n:]
    if len(y) < MIN_SALES:
        return np.nan
    w = 0.5 ** (np.arange(len(y))[::-1] / hl); o = np.argsort(y, kind="stable"); c = np.cumsum(w[o])
    S = float(y[o][np.searchsorted(c, 0.5 * c[-1])])
    a = np.sort(np.asarray(asks_lp, float))
    if not len(a):
        return S
    pos = 0.1 * (len(a) - 1); k = int(pos); A = a[k] + (a[min(k + 1, len(a) - 1)] - a[k]) * (pos - k)
    return (1 - W) * S + W * min(max(A, S - BAND), S + BAND)


def line(iid):
    """[(t ms, fair mesos)] of an item's unified fair at each 15-minute tick (items_hook.py's parts), or None."""
    global _lines
    if _lines is None:
        P = pickle.load(open(os.path.join(DIR, "parts.pkl"), "rb")); _lines = {}
        for item, d in P.items():
            p = d["P"].astype(float); S, n, A = p[:, 0 if S_MODE == "S5" else 1], p[:, 2], p[:, 3]
            k = np.searchsorted(d["ts"], d["tk"], "left")      # (sales strictly before each tick)
            f = np.where(n >= 1, (1 - W) * S + W * np.clip(np.nan_to_num(A), S - BAND, S + BAND), S)
            ok = (k >= MIN_SALES) & np.isfinite(f)
            _lines[int(item)] = list(zip(((d["tk"][ok] - 2440587.5) * 86400e3).tolist(), (10 ** f[ok]).tolist()))
    return _lines.get(int(iid))


class Equip:
    """Unified fairs of equipment copies at any moment, from the lean state's sales and events.pkl's listings."""

    def __init__(self, state_db, events_pkl):
        import sqlite3
        from collections import defaultdict
        st = sqlite3.connect(f"file:{state_db}?mode=ro", uri=True); g = defaultdict(list); self.sold = {}
        for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale WHERE price > 0 ORDER BY t, sid"):
            g[(item, c)].append((t, np.log10(p), ser))
            if ser: self.sold.setdefault((item, ser, s), t)
        self.g = {k: (np.array([x[0] for x in v], float), np.array([x[1] for x in v]), np.array([x[2] for x in v], object)) for k, v in g.items()}
        self.copies = pickle.load(open(events_pkl, "rb")); self.cache = {}

    def sales_S(self, item, cell, t, serial):
        """The group's earlier sales' log prices (the copy's own left out), oldest first."""
        T, Y, SR = self.g.get((item, cell), (np.zeros(0), np.zeros(0), np.zeros(0, object)))
        k = int(np.searchsorted(T, t, "left")); m = SR[:k] != serial
        self.last_T = T[:k][m]      # (their times, for Sa)
        return Y[:k][m]

    def asks(self, item, cell, t, serial):
        key = (item, cell)
        if key not in self.cache:
            cl = self.copies.get(key, [])
            self.cache[key] = (cl, np.array([x[2] for x in cl]), np.array([x[3] for x in cl]),
                               np.array([self.sold.get((item, x[0], x[1]), np.inf) for x in cl]), np.array([x[0] for x in cl], object))
        cl, first, last, sold_t, sers = self.cache[key]; out = []
        if not len(cl):
            return out
        for i in np.flatnonzero((first <= t) & (last >= t - LIVE_MS) & (sold_t >= t) & (sers != serial)).tolist():
            q = cl[i][4][0][1]
            for tt, pp in cl[i][4]:
                if tt > t: break
                q = pp
            if q > 0: out.append(np.log10(q))
        return out

    def fair_log(self, item, cell, t, serial):
        y = self.sales_S(item, cell, t, serial)
        return fair_log(y, self.asks(item, cell, t, serial), self.last_T, t)


if __name__ == "__main__":
    # self-check: three sales at 100 and asks at 80 and 1,000 -> S 100, A 0.1 of the way from 80 to 1,000 (held at 150 at most)
    f = fair_log(np.log10([100.0, 100, 100]), np.log10([80.0, 1000.0]))
    a = np.log10(80) + 0.1 * (np.log10(1000) - np.log10(80)); assert abs(f - (0.5 * 2 + 0.5 * min(a, 2 + BAND))) < 1e-12
    assert np.isnan(fair_log(np.log10([100.0, 100]), [])) and fair_log(np.log10([100.0] * 3), []) == 2.0
    print("ok")

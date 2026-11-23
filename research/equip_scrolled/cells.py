"""Equipment fair price from identical copies first, the formula only for the gaps (owner, 2026-11-16: the three-step
plan, after the error table showed clean copies with unusual stats carry half of all the pricing error).

A cell: the same item, the same final stats and the same slots left. Everything is causal: a sale is priced from what
was read strictly before the scan that saw it sold. The price is one weighted mean (log prices) of up to three things:

  1. sales   the median of the cell's earlier sales; weighs 1 for each of them
  2. quotes  the 10th percentile of the cell's live asks; weighs 2. Live: unsold listings by serial, latest reading
             under 6 h before, their shop not read again without them (as fair_simple; the shop = seller + channel +
             room: the game's shop ids repeat), never the priced copy's own serial
  3. formula ov2.py's ladder capped at the perfect 60% copy, moved half-way by how the 3 nearest earlier sales of the
             same item (by stats and slots, no further than 0.5) sold against it; weighs 0.5, and stands alone where
             the cell has no sale and no ask (the gaps)
  and never above the cheapest strictly better copy listed right then (same item, no stat lower, no fewer slots left).

report.py holds every comparison behind those choices and prints the error tables; README.md has the results.

    python research/equip_scrolled/data.py data.pkl            # the sales, bases and scroll prices (ov.py's data)
    python research/equip_scrolled/cells.py data.pkl [central/central.db]     # self-check, then every comparison (~10 min)
    python research/equip_scrolled/cells.py                    # the self-check alone

Scores, each over the sales a version prices: price-weighted miss (the main one; miss = |log10(sold / price)|, each
sale weighted by its price, as a percent), each-sale-equal miss, lean (price-weighted, +: sold above the price), and
the share of the mesos it prices at all. Segments: clean normal / clean unusual stats / scrolled finished with points /
scrolled with points and slots left / scrolled without points (points: a stat a scroll of the type raises differs from
the item's typical clean copy).
"""
import bisect
import collections
import json
import math
import os
import pickle
import sqlite3
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ov  # noqa: E402
from build import ROOT, TIP, ms, serial_key  # noqa: E402

H = 3600 * 1000
LIVE_H = 6
SEGS = ("clean, normal stats", "clean, unusual stats", "scrolled, finished, points", "scrolled, slots left, points",
        "scrolled, no points")
FLOOR = math.log10(1.13)      # two identical copies sell within about 13% of each other
pct = ov.pct


def parse(stats):
    s = json.loads(stats)
    left = s.get("Remaining Enhancements")
    left = left.get("value") if isinstance(left, dict) else None
    return left, {TIP[k]: v["value"] for k, v in s.items() if k in TIP and isinstance(v, dict)
                  and isinstance(v.get("value"), (int, float))}


class Data:
    """The sales of data.py's pickle with their seller, serial and cell; every listed copy's readings by item."""

    def __init__(self, d, listings, sale_keys, shop_scans):
        """listings: rows (item, stats json, price, serial, t ms, shop key, seller); sale_keys {sale id: (seller,
        serial)}; shop_scans {shop key: [t ms of its good scans]}."""
        self.d, self.rows = d, d["rows"]
        rows = self.rows
        self.n = len(rows)
        reg = collections.defaultdict(dict)       # item -> {(stats, L): cell index}
        finals = collections.defaultdict(list)    # item -> [(final, L)] by cell index

        def cell(item, final, L):
            key = (tuple(sorted(final.items())), L)
            if key not in reg[item]:
                reg[item][key] = len(finals[item])
                finals[item].append((final, L))
            return reg[item][key]
        for r in rows:
            r["seller"], r["serial"] = sale_keys.get(r["id"], (r.get("seller"), r.get("serial")))   # (a query row carries its own)
            r["cell"] = cell(r["item"], r["final"], r["L"])
        slots = {r["item"]: r["N"] for r in rows}
        seen, sellers = {}, {}
        reads = collections.defaultdict(lambda: collections.defaultdict(list))   # item -> serial -> [(t, price, shop, seller, cell)]
        for item, stats, price, serial, t, shop, seller in listings:
            if item not in slots:
                continue
            if stats not in seen:
                seen[stats] = parse(stats)
            L, final = seen[stats]
            if L is None or L > slots[item]:
                continue
            reads[item][serial].append((t, price, shop, sellers.setdefault(seller, len(sellers)), cell(item, final, L)))
        self.sellers = sellers
        self.asks = {}        # item -> arrays over readings in time order: t, log10 price, serial no, gone time, seller no, cell
        self.serial_no = {}   # item -> {serial: no}
        for item, by in reads.items():
            T, P, S, G, W, C = [], [], [], [], [], []
            self.serial_no[item] = {s: n for n, s in enumerate(by)}
            for n, v in enumerate(by.values()):
                v.sort()
                scans = shop_scans.get(v[-1][2], [])
                j = bisect.bisect_right(scans, v[-1][0])
                gone = scans[j] if j < len(scans) else math.inf     # (its shop's next good scan after its last reading)
                for t, p, _, w, c in v:
                    T.append(t), P.append(math.log10(p)), S.append(n), G.append(gone), W.append(w), C.append(c)
            o = np.argsort(T, kind="stable")
            self.asks[item] = tuple(np.array(x)[o] for x in (T, P, S, G, W, C))
        self.vec = {}         # item -> [cells, stats + 1]: each cell's stats and slots left, for the dominance rule
        for item, cs in finals.items():
            names = sorted({s for f, _ in cs for s in f})
            self.vec[item] = np.array([[f.get(s, 0) for s in names] + [L] for f, L in cs], float)
        self.finals = finals
        self.y = np.log10([r["price"] for r in rows])
        self.w = np.array([r["price"] for r in rows], float)
        self.t = np.array([r["t"] for r in rows])
        self.real = np.array([not r.get("q") for r in rows])     # (False: a copy to price, data.build's queries: never a sale)
        typ, fams = d["typ"], d["fams"]
        used = np.array([r["L"] < r["N"] for r in rows])
        left = np.array([r["L"] > 0 for r in rows])
        pts = np.array([any(r["final"].get(f["stat"], 0) != typ[r["item"]].get(f["stat"], 0) for f in fams[r["type"]])
                        for r in rows])
        normal = np.array([r["typical"] == 1 for r in rows])
        self.seg = np.where(~used & normal, 0, np.where(~used, 1, np.where(~pts, 4, np.where(left, 3, 2))))
        self.items = np.array([r["item"] for r in rows])
        self.segs = SEGS
        self._features()

    def live(self, i):
        """The item's live asks when sale i was seen: (log10 price, seller no, cell) of each listed copy's latest
        reading in the LIVE_H hours before, its shop not read again without it since, never the sold copy itself."""
        r = self.rows[i]
        a = self.asks.get(r["item"])
        if a is None:
            return (np.zeros(0),) * 3
        T, P, S, G, W, C = a
        lo, hi = np.searchsorted(T, r["t"] - LIVE_H * H), np.searchsorted(T, r["t"])
        keep = G[lo:hi] >= r["t"]
        own = self.serial_no[r["item"]].get(r["serial"], -1)
        keep &= S[lo:hi] != own
        idx = np.arange(lo, hi)[keep]
        if not len(idx):
            return (np.zeros(0),) * 3
        _, last = np.unique(S[idx][::-1], return_index=True)      # each copy's latest reading
        idx = idx[len(idx) - 1 - last]
        return P[idx], W[idx], C[idx]

    def _features(self):
        """Per sale: its cell's earlier sales and live asks, and the cheapest strictly better live copy."""
        rows, n = self.rows, self.n
        by = collections.defaultdict(list)
        for i in np.argsort(self.t, kind="stable"):
            by[(rows[i]["item"], rows[i]["cell"])].append(i)
        self.sc = [None] * n      # (log10 prices, ages ms, same seller, same serial, sale index) of the cell's earlier sales, oldest first
        # (each cell's rows are in time order: the earlier sales are a prefix; sellers and serials as numbers, to compare
        #  them all at once: the same arrays, 27 s -> a few)
        sn, cn = {}, {}
        seller = np.array([sn.setdefault(r["seller"], len(sn)) for r in rows])
        serial = np.array([cn.setdefault(r["serial"], len(cn)) for r in rows])
        no_serial = cn.get(None, -1)
        for g in by.values():
            g = np.array(g)
            sold = g[self.real[g]]
            ts = self.t[sold]
            for i in g:
                e = sold[:np.searchsorted(ts, self.t[i])]
                self.sc[i] = (self.y[e], self.t[i] - self.t[e], seller[e] == seller[i],
                              (serial[e] == serial[i]) & (serial[i] != no_serial), e)
        self.ak = [None] * n      # (log10 prices, same seller) of the cell's live asks
        self.better = np.full((n, 2), np.inf)     # the cheapest strictly better live copy: any seller, another seller
        for i, r in enumerate(rows):
            P, W, C = self.live(i)
            me = self.sellers.get(r["seller"], -1)
            same = C == r["cell"]
            self.ak[i] = (P[same], W[same] == me)
            if len(P):
                V = self.vec[r["item"]]
                dom = (V[C] >= V[r["cell"]]).all(1) & ~same
                if dom.any():
                    self.better[i, 0] = P[dom].min()
                    if (dom & (W != me)).any():
                        self.better[i, 1] = P[dom & (W != me)].min()

    # ---- comparables -------------------------------------------------------------------------------------------
    def sales_comp(self, last=None, half_h=None, seller=True, serial=True, lookback_h=None, half_n=None):
        """(log10 comparable, how many) from each sale's earlier identical sales: the median of the last `last`
        (all), weighted 0.5 ^ (age / half_h) when given, or 0.5 ^ (the sales newer than it / half_n); seller / serial
        False: without the same seller's / the same copy's earlier sales; lookback_h: only sales seen in the last so
        many hours."""
        out, cnt = np.full(self.n, np.nan), np.zeros(self.n, int)
        for i, (y, age, ss, sr, _) in enumerate(self.sc):
            m = np.ones(len(y), bool)
            if not seller:
                m &= ~ss
            if not serial:
                m &= ~sr
            if lookback_h:
                m &= age <= lookback_h * H
            y, age = y[m], age[m]
            if last:
                y, age = y[-last:], age[-last:]
            if len(y):
                wt = 0.5 ** (age / (half_h * H)) if half_h else 0.5 ** (np.arange(len(y))[::-1] / half_n) if half_n else None
                out[i], cnt[i] = (wmedian(y, wt) if wt is not None else np.median(y)), len(y)
        return out, cnt

    def ask_comp(self, q=10, seller=True):
        """(log10 of the q-th percentile of each sale's identical live asks (0: the lowest), how many)."""
        out, cnt = np.full(self.n, np.nan), np.zeros(self.n, int)
        for i, (p, same) in enumerate(self.ak):
            if not seller:
                p = p[~same]
            if len(p):
                out[i], cnt[i] = np.percentile(p, q), len(p)
        return out, cnt

    # ---- scores ------------------------------------------------------------------------------------------------
    def score(self, pred, mask=None):
        """(share of the mesos priced, price-weighted miss %, each-sale-equal miss %, lean %) over mask."""
        m = np.ones(self.n, bool) if mask is None else mask
        ok = m & np.isfinite(pred)
        if not ok.any():
            return 0.0, math.nan, math.nan, math.nan
        res = (self.y - pred)[ok]
        return (self.w[ok].sum() / self.w[m].sum(), pct(np.average(np.abs(res), weights=self.w[ok])),
                pct(np.mean(np.abs(res))), pct(np.average(res, weights=self.w[ok])))

    def line(self, name, pred, mask=None):
        c, a, b, lean = self.score(pred, mask)
        return f"{name:58s} priced {c:5.0%}  miss {a:6.1f}%  each sale equal {b:6.1f}%  lean {lean:+6.1f}%"

    def table(self, title, pred):
        """The error table of one version: per segment, its sales priced, share of the mesos, the three numbers, its
        share of all the error and of the error above the identical-copy floor."""
        ok = np.isfinite(pred)
        miss = np.where(ok, np.abs(self.y - pred), 0)
        err, above = self.w * miss, self.w * np.maximum(miss - FLOOR, 0) * ok
        print(f"{title}: prices {self.w[ok].sum() / self.w.sum():.0%} of the mesos ({ok.sum()} of {self.n} sales)")
        print(f"  {'':30s} {'sales':>6s} {'mesos':>6s} {'priced':>7s} {'miss':>7s} {'equal':>7s} {'lean':>7s} {'of error':>9s} {'above floor':>12s}")
        for s, name in list(enumerate(SEGS)) + [(None, "all")]:
            m = np.ones(self.n, bool) if s is None else self.seg == s
            c, a, b, lean = self.score(pred, m)
            print(f"  {name:30s} {m.sum():6d} {self.w[m].sum() / self.w.sum():6.0%} {c:7.0%} {a:6.1f}% {b:6.1f}% {lean:+6.1f}% "
                  f"{err[m].sum() / err.sum():9.0%} {above[m].sum() / max(above.sum(), 1e-9):12.0%}")


def wmedian(v, w):
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return v[o][np.searchsorted(c, c[-1] / 2)]


def load(pkl, db_path, loc=None):
    """loc {(channel, room): factor}: every sale's and listed copy's price divided by its shop's (fundamental.py)."""
    d = pkl if isinstance(pkl, dict) else pickle.load(open(pkl, "rb"))     # (model.py gives data.build's dict itself)
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    f = (lambda ch, rm: loc.get((ch, rm), 1.0)) if loc else (lambda ch, rm: 1.0)
    if loc:
        at = {i: (ch, rm) for i, ch, rm in db.execute("SELECT id, channel, room FROM sales")}
        for r in d["rows"]:
            r["price"] = r["price"] / f(*at.get(r["id"], (None, None)))
    keys = {i: (seller, serial_key(serial)) for i, seller, serial in db.execute("SELECT id, seller, serial FROM sales")}
    shop = "s.seller || '|' || s.channel || '|' || s.room"
    scans = collections.defaultdict(list)
    for k, at in db.execute(f"SELECT {shop}, s.scanned_at FROM scans s WHERE s.excluded IS NULL AND s.complete IS NOT 0"):
        scans[k].append(ms(at))
    for v in scans.values():
        v.sort()
    listings = ((item, stats, price / f(ch, rm), serial_key(serial), ms(at), k, seller) for item, stats, price, serial, at, k, seller, ch, rm in db.execute(
        f"SELECT l.item_id, l.stats, l.price, l.serial, s.scanned_at, {shop}, s.seller, s.channel, s.room FROM listings l JOIN scans s "
        "ON s.id = l.scan_id WHERE l.stats_checked = 1 AND l.stats IS NOT NULL AND l.price > 0 AND l.serial IS NOT NULL "
        "AND l.sold = 0 AND s.excluded IS NULL"))
    return Data(d, listings, keys, scans)


def self_check():
    """A made-up item: comparables are earlier sales only, the sold copy's own listing never counts, a listing seen
    gone doesn't either, and the strictly better copy is found."""
    st = lambda a, left: json.dumps({"Weapon Attack": {"value": a}, "Remaining Enhancements": {"value": left}})
    row = lambda i, t, price, a, left, seller, serial: {
        "id": i, "item": 1, "name": "x", "type": "Gloves", "t": t * H, "price": price, "N": 5, "L": left, "k": None,
        "final": {"WATK": a}, "typical": int(a == 0 and left == 5), "B": {}, "scroll": {}}
    d = {"rows": [row(1, 10, 100, 2, 0, "a", "s1"), row(2, 20, 200, 2, 0, "b", "s2"), row(3, 30, 400, 2, 0, "a", "s3"),
                  row(4, 30, 999, 2, 0, "c", "s4")],
         "typ": {1: {"WATK": 0}}, "fams": {"Gloves": [{"stat": "WATK", "unit": 1}]}}
    keys = {1: ("a", "s1"), 2: ("b", "s2"), 3: ("a", "s3"), 4: ("c", "s4")}
    listings = [(1, st(2, 0), 500, "s3", 29 * H, "a|1|1", "a"),      # the sold copy's own listing: never a quote
                (1, st(2, 0), 300, "s9", 28 * H, "d|1|1", "d"),      # an identical copy, live
                (1, st(2, 0), 50, "s8", 27 * H, "e|1|1", "e"),       # seen gone at 29 h: not live at 30 h
                (1, st(2, 0), 70, "s7", 20 * H, "f|1|1", "f"),       # read over 6 h before: not live
                (1, st(3, 0), 350, "s6", 29 * H, "g|1|1", "g"),      # strictly better, live
                (1, st(1, 2), 10, "s5", 29 * H, "h|1|1", "h")]       # neither better nor worse (more slots, less attack)
    D = Data(d, listings, keys, {"e|1|1": [27 * H, 29 * H]})
    c, n = D.sales_comp()
    assert np.isnan(c[0]) and c[1] == 2 and n[2] == 2 and abs(c[2] - (2 + math.log10(2) / 2)) < 1e-9, "earlier sales only"
    assert n[3] == 2, "a sale seen in the same scan is not earlier"
    assert D.sales_comp(seller=False)[1][2] == 1 and D.sales_comp(last=1)[0][2] == math.log10(200)
    a, n = D.ask_comp(0)
    assert n[2] == 1 and abs(a[2] - math.log10(300)) < 1e-9, "own / gone / old listings count as quotes"
    assert abs(D.better[2, 0] - math.log10(350)) < 1e-9 and D.better[0, 0] == np.inf, "the strictly better copy"
    assert list(D.seg) == [2, 2, 2, 2]
    print("self-check ok")


if __name__ == "__main__":
    self_check()
    if len(sys.argv) > 1:
        import report
        report.main(load(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "central", "central.db")))

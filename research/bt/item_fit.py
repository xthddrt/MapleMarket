"""One item's own blend: what premium and how many offers a sale (C), medians and half-lives fit its next sale best, and what a bid at
a share of that blend would have met (owner, 2026-12-29: "recalc specifically for my 4 held items what their most optimal fair blend
should be"; OWNER_DECISIONS 352). Its answers go into fair_formula.OWN.

    .venv/bin/python research/bt/item_fit.py [KEY ...] [--c 10 --premium 1.06]     KEY: an item id or "item id|copy key"; none: the held 4

Its whole history comes from the server in a second or two (GET /api/history); the PC's config with the token: --config (default this
checkout's config.local.json). Every sale is scored on what was known before its shop was read (|log price - log blend|, weighted by
mesos), the 1.5 cut kept, by rolling cross-validation (rolling_cv.py): the CV number first, the best on all history a side note.
Then the settings asked for (--c, --premium; else the best premium and C) through the live code itself, refresh by refresh and smoothed
(fair_formula.line), beside the live ones."""
import argparse
import bisect
import itertools
import json
import math
import os
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.dirname(os.path.abspath(__file__))]
import numpy as np  # noqa: E402
import fair_formula as F  # noqa: E402
import rolling_cv as R  # noqa: E402
import sync_client  # noqa: E402
import trade_items  # noqa: E402

DAY = 86_400_000
C = [0, 1, 2, 3, 5, 7, 10, 20, 40, 80, 160, math.inf]    # offers that count for a sale; 0: offers alone, inf: sales alone
P = np.round(np.arange(0.96, 1.305, 0.005), 3)
HS, HQ = ["live", 1, 2, 3, 5, 8, 12, 20, 40], ["live", 3, 6, 12, 25, 50, 100, 200]   # a median's half in points (live: N / 8 in its limits)
DS, DQ = [0.5, 1, 2, 4, 7, 14], [0.5, 1, 2, 4]           # the days a sale's, an offer's count halves in
AXES = ("H sales", "H offers", "sales N days", "offers N days", "C", "premium")
FITS = {"premium": [5], "C": [4], "C + premium": [4, 5], "medians' H": [0, 1], "N half-lives": [2, 3], "all six": [0, 1, 2, 3, 4, 5]}
HELD = [str(i) for i in sorted(trade_items.HOLD_IDS)] + [f"{i}|{ck}" for i, cks in trade_items.HOLD_COPIES.items() for ck in cks]


def history(cfg, key):
    """(sales [(t, price each, mesos)], offers [(t, price each, seller, serial, when it leaves the quotes)], the reply): an equipment
    copy's offer we bought leaves the quotes then, as in the refresh (sales_fair.own_quotes)."""
    d = sync_client.get(cfg, "/api/history?key=" + urllib.parse.quote(key))
    gone = [(t, p) for t, p in d["bought"]] if "|" in key else []
    out = lambda t, p: next((b for b, q in gone if q == p and 0 <= b - t < DAY), math.inf)   # noqa: E731
    return [(t, p, p * n) for t, p, n, *_ in d["sales"]], [(t, p, seller, sk, out(t, p)) for t, p, seller, sk, _ in d["quotes"]], d


def side(pts, ts, halves, days, high, limits):
    """At each moment of ts, on the points before it: the cut median and the share left of it for each half, N for each half-life."""
    t, lp = np.array([p[0] for p in pts], float), np.log10([p[1] for p in pts])
    out = [np.full((len(ts), len(halves)), np.nan), np.ones((len(ts), len(halves))), np.zeros((len(ts), len(days)))]
    for a, x in enumerate(ts):
        i = int(np.searchsorted(t, x, "left"))
        if not i:
            continue
        old = t[max(0, i - 6000):i]
        out[2][a] = [(0.5 ** ((x - old) / DAY / d)).sum() for d in days]
        n = (0.5 ** ((old[-1] - old) / F.HALF_MS)).sum()
        for b, h in enumerate(halves):
            half = F.half_n(n, limits) if h == "live" else h
            out[0][a, b], out[1][a, b] = cut(lp[max(0, i - max(F.keep(limits), int(6 * half))):i], half, high)
    return out


def cut(v, half, high):
    """fair_formula.cut_median's (median, share left), by numpy."""
    w, o = 0.5 ** (np.arange(len(v) - 1, -1, -1) / half), np.argsort(v, kind="stable")
    v, w = v[o], w[o]
    mid = lambda v, w: v[min(len(v) - 1, int(np.searchsorted(np.cumsum(w), w.sum() / 2 - 1e-12)))]   # noqa: E731
    by = math.log10(F.CUT) + 1e-9
    k = v <= mid(v, w) + by if high else v >= mid(v, w) - by
    return mid(v[k], w[k]), w[k].sum() / w.sum()


def grid(sales, offers):
    """(the miss summed by section and setting, the mesos by section, sales scored)."""
    ev = [x for x in sales if x[0] > max(sales[0][0], offers[0][0])]
    t, y, m = np.array([x[0] for x in ev]), np.log10([x[1] for x in ev]), np.array([x[2] for x in ev], float)
    u, inv = np.unique(t, return_inverse=True)
    (Sm, Sk, Sn), (Qm, Qk, Qn) = ([a[inv] for a in side(*z)] for z in ((sales, u, HS, DS, False, F.SALES), (offers, u, HQ, DQ, True, F.QUOTES)))
    sec = R.section_of(t)
    O, E = np.zeros((R.SECTIONS, len(y))), np.full((R.SECTIONS, *map(len, (HS, HQ, DS, DQ, C, P))), 1e30, np.float32)
    O[sec, np.arange(len(y))] = m
    for a, b, c, d, e in itertools.product(*(range(len(x)) for x in (HS, HQ, DS, DQ, C))):
        if (C[e] == 0 and (a or c)) or (C[e] == math.inf and (b or c or d)):   # (a side alone: the other's settings change nothing)
            continue
        ns, nq = Sn[:, c] * Sk[:, a], Qn[:, d] * Qk[:, b]
        w = np.zeros(len(y)) if C[e] == 0 else ns / (ns + nq / C[e])
        E[:, a, b, c, d, e] = O @ np.abs((y - w * Sm[:, a] - (1 - w) * Qm[:, b])[:, None] + (1 - w)[:, None] * np.log10(P))
    return E, np.bincount(sec, m, R.SECTIONS), len(y)


def named(ix):
    return ", ".join(f"{n} {v[i]}" for n, v, i in zip(AXES, (HS, HQ, DS, DQ, C, P), ix))


def fits(E, W, live):
    """Prints each fit's CV miss beside the live setting's on the same nine tests; returns the best (C, premium) on all history."""
    was = E[(slice(None), *live)]
    print(f"  live: {R.pct(was[1:].sum(), W[1:].sum()):.2f}% on the nine tests ({named(live)})")
    for nm, free in FITS.items():
        X = E[(slice(None), *(slice(None) if k in free else slice(live[k], live[k] + 1) for k in range(6)))]
        r, i = R.rolling(X.reshape(len(X), -1), W), np.unravel_index(int(X.sum(0).argmin()), X.shape[1:])
        ix = tuple(int(i[k]) if k in free else live[k] for k in range(6))
        print(f"  {nm:13s} CV {r['miss']:.2f}%, {int((r['sum'] < was[1:] - 1e-9).sum())} of 9 better | on all history {R.pct(X.sum(0).min(), W.sum()):.2f}% at {named(ix)}")
        if nm == "C + premium":
            best = C[ix[4]], float(P[ix[5]])
    return best


def bids(key, sales, offers, sets, shares=(0.90, 0.925, 0.95, 0.97, 1.0), days=28):
    """Each setting (C, premium) through fair_formula.line: its miss, where the sales stand to it, and the offers a week at each share."""
    now = int(time.time() * 1000)
    lo = now - days * DAY
    for nm, (c, premium) in sets.items():
        say = 1 / max(c, 1e-9)
        ln = list(F.line([(t, math.log10(p)) for t, p, _ in sales], [(t, math.log10(p)) for t, p, *_ in offers], premium, F.SALES_HALF_FIXED.get(key), until=now, say=say))
        T = [t for t, _ in ln]
        at = lambda t: 10 ** ln[i][1] if (i := bisect.bisect_right(T, t) - 1) >= 0 else None   # noqa: E731
        r = np.array([(t, math.log10(p / f), m) for t, p, m in sales if t > max(sales[0][0], offers[0][0]) and (f := at(t))])
        new = r[r[:, 0] >= lo]
        met = {d: {} for d in shares}
        for t, p, seller, sk, _ in offers:
            if t >= lo and (f := at(t)):
                for d in shares:
                    if p <= d * f:
                        met[d].setdefault(sk or (seller, round(p)), p)   # (a copy once, at its first read that is cheap enough)
        print(f"  {nm:5s} C {c}, premium {premium}: fair now {10 ** ln[-1][1]:,.0f}; smoothed miss {R.pct((abs(r[:, 1]) * r[:, 2]).sum(), r[:, 2].sum()):.2f}%; "
              f"sales at {10 ** np.median(r[:, 1]):.3f} x fair" + (f", {10 ** np.median(new[:, 1]):.3f} the last {days} days ({len(new)})" if len(new) else "")
              + "; offers a week at " + ", ".join(f"{d:g}: {len(v) * 7 / days:.1f} ({sum(v.values()) * 7 / days / 1e6:.0f}M)" for d, v in met.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("keys", nargs="*", default=HELD)
    ap.add_argument("--c", type=float)
    ap.add_argument("--premium", type=float)
    ap.add_argument("--config", default=os.path.join(ROOT, "config.local.json"))
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    for key in a.keys:
        t0 = time.time()
        sales, offers, d = history(cfg, key)
        t1 = time.time()
        premium, say = F.own(key, F.PREMIUM[d["kind"]])
        E, W, n = grid(sales, offers)
        print(f"\n{d['name']} ({key}): {len(sales):,} sales ({n:,} scored), {len(offers):,} offers; read in {t1 - t0:.1f} s, fitted in {time.time() - t1:.1f} s")
        near = lambda v, x: min(range(len(v)), key=lambda i: abs(v[i] - x))   # noqa: E731
        best = fits(E, W, (0, 0, DS.index(1), DQ.index(1), near(C, 1 / say), near(P, premium)))
        bids(key, sales, offers, {"live": (round(1 / say, 6), premium), "own": (best[0] if a.c is None else a.c, best[1] if a.premium is None else a.premium)})


if __name__ == "__main__":
    main()

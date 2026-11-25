"""Which fair formulation fits best, by kind of item (owner, 2026-11-22: "re-assess with our improved data what fair
formulation is most optimal ... split it by scrolls, nx, stars and clean equipments and all others ... test what is
the best fit for the items first").

The fair price's job: say what the item sells for next. So each formulation is scored on every sale against the fair
it gave just before that sale (only data from before it), by kind of item:
    miss      |log10(fair) - log10(sale price)|, as a percentage; each sale equal, and weighted by its mesos
    bias      the median of fair / sale - 1 (0: as many sales above the fair as below)
The formulation (research/fairprice/fair_simple.py): raw = (1 - w) S + w A when 3 or more asks are live, else S + thin;
S the weighted median of the last sales (half-life H sales); A a percentile of the live asks; smoothed (alpha) with a
trend on 15-minute ticks. Tried here, one change at a time from today's, then the best of each together:
    w      the asks' weight                         q      the asks' percentile ('min10': today's, the cheapest ask
    hs     H as a multiple of today's                        under 10 asks; '10', '25', '50': interpolated between offers)
    thin   what is added to S under 3 asks          alpha  the smoothing
Chosen on the sales before SPLIT, reported on those after it (out of sample).

    MM_DB=<snapshot> .venv-research/bin/python refit.py [out.pkl]
"""
import collections
import itertools
import multiprocessing
import os
import pickle
import sys
import time
import types

import numpy as np
import pandas as pd

R = "/home/bob/MapleMarket/research"
sys.path.insert(0, R + "/fairprice")
import export_fair as E  # noqa: E402
H, fair_v3, FS = E.H, E.fair_v3, E.fair_simple

T0_EVAL = 2461361.75      # 2026-11-17 00:00 -06:00: the game server's data, a shop read once
MIN_PRIOR = 10            # a sale is scored when its item has this many sales before it
HS = (0.5, 1.0, 2.0)
QS = ("min10", "10", "25", "50")
BASE = dict(w=0.2, q="min10", hs=1.0, thin=float(np.log10(1.05)), alpha=0.25)
BETA = FS.BETA
ITEMS = []                # per item: (key, group, arrays), set before the workers fork


def pct(v, p):
    """The p-th percentile of sorted v, interpolated between its values."""
    pos = p * (len(v) - 1)
    lo = int(pos)
    return v[lo] + (v[min(lo + 1, len(v) - 1)] - v[lo]) * (pos - lo)


def ticks_of(ts, qt, t_end):
    end = max(ts[-1], qt[-1] if len(qt) else ts[-1], t_end) + FS.TICK
    return np.arange(np.floor(ts[0] / FS.TICK) + 1, np.floor(end / FS.TICK) + 2) * FS.TICK


def parts(a):
    """S for each half-life scale and the asks' percentiles, at every tick (fair_simple._fair's own rules)."""
    ts, lp, qt, qlp, qvu, qlin, t_end = a
    tk = ticks_of(ts, qt, t_end)
    S = np.full((len(HS), len(tk)), np.nan)
    A = np.full((len(QS), len(tk)), np.nan)
    n_asks = np.zeros(len(tk), int)
    for i, t in enumerate(tk):
        k = np.searchsorted(ts, t, side="left")
        if k == 0:
            continue
        day = k - np.searchsorted(ts, t - FS.S_DAY, side="left")
        for j, hs in enumerate(HS):
            Hh = max(FS.HALF_LIFE_MIN, FS.HALF_LIFE_SHARE * day) * hs
            n = int(min(k, max(6 * Hh, FS.N_SALES)))
            S[j, i] = FS._wmed(lp[k - n:k], 0.5 ** (np.arange(n)[::-1] / Hh))
        lo, hi = np.searchsorted(qt, t - FS.AGE_CAP, side="right"), np.searchsorted(qt, t, side="left")
        if hi - lo >= FS.MIN_ASKS:
            lin = qlin[lo:hi][::-1]
            _, first = np.unique(lin, return_index=True)
            idx = lo + (hi - lo - 1 - first)
            x = np.sort(qlp[idx[qvu[idx] > t]])
            n_asks[i] = len(x)
            if len(x) >= FS.MIN_ASKS:
                A[0, i] = x[min(int(FS.ASK_Q * len(x)), len(x) - 1)]
                A[1, i], A[2, i], A[3, i] = pct(x, 0.10), pct(x, 0.25), pct(x, 0.50)
    return tk, S, A, n_asks


def one(n):
    """For item n: every candidate's miss (log10 fair - log10 price) at each scored sale; None with none to score."""
    key, group, a = ITEMS[n]
    ts, lp, mesos = a[0], a[1], a[7]
    ok = (np.arange(len(ts)) >= MIN_PRIOR) & (ts >= T0_EVAL)
    if not ok.any():
        return None
    tk, S, A, n_asks = parts(a[:7])
    raw = np.empty((len(CANDS), len(tk)))
    for c, cand in enumerate(CANDS):
        s = S[HS.index(cand["hs"])]
        av = A[QS.index(cand["q"])]
        raw[c] = np.where(np.isfinite(av), (1 - cand["w"]) * s + cand["w"] * av, s + cand["thin"])
    alpha = np.array([c["alpha"] for c in CANDS])
    L, T = np.empty_like(raw), np.empty_like(raw)
    lv, tr = raw[:, 0].copy(), np.zeros(len(CANDS))
    L[:, 0], T[:, 0] = lv, tr
    for i in range(1, raw.shape[1]):
        e = raw[:, i] - (lv + tr)
        lv = lv + tr + alpha * e
        tr = tr + BETA * alpha * e
        L[:, i], T[:, i] = lv, tr
    j = np.searchsorted(tk, ts[ok], side="left") - 1
    good = j >= 0
    jj = np.maximum(j, 0)
    fair = L[:, jj] + T[:, jj] * (ts[ok] - tk[jj]) / FS.TICK
    miss = (fair - lp[ok])[:, good]
    prev = np.searchsorted(ts, ts[ok], side="left") - 1          # the last sale strictly before this one's moment
    gap_h = ((ts[ok] - ts[np.maximum(prev, 0)]) * 24)[good]
    return group, key, ts[ok][good], mesos[ok][good], miss.astype(np.float32), gap_h.astype(np.float32), n_asks[jj][good]


def candidates(extra=()):
    out = [dict(BASE)]
    for k, vals in (("w", (0.0, 0.1, 0.3, 0.5)), ("q", ("10", "25", "50")), ("hs", (0.5, 2.0)), ("thin", (0.0,)), ("alpha", (0.5, 1.0))):
        out += [dict(BASE, **{k: v}) for v in vals]
    out += [c for c in extra if c not in out]
    return out


def label(c):
    d = [f"{k} {c[k]:.3g}" if isinstance(c[k], float) else f"{k} {c[k]}" for k in BASE if c[k] != BASE[k]]
    return "today's" if not d else ", ".join(d).replace("thin 0", "thin +0%")


def load():
    """(key, group, arrays) of every item with sales: the Fair export's own events (equipment: the clean-equivalent prices
    of the copies priced from 3+ identical sales)."""
    H.KEEP_NOSTATS = H.KEEP_SCROLLED = H.KEEP_TIMED = True
    sales, quotes, keys = H._timed_build()
    perm_items = H.permanent_items()
    perm = types.SimpleNamespace(sales=sales[~H.timed_apart(sales, perm_items)], quotes=quotes[~H.timed_apart(quotes, perm_items)], keys=keys)
    E.FACTORS = E.equip_factors()[0]   # (the copy factors; [1] the labels)
    if not E.FACTORS:
        raise SystemExit("no equipment factors for this snapshot: run research/optimize/export_equip_deviation.py on it first")
    sys.path.insert(0, R + "/deepdive/quotes")
    import quote_book
    qe = quote_book.read_events(["quote_id", "listing_id"])
    perm.sales, perm.quotes = E.clean_equivalent(perm.sales, perm.quotes, qe.drop_duplicates("quote_id", keep="last").set_index("quote_id").listing_id, keys)
    del qe, sales, quotes
    ev = fair_v3.item_events(perm, equip_stats=False)
    traded = FS.traded_groups()
    items = []
    for key in ev.all_keys():
        a, q = ev.sales_arrays(key), ev.quotes_arrays(key)
        if not len(a.get("t_known", ())):
            continue
        info = ev.info(key)
        iid = int(str(key).split("|")[0])
        group = ("stars" if 2070000 <= iid <= 2079999 else "scrolls" if traded.get(str(iid)) == FS.SCROLLS
                 else "NX" if info["is_cash"] == 1 else "clean equipment" if info["category"] == "Equip" else "others")
        vu = q["valid_until"].astype(float)
        items.append((str(key), group, (a["t_known"].astype(float), a["lp"].astype(float), q["t"].astype(float), q["lp"].astype(float),
                                        np.where(np.isnan(vu), np.inf, vu), pd.factorize(q["lineage_id"])[0], float(ev.t_known_max or H.T_END),
                                        (a["price_each"] * a["quantity"]).astype(float))))
    return items


def score(res, split):
    """{group: {candidate index: (n train, miss train, n test, miss test, mesos-weighted miss test, bias test)}}."""
    by = collections.defaultdict(list)
    for r in res:
        if r is not None:
            by[r[0]].append(r)
    out = {}
    for g, rs in by.items():
        t = np.concatenate([r[2] for r in rs]); w = np.concatenate([r[3] for r in rs]); m = np.concatenate([r[4] for r in rs], axis=1)
        gap = np.concatenate([r[5] for r in rs]); na = np.concatenate([r[6] for r in rs])
        item = np.concatenate([np.full(len(r[2]), i) for i, r in enumerate(rs)])
        tr, te = t < split, t >= split
        # how sure the check's differences from today's are: the items drawn again 200 times (an item's sales go together)
        rng = np.random.default_rng(0)
        d = np.abs(m[:, te]) - np.abs(m[0, te])
        it = item[te]
        sums = np.stack([np.bincount(it, weights=d[c], minlength=len(rs)) for c in range(m.shape[0])])
        cnt = np.bincount(it, minlength=len(rs))
        boot = []
        for _ in range(200):
            pick = rng.integers(0, len(rs), len(rs))
            boot.append(sums[:, pick].sum(axis=1) / max(cnt[pick].sum(), 1))
        se = np.std(boot, axis=0) * np.log(10) * 100          # in points of the miss (near enough at these sizes)
        buckets = {"under 1 h": gap < 1, "1-6 h": (gap >= 1) & (gap < 6), "over 6 h": gap >= 6, "under 3 asks live": na < 3}
        p = lambda x: 100 * (10 ** x - 1)   # noqa: E731
        big = np.log10(1.25)
        out[g] = {"items": len(rs), "n_train": int(tr.sum()), "n_test": int(te.sum()), "rows": [
            (p(np.abs(m[c, tr]).mean()), p(np.abs(m[c, te]).mean()), p(np.average(np.abs(m[c, te]), weights=w[te])),
             p(np.median(m[c, te])), p(np.median(np.abs(m[c, te]))),
             100 * float((m[c, te] < -big).mean()), 100 * float((m[c, te] > big).mean()),   # fair over 25% under / over the sale
             p(np.abs(m[c]).mean()), float(se[c])) for c in range(m.shape[0])],
            "by": {b: (int((mk & te).sum()), [p(np.abs(m[c, mk & te]).mean()) if (mk & te).any() else float("nan") for c in range(m.shape[0])],
                       [p(np.median(m[c, mk & te])) if (mk & te).any() else float("nan") for c in range(m.shape[0])]) for b, mk in buckets.items()}}
    return out


def show(sc, cands):
    for g in ("scrolls", "NX", "stars", "clean equipment", "others"):
        if g not in sc:
            continue
        s = sc[g]
        print(f"\n== {g}: {s['items']} items, {s['n_train']:,} sales to choose on, {s['n_test']:,} to check on")
        print(f"   {'formulation':34s} {'miss, chosen on':>16s} {'miss, check':>12s} {'by mesos':>9s} {'bias':>7s} {'fair 25%+ under':>16s} {'25%+ over':>10s}")
        base = s["rows"][0]
        order = sorted(range(len(cands)), key=lambda c: s["rows"][c][0])
        for c in [0] + [c for c in order if c != 0]:
            r = s["rows"][c]
            print(f"   {label(cands[c]):34s} {r[0]:15.2f}% {r[1]:11.2f}% {r[2]:8.2f}% {r[3]:+6.2f}% {r[5]:15.2f}% {r[6]:9.2f}%" + ("" if c == 0 else f"   ({r[1] - base[1]:+.2f} +- {r[8]:.2f} on the check)"))
        pick = [c for c in range(len(cands)) if cands[c] in (BASE, dict(BASE, w=0.0), dict(BASE, w=0.5), dict(BASE, q="10"), dict(BASE, thin=0.0), dict(BASE, w=0.5, q="50"))]
        print("   by the time since the item's previous sale (the check's sales; miss, and bias in brackets):")
        for b, (n, miss, bias) in s["by"].items():
            print(f"     {b:18s} {n:>7,} sales: " + "; ".join(f"{label(cands[c])} {miss[c]:.2f}% ({bias[c]:+.1f}%)" for c in pick))


CANDS = candidates([dict(BASE, w=0.1, q="10"), dict(BASE, q="10", thin=0.0), dict(BASE, w=0.0, hs=2.0), dict(BASE, w=0.1, q="10", hs=2.0),
                    dict(BASE, w=0.3, q="25"), dict(BASE, w=0.5, q="50"), dict(BASE, w=0.0, alpha=1.0), dict(BASE, q="10", alpha=0.5)])

if __name__ == "__main__":
    t0 = time.time()
    ITEMS = load()
    print(f"{len(ITEMS)} items with sales, loaded in {time.time() - t0:.0f} s", flush=True)
    import gc
    gc.collect()
    t_all = np.concatenate([a[0][(np.arange(len(a[0])) >= MIN_PRIOR) & (a[0] >= T0_EVAL)] for _, _, a in ITEMS])
    split = float(np.quantile(t_all, 0.7))
    workers = int(os.environ.get("WORKERS", "10"))
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        res = pool.map(one, range(len(ITEMS)), chunksize=8)
    sc = score(res, split)
    print(f"scored in {time.time() - t0:.0f} s; chosen on the sales before julian day {split:.2f}, checked on those after", flush=True)
    show(sc, CANDS)
    if len(sys.argv) > 1:
        pickle.dump({"cands": CANDS, "score": sc, "split": split, "res": [r for r in res if r is not None]}, open(sys.argv[1], "wb"))

"""The Etc S-curve refitted on the owner's Etc list as it is now (owner, 2026-12-05: "can you fit another S curve now for
ETC with all the included ETC items vs what it is. over all data"): the twelve of trade_items.ETC_IDS (the seven of
11-30 and the five of 12-05), every sale since the data begins, by refit14.py's recipe (the live curve's: the
mesos-weighted 2% pinball loss of min(S, 0.78), floor 0..cap, top under 1.2, steepness 0.3..8; lots under 0.1 x fair
left out), from what this PC can reach: each item's whole sales series from the server (/api/fair/item, no days: from
2026-11-11) and the offers this PC's own scrapers saw (their market.db: 11-27 on; the server serves no offers), the
cheapest quarter of each item's offers under fair as refit14 takes them. Fitted on the twelve, on the old seven alone
(what the live curve was fitted on, as a check of this data against the server's), and on sales only; each against
the live curve: bid / fair at a range of fairs, the share of the lots' mesos at or under the bid (target 2%), and the
same fitted on the first 60% of the days and checked on the last 40%.

    .venv-research/bin/python research/scurve_refit/etc_refit12.py <folder of the items' series> [market.db ...]
"""
import glob
import json
import os
import sqlite3
import sys
from datetime import datetime

import numpy as np

from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
import buy_rule as BR  # noqa: E402
import trade_items  # noqa: E402

SHARE, OFFER_SHARE, DAY, CAP = 0.02, 0.25, 86_400_000, BR.S_CEILING
NEW = {4020008, 4003004, 4001000, 2100010, 2100011}   # (the five of 2026-12-05)
FAIRS = (3e3, 1e4, 3e4, 5e4, 7e4, 1e5, 2e5, 4e5)


def S(x, lo, top, lm, g):
    return lo + (top - lo) / (1 + 10 ** (g * (lm - x)))


def bid(x, c):
    return np.minimum(S(x, c["floor"], c["top"], np.log10(c["half_way"]), c["steepness"]), c["cap"])


def bounded(th, cap, x):
    lo, top, lm, g = th
    lo = min(max(lo, 0.0), cap)
    return lo, min(max(top, lo + 0.01), 1.2), min(max(lm, x.min()), x.max()), min(max(g, 0.3), 8.0)


def fit(x, r, w, cap, starts):
    ws = w / w.sum()

    def loss(th):
        lo, top, lm, g = bounded(th, cap, x)
        e = r - np.minimum(S(x, lo, top, lm, g), cap)
        return float(np.sum(ws * np.where(e >= 0, SHARE * e, (SHARE - 1) * e)))
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 4000})
                for s in starts), key=lambda m: m.fun)
    lo, top, lm, g = bounded(best.x, cap, x)
    return {"floor": float(lo), "top": float(top), "half_way": float(10 ** lm), "steepness": float(g), "cap": cap}


def wq(v, w, q):
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return v[o][min(np.searchsorted(c, q * c[-1]), len(v) - 1)]


def local_offers(iid, dbs):
    """[(first seen ms, price each, units)] of this item's offers the local scrapers saw, each once: one at the same
    price, bundle, channel and room within 24 h of its last sighting is the same lot (refit14's rule)."""
    rows = []
    for path in dbs:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        rows += db.execute("SELECT s.scanned_at, l.price, l.bundle_size, l.quantity, s.channel, s.room, s.seller FROM listings l "
                           "JOIN scans s ON s.id = l.scan_id WHERE l.item_id = ? AND l.price > 0 AND l.quantity > 0", (iid,)).fetchall()
        db.close()
    rows = [(datetime.fromisoformat(at).timestamp() * 1000,) + tuple(rest) for at, *rest in rows]
    seen, out = {}, []
    for t, price, b, n, ch, rm, seller in sorted(rows):
        if seller in trade_items.OUR_SELLERS:
            continue
        b = b or 1
        key = (price / b, b, ch, rm)
        prev = seen.get(key)
        seen[key] = t
        if prev is not None and t - prev < DAY:
            continue
        out.append((t, price / b, n * b))
    return out


def lots(folder, dbs, ids):
    """[(item id, "sale" | "offer", t ms, fair, price / fair, units)] of every lot of these items."""
    out = []
    for iid in ids:
        s = json.load(open(os.path.join(folder, f"{iid}.json")))
        line = [(p[0], p[1]) for p in s["fair"] if p[1]]
        sl = [(p[0], p[3], p[4] * (p[5] or 1)) for p in s["sales"] if p[3] and p[4]]
        if not line or len(sl) < BR.MIN_SALES:
            continue
        ft = np.array([p[0] for p in line], float)
        fv = np.array([p[1] for p in line], float)

        def fair_before(tt):
            i = np.searchsorted(ft, float(tt), "left") - 1
            return fv[i] if i >= 0 else None
        for tt, p, n in sl:
            f = fair_before(tt)
            if f:
                out.append((iid, "sale", tt, f, p / f, n))
        offers = []
        for tt, p, n in local_offers(iid, dbs):
            f = fair_before(tt)
            if f and p < f:
                offers.append((tt, f, p / f, n))
        if offers:
            cut = wq(np.array([o[2] for o in offers]), np.array([o[3] for o in offers], float), OFFER_SHARE)
            out += [(iid, "offer", tt, f, r, n) for tt, f, r, n in offers if r <= cut]
    return [row for row in out if row[4] >= 0.1]   # (refit14: an Etc lot under 0.1 x fair is a mistake, left out)


def report(name, L, live, starts):
    t = np.array([row[2] for row in L])
    x = np.log10(np.array([row[3] for row in L]))
    r = np.array([row[4] for row in L])
    w = np.array([row[5] for row in L]) * np.array([row[3] for row in L])
    tr, te = t <= t.min() + 0.6 * (t.max() - t.min()), t > t.min() + 0.6 * (t.max() - t.min())
    new = fit(x, r, w, CAP, starts)
    new_tr = fit(x[tr], r[tr], w[tr], CAP, starts)
    print(f"\n== {name}: {len(L):,} lots ({sum(row[1] == 'sale' for row in L):,} sales, "
          f"{sum(row[1] == 'offer' for row in L):,} offers), {len({row[0] for row in L})} items, "
          f"{datetime.fromtimestamp(t.min() / 1000):%m-%d} to {datetime.fromtimestamp(t.max() / 1000):%m-%d}")
    print(f"   {'curve':10} floor   top  half-way steep | bid / fair at "
          + " ".join(f"{v / 1e3:,.0f}k" for v in FAIRS) + " | mesos bought: all days / last 40% (fit on first 60%)")
    for label, c, held in (("live", live, live), ("refit", new, new_tr)):
        b = bid(x, c)
        bt = bid(x[te], held)
        print(f"   {label:10} {c['floor']:5.3f} {c['top']:5.3f} {c['half_way']:>9,.0f} {c['steepness']:5.2f} | "
              + "  ".join(f"{float(bid(np.log10(v), c)):.2f}" for v in FAIRS)
              + f" | {100 * w[b >= r].sum() / w.sum():5.2f}% / {100 * w[te][bt >= r[te]].sum() / w[te].sum():5.2f}%")
    return new


def main():
    folder = sys.argv[1]
    dbs = sys.argv[2:] or [p for p in glob.glob(os.path.expanduser("~/MapleMarket-*/market.db")) if os.path.getsize(p) > 50 << 20]
    ids = sorted(trade_items.ETC_IDS)
    lo, top, mid, g = BR.s_curve(True, ids[0])
    live = {"floor": lo, "top": top, "half_way": mid, "steepness": g, "cap": CAP}
    starts = [(0.2, 0.8, 4.5, 1.5), (0.5, 1.0, 4.5, 1.0), (0.6, 0.9, 4.8, 3.0), (0.7, 1.2, 4.84, 8.0),
              (lo, top, np.log10(mid), g)]
    L = lots(folder, dbs, ids)
    out = {"twelve": report("the twelve (sales and this PC's offers)", L, live, starts),
           "seven": report("the old seven alone (what the live curve was fitted on)", [row for row in L if row[0] not in NEW],
                           live, starts),
           "twelve, sales only": report("the twelve, sales only", [row for row in L if row[1] == "sale"], live, starts)}
    print("\nper item (the twelve's lots): " + ", ".join(
        f"{trade_items.ETC_IDS[i]} {sum(1 for row in L if row[0] == i):,}" for i in ids))
    json.dump({"live": live, **out}, open(os.path.join(folder, "etc_refit12.json"), "w"), indent=1)


if __name__ == "__main__":
    main()

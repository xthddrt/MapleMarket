"""The equipment fair price the website uses (owner, 2026-11-17: "merge this into maplemarket fairpricing model for
equipments"): fundamental.py's baseline, for every sale and every listed copy. Not used by buying.

    m = model.run(db_path)      # every equipment sale and every listed copy (one per serial and stats, at its first reading)

A copy's fair price at a time (only what was read before it; README.md, "The baseline"):
  0. IDENT_MIN (3) or more earlier sales of identical copies by other sellers: half their weighted median (each sale
     weighing half as much as the one IDENT_HL (5) sales newer), half the 10th percentile of 3 or more identical live
     asks by other sellers (fewer: the sales alone), in logs; nothing else (owner, 2026-11-20: "done apply it").
  1. fewer such sales, identical copies (same item, stats, slots left): the median of their earlier sales, weighing 1 whatever their number, the
     10th percentile of their live asks (3 or more of them, as fair_simple; baseline() takes even one), weighing 8 x (the
     copy's price rank among the sales)^2 (ask_weight: cheap copies are listed carelessly, dear ones undercut closely), and
     the ladder's price for the copy (2. below), weighing 2, averaged in logs. Here WITHOUT the same seller's sales and asks and without the copy's own
     (a listed copy must not price itself or its seller's other copies of it: the Equipment deviation page looks for
     cheap offers). fundamental.baseline() keeps them; on the sales that made no difference (20.9% -> 21.1%).
  2. none: the ladder, ladder.py (owner, 2026-11-20: "retain the exact formula with the 1.5 and 0.5 as the champion formula
     ... update the maplemarket repo and website with it"; README.md, "The ladder"): price = structure x the item's own
     level near that state, from the sales before the copy (the same seller's too; a listed copy's ask enters nothing).
     No longer held between a better and a worse copy's sale prices (rule 3; owner, 2026-11-20, after the ablation: the
     ceiling bound on 37% of the sales and doubled the miss there). Every copy (owner, 2026-11-20: "the old formula
     shouldn't even be used anymore"): the first hours' too, an item with 1-2 clean sales or none (B as the formula had it,
     ladder.THIN_B), a scrolled copy that gained in no family's stat (its best family at 0 points); where the ladder still
     has no B, no price. Only with old=True (the scorers' benchmark): the formula before it, ledger_price.py (owner, 2026-11-17; standalone/FORMULA.md):
     the ladder from the scroll prices, moved by the item's earlier sales of OTHER copies of the same kind (n0 3); a
     clean normal copy: its clean price moved to the item's nearby earlier sales (n0 1), as before. Never above a better
     / below a worse copy's sale-based price. Slots left and 10-slot items keep the old tree (wearer's ladder, fair-bet
     tree, r 1.5, lam 1.0) inside it.
Left out against baseline(): the shops' location factors (the middle half within 1%: 0.2 of a point of miss).
The scroll prices in the formula are the exported fair lines' (central/fair_web, the last export's: a copy read after
its last point uses that point).

Returns a dict of arrays over rows (the sales, then the listed copies): rows, real (a sale), fair (log10, nan: no
price: the item has under 3 clean sales, or no clean price yet), base (log10 of the item's clean normal price then),
src ("sales" / "asks" / "formula"), ns / na (identical earlier sales / live asks used), sigma (log10: half the
16th-84th percentile gap of the SALES' misses against this same price, by kind of copy and source: measured, not
chosen), typ {item: its normal clean copy's stats}, info {query id: (machine, channel, room, expires_at, last
reading ms)} and listing {listing id: row} for every reading of a listed copy.
"""
import os
import sqlite3
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rooms"))
import cells  # noqa: E402
import data  # noqa: E402
import fundamental as fu  # noqa: E402
import ladder  # noqa: E402
import ledger_price as lp  # noqa: E402
from build import ms, serial_key  # noqa: E402
from report import mix  # noqa: E402

MIN_SIGMA_N = 30      # a (kind, source) group with fewer sales takes its source's spread, then every sale's
MIN_FLOOR_SALES = 3   # a worse copy raises a price (rule 3's floor) only with this many sales; a better one lowers it from any
                      # (owner, 2026-11-17: "as conservative than not": 20.7% -> about 21.5% on the sales, kept for safety)
MIN_ASKS = 3          # live asks count from this many on (fair_simple's rule for scrolls and NX: 3 or more live asks)
# A copy with IDENT_MIN or more earlier sales of identical copies (other sellers, other copies) is priced from them and the
# identical live asks alone (owner, 2026-11-20: "We will only be trading equipments that have effectively >=3+ identical
# sales"; "done apply it"): half the weighted median of those sales, each weighing half as much as the sale IDENT_HL
# newer, half the asks' 10th percentile (3 or more; else the sales alone), in logs; no formula. On the 62,601 sales with
# 3+ (central.db of 22:29): 14.37% / 22.39% / 12.05% against 14.08% / 21.68% / 11.40% with the formula; README.md there
IDENT_MIN, IDENT_HL = 3, 5
# The fair price where identical copies trade: the log-mean of their earlier sales' median weighing 1 (their number does not
# count: the ladder's level already counts the item's nearby sales; owner, 2026-11-20, "Yes, apply those"), their
# live asks' 10th percentile weighing ask_weight() and the ladder weighing LADDER_W (owner, 2026-11-20: "tune the blend with
# identical sales with this new formulation"; then "identical asks weight is surprisingly high ... double check": on the
# typical sale the asks are the worst of the three and the best only on dear copies). README.md, "the asks' weight
# re-checked" and "ablation": no worse than asks 4 / ladder 0.5 on three measures, both halves of the items and the hours after
LADDER_W = 2.0
ASK_W, ASK_POW = 8.0, 2   # the asks weigh ASK_W x (the copy's price rank among the sales)^ASK_POW. No number in mesos (owner, 2026-11-20:
                          # "minimum things that should be re-tuned when we have more data"): it fits as 0.8 at 10k to 8 at 1M did


def ask_weight(G, sold):
    """The identical asks' weight for copies whose price level is G (log10): by the share of the sales' ladder prices
    `sold` below it."""
    return ASK_W * (np.searchsorted(np.sort(sold), G) / max(len(sold), 1)) ** ASK_POW


def listed(db):
    """([(query id, item, stats, price, t ms, upgrades, seller, serial)], {query id: (machine, channel, room, expires_at,
    last reading ms)}, {listing id: query id}): every listed copy with the game server's stats, once per serial and
    stats (a copy scrolled between two readings is another copy), at its first reading."""
    q, info, of = {}, {}, {}
    for lid, item, stats, price, serial, up, exp, at, seller, machine, ch, rm in db.execute(
            "SELECT l.id, l.item_id, l.stats, l.price, l.serial, l.upgrades, l.expires_at, s.scanned_at, s.seller, s.machine, "
            "s.channel, s.room FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.stats_checked = 1 AND l.stats IS NOT NULL "
            "AND l.price > 0 AND l.serial IS NOT NULL AND l.sold = 0 AND s.excluded IS NULL ORDER BY s.scanned_at, l.id"):
        serial = serial_key(serial)   # (one copy whichever way its serial was read)
        k = (serial, stats)
        if k not in q:
            q[k] = -(len(q) + 1)
            info[q[k]] = [(q[k], item, stats, price, ms(at), up, seller, serial), machine, ch, rm, exp, ms(at)]
        info[q[k]][5] = ms(at)
        of[lid] = q[k]
    return [v[0] for v in info.values()], {k: tuple(v[1:]) for k, v in info.items()}, of


def source(ns, na):
    return np.where(ns >= 5, 0, np.where(ns >= 1, 1, np.where(na >= 1, 2, 3)))


def run(db_path, offers=True, min_asks=MIN_ASKS, old=False):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    queries, info, of = listed(db) if offers else ([], {}, {})
    # (first: its copies are freed before the cells are built; peak ~3.5 GB)
    lad = None if old else ladder.prices(db_path, queries, {k: v[4] for k, v in info.items()})
    D = cells.load(data.build(db_path, queries), db_path)
    (S, ns), (A, na) = D.sales_comp(seller=False, serial=False), D.ask_comp(10, seller=False)
    A = np.where(na >= min_asks, A, np.nan)      # (one or two asks are one seller's wish: a 69,696,969 umbrella, 2026-11-16)
    L = mix(D, [(S, ns), (A, 2.0)])
    X = fu.Prep(D, L=L, min_floor=MIN_FLOOR_SALES)
    row = {r["id"]: i for i, r in enumerate(D.rows)}
    start = np.zeros(D.n)      # log10 of the factor a scrolled copy's structure started from (ladder.py: its group's rate a point ^ its points from the 8th on)
    if old:      # the formula before the ladder (the research benchmark only)
        tree = X.formula(fu.R, fu.LAM)
        F, G, used = lp.price(D, X.b, X.share, tree, X.funds[("linear", True, "best")])
        G = np.where(D.seg == 0, fu.moved(D, tree, X.nb, fu.N0), G)     # (a clean normal copy: as before)
        nb = {**used, **{i: e[-lp.NB_SHOWN:] for i, e in X.nb.items() if D.seg[i] == 0}}
    else:        # the ladder for every copy (owner, 2026-11-20: "the old formula shouldn't even be used anymore"): F its
        # structure, G its price, nb the earlier sales its level leaned on
        at = lambda j: np.array([lad[r["id"]][j] / np.log(10) if r["id"] in lad else np.nan for r in D.rows])   # noqa: E731
        G, F, start = at(0), at(1), at(3)
        nb = {i: [row[j] for j in lad[D.rows[i]["id"]][2] if j in row][-lp.NB_SHOWN:] for i in np.where(np.isfinite(G))[0]}
    rule3 = np.where(X.lo <= X.hi, np.clip(G, X.lo, X.hi), G) if old else G      # (the bounds: the old formula's only)
    wa = ask_weight(np.where(np.isfinite(rule3), rule3, A), rule3[D.real & np.isfinite(rule3)])   # (no ladder price: the asks' own level)
    P = mix(D, [(S, 1.0), (A, wa), (rule3, LADDER_W)], rule3)
    S5, _ = D.sales_comp(seller=False, serial=False, half_n=IDENT_HL)
    ident = ns >= IDENT_MIN
    P = np.where(ident, np.where(np.isfinite(A), 0.5 * S5 + 0.5 * A, S5), P)
    ns, na = np.where(np.isfinite(S), ns, 0), np.where(np.isfinite(A), na, 0)
    src = source(ns, na)
    # sigma: the sales' own misses against this price, by kind of copy and source; thin groups fall back
    res, ok = D.y - P, D.real & np.isfinite(P)
    half = lambda m: float(np.subtract(*np.percentile(res[m], [84, 16])) / 2)
    every = half(ok)
    by_src = {s: (half(ok & (src == s)) if (ok & (src == s)).sum() >= MIN_SIGMA_N else every) for s in range(4)}
    sigma = np.empty(D.n)
    for g in range(len(D.segs)):
        for s in range(4):
            m = (D.seg == g) & (src == s)
            sigma[m] = half(ok & m) if (ok & m).sum() >= MIN_SIGMA_N else by_src[s]
    return {"rows": D.rows, "real": D.real, "typ": D.d["typ"], "fair": P, "base": X.b, "seg": D.seg, "segs": D.segs, "y": D.y,
            "src": np.array(["sales", "sales", "asks", "formula"])[src], "ns": ns, "na": na, "sigma": sigma,
            "info": info, "listing": {lid: row[q] for lid, q in of.items() if q in row},
            # the evidence behind each price, for the Equipment deviation page (owner, 2026-11-17: "shows me all the sales
            # data that was used to derive the fair price"): the formula F (layer 1), the gap price G (F moved by nb:
            # the item's other copies' sales, layer 2; a clean normal copy: its nearby sales), rule 3's floor / ceiling and the cells that set them, and D (cells; D.ak: the asks each price used)
            "F": F, "G": G, "S": S, "A": A, "rule3": rule3, "wa": wa, "S5": S5, "ident": ident, "start": start, "nb": nb, "lo": X.lo, "hi": X.hi, "lo_c": X.lo_c, "hi_c": X.hi_c, "asks_used": na >= min_asks, "D": D}


def self_check():
    assert list(source(np.array([7, 2, 0, 0]), np.array([0, 3, 4, 0]))) == [0, 1, 2, 3]
    print("model self-check ok")


if __name__ == "__main__":
    self_check()
    if len(sys.argv) > 1:
        import time
        t0 = time.time()
        m = run(sys.argv[1])
        q = ~m["real"]
        print(f"{m['real'].sum()} sales, {q.sum()} listed copies ({np.isfinite(m['fair'][q]).mean():.0%} priced) in {time.time() - t0:.0f} s")

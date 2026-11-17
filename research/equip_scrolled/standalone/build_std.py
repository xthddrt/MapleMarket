"""Build the standalone-formula data set (README.md): every equipment sale and every listed copy (one per serial and
stats, at its first reading), with what a formula may use and what it is scored against.

    nice python research/equip_scrolled/standalone/build_std.py     # writes sales.pkl, quotes.pkl, items.pkl beside
                                                                    # this file, or into $MM_STD_DATA (~12 min, not in git)
"""
import collections
import os
import pickle
import sqlite3
import sys
import time

import numpy as np

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, R + "/research/equip_scrolled")
sys.path.insert(0, R + "/research/rooms")
import cells  # noqa: E402
import data  # noqa: E402
import fundamental as fu  # noqa: E402
import model  # noqa: E402
from build import COL  # noqa: E402
from report import mix  # noqa: E402

OUT = os.environ.get("MM_STD_DATA", os.path.dirname(os.path.abspath(__file__)))
DB = R + "/central/central.db"
STATS = ["WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "EVA", "SPD", "JMP", "HP", "MP", "WDEF", "MDEF"]
SI = {s: j for j, s in enumerate(STATS)}
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:5.0f}s]", *a, flush=True)


db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
queries, info, of = model.listed(db)
agg = {}     # (serial, hash of stats) -> [lowest ask, readings]
for serial, stats, price in db.execute(
        "SELECT l.serial, l.stats, l.price FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.stats_checked = 1 AND "
        "l.stats IS NOT NULL AND l.price > 0 AND l.serial IS NOT NULL AND l.sold = 0 AND s.excluded IS NULL"):
    a = agg.setdefault((serial, hash(stats)), [price, 0])
    a[0], a[1] = min(a[0], price), a[1] + 1
qagg = {q[0]: agg[(q[7], hash(q[2]))] for q in queries}
del agg
log(len(queries), "listed copies")
D = cells.load(data.build(DB, queries), DB)
n, rows = D.n, D.rows
log(n, "rows,", int(D.real.sum()), "sales")
items = np.unique(D.items)
fold_of = dict(zip(items, np.random.default_rng(0).permutation(len(items)) % 5))     # (the folds refit.py uses)
fold = np.array([fold_of[i] for i in D.items])
(S_, ns), (A_, na) = D.sales_comp(seller=False, serial=False), D.ask_comp(10, seller=False)
A_ = np.where(na >= model.MIN_ASKS, A_, np.nan)
Lid = mix(D, [(S_, ns), (A_, 2.0)])
b = fu.clean_price(D)
u0_own, share = fu.plain_value(D, b)
types = np.array([r["type"] for r in rows], object)
u0_type = b + np.array([share[t] for t in types])
log("clean prices and plain values")

fams, typ = D.d["fams"], D.d["typ"]
FMAX = max(len(v) for v in fams.values())
assert max(len(f["tiers"]) for v in fams.values() for f in v) <= 4
final = np.array([[r["final"].get(s, 0) for s in STATS] for r in rows], np.float32)
ix = {it: k for k, it in enumerate(items)}
item_ix = np.array([ix[i] for i in D.items])
typm = np.array([[typ[it].get(s, 0) for s in STATS] for it in items], np.float32)
x = final - typm[item_ix]
sp = np.full((n, FMAX, 4), np.nan, np.float32)        # each scroll's fair price then: [row, family of the type, tier]
ppp = np.full((n, len(STATS)), np.nan, np.float32)    # mesos per raw point of a stat: the cheapest fair / (rate x points), no Chaos
unit_price = np.zeros(n, np.float32)                  # the type's dearest family: mesos per Lesser step
for i, r in enumerate(rows):
    for fi, fm in enumerate(fams[r["type"]]):
        plain, every = [], []
        for ti, (name, p, pts, sid, ch) in enumerate(fm["tiers"]):
            c = r["scroll"].get(sid)
            if c:
                sp[i, fi, ti] = c
                every.append(c / (p * pts))
                if not ch:
                    plain.append(c / (p * pts))
        if every:
            pp = min(plain or every)
            j = SI[fm["stat"]]
            ppp[i, j] = pp if np.isnan(ppp[i, j]) else min(ppp[i, j], pp)
            unit_price[i] = max(unit_price[i], pp * fm["unit"])
worth = np.where(np.isfinite(ppp), np.abs(x) * ppp, 0)
dom = np.where(worth.max(1) > 0, worth.argmax(1), -1)             # the stat the copy's points are in (by mesos)
E_dearest = np.where(unit_price > 0, np.where(np.isfinite(ppp), x * ppp, 0).sum(1) / np.maximum(unit_price, 1e-9), np.nan)
log("scroll prices per row")

# the tree as the website has it (r 1.5, lam 1, the best scroll at each step), with the plain value from the type's share only
sub = np.where((D.seg != 0) & np.isfinite(b))[0]
trows = [dict(rows[i], _b=10 ** b[i], _u0=10 ** u0_type[i]) for i in sub]
f = fu.Fund(D.d, trows, "linear", True, "best").solve(fu.R)
F_tree = np.where(D.seg == 0, b, np.nan)
tree_m, tree_E, tree_W, tree_stat = (np.full(n, np.nan) for _ in range(4))
best = np.full(len(trows), -np.inf)
for k, i in enumerate(f.ri):
    if f.v[k] > best[i]:
        best[i] = f.v[k]
        j = sub[i]
        tree_m[j], tree_E[j], tree_W[j] = f.m[k], f.E0[k], np.log10(max(f.w0[k], 1e-9))
        tree_stat[j] = SI[next(q["stat"] for q in fams[rows[j]["type"]] if q["fam"] == f.names[k])]
F_tree[sub] = f.fair(fu.LAM)
log("the tree")
f0 = fu.Fund(D.d, [dict(q, final=dict(typ[q["item"]])) for q in trows], "linear", True, "best").solve(fu.R)
V0_tree = np.where(D.seg == 0, b, np.nan)
V0_tree[sub] = f0.fair(fu.LAM)
del f, f0, trows
log("the tree without the points")

# the market's use of each item before each row: copies seen (sales and listed copies), scrolled with points, in this stat
n_before, n_scr, n_scr_stat = (np.zeros(n, int) for _ in range(3))
by = collections.defaultdict(list)
for i, r in enumerate(rows):
    by[r["item"]].append(i)
for it, idx in by.items():
    idx = np.array(idx)
    p0 = ppp[idx[0]]
    N = rows[idx[0]]["N"]
    kind = []
    for fin, Lc in D.finals[it]:
        w = np.where(np.isfinite(p0), np.abs(np.array([fin.get(s, 0) for s in STATS]) - typm[ix[it]]) * p0, 0)
        kind.append(int(w.argmax()) if Lc < N and w.max() > 0 else -1)
    kind = np.array(kind)
    ev = [(D.t[i], kind[rows[i]["cell"]]) for i in idx if D.real[i]]
    if it in D.asks:
        T, P, Sn, G, W, C = D.asks[it]
        seen = set()
        for t, s, c in zip(T, Sn, C):
            if (s, c) not in seen:
                seen.add((s, c))
                ev.append((t, kind[c]))
    ev.sort(key=lambda e: e[0])
    ts, ks = np.array([e[0] for e in ev]), np.array([e[1] for e in ev])
    k = np.searchsorted(ts, D.t[idx])
    n_before[idx] = k
    n_scr[idx] = np.concatenate([[0], np.cumsum(ks >= 0)])[k]
    for s in set(dom[idx]) - {-1}:
        m = dom[idx] == s
        n_scr_stat[idx[m]] = np.concatenate([[0], np.cumsum(ks == s)])[k[m]]
log("the market's use of each item")

# the items
gi = {r[0]: r for r in db.execute("SELECT item_id, name, req_level, req_job, upgrade_slots, npc_price, "
                                  + ", ".join(COL[s] for s in STATS) + " FROM game_items")}
first = {}
for i, r in enumerate(rows):
    first.setdefault(r["item"], i)
clean = np.array([r["L"] == r["N"] for r in rows])
roll = {k: np.full((len(items), len(STATS)), np.nan, np.float32) for k in ("min", "p05", "p95", "max")}
b_med, n_sales, n_scrolled = np.full(len(items), np.nan), np.zeros(len(items), int), np.zeros(len(items), int)
for it, idx in by.items():
    idx = np.array(idx)
    c = final[idx[clean[idx]]]
    if len(c):
        roll["min"][ix[it]], roll["max"][ix[it]] = c.min(0), c.max(0)
        roll["p05"][ix[it]], roll["p95"][ix[it]] = np.percentile(c, 5, 0), np.percentile(c, 95, 0)
    s0 = idx[D.real[idx] & (D.seg[idx] == 0)]
    if len(s0):
        b_med[ix[it]] = np.median(D.y[s0])
    n_sales[ix[it]] = D.real[idx].sum()
    n_scrolled[ix[it]] = (D.real[idx] & np.isin(D.seg[idx], (2, 3))).sum()
ITEM = {"id": items, "name": np.array([rows[first[it]]["name"] for it in items], object),
        "type": np.array([rows[first[it]]["type"] for it in items], object),
        "weapon": np.array([len(fams[rows[first[it]]["type"]]) == 1 for it in items]),
        "level": np.array([gi[it][2] or 0 for it in items]), "job": np.array([gi[it][3] or 0 for it in items]),
        "slots": np.array([rows[first[it]]["N"] for it in items]), "npc_price": np.array([gi[it][5] or 0 for it in items]),
        "typ": typm, "base": np.array([[gi[it][6 + j] or 0 for j in range(len(STATS))] for it in items], np.float32),
        "roll_min": roll["min"], "roll_p05": roll["p05"], "roll_p95": roll["p95"], "roll_max": roll["max"],
        "b_med": b_med, "n_sales": n_sales, "n_scrolled_sales": n_scrolled}

# what became of each listed copy
tmax = D.t.max()
sold = collections.defaultdict(list)
for i in np.where(D.real)[0]:
    if rows[i]["serial"] is not None:
        sold[(rows[i]["item"], rows[i]["serial"])].append((D.t[i], rows[i]["price"], rows[i]["cell"]))
ask_min, n_read, last_t, sold_later, sold_price, sold_same = (np.full(n, np.nan) for _ in range(6))
for i in np.where(~D.real)[0]:
    r = rows[i]
    ask_min[i], n_read[i] = qagg[r["id"]]
    last_t[i] = info[r["id"]][4]
    later = [s for s in sold.get((r["item"], r["serial"]), ()) if s[0] >= D.t[i]]
    sold_later[i] = bool(later)
    if later:
        s = min(later)
        sold_price[i], sold_same[i] = s[1], s[2] == r["cell"]

cols = {"id": np.array([r["id"] for r in rows]), "item": D.items, "item_ix": item_ix, "t": D.t, "price": D.w, "y": D.y,
        "N": np.array([r["N"] for r in rows]), "L": np.array([r["L"] for r in rows]), "seg": D.seg, "fold": fold,
        "late": D.t >= np.median(D.t[D.real]), "cell": np.array([r["cell"] for r in rows]),
        "seller": np.array([hash(r["seller"]) for r in rows]),
        "b": b, "u0_type": u0_type, "u0_own": u0_own, "final": final, "sp": sp, "ppp": ppp, "unit_price": unit_price, "dom": dom,
        "E_dearest": E_dearest, "F_tree": F_tree, "tree_m": tree_m, "tree_E": tree_E, "tree_W": tree_W, "tree_stat": tree_stat,
        "V0_tree": V0_tree, "n_before": n_before, "n_scr": n_scr, "n_scr_stat": n_scr_stat,
        "ref_ident": Lid, "ref_ident_sales": np.where(np.isfinite(S_), ns, 0), "ref_ident_asks": np.where(np.isfinite(A_), na, 0),
        "first_sight": np.array([bool(r.get("first_sight")) for r in rows]),
        "ask_min": ask_min, "n_read": n_read, "hours_listed": (last_t - D.t) / 3.6e6, "hours_to_end": (tmax - last_t) / 3.6e6,
        "sold_later": sold_later, "sold_price": sold_price, "sold_same": sold_same}
for name, m in (("sales", D.real), ("quotes", ~D.real)):
    pickle.dump({k: v[m] for k, v in cols.items()}, open(os.path.join(OUT, name + ".pkl"), "wb"), protocol=4)
    log(name, int(m.sum()))
pickle.dump({"ITEM": ITEM, "STATS": STATS, "FAMS": fams, "typ": typ, "vol": D.d.get("vol", {}), "share": share, "segs": D.segs},
            open(os.path.join(OUT, "items.pkl"), "wb"), protocol=4)
log("done")

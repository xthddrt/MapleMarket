"""Score versions of the equipment formula the same way (std.score; price-weighted / typical miss):
   L1, L1+2 on ID (not clean normal, with identical copies) and GAP (without), fitted on every sale;
   L1+2 on the later half with the formula's numbers from the earlier half; L1 on held-out items (5 folds);
   listed copies unsold a day or more that the formula (L1) puts at over 2x the ask.
    cd research/equip_scrolled/standalone && python <this> [name filter ...]      (BOOT=1: resampling test against "as written")
"""
import collections
import os
import sys
import warnings

import numpy as np

sys.path.insert(0, os.getcwd())
import std  # noqa: E402
import cand_ledger as c3  # noqa: E402
import cand_simple as cs  # noqa: E402

warnings.simplefilter("ignore")
T, Q = std.load("sales"), std.load("quotes")
gp = std.groups(T)
idm = np.isfinite(T.ref_ident)
ALL = np.ones(T.n, bool)
tree = np.where(np.isfinite(T.F_tree), T.F_tree, T.b)
ID, GAP = gp["NC"] & idm, gp["NC"] & ~idm


def c3_pieces(T_, par):
    nb, ns, mainstat, val = c3.usage(T_)
    s = c3.ladder(T_, "scrolled", np.where(T_.seg != 1, T_.tree_stat, np.nan), par)
    c1 = c3.ladder(T_, "clean", np.where((T_.seg == 1) & (mainstat >= 0), mainstat, np.nan), par)
    x = np.where(np.isfinite(c1["E"]), c1["E"], 0.0)
    with np.errstate(all="ignore"):
        head = (c1["g"] ** x - 1) * c1["M"]
    return {"s": s, "x": x, "head": head, "has": (mainstat >= 0) & np.isfinite(c1["M"])}


def layer2(pc, pred0, special="U", n0=3.0):
    """The item's own numbers from its earlier sales of other copies of the same kind (never the identical ones), moved
    by n / (n + n0). special: the kinds with their own rule (F finished: the ladder's level; U clean roll above normal:
    the share of the scroller's premium paid; D clean roll below: the discount per step); the rest: sold / formula."""
    s, x, head = pc["s"], pc["x"], pc["head"]
    B, P, y, b = 10 ** T.b, T.price, T.y, T.b
    ok = T.ok & np.isfinite(y)
    kind = np.full(T.n, "", object)
    kind[ok & (T.seg == 2)] = "F"
    kind[ok & (T.seg == 3)] = "S"
    kind[ok & (T.seg == 2) & (T.N >= 10)] = "S"
    kind[ok & (T.seg == 4)] = "Z"
    kind[ok & (T.seg == 1)] = "N"
    kind[ok & (T.seg == 1) & pc["has"] & (x >= 0.1)] = "U"
    kind[ok & (T.seg == 1) & pc["has"] & (x <= -0.1)] = "D"
    fam = np.where(np.isfinite(T.tree_stat), T.tree_stat, -1).astype(int)
    with np.errstate(all="ignore"):
        lad = s["m"] * (s["g"] ** s["E"] - 1)
        v = np.full(T.n, np.nan)
        for k_ in "FUDNZ":
            v[kind == k_] = (y - pred0)[kind == k_]
        if "F" in special:
            v[kind == "F"] = np.nan
            f = (kind == "F") & (s["E"] >= 0.5) & (P > s["u0"]) & np.isfinite(lad)
            v[f] = np.log10((P - s["u0"])[f] / lad[f])
        if "U" in special:
            v[kind == "U"] = ((P - B) / head)[kind == "U"]
        if "D" in special:
            v[kind == "D"] = ((y - b) / x)[kind == "D"]
        v[kind == "S"] = (y - tree)[kind == "S"]
    group = np.array([f"{k}|{it}|{fm if k in 'FS' else ''}" for k, it, fm in zip(kind, T.item_ix, fam)], object)
    out = pred0.copy()
    out[kind == "S"] = tree[kind == "S"]
    by = collections.defaultdict(list)
    for i in np.where(kind != "")[0]:
        by[group[i]].append(i)
    for g, rows in by.items():
        rows = np.array(rows)
        k = g[0]
        if len(rows) < 2:
            continue
        allow = (T.ref_cell[rows][:, None] != T.ref_cell[rows][None, :]) & (T.t[rows][None, :] < T.t[rows][:, None])
        allow &= np.isfinite(v[rows])[None, :]
        n = allow.sum(1)
        with np.errstate(all="ignore"):
            med = np.nanmedian(np.where(allow, v[rows][None, :], np.nan), 1)
            w = n / (n + n0)
            has = n > 0
            if k == "S":
                new = tree[rows] + w * med
            elif k not in special:
                new = pred0[rows] + w * med
            elif k == "F":
                new = np.log10(s["u0"][rows] + 10 ** (w * med) * lad[rows])
                has &= (s["E"][rows] >= 0.5) & np.isfinite(lad[rows])
            elif k == "U" and "S" in special:      # one number per item: the share of the scroller's premium paid, from
                sh = (n * np.where(has, med, 0) + n0 * pc["w"][rows]) / (n + n0)      # the prior w (the scrolled share) to the item's own
                new = np.log10(np.maximum(B[rows] + sh * head[rows], 0.2 * B[rows]))
            elif k == "U":
                new = w * np.log10(np.maximum(B[rows] + med * head[rows], 0.2 * B[rows])) + (1 - w) * pred0[rows]
            else:
                new = w * (b[rows] + x[rows] * med) + (1 - w) * pred0[rows]
        out[rows] = np.where(has & np.isfinite(new), new, out[rows])
    return out


def sc(p, m):
    s = std.score(T, p, m)
    return f"{s['pw']:5.1f}/{s['med']:5.1f}"


def boot(pa, pb, mask, n=400, seed=0):
    """The price-weighted miss of pb minus pa's (points), resampling whole items: the middle 90%."""
    rng = np.random.default_rng(seed)
    rows = np.where(mask)[0]
    items, inv = np.unique(T.item_ix[rows], return_inverse=True)
    w = T.price[rows]
    ea, eb = np.abs(T.y - pa)[rows] * w, np.abs(T.y - pb)[rows] * w
    A, Bb, Ww = (np.bincount(inv, v, len(items)) for v in (ea, eb, w))
    d = []
    for _ in range(n):
        k = rng.integers(0, len(items), len(items))
        d.append(std.pct(Bb[k].sum() / Ww[k].sum()) - std.pct(A[k].sum() / Ww[k].sum()))
    return np.percentile(d, [5, 50, 95])


def run(name, mod, opt=None, pieces=None, special="U", keep=None):
    if opt is not None:
        mod.OPT.clear()
        mod.OPT.update(dict(steps="ratio", wearer="table", share="causal", trim=1.05, blend="log"), **opt)
    pieces = pieces or mod.pieces
    par = mod.fit(T, ALL)
    p0 = mod.predict(T, par)
    p2 = layer2(pieces(T, par), p0, special)
    pe = mod.fit(T, ~T.late)
    e2 = layer2(pieces(T, pe), mod.predict(T, pe), special)
    cv = np.full(T.n, np.nan)
    for f in range(5):
        pf = mod.fit(T, T.fold != f)
        cv[T.fold == f] = mod.predict(T, pf)[T.fold == f]
    q = std.quote_scores(Q, mod.predict(Q, par))
    whole = np.where(idm, T.ref_ident, p2)
    print(f"{name:58s} {sc(p0, ID):>11s} {sc(p0, GAP):>11s} | {sc(p2, ID):>11s} {sc(p2, GAP):>11s} | {sc(e2, ID & T.late):>11s} "
          f"{sc(e2, GAP & T.late):>11s} | {sc(cv, gp['NC']):>11s} | {q['fb2']:4.1f}% | whole {sc(whole, gp['NC'])}", flush=True)
    print("      " + ", ".join(f"{k} {v}" for k, v in par.items() if k != "table")
          + ("; table " + str({s_: round(float(10 ** v), 2) for wpn in (True, False) for s_, v in zip(T.STATS, par["table"][wpn]) if v}) if "table" in par else ""))
    if keep is not None:
        keep[name] = (p0, p2, e2)
    return p0, p2, e2


if __name__ == "__main__":
    want = sys.argv[1:]
    on = lambda n: not want or any(w in n for w in want)
    print(f"{T.n} sales; ID {int(ID.sum())}, GAP {int(GAP.sum())}; target (identical copies) on ID {sc(T.ref_ident, ID)}   (price-weighted / typical)")
    print(f"{'':58s} {'L1: ID':>11s} {'GAP':>11s} | {'L1+2: ID':>11s} {'GAP':>11s} | {'later: ID':>11s} {'GAP':>11s} | {'held-out L1':>11s} | >2x ask")
    K = {}
    if on("as written"):
        run("as written (FORMULA.md)", c3, None, c3_pieces, "FUD", K)
    if on("today"):
        import sim
        V = sim.vectors(T, Q)
        okk = T.ok & np.isfinite(T.y)
        today = tree.copy()
        for it, rows in sim.by_item(T, okk & np.isfinite(tree)).items():
            if len(rows) < 2:
                continue
            dist = np.abs(V[rows][:, None, :] - V[rows][None, :, :]).sum(2)
            allow = (dist <= sim.REACH) & (T.ref_cell[rows][:, None] != T.ref_cell[rows][None, :]) & (T.t[rows][None, :] < T.t[rows][:, None])
            nn = allow.sum(1)
            med = np.nanmedian(np.where(allow, (T.y - tree)[rows][None, :], np.nan), 1)
            today[rows] = np.where(nn > 0, tree[rows] + nn / (nn + 1.0) * med, tree[rows])
        print(f"{'today (tree + nearby sales)':58s} {sc(tree, ID):>11s} {sc(tree, GAP):>11s} | {sc(today, ID):>11s} {sc(today, GAP):>11s} | {sc(today, ID & T.late):>11s} "
              f"{sc(today, GAP & T.late):>11s} | {'':>11s} | {std.quote_scores(Q, np.where(np.isfinite(Q.F_tree), Q.F_tree, Q.b))['fb2']:4.1f}% | whole {sc(np.where(idm, T.ref_ident, today), gp['NC'])}")
        K["today"] = (tree, today, today)
    NEW = dict(wearer="none", blend="share", pin={"s_lo": 0.0})
    configs = [
        ("NEW: no table, pays share w of the scroller's premium", NEW),
        ("NEW, P 80", dict(NEW, pin={"s_lo": 0.0, "P": 80.0})),
        ("NEW, P 80, weapons' plain 0.74", dict(NEW, pin={"s_lo": 0.0, "P": 80.0, "kw": 0.74})),
        ("NEW, P 80, share from every copy of the item", dict(NEW, pin={"s_lo": 0.0, "P": 80.0}, share="item")),
        ("simpler, the earlier one (log steps)", dict(steps="log")),
        ("simpler, straight mesos ratio", dict()),
        ("simpler, table untrimmed", dict(trim=1.0)),
        ("wearer: none (B)", dict(wearer="none")),
        ("wearer: B x q^x (one number)", dict(wearer="q")),
        ("wearer: B + smin x the scroller's premium (one number)", dict(wearer="head")),
        ("simpler, share from every copy of the item", dict(share="item")),
        ("wearer q, share from every copy of the item", dict(wearer="q", share="item")),
        ("wearer head, share from every copy of the item", dict(wearer="head", share="item")),
    ] + [(f"simpler, P pinned {P:.0f}", dict(pin={"P": P})) for P in (40.0, 60.0, 80.0, 110.0, 150.0)]
    for name, opt in configs:
        if on(name):
            run(name, cs, opt, keep=K)
            if name.startswith("NEW"):
                run(name + " + ONE number per item (layer 2 S)", cs, opt, special="US", keep=K)
    if os.environ.get("BOOT") and "as written (FORMULA.md)" in K:
        a = K["as written (FORMULA.md)"]
        print("\nresampling whole items (400 times): price-weighted miss minus the written formula's, points: 5% / middle / 95%")
        for name, b in K.items():
            if name.startswith("as written"):
                continue
            if name == "today":
                a2 = K["NEW, P 80 + ONE number per item (layer 2 S)"] if "NEW, P 80 + ONE number per item (layer 2 S)" in K else None
                if a2:
                    r = [boot(b[1], a2[1], ID), boot(b[1], a2[1], GAP), boot(b[2], a2[2], GAP & T.late)]
                    print(f"  {'NEW P 80 + S minus TODAY':56s} L1+2 ID {r[0][0]:+5.1f} / {r[0][1]:+5.1f} / {r[0][2]:+5.1f}   GAP {r[1][0]:+5.1f} / {r[1][1]:+5.1f} / {r[1][2]:+5.1f}   "
                          f"later GAP {r[2][0]:+5.1f} / {r[2][1]:+5.1f} / {r[2][2]:+5.1f}")
                continue
            r = [boot(a[1], b[1], ID), boot(a[1], b[1], GAP), boot(a[2], b[2], GAP & T.late)]
            print(f"  {name:56s} L1+2 ID {r[0][0]:+5.1f} / {r[0][1]:+5.1f} / {r[0][2]:+5.1f}   GAP {r[1][0]:+5.1f} / {r[1][1]:+5.1f} / {r[1][2]:+5.1f}   "
                  f"later GAP {r[2][0]:+5.1f} / {r[2][1]:+5.1f} / {r[2][2]:+5.1f}")

"""Every comparison of the three-step plan (cells.py runs it): the formula alone, identical earlier sales, quotes,
the dominance rule, the formula's two fixes, the nearest match, and the final combination with its error table.

Each tuned choice is checked twice (check()): picked on 4 of 5 folds of the items and scored on the fifth; picked on
the earlier half of the sales and scored on the later half.
"""
import collections

import numpy as np

import ov
import ov2
import tree

pct = ov.pct


def wm(D, pred, m):
    return np.average(np.abs(D.y[m] - pred[m]), weights=D.w[m])


def check(D, label, preds, mask=None):
    """The best of preds {name: log10 prices} on the sales every one of them prices (within mask), and whether the
    choice holds on held-out items and on the later half. Returns the best one's name."""
    names = list(preds)
    P = np.stack([preds[k] for k in names])
    ok = np.isfinite(P).all(0) & (True if mask is None else mask)
    best = min(range(len(names)), key=lambda k: wm(D, P[k], ok))
    picks, num, den = [], 0.0, 0.0
    for f in range(5):
        tr, te = ok & (D.fold != f), ok & (D.fold == f)
        k = min(range(len(names)), key=lambda k: wm(D, P[k], tr))
        picks.append(names[k])
        num, den = num + (np.abs(D.y - P[k])[te] * D.w[te]).sum(), den + D.w[te].sum()
    mid = np.median(D.t[ok])
    early, late = ok & (D.t < mid), ok & (D.t >= mid)
    ke = min(range(len(names)), key=lambda k: wm(D, P[k], early))
    kl = min(range(len(names)), key=lambda k: wm(D, P[k], late))
    print(f"  check {label}: best {names[best]} {pct(wm(D, P[best], ok)):.1f}%; held-out items {pct(num / den):.1f}% "
          f"(picks {dict(collections.Counter(picks))}); picked on the earlier half {names[ke]} -> later half "
          f"{pct(wm(D, P[ke], late)):.1f}% (its own best: {names[kl]} {pct(wm(D, P[kl], late)):.1f}%)")
    return names[best]


def mix(D, parts, fallback=None):
    """The weighted mean in log space of parts [(log10 prices, weights)], each where it has a value; fallback where
    none has."""
    num, den = np.zeros(D.n), np.zeros(D.n)
    for v, wt in parts:
        wt = np.broadcast_to(np.asarray(wt, float), (D.n,))
        m = np.isfinite(v) & (wt > 0)
        num[m] += wt[m] * v[m]
        den[m] += wt[m]
    out = np.where(den > 0, num / np.maximum(den, 1e-12), np.nan)
    return out if fallback is None else np.where(np.isfinite(out), out, fallback)


def setup(D):
    rng = np.random.default_rng(0)
    items = np.unique(D.items)
    fold = dict(zip(items, rng.permutation(len(items)) % 5))
    D.fold = np.array([fold[i] for i in D.items])
    D.F0 = ov.Pairs(D.d, D.rows).value(ov.Q, ov.KAPPA)       # the formula as it was (ov.py)
    print(f"{D.n} equipment sales, {D.w.sum() / 1e9:.2f}B mesos, {len(items)} items; "
          f"{sum(len(a[0]) for a in D.asks.values())} readings of listed copies")
    D.table("0. the formula alone (ov.py, as it was)", D.F0)


def step1(D):
    print("\n== 1. identical copies first: earlier sales of the same item, stats and slots left")
    S, n = D.sales_comp()
    print(D.line("every earlier identical sale, their median", S))
    strict, ns = D.sales_comp(seller=False, serial=False)
    for name, kw in (("without the same seller's", {"seller": False}), ("without the same copy's (serial)", {"serial": False}),
                     ("without either", {"seller": False, "serial": False})):
        print(D.line(name, D.sales_comp(**kw)[0]))
    both = np.isfinite(strict)
    print(D.line("  on the sales that have another seller's: every earlier sale", S, both))
    print(D.line("  on the same sales: other sellers' only", strict, both))
    print(D.line("  on the same sales: the formula", D.F0, both))
    print("  by how many earlier identical sales there are (other sellers' and copies' only):")
    for a, b in ((1, 1), (2, 2), (3, 4), (5, 9), (10, 19), (20, 10 ** 9)):
        m = (ns >= a) & (ns <= b)
        print(D.line(f"    {a}{'' if a == b else '+' if b > 10 ** 6 else '-' + str(b)} earlier sales", strict, m)
              + f"   the formula there {pct(wm(D, D.F0, m & np.isfinite(D.F0))):.1f}%")
    print("  how recent (all sellers):")
    last = {f"last {k}": D.sales_comp(last=k)[0] for k in (1, 2, 3, 5, 10, 20)}
    last["all"] = S
    for k, v in last.items():
        print(D.line(f"    {k}", v))
    half = {f"half-life {h} h": D.sales_comp(half_h=h)[0] for h in (3, 6, 12, 24, 48)}
    for k, v in half.items():
        print(D.line(f"    weighted median, {k}", v))
    for h in (6, 12, 24):
        print(D.line(f"    only the last {h} h", D.sales_comp(lookback_h=h)[0]))
    D.last = int(check(D, "how many sales back", last).split()[-1].replace("all", "0"))
    check(D, "time weighting", dict(half, all=S))
    D.S, D.ns = D.sales_comp(last=D.last or None)
    print(f"  -> the comparable: the median of the last {D.last or 'all'} earlier identical sales")
    print("  with the formula where there are few (each earlier sale weighs 1, the formula c):")
    comb = {f"c {c:g}": mix(D, [(D.S, D.ns), (D.F0, c)], D.F0) for c in (0, 0.25, 0.5, 1, 2, 4)}
    for k in (2, 3):
        comb[f"sales when >= {k}, else formula"] = np.where(D.ns >= k, D.S, D.F0)
    for k, v in comb.items():
        print(D.line(f"    {k}", v))
    D.c1 = check(D, "the formula's weight", comb, np.isfinite(D.F0))
    D.P1 = comb["c 0"]
    D.table("1. earlier identical sales, else the formula", D.P1)


def step2(D):
    print("\n== 2. quotes: the live asks of the same item, stats and slots left (never the sold copy's own listing)")
    first = min(a[0][0] for a in D.asks.values())
    since = D.t >= first
    print(f"  listed copies are known since {(D.t[since].min() - D.t.min()) / 3.6e6:.0f} h into the sales: "
          f"{since.sum()} sales, {D.w[since].sum() / D.w.sum():.0%} of the mesos, come after")
    A = {}
    for q in (0, 10, 25, 50):
        for seller in (True, False):
            A[(q, seller)], na = D.ask_comp(q, seller)
            if seller:
                D.na = na
            print(D.line(f"  {'lowest' if q == 0 else f'{q}th percentile of the'} live asks{'' if seller else ', other sellers only'}",
                         A[(q, seller)], since))
    has_a, has_s = np.isfinite(A[(10, True)]), np.isfinite(D.S)
    for a, b in ((1, 1), (2, 2), (3, 5), (6, 10 ** 9)):
        m = (D.na >= a) & (D.na <= b)
        print(D.line(f"    {a}{'' if a == b else '+' if b > 10 ** 6 else '-' + str(b)} live asks: lowest / 10th percentile", A[(0, True)], m)
              + f" / {pct(wm(D, A[(10, True)], m)):.1f}%")
    both = has_a & has_s
    print(f"  the sales with both earlier sales and live asks ({both.sum()}, {D.w[both].sum() / D.w.sum():.0%} of the mesos):")
    print(D.line("    earlier sales alone", D.S, both))
    for q in (0, 10, 25):
        print(D.line(f"    {'lowest ask' if q == 0 else f'{q}th percentile ask'} alone", A[(q, True)], both))
    only_a = has_a & ~has_s
    print(f"  the sales with live asks but no earlier sale ({only_a.sum()}, {D.w[only_a].sum() / D.w.sum():.0%} of the mesos):")
    for q in (0, 10, 25):
        print(D.line(f"    {'lowest ask' if q == 0 else f'{q}th percentile ask'}", A[(q, True)], only_a))
    print(D.line("    the formula there", D.F0, only_a))
    print("  one comparable from all three (each earlier sale weighs 1, the asks' level a, the formula c 0: only when nothing else):")
    comb = {}
    for q in (0, 10, 25):
        for a in (0.5, 1, 2, 4, 8):
            comb[f"q{q} a {a:g}"] = mix(D, [(D.S, D.ns), (A[(q, True)], a)], D.F0)
    comb["no asks"] = D.P1
    for q in (0, 10):
        comb[f"q{q} only without sales"] = np.where(has_s, D.S, np.where(np.isfinite(A[(q, True)]), A[(q, True)], D.F0))
        comb[f"q{q} a 2, other sellers"] = mix(D, [(D.S, D.ns), (A[(q, False)], 2)], D.F0)
        comb[f"q{q} a = asks / 2"] = mix(D, [(D.S, D.ns), (A[(q, True)], D.na / 2)], D.F0)
    for k, v in comb.items():
        print(D.line(f"    {k}", v))
    best = check(D, "the asks' weight", comb, np.isfinite(D.F0))
    check(D, "the asks' weight, sales since quotes exist", comb, np.isfinite(D.F0) & since)
    D.A, D.aw = A[(10, True)], 2.0
    D.P2 = mix(D, [(D.S, D.ns), (D.A, D.aw)], D.F0)
    print(f"  -> kept: the 10th percentile of the live asks, weighing {D.aw:g} earlier sales (the check's best: {best})")
    D.table("2. earlier identical sales and live asks, else the formula", D.P2)
    print("  the dominance rule: never above the cheapest strictly better copy listed live")
    for name, col in (("any seller's", 0), ("another seller's", 1)):
        cap = D.better[:, col]
        hit = np.isfinite(cap)
        above = hit & (D.y > cap)
        print(f"    a strictly better live copy ({name}): {hit.sum()} sales, {D.w[hit].sum() / D.w.sum():.0%} of the mesos; "
              f"sold above it anyway: {above.sum()} sales ({above.sum() / max(hit.sum(), 1):.0%} of them, {D.w[above].sum() / D.w.sum():.0%} of the mesos)")
        for label, P in (("the formula", D.F0), ("step 1", D.P1), ("step 2", D.P2)):
            capped = np.minimum(P, cap)
            moved = np.isfinite(P) & (capped < P)
            print(f"      {label}: {moved.sum()} prices lowered ({D.w[moved].sum() / D.w.sum():.0%} of the mesos); on those "
                  f"{pct(wm(D, P, moved)):.1f}% -> {pct(wm(D, capped, moved)):.1f}%; overall {D.score(P)[1]:.1f}% -> {D.score(capped)[1]:.1f}%")
    D.cap = D.better[:, 0]
    check(D, "the dominance rule on step 2", {"without": D.P2, "with": np.minimum(D.P2, D.cap)}, np.isfinite(D.F0))


LONG = {"Outfit", "Shoes", "Top", "Bottom", "Hat", "Shield"}      # overalls, shoes and the 7-slot armor


def step3_formula(D):
    print("\n== 3a. the formula's two breaks (ov2.py), on the formula alone")
    gap = ~np.isfinite(D.S) & ~np.isfinite(D.A)
    left, long_ = D.seg == 3, np.array([r["type"] in LONG for r in D.rows])
    fails = np.array([ov2.failed_slots(D.d, r) for r in D.rows])
    print(f"  the gaps (no identical earlier sale, no identical live ask): {gap.sum()} sales, {D.w[gap].sum() / D.w.sum():.0%} of the mesos; "
          f"copies with a failed slot and slots left: {((fails > 0) & (D.seg >= 3) & np.array([r['L'] > 0 for r in D.rows])).sum()}")
    print(f"  {'cap':>5s} {'after a failure':>16s} {'all':>8s} {'gaps':>8s} {'slots left':>11s} {'finished':>9s} {'long items':>11s} {'clean unusual':>14s} {'lean, slots left':>17s}")
    V = {}
    sub = np.where(D.seg != 0)[0]        # (a clean normal copy is worth its base price under every version)
    part = [D.rows[i] for i in sub]
    for cap, rule, bet in ((None, "tree", None), (1.5, "tree", None), (1.0, "tree", None), (0.8, "tree", None), ("obs", "tree", None),
                           (None, "safe", None), (None, "stop", None), (1.0, "safe", None), (1.0, "stop", None),
                           (None, "safe", "tree"), (None, "stop", "tree"), (1.0, "safe", "tree"), (1.0, "stop", "tree"),
                           ("obs", "safe", "tree"), ("obs", "stop", "tree")):
        F = D.F0.copy()
        F[sub] = ov2.Pairs2(D.d, part, cap=cap, rule=rule, bet=bet).value()
        name = f"cap {cap}, {rule}" + (", ladder as the tree's" if bet else "")
        V[name] = F
        print(f"  {str(cap):>5s} {rule + ('*' if bet else ''):>16s} {D.score(F)[1]:7.1f}% {D.score(F, gap)[1]:7.1f}% {D.score(F, left)[1]:10.1f}% "
              f"{D.score(F, D.seg == 2)[1]:8.1f}% {D.score(F, long_ & (D.seg >= 2))[1]:10.1f}% {D.score(F, D.seg == 1)[1]:13.1f}% {D.score(F, left)[3]:+16.1f}%")
    print("  (*: the rule prices only the copies that have a failed slot; the ladder's level is the tree's)")
    assert np.nanmax(np.abs(V["cap None, tree"] - D.F0)) < 1e-9, "ov2's defaults are not ov.py"
    out = D.F0.copy()          # the cap "obs" with each fifth of the items capped by the other items' sales only
    for f in range(5):
        v = ov2.Pairs2(D.d, part, cap="obs", cap_from=D.fold[sub] != f).value()
        out[sub[D.fold[sub] == f]] = v[D.fold[sub] == f]
    V["cap obs, tree, the top from the other items' sales"] = out
    print(f"  {'obs':>5s} {'tree, held-out':>16s} {D.score(out)[1]:7.1f}% {D.score(out, gap)[1]:7.1f}% {D.score(out, left)[1]:10.1f}% "
          f"{D.score(out, D.seg == 2)[1]:8.1f}% {D.score(out, long_ & (D.seg >= 2))[1]:10.1f}% {D.score(out, D.seg == 1)[1]:13.1f}% {D.score(out, left)[3]:+16.1f}%"
          "   (each fifth of the items capped by the other items' sales)")
    best = check(D, "cap and rule, every sale", V)
    check(D, "cap and rule, the gaps", V, gap)
    check(D, "cap and rule, scrolled copies with slots left", V, left)
    D.Fv = V
    print("  an extra discount for each failed slot (on the kept formula below; copies with slots left / every scrolled copy):")
    F = V[KEEP]
    scrolled = D.seg >= 2
    disc = {}
    for dd in (1.0, 0.9, 0.8, 0.7, 0.5):
        disc[f"x {dd:g} per failed slot, slots left"] = F + np.where(left, fails, 0) * np.log10(dd)
        disc[f"x {dd:g} per failed slot, every scrolled"] = F + np.where(scrolled, fails, 0) * np.log10(dd)
    for k, v in disc.items():
        print(D.line(f"    {k}", v, scrolled))
    check(D, "the failed-slot discount", disc, scrolled)
    D.F1 = F
    print(f"  -> kept: {KEEP} (the check's best on every sale: {best})")
    D.table(f"3a. the formula alone with {KEEP}", D.F1)


KEEP = "cap 1.0, tree"     # ("cap obs" scores as well in sample but fails on held-out items: 56% against 41%)
FORMULA = {"cap": 1.0}


def step3_tree(D):
    print("\n== 3c. a tree fitted to real prices (tree.py) against the exponential ladder, as the formula alone")
    sub = np.where(D.seg != 0)[0]             # (a clean normal copy keeps its clean price under every formula)
    P = tree.Tree(D.d, [D.rows[i] for i in sub])
    t, fold = D.t[sub], D.fold[sub]
    edges = np.quantile(t, np.arange(1, 8) / 8)
    block = np.searchsorted(edges, t, side="right")
    ones = np.ones(len(sub))

    def run(how, weights=None, per_item=False, top="exp", **kw):
        """how: "causal" (each eighth of the sales from the curves of the sales before it; the first eighth has no
        price), "items" (each fifth of the items from the other items' sales), "all" (fitted on every sale: flattering)."""
        out = np.full(D.n, np.nan)
        parts = [(t < edges[b - 1], block == b) for b in range(1, 8)] if how == "causal" else \
            [(fold != f, fold == f) for f in range(5)] if how == "items" else [(ones > 0, ones > 0)]
        for train, test in parts:
            c = P.fit(train, weights, per_item)
            v = P.value(c, top=top, r=P.fair_r(c, train) if top == "fair" else None, **kw)
            out[sub[test]] = v[test]
        return out
    base = run("causal")
    has = np.isfinite(base)
    print(f"  causal: the curves of each eighth of the sales come from the sales before it; priced {has.sum()} of {len(sub)} "
          f"copies that aren't clean normal ({D.w[has].sum() / D.w[sub].sum():.0%} of their mesos; the first eighth and families never sold finished have none)")
    obs = D.F1
    cols = (("all", has), ("clean unusual", has & (D.seg == 1)), ("finished", has & (D.seg == 2)), ("slots left", has & (D.seg == 3)),
            ("no points", has & (D.seg == 4)))
    print(f"  {'':46s}" + "".join(f"{n:>15s}" for n, _ in cols) + "   (price-weighted miss; each sale equal; lean)")

    def row(name, F):
        print(f"  {name:46s}" + "".join(f"{D.score(F, m)[1]:7.1f}%{D.score(F, m)[2]:6.0f}%" for _, m in cols)
              + f"   lean {D.score(F, has)[3]:+.1f}%")
    row("the exponential ladder (ov.py as it was)", D.F0)
    row("the exponential ladder, capped (the kept formula)", obs)
    V = {"family curve": base}
    row("fitted tree: the family's curve, top x1.5 a point", base)
    for name, kw in (("top: flat", {"top": "flat"}), ("top: linear", {"top": "linear"}), ("top: fair (the 10% scroll's bet)", {"top": "fair"}),
                     ("the curve fitted with each sale equal", {"weights": ones}),
                     ("under the fewest points sold: ov.py's shape", {"low": "exp"}),
                     ("clean price >= going on, per item (root cap)", {"root_cap": True}),
                     ("margin d 0.9", {"d": 0.9}), ("margin d 0.8", {"d": 0.8}),
                     ("per item (own sales; the family's shape elsewhere)", {"per_item": True}),
                     ("per item, low exp", {"per_item": True, "low": "exp"}),
                     ("per item, low exp, root cap", {"per_item": True, "low": "exp", "root_cap": True}),
                     ("per item, low exp, root cap, top linear", {"per_item": True, "low": "exp", "root_cap": True, "top": "linear"}),
                     ("per item, low exp, root cap, d 0.9", {"per_item": True, "low": "exp", "root_cap": True, "d": 0.9}),
                     ("family, low exp, root cap", {"low": "exp", "root_cap": True})):
        V[name] = run("causal", **kw)
        row("  " + name, V[name])
    best = check(D, "the fitted tree's choices", V, has)
    kw = TREE
    D.T = run("causal", **kw)
    row("kept: " + ", ".join(f"{k} {v}" for k, v in kw.items()), D.T)
    print(f"  (the check's best: {best})")
    gap = ~np.isfinite(D.S) & ~np.isfinite(D.A)
    for label, m in (("every copy it prices", has), ("the gaps", has & gap), ("the gaps, finished copies", has & gap & (D.seg == 2)),
                     ("the gaps, clean unusual", has & gap & (D.seg == 1)), ("the gaps, slots left", has & gap & (D.seg == 3))):
        print("  " + D.line(f"{label}: fitted tree", D.T, m) + f" | ladder as it was {D.score(D.F0, m)[1]:.1f}%, capped {D.score(obs, m)[1]:.1f}%")
        check(D, f"tree against ladder, {label}", {"fitted tree": D.T, "ladder as it was": D.F0, "ladder capped": obs}, m)
    items = run("items", **{k: v for k, v in kw.items() if k != "per_item"})
    hi = np.isfinite(items) & has
    print("  held-out items (the family's curve from the other items' sales only; no per-item part), on the copies both price:")
    for n, F in (("fitted tree, held-out items", items), ("fitted tree, causal", D.T), ("ladder as it was", D.F0), ("ladder capped", obs)):
        print("  " + D.line(f"  {n}", F, hi))
    print("  " + D.line("  fitted on every sale (flattering: the sale itself is in its curve)", run("all", **kw), has))
    # the root: is scrolling a clean copy a fair bet at the fitted prices?
    fit_kw = {k: v for k, v in kw.items() if k in ("per_item",)}
    val_kw = {k: v for k, v in kw.items() if k not in ("per_item", "root_cap")}
    P.value(P.fit(ones > 0, **fit_kw), **val_kw)
    counts = dict(zip(*np.unique(D.items, return_counts=True)))
    used = collections.Counter(r["item"] for r in D.rows if r["L"] < r["N"])
    ok = np.isfinite(P.root) & (P.root > 0)
    sc = np.array([used[i] / counts[i] >= 0.2 for i in P.item])
    for label, m in (("items people scroll (20%+ of their sold copies have used slots)", ok & sc), ("the other items", ok & ~sc)):
        ratio = P.root[m] / P.Bp[m]
        print(f"  the root without the cap, {label}: the tree's value of a clean normal copy / its clean price: median "
              f"{np.median(ratio):.2f}; going on would pay (above the clean price) on {np.mean(ratio > 1.001):.0%} of {m.sum()} copies")
    # what the trees do after a failed slot, by the copy's roll (owner: a good roll can still be worth scrolling on)
    P.value(P.fit(ones > 0, **fit_kw), **{k: v for k, v in kw.items() if k != "per_item"})
    kind, E = np.full(len(sub), -2), np.full(len(sub), -np.inf)
    np.maximum.at(kind, P.ri, np.where(np.isfinite(P.v), P.kind, -2))
    np.maximum.at(E, P.ri, P.E)
    fails = np.array([ov2.failed_slots(D.d, D.rows[i]) for i in sub])
    left = np.array([D.rows[i]["L"] > 0 for i in sub])
    k = np.array([-1 if D.rows[i]["k"] is None else D.rows[i]["k"] for i in sub])
    safe, stop = D.Fv["cap None, safe, ladder as the tree's"], D.Fv["cap None, stop, ladder as the tree's"]
    print("  after a failed slot (sold copies with a failed slot and slots left), by what the copy has:")
    for label, g in (("no success yet, a good roll (points above the normal copy)", (k == 0) & (E >= 0.5)),
                     ("no success yet, a normal or poor roll", (k == 0) & (E < 0.5)), ("one or more successes", k >= 1),
                     ("success count not known", k < 0), ("all of them", k > -9)):
        g = g & (fails > 0) & left
        m = np.zeros(D.n, bool)
        m[sub[g]] = True
        m &= np.isfinite(D.F0)
        on = np.mean(D.F0[m] > stop[m] + 1e-6) if m.any() else np.nan
        print(f"    {label}: {m.sum()} copies, {D.w[m].sum() / D.w.sum():.1%} of the mesos; the ladder's tree goes on with {on:.0%} of them, "
              f"the fitted tree with {np.mean(kind[g] >= 0):.0%}")
        print(f"      miss: the tree decides {D.score(D.F0, m)[1]:.1f}% (equal {D.score(D.F0, m)[2]:.0f}%, lean {D.score(D.F0, m)[3]:+.0f}%) | only the 100% scroll "
              f"{D.score(safe, m)[1]:.1f}% ({D.score(safe, m)[2]:.0f}%, {D.score(safe, m)[3]:+.0f}%) | nothing more {D.score(stop, m)[1]:.1f}% ({D.score(stop, m)[2]:.0f}%, "
              f"{D.score(stop, m)[3]:+.0f}%) | fitted tree {D.score(D.T, m)[1]:.1f}% on {np.isfinite(D.T[m]).sum()}")
    # two scroll stats on one copy: how much is at stake for the two-stat state (not built in this pass)
    nstats = np.array([sum(r["final"].get(f["stat"], 0) > D.d["typ"][r["item"]].get(f["stat"], 0) for f in D.d["fams"][r["type"]]) for r in D.rows])
    for label, m in (("points in two or more scroll stats", nstats >= 2), ("points in one scroll stat", nstats == 1)):
        for seg_label, sm in (("scrolled", D.seg >= 2), ("clean", D.seg == 1)):
            mm = m & sm
            print(f"  {label}, {seg_label}: {mm.sum()} sold copies, {D.w[mm].sum() / D.w.sum():.1%} of the mesos; the ladder (other stats through "
                  f"the exchange rate) misses by {D.score(D.F0, mm)[1]:.1f}% (each sale equal {D.score(D.F0, mm)[2]:.0f}%)")
    top2 = collections.Counter()
    for i in np.where(nstats >= 2)[0]:
        top2[D.rows[i]["name"]] += D.w[i]
    print("    most mesos in two-stat copies: " + ", ".join(f"{n} {v / D.w[nstats >= 2].sum():.0%}" for n, v in top2.most_common(6)))


TREE = {"per_item": True, "low": "exp", "root_cap": True}


def near_sales(D, F, K=3, by="formula", max_d=None):
    """F moved by how the K nearest earlier sales of the same item sold against it (the median of their
    log10(sold / F)); nearest by the formula's own value (by="formula") or by the stats and slots, each stat over its
    spread in the item (by="stats"); ties: the latest. K 0: every earlier sale of the item. max_d: no further than this."""
    out, res = np.full(D.n, np.nan), D.y - F
    cell = np.array([r["cell"] for r in D.rows])
    groups = collections.defaultdict(list)
    for i in np.argsort(D.t, kind="stable"):
        if np.isfinite(F[i]):
            groups[D.items[i]].append(i)
    for item, g in groups.items():
        g = np.array(g)
        tg, V = D.t[g], D.vec[item]
        span = np.maximum(V.max(0) - V.min(0), 1)
        for i in g:
            n = np.searchsorted(tg, D.t[i])        # (strictly earlier)
            if not n:
                continue
            e = g[:n]
            if (K and n > K) or max_d is not None:
                dist = np.abs(F[e] - F[i]) if by == "formula" else (np.abs(V[cell[e]] - V[cell[i]]) / span).sum(1)
                o = np.lexsort((-np.arange(n), dist))[:K or n]
                if max_d is not None:
                    o = o[dist[o] <= max_d]
                    if not len(o):
                        continue
                e = e[o]
            out[i] = F[i] + np.median(res[e])
    return out


def near_asks(D, idx, F, K=3, **formula):
    """For the sales idx: the K nearest live cells of the item (by stats and slots), each one's 10th-percentile ask x
    formula(the copy) / formula(that cell), their median. F: the copies' own formula values (the same formula)."""
    synth, owner, level = [], [], []
    for i in idx:
        r = D.rows[i]
        P, _, C = D.live(i)
        other = C != r["cell"]
        if not np.isfinite(F[i]) or not other.any():
            continue
        P, C = P[other], C[other]
        cu = np.unique(C)
        V = D.vec[r["item"]]
        dist = (np.abs(V[cu] - V[r["cell"]]) / np.maximum(V.max(0) - V.min(0), 1)).sum(1)
        for c in cu[np.argsort(dist, kind="stable")[:K]]:
            final, L = D.finals[r["item"]][c]
            synth.append(dict(r, final=final, L=L, k=None))
            owner.append(i), level.append(np.percentile(P[C == c], 10))
    out = np.full(D.n, np.nan)
    if synth:
        there = ov2.Pairs2(D.d, synth, **formula).value()
        owner, moved = np.array(owner), np.array(level) + F[np.array(owner)] - there
        for i in np.unique(owner):
            v = moved[(owner == i) & np.isfinite(moved)]
            if len(v):
                out[i] = np.median(v)
    return out


def step3_near(D):
    print("\n== 3d. copies with no identical match: the formula moved by the nearest match of the same item")
    gap = ~np.isfinite(D.S) & ~np.isfinite(D.A)
    F = D.F1
    print(f"  the gaps: {gap.sum()} sales, {D.w[gap].sum() / D.w.sum():.0%} of the mesos; with a formula price: "
          f"{(gap & np.isfinite(F)).sum()} ({D.w[gap & np.isfinite(F)].sum() / D.w.sum():.0%})")
    for s, name in enumerate(D.segs):
        m = gap & (D.seg == s)
        print(f"    {name:30s} {m.sum():5d} sales, {D.w[m].sum() / D.w.sum():5.1%} of all the mesos; the formula prices "
              f"{D.score(F, m)[0]:.0%} of it, miss {D.score(F, m)[1]:.1f}%")
    V = {}

    def both(name, full):
        V[name] = full
        V[name + ", half the move"] = F + 0.5 * (full - F)
    for K in (1, 3, 5):
        both(f"nearest {K} sales by formula value", near_sales(D, F, K))
    both("every earlier sale of the item", near_sales(D, F, 0))
    both("nearest 3 sales by stats", near_sales(D, F, 3, "stats"))
    both("nearest 5 sales within x1.5 by formula value", near_sales(D, F, 5, max_d=np.log10(1.5)))
    both("nearest 3 sales within 0.5 by stats", near_sales(D, F, 3, "stats", max_d=0.5))
    both("nearest 3 live cells' asks", near_asks(D, np.where(gap & np.isfinite(F))[0], F, 3, **FORMULA))
    cols = (("gaps", gap), ("clean unusual", gap & (D.seg == 1)), ("finished", gap & (D.seg == 2)), ("slots left", gap & (D.seg == 3)))
    print(f"  {'':58s} {'has one':>8s}" + "".join(f"{n:>22s}" for n, _ in cols) + "   (its miss / the formula's on the same sales; price-weighted)")
    for k, v in V.items():
        ok = np.isfinite(v)
        print(f"  {k:58s} {D.w[gap & ok].sum() / D.w[gap & np.isfinite(F)].sum():8.0%}"
              + "".join(f"{D.score(v, m)[1]:12.1f}% /{D.score(F, m & ok)[1]:6.1f}%" for _, m in cols)
              + f"   each sale equal {D.score(v, gap)[2]:.0f}% / {D.score(F, gap & ok)[2]:.0f}%")
    full = {k: np.where(np.isfinite(v), v, F) for k, v in V.items()}      # (each, else the formula alone)
    full["the formula alone"] = F
    best = check(D, "the gaps: which nearest match", full, gap & np.isfinite(F))
    D.G, D.near = full[best], best
    print(f"  -> kept for the gaps: {best}")
    comb = {"gaps: the formula as it was": mix(D, [(D.S, D.ns), (D.A, D.aw)], D.F0),
            "gaps: the kept formula": mix(D, [(D.S, D.ns), (D.A, D.aw)], F),
            "gaps: the nearest match": mix(D, [(D.S, D.ns), (D.A, D.aw)], D.G)}
    for c in (0.5, 1, 2):
        comb[f"the nearest match also beside the comparables, weight {c:g}"] = mix(D, [(D.S, D.ns), (D.A, D.aw), (D.G, c)], D.G)
    for k, v in comb.items():
        print(D.line(f"  {k}", v))
    D.c3 = check(D, "the gaps' price in the combination", comb, np.isfinite(D.F0))
    D.P3 = comb[D.c3]
    print(f"  -> kept: {D.c3}")
    D.table("3. identical sales and asks, and the nearest match", D.P3)


def final(D):
    print("\n== the versions in turn (each over the sales it prices)")
    fin = np.minimum(D.P3, D.cap)
    steps = (("0. the formula alone, as it was (ov.py)", D.F0), ("1. + earlier identical sales", D.P1),
             ("2. + identical live asks", D.P2), (f"3. + the capped ladder moved by the nearest match ({D.near})", D.P3),
             ("4. + never above a strictly better live copy (final)", fin))
    for name, P in steps:
        print(D.line(name, P))
    print("  the same, on the sales the formula prices:")
    for name, P in steps:
        print(D.line("  " + name, P, np.isfinite(D.F0)))
    D.table("FINAL", fin)
    print("  before -> after, per segment (price-weighted miss; each sale equal; lean; share of the mesos priced):")
    for s, name in list(enumerate(D.segs)) + [(None, "all")]:
        m = np.ones(D.n, bool) if s is None else D.seg == s
        a, b = D.score(D.F0, m), D.score(fin, m)
        print(f"    {name:30s} {a[1]:6.1f}% -> {b[1]:5.1f}%   {a[2]:6.1f}% -> {b[2]:5.1f}%   {a[3]:+6.1f}% -> {b[3]:+5.1f}%   {a[0]:4.0%} -> {b[0]:4.0%}")
    S2, n2 = D.sales_comp(seller=False, serial=False)
    strict = np.minimum(mix(D, [(S2, n2), (D.ask_comp(10, seller=False)[0], D.aw)], D.G), D.better[:, 1])
    print(D.line("final, never the same seller's or the same copy's sales and asks", strict))
    late = D.t >= np.median(D.t)
    since = D.t >= min(a[0][0] for a in D.asks.values())
    for label, m in (("the later half of the sales", late), ("the sales since listed copies are known", since)):
        print(D.line(f"{label}: the formula as it was", D.F0, m))
        print(D.line(f"{label}: final", fin, m))
    print("  by fifth of the items (held-out folds): the formula as it was "
          + ", ".join(f"{D.score(D.F0, D.fold == f)[1]:.1f}%" for f in range(5)) + " | final "
          + ", ".join(f"{D.score(fin, D.fold == f)[1]:.1f}%" for f in range(5)))
    un = ~np.isfinite(fin)
    print(f"  still no price: {un.sum()} sales, {D.w[un].sum() / D.w.sum():.1%} of the mesos: "
          + ", ".join(f"{n} {(un & (D.seg == s)).sum()}" for s, n in enumerate(D.segs)))


def main(D):
    setup(D)
    step1(D)
    step2(D)
    step3_formula(D)
    step3_tree(D)
    step3_near(D)
    final(D)

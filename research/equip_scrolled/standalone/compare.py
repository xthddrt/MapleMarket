"""Four versions on one scorer: today's (tree + nearby sales), the old formula with A + B (roll table on clean copies +
nearby sales of the same kind), the new formula alone, the new formula + the item's own numbers. Earlier sales only,
never the identical copies."""
from anchor import *
import cand_roll
idm = np.isfinite(T.ref_ident)
pts, cl = np.isin(T.seg, (2, 3)), np.isin(T.seg, (0, 1))


def nudged_kind(F, n0=1.0):
    """B: the formula moved to the item's nearby EARLIER sales of the same kind (scrolled with points to scrolled with
    points, clean to clean, a copy with nothing gained to any), never the identical ones."""
    out = F.copy()
    for it, rows in by_item(T, ok & np.isfinite(F)).items():
        if len(rows) < 2:
            continue
        dist = np.abs(V[rows][:, None, :] - V[rows][None, :, :]).sum(2)
        allow = (dist <= REACH) & (T.ref_cell[rows][:, None] != T.ref_cell[rows][None, :]) & (T.t[rows][None, :] < T.t[rows][:, None])
        same = (pts[rows][:, None] & pts[rows][None, :]) | (cl[rows][:, None] & cl[rows][None, :]) | (~pts[rows] & ~cl[rows])[:, None]
        allow &= same
        n = allow.sum(1)
        with np.errstate(all="ignore"):
            med = np.nanmedian(np.where(allow, (y - F)[rows][None, :], np.nan), 1)
        out[rows] = np.where(n > 0, F[rows] + n / (n + n0) * med, F[rows])
    return out


roll = cand_roll.predict(T, cand_roll.fit(T, np.ones(T.n, bool)))
roll = np.where(np.isfinite(roll), roll, T.b)
ver = {"today (old + nearby)": nudged(tree, causal=True), "old + A + B": nudged_kind(roll), "new alone": pred0,
       "new + item numbers": np.where(T.seg == 0, nudged(tree, causal=True), anchored(3.0, True)[0])}
cats = [("clean, normal", T.ok & (T.seg == 0)), ("clean, unusual roll", gp["clean unusual"]), ("finished", gp["finished"]), ("slots open", gp["slots left"]),
        ("nothing gained", gp["no points"]), ("ALL but clean normal", gp["NC"]), ("ALL", T.ok)]
f = lambda p, m: "{pw:5.1f} / {med:5.1f} / {eq:5.1f}".format(**std.score(T, p, m)) if m.sum() else ""
def table(title, rows, cols):
    print(f"\n{title}   (price-weighted / typical / each equal)")
    print(f"  {'':22s} {'sales':>6s} {'mesos':>6s}" + "".join(f"{c[:24]:>24s}" for c, _ in cols))
    tot = T.price[rows[-1][1]].sum()
    for nm, m in rows:
        print(f"  {nm:22s} {int(m.sum()):6d} {T.price[m].sum() / tot:6.1%}" + "".join(f"{f(p, m):>24s}" for _, p in cols))
table("1. FORMULA ONLY, on the copies that have identical ones (the identical median is the target)",
      [(nm, m & idm) for nm, m in cats], [("TARGET identical", T.ref_ident)] + list(ver.items()))
table("2. The copies WITHOUT identical ones (what the formula really prices)", [(nm, m & ~idm) for nm, m in cats], list(ver.items()))
table("3. THE WHOLE MODEL: identical copies first, the formula for the rest", cats, [(k, np.where(idm, T.ref_ident, p)) for k, p in ver.items()])

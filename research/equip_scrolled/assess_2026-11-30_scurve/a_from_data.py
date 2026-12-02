"""A per kind straight from the data, no replay (owner, 2026-12-01: "see without anything else if there is a way for us to
simply and intuitively set what A should be for each category with only market data and our trades data. and fair
pricing data").

    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python a_from_data.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

What N / (N + A) stands for: how much of the fair price an item with N recent sales really brings back. For every offer
the rule could buy (at or under 0.80 x fair), RECOVERY = what a unit resold for later / the fair at the offer, never
over 1, and 0 when it was never resold. By N it climbs to a ceiling; A is the one number for which
ceiling x N / (N + A) follows it (least squares, each lot weighted by its mesos at fair). A is also the N at which only
half the ceiling comes back. Our own trades are laid beside it as a check.
"""
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB
import speed_fit as SF
SS = TB.SS

AG = (0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 40, 60, 80)
NB = {0: (0, 25, 50, 100, 200, 400, 800, 1600, np.inf), 1: (0, 25, 50, 100, 200, 400, 800, np.inf), 2: (0, 200, 500, 1000, np.inf), 3: (0, 1, 2, 3, 5, 8, 12, 25, 50, np.inf)}
NAMES = ("Stat scrolls", "NX", "Etc", "Equipment")


def lots(ki, days=None):
    """(N, recovery, mesos at fair, never resold) of the kind's offers at or under 0.80 x fair (the last `days` days)."""
    g = SS.K[SS.KINDS[ki]]
    if days: g = g[g.t >= g.t.max() - days]
    fair = g.sell.values if ki == 3 else g.F.values; later = g.later.values; never = np.isnan(later)
    rec = np.where(never, 0.0, np.minimum(fair, np.where(never, 0.0, later)) / fair)
    return g.N.values.astype(float), rec, (g.units.values * fair).astype(float), never


def fit_a(n, rec, w, ceil=None):
    """(A, ceiling, error): the least-squares A for ceiling x n / (n + A); ceiling fitted (never over 1) or given."""
    best = None
    for a in AG:
        f = np.where(n + a > 0, n / np.maximum(n + a, 1e-12), 1.0); c = min(1.0, float((w * f * rec).sum() / (w * f * f).sum())) if ceil is None else ceil
        e = float((w * (rec - c * f) ** 2).sum() / w.sum())
        if best is None or e < best[2]: best = (a, c, e)
    return best


if __name__ == "__main__":
    ours = {ki: [] for ki in range(4)}; S = SF.lots(True); buy = {(int(b["item_id"]), round(b["t"])): b for b in SS.buys}
    for ki in S:
        for u, h, n, cnt, m, tb, iid, mesos in S[ki]:
            b = buy.get((int(iid), round(tb)))
            if b and b.get("fair"): ours[ki].append((n, min(1.0, b["got"] / 0.97 / (u * b["fair"])), u * b["fair"]))
    for ki in (3, 0, 1, 2):
        n, rec, w, never = lots(ki); a, c, _ = fit_a(n, rec, w); n2, rec2, w2, nv2 = lots(ki, 14.0); a2, c2, _ = fit_a(n2, rec2, w2); a1, _, _ = fit_a(n, rec, w, ceil=1.0); au, cu, _ = fit_a(n, rec, np.ones(len(n)))
        print(f"\n===== {NAMES[ki]}: {len(n):,} offers at or under 0.80 x fair ({w.sum() / 1e6:,.0f}M at fair), {never.mean():.1%} never resold")
        print(f"  A = {a:g} (ceiling {c:.2f}), meso-weighted, all the data   |   the last 14 days: A {a2:g} (ceiling {c2:.2f}, {len(n2):,} offers)   |   every lot the same weight: A {au:g} (ceiling {cu:.2f})   |   ceiling held at 1: A {a1:g}")
        print("  N | offers | mesos | never resold | recovery: mean (by mesos), middle of the resold | ceiling x N/(N+A) | OUR lots: count, what they sold for / fair (by mesos)")
        e = NB[ki]; o = np.array(ours[ki]).reshape(-1, 3)
        for lo, hi in zip(e[:-1], e[1:]):
            m = (n >= lo) & (n < hi)
            if m.sum() < 15: continue
            nm = float(np.exp((w[m] * np.log(np.maximum(n[m], 0.1))).sum() / w[m].sum())); x = o[(o[:, 0] >= lo) & (o[:, 0] < hi)]
            print(f"   {lo:>5g}-{min(hi, 99999):<5g} | {m.sum():5d} | {w[m].sum() / 1e6:7.1f}M | {never[m].mean():5.1%} | {(w[m] * rec[m]).sum() / w[m].sum():.2f}, {np.median(rec[m & ~never]) if (m & ~never).any() else float('nan'):.2f} | {c * nm / (nm + a):.2f} | "
                  + (f"{len(x):3d}, {(x[:, 1] * x[:, 2]).sum() / x[:, 2].sum():.2f}" if len(x) else "  0,    -"))

    # how cautious: the same fit on what comes back in the worse cases (the low quarter and the low tenth of lots by N group)
    def wq(v, w_, q):
        o = np.argsort(v); c = np.cumsum(w_[o]) / w_.sum(); return float(v[o][min(np.searchsorted(c, q), len(v) - 1)])
    print("\n===== HOW CAUTIOUS: A fitted to the average recovery, and to the recovery in the worse cases, by N group (ceiling fitted | ceiling 1)")
    for ki in (3, 0, 1, 2):
        n, rec, w, never = lots(ki); e = NB[ki]; rows = []
        for lo, hi in zip(e[:-1], e[1:]):
            m = (n >= lo) & (n < hi)
            if m.sum() >= 30: rows.append((float(np.exp((w[m] * np.log(np.maximum(n[m], 0.1))).sum() / w[m].sum())), float(w[m].sum()), float((w[m] * rec[m]).sum() / w[m].sum()), wq(rec[m], w[m], 0.25), wq(rec[m], w[m], 0.10)))
        if len(rows) < 3: print(f"  {NAMES[ki]:12s} too few N groups"); continue
        r = np.array(rows); out = []
        for j, lab in ((2, "average"), (3, "the low quarter"), (4, "the low tenth")):
            a, c, _ = fit_a(r[:, 0], r[:, j], r[:, 1]); a1, _, _ = fit_a(r[:, 0], r[:, j], r[:, 1], ceil=1.0)
            out.append(f"{lab}: A {a:g} (ceiling {c:.2f}) | A {a1:g};  by N group " + ", ".join(f"{v:.2f}" for v in r[:, j]))
        print(f"  {NAMES[ki]:12s} " + "\n               ".join(out))

    # self-check: the fit finds the A a made-up set was built with; and the plot's points (a_plot.json)
    _n = np.array([1, 2, 4, 8, 16, 64.0]); assert fit_a(_n, _n / (_n + 3), np.ones(6), ceil=1.0)[0] == 3
    import json
    plot = {}
    for ki in (3, 0, 1, 2):
        n, rec, w, never = lots(ki); e = NB[ki]; o = np.array(ours[ki]).reshape(-1, 3); g = []
        for lo, hi in zip(e[:-1], e[1:]):
            m = (n >= lo) & (n < hi); x = o[(o[:, 0] >= lo) & (o[:, 0] < hi)]
            if m.sum() < 15: continue
            g.append(dict(n=round(float(np.exp((w[m] * np.log(np.maximum(n[m], 0.1))).sum() / w[m].sum())), 2), offers=int(m.sum()), avg=round(float((w[m] * rec[m]).sum() / w[m].sum()), 3), mid=round(wq(rec[m], w[m], 0.5), 3), low=round(wq(rec[m], w[m], 0.25), 3),
                          ours_n=len(x), ours=round(float((x[:, 1] * x[:, 2]).sum() / x[:, 2].sum()), 3) if len(x) else None))
        plot[NAMES[ki]] = g
    json.dump(plot, open("a_plot.json", "w")); print("\n" + json.dumps(plot))

    # ALL THE DATA, lot by lot, no N groups (owner, 2026-12-01: "do this A fit using all the item quotes and sales data we
    # have in the entirety of all time period ... A values in average and 25 percentile"): the average by least squares,
    # the 25th percentile by the quantile's own loss (a lot under the curve costs 0.75 per point, over it 0.25)
    def fit_q(n, rec, w, q=0.25):
        loss = {a: float((w * np.where((r := rec - np.where(n + a > 0, n / np.maximum(n + a, 1e-12), 1.0)) >= 0, q * r, (q - 1) * r)).sum()) for a in AG + (100, 150)}
        return min(loss, key=loss.get)
    assert fit_q(_n, _n / (_n + 3), np.ones(6)) == 3
    day = lambda jd: str(__import__("pandas").Timestamp((jd - 2440587.5) * 86400, unit="s"))[:10]
    print("\n===== ALL THE DATA, lot by lot (ceiling 1): A on the average | on the 50th percentile | on the 25th percentile | the same three, every lot the same weight | by halves of the period (average, 50th, 25th)")
    for ki in (0, 1, 2, 3):
        g = SS.K[SS.KINDS[ki]]; n, rec, w, never = lots(ki); one = np.ones(len(n)); h = g.t.values < np.median(g.t.values)
        print(f"  {NAMES[ki]:12s} {day(g.t.min())} to {day(g.t.max())}, {len(n):6,} offers | A {fit_a(n, rec, w, ceil=1.0)[0]:g} | A {fit_q(n, rec, w, 0.5):g} | A {fit_q(n, rec, w):g} | {fit_a(n, rec, one, ceil=1.0)[0]:g}, {fit_q(n, rec, one, 0.5):g}, {fit_q(n, rec, one):g} | never resold {never.mean():.1%} | "
              + "; ".join(f"{fit_a(n[m], rec[m], w[m], ceil=1.0)[0]:g}, {fit_q(n[m], rec[m], w[m], 0.5):g}, {fit_q(n[m], rec[m], w[m]):g}" for m in (h, ~h)))

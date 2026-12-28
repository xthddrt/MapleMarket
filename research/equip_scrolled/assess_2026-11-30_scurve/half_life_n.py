"""N's half-life for what N is: a count of an item's recent sales, so a reading of how fast it sells now (owner,
2026-12-01: "the ideal half life for N, just intuitively for what it is"). The half-life that reads it best is the one
whose N best foretells which items sell the NEXT day. For every item and every day of the data: N at each half-life
from the sales up to that moment, as the item's share of its kind's N, times the kind's sales really seen in the
following 24 hours, against the item's own sales in them. (Shares, not counts: the sales we see a day follow how many
rooms were crawled that day, 500 to 40,000, which every item shares.) Score: the Poisson deviance a reading (lower better).

    <repo>/.venv-research/bin/python half_life_n.py <repo> <cache dir> <lean state.db folder> [<equipment scratch: rows_now.pkl, state.db>]
"""
import pickle, sqlite3, sys
import numpy as np

HL = (0.5, 1, 2, 3, 4, 6, 8, 12, 16)
SMOOTH = 0.1      # added to every item's N before the shares (an item with no sale yet still sells now and then)


def readings(T, moments):
    """(the item's sales in the 24 h after each moment, its N at each moment by half-life [half-life][moment]); T sorted, days."""
    a = np.searchsorted(T, moments + 1.0, "right") - np.searchsorted(T, moments, "right"); n = []
    for hl in HL:
        cum = np.concatenate([[0.0], np.cumsum(2.0 ** ((T - T[0]) / hl))])
        n.append(cum[np.searchsorted(T, moments, "right")] * 2.0 ** (-(moments - T[0]) / hl))
    return a, np.array(n)


def deviance(series, moments):
    """[half-life][moment] Poisson deviance an item of the next day's sales against the day's total x the item's share of N."""
    R = [readings(T, moments) for T in series]; a = np.array([r[0] for r in R], float); n = np.array([r[1] for r in R]) + SMOOTH     # [item][moment], [item][half-life][moment]
    lam = a.sum(0)[None, None, :] * n / n.sum(0)[None]; a = a[:, None, :]
    return 2 * (np.where(a > 0, a * np.log(np.maximum(a, 1e-12) / lam), 0.0) - (a - lam))      # [item][half-life][moment]


BANDS = (0, 1, 5, 25, 100, 1e9)      # an item's sales a day over the whole data


def run(name, series, split):
    """series: {item: sorted sale times in days}. Prints the mean deviance by half-life: all days, the days before / from `split`, and by how busy the item is."""
    t0 = min(T[0] for T in series.values()); t1 = max(T[-1] for T in series.values()); moments = np.arange(t0 + 2.0, t1 - 1.0, 1.0)
    D = deviance(list(series.values()), moments); rate = np.array([len(T) for T in series.values()]) / (t1 - t0)
    show = lambda x: ", ".join(f"{v:.3f}" + ("*" if v == x.min() else "") for v in x)
    print(f"  {name}: {len(series):,} items x {len(moments)} days\n    all days: {show(D.mean((0, 2)))}\n    before 11-27: {show(D[:, :, moments < split].mean((0, 2)))}\n    from 11-27: {show(D[:, :, moments >= split].mean((0, 2)))}")
    for lo, hi in zip(BANDS[:-1], BANDS[1:]):
        m = (rate >= lo) & (rate < hi)
        if m.sum() >= 5: print(f"    items selling {lo:g}-{min(hi, 9999):g} a day ({m.sum():,}): {show(D[m].mean((0, 2)))}")


def fit_a(n, rec, w):
    """(A, RMS error) of the least-squares N / (N + A) on the share of fair that came back."""
    best = None
    for a in (0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 40, 60, 80, 120):
        e = float((w * (rec - np.where(n + a > 0, n / np.maximum(n + a, 1e-12), 1.0)) ** 2).sum() / w.sum()) ** 0.5
        if best is None or e < best[1]: best = (a, e)
    return best


if __name__ == "__main__":
    # self-check: two items at a steady 4 and 1 a day are foretold alike by every half-life; when one's rate jumps the short ones do better
    rs = np.random.RandomState(1); one = np.sort(rs.uniform(0, 20, 20)); steady = np.sort(rs.uniform(0, 20, 80))
    d = deviance([steady, one], np.arange(2.0, 19.0)).mean((0, 2)); assert d.max() < 2.5 * d.min(), d
    jump = np.sort(np.concatenate([rs.uniform(0, 10, 10), rs.uniform(10, 20, 200)])); d = deviance([jump, steady], np.arange(10.0, 19.0)).mean((0, 2)); assert d[0] < d[-1], d
    repo, cache, lean = sys.argv[1:4]; eqdir = sys.argv[4] if len(sys.argv) > 4 else None; sys.path[:0] = [repo]
    import trade_items
    d = pickle.load(open(cache + "/all_offers.pkl", "rb"))["d"]; s = d[d.src == "sale"].sort_values("t")
    etc = s.key.map({k: trade_items.is_etc(k) for k in s.key.unique()}).values; kind = np.where(etc, "Etc", np.where(s.stk.values, "Stat scrolls", "NX"))
    split = 2440587.5 + (np.datetime64("2026-11-27T06:00") - np.datetime64("1970-01-01T00:00")) / np.timedelta64(1, "D")
    print("mean Poisson deviance of the next day's sales, by N's half-life in days: " + ", ".join(map(str, HL)) + "   (* the best; 4 is live's)")
    for name in ("Stat scrolls", "NX", "Etc"):
        g = s[kind == name]; run(name, {k: x.t.values for k, x in g.groupby("key")}, split)
    st = sqlite3.connect(f"file:{lean}/state.db?mode=ro", uri=True); eq = {}
    for item, cell, t in st.execute("SELECT item, cell, t FROM e_sale ORDER BY t"): eq.setdefault((item, cell), []).append(t / 86400e3 + 2440587.5)
    eq = {k: np.array(v) for k, v in eq.items()}; run("Equipment", {k: v for k, v in eq.items() if len(v) >= 3}, split)

    # in the rule's own use: how well N / (N + A) at each half-life follows what came back (a_from_data.py's share of fair), each with its best A
    import pandas as pd, flat_cost_all_kinds as FC, fit_ab as FA
    D = pickle.load(open(cache + "/all_offers.pkl", "rb")); out = {n: [] for n in ("Stat scrolls", "NX", "Etc", "Equipment")}
    names = {"stackable (stat scrolls)": "Stat scrolls", "non-stackable (NX, stars, bullets)": "NX", "Etc (the owner's seven)": "Etc"}
    for hl in HL:
        FC.HALF_D = float(hl); o, _ = FC.prepare(D["d"], D["t_end"], 4.0, repo, D.get("first"), D.get("first_ms"))
        for k, g in o.groupby("kind"):
            F = g.F.values; never = g.later.isna().values; rec = np.where(never, 0.0, np.minimum(F, g.later.fillna(0).values) / F); out[names[k]].append(fit_a(g.N.values, rec, g.units.values * F))
    FC.HALF_D = 4.0
    if eqdir:
        R = pd.read_pickle(f"{eqdir}/rows_now.pkl"); st2 = sqlite3.connect(f"file:{eqdir}/state.db?mode=ro", uri=True)
        R = FA.judged(R, st2.execute("SELECT max(t) FROM e_sale").fetchone()[0])
        N = {hl: np.array([float((w ** (4.0 / hl)).sum()) for w in R.w]) for hl in HL}      # (a sale's weight at 4 days, 0.5^(age / 4), to the power 4 / half-life)
        rec = np.where(R.R.isna(), 0.0, np.minimum(R.sell, R.R.fillna(0)) / R.sell).astype(float); w = R.sell.values.astype(float)
        out["Equipment"] = [fit_a(N[hl], rec, w) for hl in HL]; assert np.corrcoef(N[4], R.N.values)[0, 1] > 0.999      # (N at 4 days rebuilt from the weights is the rows' own N)
    print("\nN / (N + A) against the share of fair that came back, by N's half-life in days: its best A, and the error left (points of fair, * the least)")
    for n, v in out.items():
        if v: print(f"  {n:12s} " + ", ".join(f"A {a:g}: {100 * e:.2f}" + ("*" if e == min(x[1] for x in v) else "") for a, e in v))

"""The live S-curves against the proposal (bid for a lot = 0.80 x fair x N / (N + A) - B) on the last 7 days of offers really
seen: the buys each would make and their expected profit at our list price, 0.97 x 0.98 x fair - price a unit (owner,
2026-12-01: "what is total profit of last 7 days of each based on buys expected on the quotes that were really seen").

    <repo>/.venv-research/bin/python last7.py <repo> <cache dir with all_offers.pkl> <equipment scratch> ["A,B;A,B;A,B;A,B"]
"""
import os, pickle, sqlite3, sys
import numpy as np, pandas as pd
import flat_cost_all_kinds as FC, fit_ab as FA

PAIR = {"stackable": (24, 7000), "non-stackable": (3, 9000), "Etc": (0, 7000), "equipment": (3.5, 17000)}   # A, B (= the floor a buy)
if len(sys.argv) > 4:                             # A,B;A,B;A,B;A,B for scrolls, NX, Etc, equipment
    PAIR = dict(zip(("stackable", "non-stackable", "Etc", "equipment"), (tuple(map(float, x.split(","))) for x in sys.argv[4].split(";"))))
repo = os.path.abspath(sys.argv[1])
D = pickle.load(open(sys.argv[2] + "/all_offers.pkl", "rb"))
o, _ = FC.prepare(D["d"], D["t_end"], 4.0, repo, D.get("first"), D.get("first_ms"), judged=False)
o = o[o.t >= D["t_end"] - 7].copy(); o["exp"] = o.units * (0.97 * FC.list_price(o.F) - o.price)
K = [(k, g.reset_index(drop=True)) for k, g in o.groupby("kind")]
sys.path[:0] = [repo]
import equip_feed as EF
R = pd.read_pickle(os.path.join(sys.argv[3], "rows_zero.pkl")).sort_values("t", kind="stable")
end = sqlite3.connect(f"file:{sys.argv[3]}/state.db?mode=ro", uri=True).execute("SELECT max(t) FROM e_sale").fetchone()[0]
R = R[R.t >= end - 7 * 86400e3].reset_index(drop=True); fc = np.fmin(R.sell, R.sv); c = EF.CURVE; base = fc * R.N / (R.N + EF.CHANCE_A)
e = pd.DataFrame({"t": R.t / 86400e3 + 2440587.5, "price": R.p, "units": 1.0, "Ft": fc, "N": R.N, "cid": R.cid, "exp": 0.97 * FC.list_price(R.sell) - R.p,
                  "gain": np.where(R.R.notna(), 0.97 * np.fmin(FC.list_price(R.sell), R.R) - R.p, np.nan),
                  "live": np.minimum(c["cap"], c["lo"] + (c["hi"] - c["lo"]) / (1 + (c["mid"] / base) ** c["g"])) * base})
K.append(("equipment", e))
day = lambda t: pd.Timestamp((t - 2440587.5) * 86400, unit="s").tz_localize("UTC").tz_convert("America/Chicago").strftime("%m-%d %H:%M")
tot = {"live": np.zeros(4), "proposed": np.zeros(4)}
print("kind | rule | buys | paid | expected profit at our list | after the floor a buy | (resale so far: lots with a later sale, their net)")
for k, g in K:
    a, b = next(v for n, v in PAIR.items() if k.startswith(n))
    lk = np.flatnonzero(((g.live > 0) & (g.price <= g.live)).values); pk = FA.take(g, FA.margin(g, a), b)
    if "cid" in g and len(lk): lk = lk[np.unique(g.cid.values[lk], return_index=True)[1]]
    print(f"{k[:34]}: {len(g):,} offers at or under 0.80 x fair, {day(g.t.min())} to {day(g.t.max())}")
    for lab, kk in (("live", lk), ("proposed", pk)):
        paid = float((g.units.values * g.price.values)[kk].sum()); ex = float(g.exp.values[kk].sum()); gn = g.gain.values[kk]
        tot[lab] += (len(kk), paid, ex, ex - b * len(kk))
        print(f"   {lab:8s} {len(kk):5d} | {paid / 1e6:6.2f}M | {FC.M(ex):>8s} | {FC.M(ex - b * len(kk)):>8s} | ({int(np.isfinite(gn).sum())} lots, {FC.M(np.nansum(gn))}, losing {int((gn < 0).sum())})" + (f"   A {a}, B {b:,}" if lab == "proposed" else ""))
for lab, v in tot.items():
    print(f"TOTAL {lab:8s} {int(v[0]):5d} buys | paid {v[1] / 1e6:6.2f}M | expected {FC.M(v[2])} | after the floor a buy {FC.M(v[3])}")

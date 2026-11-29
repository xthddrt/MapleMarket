"""One graph, the 0.80 cap where the owner means it (2026-11-28: "the 0.8 cap is suppose to be for what final listed price /
buy price minimum discount is"; "i like how in the scrolls and nx situation it all can be shown in 1 graph").
Every rule here is bid = min(S(base), 0.80) x base, the S refitted at the cheapest 2% under the cap (scurve_cap_fit), so
one chart (price / base against base, the S, the 0.80 line) shows it all, as for scrolls and NX. They differ in the base:
  value      min(value, cheapest unsold) x N / (N + a)                 (live since e6c787b: the cap is on the sales' value)
  list       min(our list fair, cheapest unsold) x N / (N + a)         (the cap on what we list at, as before e6c787b and as
                                                                        scrolls / NX; the chance it sells on top)
  +sd        the same x (1 - spread), spread = the sales' weighted RMS of sale / value - 1
Judged on the replay of every listing and price cut: at the market (0.95 x the middle of the next 5 identical sales, as
before) and at our list price (0.97 x the lower of our list price and 0.98 x that middle: what our store would get);
the curve 1.5x looser with the cap unchanged; the +10 attack Work Gloves, Titan, Brown Sonata, our 35 buys.
    python onegraph.py <out.json>"""
import json, math, pickle, sqlite3, sys, importlib.util
from datetime import datetime
import numpy as np, pandas as pd
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
spec = importlib.util.spec_from_file_location("agree", f"{H}/agree.py"); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import scurve_cap_fit as CF, equip_feed as EF, buy_rule as BR
NET = A.NET
names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
T = lambda s: datetime.fromisoformat(s).timestamp() * 1000
WG = [(33_000_000, T("2026-11-15T18:15:00")), (28_499_999, T("2026-11-24T01:53:00")), (26_499_999, T("2026-11-25T08:33:00")),
      (26_400_000, T("2026-11-25T23:31:00")), (29_999_999, T("2026-11-25T23:50:00"))]
WG_AT = {"now": (T("2026-11-28T08:17:00"), 26_999_999), "9 days on": (T("2026-12-04T23:50:00"), None)}
cases = pickle.load(open(f"{A.S}/cases.pkl", "rb"))


def base(kind, a, v, N, sd, sell, sv):
    ref = v if kind.startswith("value") else sell
    if ref is None: return 0.0
    if sv is not None: ref = min(ref, sv)
    b = ref * N / (N + a)
    return b * max(0.0, 1 - sd) if kind.endswith("+sd") else b


def bid(b, c, mult=1.0):
    return min(0.8, mult * float(CF.FB.S(math.log10(b), c["floor"], c["ceiling"], math.log10(c["half_way"]), c["steepness"]))) * b if b > 0 else 0.0


def run(kind, h, a, D):
    L = pd.DataFrame(D["lots"], columns=A.LOT_COLS)
    ref = (L.F if kind.startswith("value") else L.sell).astype(float)
    ref = np.where(L.sv.notna(), np.minimum(ref, L.sv.astype(float).fillna(np.inf)), ref)
    L["base"] = ref * L.N / (L.N + a) * (np.maximum(0.0, 1 - L.sd) if kind.endswith("+sd") else 1.0)
    d = L[(L.base > 0) & (L.sale | (L.p < L.base))].copy()
    d["r"], d["w"] = d.p / d.base, d.base
    off = d[~d.sale]
    keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
    d = pd.concat([d[d.sale], keep]); d = d[(d.F >= EF.MIN_FAIR) & np.isfinite(d.base)]
    lo, hi, lm, g = CF.fit_capped(np.log10(d.base.values), d.r.values, d.w.values, 0.02, CF.STARTS + [(0.3, 0.87, math.log10(5e5), 4.0)])
    c = {"floor": lo, "ceiling": hi, "half_way": 10 ** lm, "steepness": g, "cap": 0.8}
    res = {"curve": c}
    rows = sorted(D["rows"], key=lambda z: z["t"])
    for mult in (1.0, 1.5):
        seen, B = set(), []
        for z in rows:
            v, N, *_, sd, sdl = z["x"]
            if z["copy"] in seen or v < EF.MIN_FAIR: continue
            b = base(kind, a, v, N, sd, z["sell"], z["sv"])
            if z["p"] <= bid(b, c, mult):
                seen.add(z["copy"]); B.append((z, b))
        gm = [NET * z["R"] - z["p"] for z, _ in B if z["R"] is not None]
        gl = [0.97 * min(z["list"], 0.98 * z["R"]) - z["p"] for z, _ in B if z["R"] is not None]
        U = [z for z, _ in B if z["R"] is None]
        res[mult] = {"buys": len(B), "gain": sum(gm), "gain_list": sum(gl), "losing": sum(1 for v in gm if v < 0), "lost": -sum(v for v in gm if v < 0),
                     "losing_list": sum(1 for v in gl if v < 0), "lost_list": -sum(v for v in gl if v < 0),
                     "unsold": len(U), "unsold_paid": sum(z["p"] for z in U),
                     "bad": [(names.get(z["copy"][0], "?"), round(z["p"]), "no later sale" if z["R"] is None else f"loss {round(z['p'] - NET * z['R']):,}")
                             for z, _ in B if z["R"] is None or NET * z["R"] < z["p"]],
                     "bad_list": [(names.get(z["copy"][0], "?"), round(z["p"]), round(z["list"]), f"{0.97 * min(z['list'], 0.98 * z['R']) - z['p']:,.0f}")
                                  for z, _ in B if z["R"] is not None and 0.97 * min(z["list"], 0.98 * z["R"]) < z["p"]],
                     "paid_over_list": [round(z["p"] / z["list"], 3) for z, _ in B if z["list"]],
                     "bought": [(names.get(z["copy"][0], "?"), round(z["p"]), round(z["t"]), round(b), round(z["list"] or 0), z["R"]) for z, b in B]}
    for lab, (now, ask) in WG_AT.items():
        P = np.array([p for p, _ in WG], float); W = 0.5 ** (np.maximum(0.0, now - np.array([t for _, t in WG])) / (h * A.D_))
        x = A.parts(P, W, ask)
        g_ = {"s": [[p, f"s{i}", None, t] for i, (p, t) in enumerate(WG)], "a": [[ask, "x", None]] if ask else [], "w": [[ask, "x", None]] if ask else []}
        res["wg " + lab] = round(bid(base(kind, a, x[0], x[1], x[6], EF.price(g_, "me", None, now_ms=now)["sell"], ask), c))
    got = []
    for cse in cases:
        P = np.array([s[0] for s in cse["grp"]["s"]], float)
        W = 0.5 ** (np.maximum(0.0, cse["t"] * 1000 - np.array([s[3] for s in cse["grp"]["s"]], float)) / (h * A.D_))
        x = A.parts(P, W, cse["stood"])
        sell = EF.price(cse["grp"], None, None, now_ms=cse["t"] * 1000)["sell"]
        cb = bid(base(kind, a, x[0], x[1], x[6], sell, cse["stood"]), c)
        ok = x[0] >= EF.MIN_FAIR and cse["paid"] <= cb
        if ok: got.append(cse)
        if (cse["name"], cse["at"]) in (("Titan", "11-28T09:07"), ("Brown Sonata", "11-27T06:57")):
            res[cse["name"]] = (bool(ok), round(cb))
    res["ours"] = {"bought": len(got), "profit": sum(0.97 * x["list"] - x["paid"] for x in got if x["sold"]), "unsold_paid": sum(x["paid"] for x in got if not x["sold"])}
    return res


if __name__ == "__main__":
    assert base("list", 2, 100, 2.0, 0.5, 80, None) == 40 and base("list+sd", 2, 100, 2.0, 0.5, 80, 60) == 15   # (min(80, 60) x 2/4 x 0.5)
    assert base("value", 2, 100, 2.0, 0.5, 80, None) == 50
    CELLS = {4: [("value", 2), ("list", 2), ("list", 1), ("list+sd", 2), ("list+sd", 1)],
             3: [("value+sd", 1), ("value+sd", 2), ("list", 2), ("list", 1), ("list+sd", 2), ("list+sd", 1)]}
    out = {}
    for h, cells in CELLS.items():
        D = pickle.load(open(f"{A.S}/agree/pass_h{h}.pkl", "rb"))
        for kind, a in cells:
            r = run(kind, h, a, D); out[f"{kind}_h{h}_a{a}"] = r
            r1, r15, c = r[1.0], r[1.5], r["curve"]
            print(f"{kind:8s} h{h} a{a}: curve {c['floor']:.3f}/{c['ceiling']:.2f}/{c['half_way']:,.0f}/{c['steepness']:.2f} | {r1['buys']} buys +{r1['gain'] / 1e6:.2f}M market, "
                  f"+{r1['gain_list'] / 1e6:.2f}M at our list | bad {r1['bad']} | at list losing {r1['losing_list']} {r1['bad_list']} | x1.5 lose {r15['losing']} ({r15['lost'] / 1e6:.2f}M) "
                  f"unsold {r15['unsold']} ({r15['unsold_paid'] / 1e6:.2f}M), at list lose {r15['losing_list']} ({r15['lost_list'] / 1e6:.2f}M) | WG {r['wg now'] / 1e6:.1f}M / {r['wg 9 days on'] / 1e6:.1f}M | "
                  f"Titan {r['Titan']} Sonata {r['Brown Sonata']} | ours {r['ours']['bought']} +{r['ours']['profit'] / 1e6:.2f}M unsold {r['ours']['unsold_paid'] / 1e3:.0f}k | "
                  f"paid/list max {max(r1['paid_over_list'])}", flush=True)
    json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)

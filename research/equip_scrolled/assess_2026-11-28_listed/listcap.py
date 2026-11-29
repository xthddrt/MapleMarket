"""The 0.80 cap on OUR LIST PRICE instead of on the base (owner, 2026-11-28: "the 0.8 cap is suppose to be for what final
listed price / buy price minimum discount is"):
  bid = min(S(base) x base, 0.80 x our day-one list price),   S never over 1 (no bid over the base itself)
S refitted at the cheapest 2% of the mesos UNDER that per-lot cap (the pinball loss of min(S, 1, 0.8 x list / base)), on the
lots of agree.py's pass (value 60k+). Against the same rules with the cap on the base (agree_score*.json curves).
Both judged the same way: the replay of every listing and price cut, the curve 1.5x looser with the caps unchanged, the
+10 attack Work Gloves, Titan, Brown Sonata and our own 35 buys.
    python listcap.py <out.json>"""
import json, math, pickle, sqlite3, sys, importlib.util
from datetime import datetime
import numpy as np, pandas as pd
from scipy.optimize import minimize
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
spec = importlib.util.spec_from_file_location("agree", f"{H}/agree.py"); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import fit_bid_scurve as FB, scurve_cap_fit as CF, equip_feed as EF, buy_rule as BR
NET, LCAP = A.NET, 0.80
names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
T = lambda s: datetime.fromisoformat(s).timestamp() * 1000
WG = [(33_000_000, T("2026-11-15T18:15:00")), (28_499_999, T("2026-11-24T01:53:00")), (26_499_999, T("2026-11-25T08:33:00")),
      (26_400_000, T("2026-11-25T23:31:00")), (29_999_999, T("2026-11-25T23:50:00"))]
WG_AT = {"now": (T("2026-11-28T08:17:00"), 26_999_999), "9 days on": (T("2026-12-04T23:50:00"), None)}
cases = pickle.load(open(f"{A.S}/cases.pkl", "rb"))
old = json.load(open(f"{H}/agree_score.json")); old.update(json.load(open(f"{H}/agree_score_sd.json")))


def S_raw(x, c):
    return FB.S(x, c["floor"], c["ceiling"], np.log10(c["half_way"]), c["steepness"])


def fit_listcap(x, r, w, capr, q=0.02):
    ws = w / w.sum()
    def loss(th):
        lo, hi, lm, g = th
        e = r - np.minimum(np.minimum(FB.S(x, lo, hi, lm, max(g, 0.05)), 1.0), capr)
        return float(np.sum(ws * np.where(e >= 0, q * e, (q - 1) * e)))
    starts = CF.STARTS + [(0.3, 0.87, math.log10(5e5), 4.0), (0.42, 1.0, math.log10(4.4e5), 2.9)]
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 1500}) for s in starts), key=lambda m: m.fun)
    lo, hi, lm, g = best.x
    return {"floor": float(lo), "ceiling": float(hi), "half_way": float(10 ** lm), "steepness": float(max(g, 0.05))}


def bid(b, lst, c, mode, mult=1.0):
    """The bid at base b and our list price lst: the cap on the base (mode "base") or on our list price ("list")."""
    if b <= 0: return 0.0
    s = mult * float(S_raw(math.log10(b), c))
    if mode == "base": return min(s, 0.8) * b
    return min(min(s, 1.0) * b, LCAP * lst) if lst else 0.0


def wg_list(now, ask):
    g = {"s": [[p, f"s{i}", None, t] for i, (p, t) in enumerate(WG)], "a": [[ask, "x", None]] if ask else [], "w": [[ask, "x", None]] if ask else []}
    return BR.store_price(EF.price(g, "me", None, now_ms=now)["sell"], BR.LIST_AT)


def judge(m, h, a, c, mode, rows):
    res = {"curve": c}
    for mult in (1.0, 1.5):
        seen, B = set(), []
        for z in rows:
            v, *rest = z["x"]
            if z["copy"] in seen or v < EF.MIN_FAIR: continue
            b = float(A.base(m, a, *rest))
            if z["p"] <= bid(b, z["list"], c, mode, mult):
                seen.add(z["copy"]); B.append((z, b))
        gg = [NET * z["R"] - z["p"] for z, _ in B if z["R"] is not None]
        lost = [v for v in gg if v < 0]; U = [z for z, _ in B if z["R"] is None]
        res[mult] = {"buys": len(B), "gain": sum(gg), "losing": len(lost), "lost": -sum(lost), "unsold": len(U), "unsold_paid": sum(z["p"] for z in U),
                     "bad": [(names.get(z["copy"][0], "?"), round(z["p"]), "no later sale" if z["R"] is None else f"loss {round(z['p'] - NET * z['R']):,}")
                             for z, _ in B if z["R"] is None or NET * z["R"] < z["p"]],
                     "bought": sorted((names.get(z["copy"][0], "?"), round(z["p"]), round(z["t"])) for z, _ in B),
                     "list_binds": sum(1 for z, b in B if mode == "list" and z["list"] and LCAP * z["list"] < min(float(S_raw(math.log10(b), c)) * mult, 1.0) * b),
                     "paid_over_list": [round(z["p"] / z["list"], 2) for z, _ in B if z["list"]]}
    for lab, (now, ask) in WG_AT.items():
        P = np.array([p for p, _ in WG], float); W = 0.5 ** (np.maximum(0.0, now - np.array([t for _, t in WG])) / (h * A.D_))
        x = A.parts(P, W, ask)
        res["wg " + lab] = round(bid(float(A.base(m, a, *x[1:])), wg_list(now, ask), c, mode))
    got = []
    for cse in cases:
        P = np.array([s[0] for s in cse["grp"]["s"]], float)
        W = 0.5 ** (np.maximum(0.0, cse["t"] * 1000 - np.array([s[3] for s in cse["grp"]["s"]], float)) / (h * A.D_))
        x = A.parts(P, W, cse["stood"]); cb = bid(float(A.base(m, a, *x[1:])), cse["list"], c, mode)
        ok = x[0] >= EF.MIN_FAIR and cse["paid"] <= cb
        if ok: got.append(cse)
        if (cse["name"], cse["at"]) in (("Titan", "11-28T09:07"), ("Brown Sonata", "11-27T06:57")):
            res[cse["name"]] = (bool(ok), round(cb))
    res["ours"] = {"bought": len(got), "profit": sum(0.97 * x["list"] - x["paid"] for x in got if x["sold"]), "unsold_paid": sum(x["paid"] for x in got if not x["sold"])}
    return res


if __name__ == "__main__":
    assert bid(100_000, 90_000, {"floor": 0.5, "ceiling": 2.0, "half_way": 1e5, "steepness": 3}, "list") == 72_000   # (the list cap binds)
    assert bid(100_000, 90_000, {"floor": 0.5, "ceiling": 2.0, "half_way": 1e5, "steepness": 3}, "base") == 80_000   # (the base cap)
    CELLS = [("now", 4, 2), ("now", 3, 2), ("now", 4, 1), ("now", 3, 1), ("sd1", 3, 1), ("sd1", 3, 2), ("sd1", 4, 1), ("sd1", 4, 2)]
    out = {}
    for h in (4, 3):
        D = pickle.load(open(f"{A.S}/agree/pass_h{h}.pkl", "rb"))
        rows = sorted(D["rows"], key=lambda z: z["t"])
        L = pd.DataFrame(D["lots"], columns=A.LOT_COLS)
        for m, hh, a in CELLS:
            if hh != h: continue
            for mode in ("base", "list"):
                if mode == "base":
                    c = old[f"{m}_h{h}_a{a:.1f}"]["curve"]
                else:
                    d = L.copy(); d["base"] = A.base(m, a, d.N, d.cap, d.S1, d.qcap, d.Na, d.sd, d.sdl)
                    d = d[(d.base > 0) & (d.sale | (d.p < d.base))].copy()
                    d["r"], d["w"] = d.p / d.base, d.base
                    off = d[~d.sale]
                    keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
                    d = pd.concat([d[d.sale], keep]); d = d[(d.F >= EF.MIN_FAIR) & d.list.notna()]
                    c = fit_listcap(np.log10(d.base.values), d.r.values, d.w.values, (LCAP * d.list / d.base).values)
                    sl = (LCAP * d.list / d.base).values
                    c["lots"], c["cap_over_base"] = len(d), [round(float(v), 2) for v in np.percentile(sl, [10, 50, 90])]
                r = judge(m, h, a, c, mode, rows)
                out[f"{m}_h{h}_a{a}_{mode}"] = r
                r1, r15 = r[1.0], r[1.5]
                pol = r1["paid_over_list"]
                print(f"{m:4s} h{h} a{a} cap on {mode:4s}: curve {c['floor']:.3f}/{c['ceiling']:.2f}/{c['half_way']:,.0f}/{c['steepness']:.2f} | {r1['buys']} buys +{r1['gain'] / 1e6:.2f}M "
                      f"bad {r1['bad']} | x1.5 lose {r15['losing']} ({r15['lost'] / 1e6:.2f}M) unsold {r15['unsold']} ({r15['unsold_paid'] / 1e6:.2f}M) | "
                      f"WG {r['wg now'] / 1e6:.1f}M / {r['wg 9 days on'] / 1e6:.1f}M | Titan {r['Titan']} Sonata {r['Brown Sonata']} | ours {r['ours']['bought']} +{r['ours']['profit'] / 1e6:.2f}M "
                      f"unsold {r['ours']['unsold_paid'] / 1e3:.0f}k | list cap binds {r1['list_binds']} | paid/list max {max(pol) if pol else '-'} median {np.median(pol) if pol else '-'}", flush=True)
    json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)

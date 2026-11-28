"""The grid: half-life h (days) x chance N / (N + a). For each cell the 2% S-curve refitted on its own base (lots, value
60k+, under the 0.80 cap), then the replay of every listing and price cut (its own rows) at the fitted bids and x1.5, x2;
the bad trades named; the +10 attack Work Gloves' bid now and 9 days after its last sale."""
import json, math, pickle, sqlite3, sys
from datetime import datetime
import numpy as np, pandas as pd
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize", "/home/bob/MapleMarket"]
import scurve_cap_fit as CF, equip_feed as EF
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
NET, D_ = 0.97 * 0.98, 86400e3
T = lambda s: datetime.fromisoformat(s).timestamp() * 1000
WG = [(33_000_000, T("2026-11-15T18:15:00")), (28_499_999, T("2026-11-24T01:53:00")), (26_499_999, T("2026-11-25T08:33:00")),
      (26_400_000, T("2026-11-25T23:31:00")), (29_999_999, T("2026-11-25T23:50:00"))]
def value(sales, now, h):
    w = [0.5 ** (max(0.0, now - t) / (h * D_)) for _, t in sales]
    return EF.wmedian([p for p, _ in sales], w), sum(w)
out = {}
HS = [int(v) for v in sys.argv[1].split(',')] if len(sys.argv) > 1 else [3, 4, 5]
AS = [int(v) for v in sys.argv[2].split(',')] if len(sys.argv) > 2 else [1, 2, 3]
for h in HS:
    R = pickle.load(open(f"{S}/grid/replay_h{h}.pkl", "rb")); rows = sorted(R["rows"], key=lambda z: z["t"]); days = R["days"]
    for a in AS:
        d = pd.read_pickle(f"{S}/grid/lots_h{h}_a{a}.pkl"); d = d[d.F >= EF.MIN_FAIR].reset_index(drop=True)
        x, r, w, t = d.x.values, d.r.values, d.w.values, d.t.values
        st0 = CF.STARTS + [(0.3, 0.87, math.log10(5e5), 4.0)]
        lo, hi, lm, g = CF.fit_capped(x, r, w, 0.02, st0)
        c = {"floor": lo, "ceiling": hi, "half_way": 10 ** lm, "steepness": g, "cap": 0.8}
        cut = t.min() + 0.6 * (t.max() - t.min()); tr, te = t <= cut, t > cut
        hh = CF.fit_capped(x[tr], r[tr], w[tr], 0.02, st0)
        ch = {"floor": hh[0], "ceiling": hh[1], "half_way": 10 ** hh[2], "steepness": hh[3], "cap": 0.8}
        bought_in = 100 * w[CF.bid(x, c) >= r].sum() / w.sum()
        bought_out = 100 * w[te][CF.bid(x[te], ch) >= r[te]].sum() / w[te].sum()
        res = {"curve": c, "in": bought_in, "out": bought_out, "shares": [float(CF.bid(math.log10(v), c)) for v in (1e5, 3e5, 1e6)]}
        for m in (1.0, 1.5, 2.0):
            seen, B = set(), []
            for z in rows:
                if z["copy"] in seen or z["F"] < EF.MIN_FAIR: continue
                base = (min(z["F"], z["stood"]) if z["stood"] is not None else z["F"]) * z["N"] / (z["N"] + a)
                if z["p"] <= min(0.95, m * float(CF.bid(math.log10(base), c))) * base:
                    seen.add(z["copy"]); B.append(z)
            J = [z for z in B if z["R"] is not None]; gg = [NET * z["R"] - z["p"] for z in J]
            U = [z for z in B if z["R"] is None]; lost = [v for v in gg if v < 0]
            res[m] = {"buys": len(B), "paid": sum(z["p"] for z in B), "gain": sum(gg), "losing": len(lost), "lost": -sum(lost),
                      "unsold": len(U), "unsold_paid": sum(z["p"] for z in U),
                      "bad": [(names.get(z["copy"][0], "?"), round(z["p"]), round(z["F"]), round(z["N"], 1),
                               "no later sale" if z["R"] is None else f"loss {round(z['p'] - NET * z['R']):,}") for z in B
                              if z["R"] is None or NET * z["R"] < z["p"]]} if m == 1.0 else \
                     {"buys": len(B), "paid": sum(z["p"] for z in B), "gain": sum(gg), "losing": len(lost), "lost": -sum(lost),
                      "unsold": len(U), "unsold_paid": sum(z["p"] for z in U)}
        wg = {}
        for lab, now, u in (("now", T("2026-11-28T08:17:00"), 26_999_999), ("9 days on", T("2026-12-04T23:50:00"), None)):
            v, N = value(WG, now, h)
            base = (min(v, u) if u else v) * N / (N + a)
            wg[lab] = (round(v), round(N, 2), round(float(CF.bid(math.log10(base), c)) * base))
        res["wg"] = wg
        out[f"h{h}_a{a}"] = res
        r1 = res[1.0]
        print(f"h{h} a{a}: curve {c['floor']:.3f}/{c['ceiling']:.2f}/{c['half_way']:,.0f}/{c['steepness']:.2f} ({bought_in:.2f}% in, {bought_out:.2f}% out) | "
              f"x1 {r1['buys']} buys +{r1['gain']/1e6:.2f}M bad {r1['bad']} | x1.5 {res[1.5]['buys']} +{res[1.5]['gain']/1e6:.2f}M lose {res[1.5]['losing']} ({res[1.5]['lost']/1e6:.2f}M) unsold {res[1.5]['unsold']} ({res[1.5]['unsold_paid']/1e6:.2f}M) | "
              f"x2 {res[2.0]['buys']} +{res[2.0]['gain']/1e6:.2f}M lose {res[2.0]['losing']} ({res[2.0]['lost']/1e6:.2f}M) unsold {res[2.0]['unsold']} ({res[2.0]['unsold_paid']/1e6:.2f}M) | WG {wg}", flush=True)
json.dump(out, open(sys.argv[3] if len(sys.argv) > 3 else f"{S}/grid/score.json", "w"), indent=1, default=str)

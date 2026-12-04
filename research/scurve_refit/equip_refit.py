"""The equipment buy rule's S-curve refitted (owner, 2026-12-04: "and what about equipments"), the live rule's own recipe
(research/equip_scrolled/assess_2026-11-28_listed/onegraph.py, "list" h4 a2; equip_feed.CURVE):
  base   min(our list fair, the cheapest unsold identical copy of the 3 days before) x N / (N + 2), N the identical
         sales' weights, halving every 4 days (agree.py's one_pass, on today's lean state and listing history)
  lots   every identical sale, and the cheapest quarter of each item's first listings under the base; our list fair
         60k+ (equip_feed.MIN_FAIR); weight = base
  fit    floor, top, half-way and steepness minimizing the 2% pinball loss of min(S, cap) (bounded to a real S, as
         refit14.py), under the live cap 0.80 and the new 0.78 (0.80 x our list price), on the last 14 days and on all
         the data
  replay every first listing and price cut the rule would have bought (one buy a copy), judged at our list: 0.97 x the
         lower of our list price and 0.98 x the middle of the next 5 identical sales, less the price
    1. <repo>/.venv-research/bin/python <repo>/research/equip_scrolled/assess_2026-11-28_listed/events.py <eq>/state.db
       <repo>/central/central.db <eq>/events.pkl
    2. [MM_DEMAND_K=0.08] <repo>/.venv-research/bin/python equip_refit.py pass <eq>          (-> <eq>/agree/pass_h4.pkl)
    3. <repo>/.venv-research/bin/python equip_refit.py fit <eq> <out.json> [<lots out.pkl>]
"""
import importlib.util, json, math, os, pickle, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H = os.path.join(REPO, "research", "equip_scrolled", "assess_2026-11-28_listed")
sys.path[:0] = [os.path.join(REPO, "research", "optimize"), REPO]
spec = importlib.util.spec_from_file_location("agree", os.path.join(H, "agree.py"))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import equip_feed as EF, buy_rule as BR      # noqa: E402

cmd, EQ = sys.argv[1], sys.argv[2]
if os.environ.get("MM_DEMAND_K"):   # (the demand cut's K for this pass, equip_feed.DEMAND_K; live 0.14)
    EF.DEMAND_K = float(os.environ["MM_DEMAND_K"])
    print("demand cut K", EF.DEMAND_K, flush=True)
A.S = EQ
A.one_pass.__globals__["S"] = EQ
if cmd == "pass":
    A.one_pass(4)
    sys.exit(0)

OUT = sys.argv[3]
LOTS_OUT = sys.argv[4] if len(sys.argv) > 4 else None
D = pickle.load(open(os.path.join(EQ, "agree", "pass_h4.pkl"), "rb"))
L = pd.DataFrame(D["lots"], columns=A.LOT_COLS)
ref = np.where(L.sv.notna(), np.minimum(L.sell.astype(float), L.sv.astype(float).fillna(np.inf)), L.sell.astype(float))
L["base"] = ref * L.N / (L.N + 2)
d = L[(L.base > 0) & (L.sale | (L.p < L.base))].copy()
d["r"], d["w"] = d.p / d.base, d.base
off = d[~d.sale]
keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
d = pd.concat([d[d.sale], keep])
d = d[(d.sell >= EF.MIN_FAIR) & np.isfinite(d.base)].copy()
d["x"] = np.log10(d.base)
T_END = float(L.t.max())
DAY = 86_400_000
day = lambda ms: pd.to_datetime(ms, unit="ms") - pd.Timedelta(hours=6)
print(f"equipment lots {day(d.t.min()):%m-%d %H:%M} to {day(d.t.max()):%m-%d %H:%M} CST: {len(d):,} ({int(d.sale.sum()):,} sales), "
      f"{d.key.nunique()} items; replay rows {len(D['rows']):,}")
if LOTS_OUT:
    d.assign(kind="equipment", src=np.where(d.sale, "sale", "offer"))[["key", "kind", "src", "t", "x", "r", "w"]].to_pickle(LOTS_OUT)


def S(x, lo, top, lm, g):
    return lo + (top - lo) / (1 + 10 ** (g * (lm - x)))


def bounded(th, cap, x):
    lo, top, lm, g = th
    lo = min(max(lo, 0.0), cap)
    return lo, min(max(top, lo + 0.01), 1.2), min(max(lm, x.min()), x.max()), min(max(g, 0.3), 8.0)


def fit(x, r, w, cap):
    ws = w / w.sum()

    def loss(th):
        lo, top, lm, g = bounded(th, cap, x)
        e = r - np.minimum(S(x, lo, top, lm, g), cap)
        return float(np.sum(ws * np.where(e >= 0, 0.02 * e, -0.98 * e)))
    starts = [(0.3, 0.84, math.log10(4.2e5), 4.9), (0.2, 0.8, 5.0, 1.5), (0.5, 1.0, 5.5, 1.0), (0.3, 0.9, 6.0, 3.0), (0.1, 0.8, 5.5, 2.0)]
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 2000}) for s in starts),
               key=lambda m: m.fun)
    lo, top, lm, g = bounded(best.x, cap, x)
    return {"floor": float(lo), "top": float(top), "half_way": float(10 ** lm), "steepness": float(g), "cap": cap}


def bid(x, c):
    return np.minimum(S(x, c["floor"], c["top"], np.log10(c["half_way"]), c["steepness"]), c["cap"])


def replay(c, t_from):
    """The first listings and price cuts the rule would have bought (one buy a copy), judged at our list."""
    seen, gain, buys, unsold, paid = set(), [], 0, 0, 0.0
    for z in sorted(D["rows"], key=lambda z: z["t"]):
        if z["t"] < t_from or z["copy"] in seen or z["sell"] is None or z["sell"] < EF.MIN_FAIR or z["list"] is None:
            continue
        v, N = z["x"][0], z["x"][1]
        b = (min(z["sell"], z["sv"]) if z["sv"] else z["sell"]) * N / (N + 2)
        if b <= 0 or z["p"] > float(bid(np.log10(b), c)) * b:
            continue
        seen.add(z["copy"]); buys += 1; paid += z["p"]
        if z["R"] is None:
            unsold += 1
        else:
            gain.append(0.97 * min(z["list"], 0.98 * z["R"]) - z["p"])
    days = (T_END - 2 * DAY - t_from) / DAY
    g = np.array(gain)
    return {"buys_day": buys / days, "spend_day": paid / days, "gain_day": g.sum() / days, "losers": int((g < 0).sum()), "unsold": unsold}


NEW_CAP = round(0.80 * BR.LIST_AT, 4)   # (0.80 x our list price: 0.78, the owner's 2026-12-04 cap)
live = {"floor": EF.CURVE["lo"], "top": EF.CURVE["hi"], "half_way": EF.CURVE["mid"], "steepness": EF.CURVE["g"], "cap": 0.80}
BASES = (6e4, 1e5, 3e5, 1e6, 3e6, 1e7)
res = {}
for lab, days in (("14 days", 14), ("all data", 400)):
    t0 = max(T_END - days * DAY, float(d.t.min()))
    g = d[d.t > t0]
    x, r, w, t = g.x.values, g.r.values, g.w.values, g.t.values
    cut = t.min() + 0.6 * (t.max() - t.min()); tr, te = t <= cut, t > cut
    curves = {"live": live, "refit, cap 0.80": fit(x, r, w, 0.80), "refit, cap 0.78": fit(x, r, w, NEW_CAP)}
    print(f"\n== equipment, {lab}: {len(g):,} lots, {g.key.nunique()} items; target: the cheapest 2% of the base's mesos")
    print(f"   {'curve':18} floor   top   half-way  steep  cap | bid / base at " + " ".join(f"{v / 1e3:,.0f}k" if v < 1e6 else f"{v / 1e6:g}M" for v in BASES)
          + " | bought (all / last 40%, fit on first 60%) | buys/day  spend/day  gain/day at our list  losers  unsold")
    res[lab] = {}
    for name, c in curves.items():
        held = c if name == "live" else fit(x[tr], r[tr], w[tr], c["cap"])
        q = {**c, "bought": 100 * w[bid(x, c) >= r].sum() / w.sum(), "bought_later": 100 * w[te][bid(x[te], held) >= r[te]].sum() / w[te].sum(),
             **replay(c, t0)}
        res[lab][name] = q
        print(f"   {name:18} {c['floor']:5.2f} {c['top']:5.2f} {c['half_way']:>10,.0f} {c['steepness']:6.2f} {c['cap']:4.2f} | "
              + " ".join(f"{float(bid(np.log10(v), c)):.2f}" for v in BASES)
              + f" | {q['bought']:5.2f}% / {q['bought_later']:5.2f}% | {q['buys_day']:7.1f} {q['spend_day'] / 1e6:8.2f}M {q['gain_day'] / 1e6:+8.2f}M {q['losers']:6d} {q['unsold']:6d}")
json.dump(res, open(OUT, "w"), indent=1)

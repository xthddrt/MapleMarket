"""The buy trigger's S-curves refitted on the last 14 days (owner, 2026-12-04: "pull up what they currently are. and refit
them to see what the refit would look like. (refit based on the last 14 days of data)"; "i want to make it .8*.975*fair").

    <repo>/.venv-research/bin/python refit14.py <repo> <fair_web folder> [days, default 14] [--out fits.json]
        [--lots lots.pkl [--lots-only]]

The live fit's own recipe (research/optimize/fit_bid_scurve.py, scurve_cap_fit.py "C", OWNER_DECISIONS 62), from the lean
refresh's export instead of the 4 GB quote store:
  lots   every sale, and the cheapest quarter (by units) of each item's offers below fair, each offer once (first seen;
         one at the same price, bundle, channel and room within 24 h of its last sighting is the same lot), each
         against the Fair tab's fair just before it; weight = units x fair
  kinds  stackable (stat scrolls: stack limit over 1, not stars or bullets, not the owner's Etc items), non-stackable
         (NX pieces, stars and bullets), Etc (trade_items.ETC_IDS; lots under 0.1 x fair left out, as that fit did)
  fit    floor, top, half-way and steepness minimizing the mesos-weighted 2% pinball loss of min(S, cap), every lot;
         kept to a real S (bounded(): floor 0..cap, top floor..1.2, half-way within the data, steepness 0.3..8)
Each kind fitted under the live cap (0.80 x fair) and the asked one (0.80 x 0.975 = 0.78 x fair). Checks: the share of
mesos at or under the bid (target 2%) in the 14 days, and fitted on the first 60% of the days, on the last 40%; a
replay of the offers the trigger would have bought (the live minimum fairs and the 15k minimum at our list), each
judged by the median of the item's next 5 sales: gain = units x (0.97 x 0.975 x that median - price).
"""
import json, os, sqlite3, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize

repo, FW = os.path.abspath(sys.argv[1]), sys.argv[2]
DAYS = float(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else 14.0
OUT = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
LOTS = sys.argv[sys.argv.index("--lots") + 1] if "--lots" in sys.argv else None   # (the lots saved, for plot.py; with
LOTS_ONLY = "--lots-only" in sys.argv                                                #  --lots-only nothing is fitted)
sys.path[:0] = [repo]
import buy_rule as BR, trade_items            # noqa: E402
from fair_item import assemble                # noqa: E402

SHARE, OFFER_SHARE, DAY = 0.02, 0.25, 86_400_000
CAPS = {"live cap 0.80": 0.80, "cap 0.78": round(0.80 * BR.LIST_AT, 4)}
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
traded = trade_items.tradeable_ids(db, etc=True)
untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
T_END = json.load(open(os.path.join(FW, "items.json")))["meta"]["snapshot_ms"]
T0 = T_END - DAYS * DAY


def kind_of(i):
    if trade_items.is_etc(i):
        return "Etc"
    return "stackable" if i // 10000 not in (207, 233) and (stack.get(i) or 1) > 1 else "non-stackable"


def wq(v, w, q):
    o = np.argsort(v); c = np.cumsum(w[o]); return v[o][min(np.searchsorted(c, q * c[-1]), len(v) - 1)]


parts, nexts = [], {}
for iid in sorted(set(traded) - untradable):
    if not os.path.exists(os.path.join(FW, "item", f"{iid}.json")):
        continue
    s = assemble(FW, str(iid))
    line = [(r[0], r[1]) for r in s["fair"] if r[1]]
    sl = sorted((r[0], r[3], r[4] * (r[5] or 1)) for r in s["sales"] if r[3] and r[4])
    if len(sl) < BR.MIN_SALES or not line:
        continue
    ft, fv = (np.array(c, float) for c in zip(*line))
    st, sp, sn = (np.array(c, float) for c in zip(*sl))
    nexts[iid] = (st, sp)

    def fair_before(t):
        i = np.searchsorted(ft, np.asarray(t, float), "left") - 1
        return np.where(i >= 0, fv[np.maximum(i, 0)], np.nan)
    k = kind_of(iid)
    m = st > T0
    parts.append(pd.DataFrame({"key": iid, "kind": k, "src": "sale", "t": st[m], "p": sp[m], "units": sn[m], "fair": fair_before(st[m])}))
    last, off = {}, []
    for t0, t1, pe, n, b, ch, rm in sorted(s["quotes"], key=lambda r: r[0]):
        key = (pe, b, ch, rm); prev = last.get(key)
        last[key] = max(prev or 0, t1 if t1 is not None else float("inf"))
        if prev is not None and t0 - prev < DAY:
            continue
        if t0 > T0 and pe and n:
            off.append((t0, pe, n * (b or 1)))
    if off:
        ot, op, on = (np.array(c, float) for c in zip(*off))
        parts.append(pd.DataFrame({"key": iid, "kind": k, "src": "offer", "t": ot, "p": op, "units": on, "fair": fair_before(ot)}))
d = pd.concat(parts, ignore_index=True)
d = d[np.isfinite(d.fair) & (d.fair > 0) & (d.p > 0)].copy()
d["r"] = d.p / d.fair
off = d[(d.src == "offer") & (d.r < 1)]
cut = off.groupby("key")[["r", "units"]].apply(lambda g: wq(g.r.values, g.units.values, OFFER_SHARE))
L = pd.concat([d[d.src == "sale"], off[off.r <= off.key.map(cut)]], ignore_index=True)
L = L[(L.kind != "Etc") | (L.r >= 0.1)]
L["x"], L["w"] = np.log10(L.fair), L.units * L.fair
day = lambda ms: pd.to_datetime(ms, unit="ms") - pd.Timedelta(hours=6)
print(f"lots {day(L.t.min()):%m-%d %H:%M} to {day(L.t.max()):%m-%d %H:%M} CST: " + ", ".join(
    f"{k} {len(g):,} ({(g.src == 'sale').sum():,} sales, {g.key.nunique()} items)" for k, g in L.groupby("kind")))


if LOTS:
    L.attrs["t_end"] = T_END
    L[["key", "kind", "src", "t", "x", "r", "w"]].to_pickle(LOTS)
    if LOTS_ONLY:
        sys.exit(0)


def S(x, lo, top, lm, g):
    return lo + (top - lo) / (1 + 10 ** (g * (lm - x)))


def bid(x, c):
    return np.minimum(S(x, c["floor"], c["top"], np.log10(c["half_way"]), c["steepness"]), c["cap"])


def bounded(th, cap, x):
    """The four numbers kept to a real S: floor 0..cap, top floor..1.2, half-way within the lots' fairs, steepness 0.3..8
    (unbounded, 14 days of lots let the fit run to a straight line or a step: a top of 50, a steepness of 218)."""
    lo, top, lm, g = th
    lo = min(max(lo, 0.0), cap)
    return lo, min(max(top, lo + 0.01), 1.2), min(max(lm, x.min()), x.max()), min(max(g, 0.3), 8.0)


def fit(x, r, w, cap, starts):
    ws = w / w.sum()

    def loss(th):
        lo, top, lm, g = bounded(th, cap, x)
        e = r - np.minimum(S(x, lo, top, lm, g), cap)
        return float(np.sum(ws * np.where(e >= 0, SHARE * e, (SHARE - 1) * e)))
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 2000})
                for s in starts), key=lambda m: m.fun)
    lo, top, lm, g = bounded(best.x, cap, x)
    return {"floor": float(lo), "top": float(top), "half_way": float(10 ** lm), "steepness": float(g), "cap": cap}


def pinball(r, w, b):
    e = r - b
    return float(np.sum(w * np.where(e >= 0, SHARE * e, (SHARE - 1) * e)) / w.sum()) * 1e4


def live(kind):
    lo, top, mid, g = BR.s_curve(kind == "stackable", next(iter(trade_items.ETC_IDS)) if kind == "Etc" else None)
    return {"floor": lo, "top": top, "half_way": mid, "steepness": g, "cap": BR.S_CEILING}


def replay(g, c):
    """The offers the trigger would have bought (live minimum fairs, the 15k minimum at our list), each judged by the median
    of the item's next 5 sales; 2 days kept at the end so each has a chance to be judged."""
    o = g[(g.src == "offer") & (g.t <= T_END - 2 * DAY)]
    stk = o.kind.values != "non-stackable"
    m = (o.r.values <= bid(o.x.values, c)) & np.where(stk, o.fair.values >= BR.STACK_MIN_FAIR, o.fair.values >= BR.PIECE_MIN_FAIR)
    units = np.where(stk, o.units.values, 1.0)
    pays = np.array([BR.list_profit(f, p, u) >= BR.MIN_PROFIT for f, p, u in zip(o.fair.values, o.p.values, units)])
    m &= pays
    later = np.full(len(o), np.nan)
    for j in np.flatnonzero(m):
        T, P = nexts[o.key.values[j]]
        i = np.searchsorted(T, o.t.values[j], "right")
        if i < len(T):
            later[j] = np.median(P[i:i + 5])
    j = m & np.isfinite(later)
    gain = (units * (0.97 * BR.LIST_AT * later - o.p.values))[j]
    days = (T_END - 2 * DAY - T0) / DAY
    return {"buys_day": m.sum() / days, "gain_per_spend": gain.sum() / max((units * o.p.values)[j].sum(), 1), "spend_day": (units * o.p.values)[m].sum() / days, "gain_day": gain.sum() / days,
            "losers": int((gain < 0).sum()), "judged": int(j.sum())}


FAIRS = (1e4, 4e4, 1e5, 3e5, 1e6, 3e6)
res = {}
for kind in ("stackable", "non-stackable", "Etc"):
    g = L[L.kind == kind]
    x, r, w, t = g.x.values, g.r.values, g.w.values, g.t.values
    tr, te = t <= T0 + 0.6 * (T_END - T0), t > T0 + 0.6 * (T_END - T0)
    lv = live(kind)
    starts = [(0.2, 0.8, 4.5, 1.5), (0.5, 1.0, 5.5, 1.0), (0.3, 0.9, 6.0, 1.5), (0.6, 0.8, 4.5, 3.0),
              (lv["floor"], lv["top"], np.log10(lv["half_way"]), lv["steepness"])]
    curves = {"live": lv}
    for name, cap in CAPS.items():
        curves[f"refit, {name}"] = fit(x, r, w, cap, starts)
    print(f"\n== {kind}: {len(g):,} lots, {g.key.nunique()} items; target: the cheapest 2% of the mesos")
    print(f"   {'curve':20} floor   top  half-way  steep  cap | bid / fair at " + " ".join(f"{v / 1e3:,.0f}k" if v < 1e6 else f"{v / 1e6:g}M" for v in FAIRS)
          + " | bought (14 d / last 40%, fit on first 60%) | buys/day  spend/day  gain/day  losers gain/spend")
    res[kind] = {}
    for name, c in curves.items():
        b = bid(x, c)
        held = c if name == "live" else fit(x[tr], r[tr], w[tr], c["cap"], starts)
        bt = bid(x[te], held)
        rp = replay(g, c)
        res[kind][name] = {**c, "bought": 100 * w[b >= r].sum() / w.sum(), "bought_later": 100 * w[te][bt >= r[te]].sum() / w[te].sum(),
                           "loss": pinball(r, w, b), **rp}
        q = res[kind][name]
        print(f"   {name:20} {c['floor']:5.2f} {c['top']:5.2f} {c['half_way']:>9,.0f} {c['steepness']:6.2f} {c['cap']:4.2f} | "
              + " ".join(f"{float(bid(np.log10(v), c)):.2f}" for v in FAIRS)
              + f" | {q['bought']:5.2f}% / {q['bought_later']:5.2f}% | {q['buys_day']:7.1f} {q['spend_day'] / 1e6:8.2f}M {q['gain_day'] / 1e6:+8.2f}M {q['losers']:5d} {q['gain_per_spend']:6.1%}")
if OUT:
    json.dump(res, open(OUT, "w"), indent=1)

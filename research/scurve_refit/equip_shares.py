"""Equipment: is the buy curve too selective? (owner, 2026-12-04: "i feel like equipments we are not trading much as in i
feel like we are too selective. can you see if we are missing any really good trades with the current equipment curve.
and can you plot the all data fit for 3% and 4% and 5% as well. and tell me which of those results in highest expected
profits, number of peak slots used, and number of losing trades or not sold by unit and total mesos")

    <repo>/.venv-research/bin/python equip_shares.py <eq folder with agree/pass_h4.pkl> <out.json> [<chart.png>]
        [--k 0.08] [--a 1] [--shares 0.02,0.03]
  --k  the demand cut's K (the pass was made at the live 0.14): each copy's list fair rescaled by
       (1 - k / sqrt(1 + n3)) / (1 - 0.14 / sqrt(1 + n3)), n3 its group's identical sales in the 3 days before (at most 20;
       a replay row's from its prior sales' ages, a fit lot's from the lean state's e_sale); our list price made again
  --a  the chance N / (N + a) in the base (live 2)

The curves: live (cap 0.80 x base), live with the 0.78 cap, and the all-data refit under the 0.78 cap at the cheapest
2%, 3%, 4% and 5% of the base's mesos (equip_refit.py's recipe and lots). Each replayed on every first listing and price
cut of an identical-sale group (agree.py's rows: only offers at or under 0.8 x the sales' value are in them), with the
live rule's other checks: our list fair 60k+ (equip_feed.MIN_FAIR), the copy bringing 15k+ at our list
(buy_rule.MIN_PROFIT on its sell price), one buy a copy.
  profit   0.97 x the lower of our list price and 0.98 x the middle of the next 5 identical sales, less the price (what
           our store would get, as the live rule's fit judged it)
  loser    a bought copy whose profit is under 0
  unsold   no identical sale after the buy in the data (the price paid counted as at risk)
  slots    each bought copy held from its buy to the item's next identical sale by anyone (optimistic: ours is not
           always that sale), an unsold one to the end of the data; peak = the most held at once
Missed: offers the live curve passed on (over its bid) that would have brought 100k+ and 25%+ at our list, the next
5 identical sales' middle confirming it, best row of each copy.
"""
import importlib.util, json, math, os, sqlite3, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H = os.path.join(REPO, "research", "equip_scrolled", "assess_2026-11-28_listed")
sys.path[:0] = [os.path.join(REPO, "research", "optimize"), REPO]
import pickle  # noqa: E402
import equip_feed as EF, buy_rule as BR      # noqa: E402

ARGS = [a for a in sys.argv[1:]]
opt = lambda name, d: (type(d)(ARGS[ARGS.index(name) + 1]) if name in ARGS else d)
K_NEW, A_CH = opt("--k", 0.14), opt("--a", 2.0)
SHARES = [float(v) for v in opt("--shares", "0.02,0.03,0.04,0.05").split(",")]
POS = [a for i, a in enumerate(ARGS) if not a.startswith("--") and (i == 0 or not ARGS[i - 1].startswith("--"))]
EQ, OUT = POS[0], POS[1]
CHART = POS[2] if len(POS) > 2 else None
K_OLD = 0.14   # (the pass's own: equip_feed.DEMAND_K when it was made)
scale = lambda n3: (1 - K_NEW / math.sqrt(1 + n3)) / (1 - K_OLD / math.sqrt(1 + n3))
CAP = round(0.80 * BR.LIST_AT, 4)
DAY, H_ = 86_400_000, 3_600_000
D = pickle.load(open(os.path.join(EQ, "agree", "pass_h4.pkl"), "rb"))
COLS = ["key", "t", "p", "sale", "F", "N", "cap", "S1", "qcap", "Na", "sd", "sdl", "list", "sell", "sv"]
L = pd.DataFrame(D["lots"], columns=COLS)
rows = sorted(D["rows"], key=lambda z: z["t"])
del D
W3 = 0.5 ** (3 / 4)   # (a prior sale's weight halves every 4 days: 3 days or newer weighs this much or more)
if K_NEW != K_OLD:
    for z in rows:
        if z["sell"] is not None:
            n3 = min(20, sum(1 for _, ww in z["sales"] if ww >= W3 - 5e-4))
            z["sell"] = z["sell"] * scale(n3)
            z["list"] = BR.store_price(z["sell"], BR.LIST_AT)
    st = sqlite3.connect(f"file:{os.path.join(EQ, 'state.db')}?mode=ro", uri=True)
    n3s = []
    for key, t, p, sale in zip(L.key.values, L.t.values, L.p.values, L.sale.values):
        q = ("SELECT cell, seller FROM e_sale WHERE item = ? AND t = ? AND abs(price - ?) < 1" if sale else
             "SELECT cell, seller FROM e_copy WHERE item = ? AND t = ? AND abs(price - ?) < 1")
        hit = st.execute(q, (int(key), int(t), float(p))).fetchone()
        n3s.append(min(20, st.execute("SELECT count(*) FROM e_sale WHERE item = ? AND cell = ? AND t >= ? AND t < ? AND seller != ?",
                                      (int(key), hit[0], int(t) - 3 * 86_400_000, int(t), hit[1])).fetchone()[0]) if hit else -1)
    L["n3"] = n3s
    print(f"demand cut K {K_OLD} -> {K_NEW}: fit lots with their group found {100 * (L.n3 >= 0).mean():.1f}%", flush=True)
    L = L[L.n3 >= 0].copy()
    L["sell"] = L.sell.astype(float) * L.n3.map(scale)
print(f"K {K_NEW}, chance N / (N + {A_CH:g})", flush=True)
ref = np.where(L.sv.notna(), np.minimum(L.sell.astype(float), L.sv.astype(float).fillna(np.inf)), L.sell.astype(float))
L["base"] = ref * L.N / (L.N + A_CH)
d = L[(L.base > 0) & (L.sale | (L.p < L.base))].copy()
del L
d["r"], d["w"] = d.p / d.base, d.base
off = d[~d.sale]
keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
d = pd.concat([d[d.sale], keep])
d = d[(d.sell >= EF.MIN_FAIR) & np.isfinite(d.base)]
x, r, w = np.log10(d.base.values), d.r.values, d.w.values
T_END = max(z["t"] for z in rows) + 48 * H_            # (the rows stop 48 h before the data's end)


def S(x, lo, top, lm, g):
    return lo + (top - lo) / (1 + 10 ** (g * (lm - x)))


def bounded(th, cap):
    lo, top, lm, g = th
    lo = min(max(lo, 0.0), cap)
    return lo, min(max(top, lo + 0.01), 1.2), min(max(lm, x.min()), x.max()), min(max(g, 0.3), 8.0)


def fit(q, cap):
    ws = w / w.sum()

    def loss(th):
        lo, top, lm, g = bounded(th, cap)
        e = r - np.minimum(S(x, lo, top, lm, g), cap)
        return float(np.sum(ws * np.where(e >= 0, q * e, (q - 1) * e)))
    starts = [(0.3, 0.84, math.log10(4.2e5), 4.9), (0.2, 0.8, 5.0, 1.5), (0.5, 1.0, 5.5, 1.0), (0.3, 0.9, 6.0, 3.0), (0.4, 0.9, 5.5, 2.0)]
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 2000}) for s in starts),
               key=lambda m: m.fun)
    lo, top, lm, g = bounded(best.x, cap)
    return {"floor": float(lo), "top": float(top), "half_way": float(10 ** lm), "steepness": float(g), "cap": cap}


def bid_share(b, c):
    return float(min(S(math.log10(b), c["floor"], c["top"], math.log10(c["half_way"]), c["steepness"]), c["cap"]))


def base_of(z):
    N = z["x"][1]
    return (min(z["sell"], z["sv"]) if z["sv"] else z["sell"]) * N / (N + A_CH)


def profit(z):
    return 0.97 * min(z["list"], 0.98 * z["R"]) - z["p"]


def ok_rule(z):
    return z["sell"] is not None and z["list"] is not None and z["sell"] >= EF.MIN_FAIR and BR.list_profit(z["sell"], z["p"]) >= BR.MIN_PROFIT


T0 = rows[0]["t"]
DAYS = (T_END - 48 * H_ - T0) / DAY


def replay(c):
    seen, B = set(), []
    for z in rows:
        if z["copy"] in seen or not ok_rule(z):
            continue
        b = base_of(z)
        if b > 0 and z["p"] <= bid_share(b, c) * b:
            seen.add(z["copy"]); B.append(z)
    sold = [z for z in B if z["R"] is not None]
    g = np.array([profit(z) for z in sold])
    unsold = [z for z in B if z["R"] is None]
    ev = sorted([(z["t"], 1) for z in B] + [(z["t"] + z["next_h"] * H_, -1) for z in sold] + [(T_END, -1) for z in unsold])
    held = peak = 0
    for _, s in ev:
        held += s; peak = max(peak, held)
    return {"buys": len(B), "buys_day": len(B) / DAYS, "spent": float(sum(z["p"] for z in B)), "profit": float(g.sum()),
            "profit_day": float(g.sum() / DAYS), "losers": int((g < 0).sum()), "lost": float(-g[g < 0].sum()),
            "unsold": len(unsold), "unsold_paid": float(sum(z["p"] for z in unsold)), "peak_slots": peak,
            "middle_hold_h": float(np.median([z["next_h"] for z in sold])) if sold else None}


live = {"floor": EF.CURVE["lo"], "top": EF.CURVE["hi"], "half_way": EF.CURVE["mid"], "steepness": EF.CURVE["g"], "cap": 0.80}
curves = {"live (cap 0.80)": live, "live, cap 0.78": dict(live, cap=CAP)}
for q in SHARES:
    curves[f"refit {q * 100:g}%, cap 0.78"] = fit(q, CAP)
BASES = (6e4, 1e5, 2e5, 3e5, 5e5, 1e6, 3e6)
day = lambda ms: pd.to_datetime(ms, unit="ms") - pd.Timedelta(hours=6)
print(f"fit lots {len(d):,} ({int(d.sale.sum()):,} identical sales, {d.key.nunique()} items); replay {len(rows):,} first listings and price cuts, "
      f"{day(T0):%m-%d %H:%M} to {day(T_END - 48 * H_):%m-%d %H:%M} CST ({DAYS:.1f} days)")
print(f"\n{'curve':22} floor  top   half-way  steep | bid / base at " + " ".join(f"{v / 1e3:,.0f}k" if v < 1e6 else f"{v / 1e6:g}M" for v in BASES))
res = {}
for n, c in curves.items():
    print(f"{n:22} {c['floor']:5.2f} {c['top']:5.2f} {c['half_way']:>10,.0f} {c['steepness']:5.2f} | " + " ".join(f"{bid_share(v, c):.2f}" for v in BASES))
print(f"\n{'curve':22} buys  /day   spent    profit  /day | losers (lost)   | unsold (paid)    | peak slots | middle hours to the next sale")
for n, c in curves.items():
    q = replay(c); res[n] = {**c, **q}
    print(f"{n:22} {q['buys']:4d} {q['buys_day']:5.1f} {q['spent'] / 1e6:6.2f}M {q['profit'] / 1e6:+7.2f}M {q['profit_day'] / 1e6:+5.2f}M | "
          f"{q['losers']:3d} ({q['lost'] / 1e6:5.2f}M) | {q['unsold']:3d} ({q['unsold_paid'] / 1e6:5.2f}M) | {q['peak_slots']:5d} | {q['middle_hold_h'] or 0:5.1f}")

# the good trades the live curve passed on
names = dict(sqlite3.connect(f"file:{REPO}/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
best = {}
for z in rows:
    if z["R"] is None or not ok_rule(z):
        continue
    b = base_of(z)
    if b <= 0 or z["p"] <= bid_share(b, live) * b:
        continue
    g = profit(z)
    if g >= 100_000 and g >= 0.25 * z["p"] and (z["copy"] not in best or g > best[z["copy"]][0]):
        best[z["copy"]] = (g, z, b)
miss = sorted(best.values(), key=lambda v: -v[0])
print(f"\nmissed by the live curve: {len(miss)} copies that would have brought 100k+ and 25%+ at our list "
      f"({sum(v[0] for v in miss) / 1e6:.1f}M); the best 15:")
print(f"  {'item':34} {'when':11} {'price':>11} {'base':>11} {'live bid':>11} {'our list':>11} {'next 5 mid':>11} {'profit':>10}  N")
for g, z, b in miss[:15]:
    print(f"  {names.get(z['copy'][0], str(z['copy'][0]))[:34]:34} {day(z['t']):%m-%d %H:%M} {z['p']:11,.0f} {b:11,.0f} {bid_share(b, live) * b:11,.0f} "
          f"{z['list']:11,.0f} {z['R']:11,.0f} {g:10,.0f} {z['x'][1]:4.1f}")
caught = {n: sum(1 for g, z, b in miss if z["p"] <= bid_share(b, c) * b) for n, c in curves.items()}
print("  of them, bought at the same listing by: " + ", ".join(f"{n} {k}" for n, k in caught.items()))
json.dump({"curves": res, "missed": [{"item": names.get(z["copy"][0]), "t": z["t"], "price": z["p"], "base": b, "list": z["list"], "R": z["R"],
                                      "profit": g, "N": z["x"][1]} for g, z, b in miss]}, open(OUT, "w"), indent=1)

if CHART:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    SURF, INK, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e6e3"
    COL = {"refit 2%, cap 0.78": "#2a78d6", "refit 3%, cap 0.78": "#1baf7a", "refit 4%, cap 0.78": "#eda100", "refit 5%, cap 0.78": "#eb6834"}
    fig, ax = plt.subplots(figsize=(12, 6.4), dpi=130, facecolor=SURF)
    ax.set_facecolor(SURF)
    rng = np.random.default_rng(7)
    i = rng.choice(len(x), min(len(x), 15000), replace=False, p=w / w.sum())
    ax.scatter(10 ** x[i], r[i], s=4, color="#9aa7b3", alpha=0.25, lw=0, label="identical sales and cheap listings (a sample, by mesos)")
    X = np.linspace(np.log10(EF.MIN_FAIR * 0.5), np.percentile(x, 99.8), 400)
    for n, c in curves.items():
        if n == "live, cap 0.78":
            continue
        q = res[n]
        col, ls, lw = (MUTED, "--", 1.8) if n.startswith("live") else (COL[n], "-", 2.4)
        ax.plot(10 ** X, [bid_share(10 ** v, c) for v in X], color=col, ls=ls, lw=lw,
                label=f"{n}: {q['buys']} buys, profit {q['profit'] / 1e6:+.1f}M, peak {q['peak_slots']} slots, "
                      f"{q['losers']} losers, {q['unsold']} unsold")
    for cap in (0.80, 0.78):
        ax.axhline(cap, color=INK, lw=0.7, ls=":")
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e6:g}M" if v >= 1e6 else f"{v / 1e3:g}k"))
    ax.set_xlim(10 ** X[0], 10 ** X[-1]); ax.set_ylim(0.2, 1.05)
    ax.set_xlabel("base: what we expect to get for the copy (mesos, log scale)", color=MUTED)
    ax.set_ylabel("price / base", color=MUTED)
    ax.grid(True, color=GRID, lw=0.7)
    ax.tick_params(colors=MUTED, labelsize=9)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.set_title(f"Equipment buy curve: live and the all-data refit at the cheapest 2-5% (cap 0.78); replay of {DAYS:.1f} days",
                 loc="left", fontsize=11.5, color=INK)
    ax.legend(loc="upper left", fontsize=8.3, frameon=True, facecolor=SURF, edgecolor=GRID)
    fig.tight_layout()
    fig.savefig(CHART, facecolor=SURF)
    print("chart:", CHART)

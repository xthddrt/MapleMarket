"""The equipment buy S-curve checked on all history (owner, 2026-11-30: "can you check equipment discount rate s curve
with all the data. as well as if it makes sense its so much lower than all the other S-curves for the same 2% lowest. and
can you see what are all the items that we would have bought if we saw it as a quote and sale and all the ones close that
we didn't and assess if we are modeling this suboptimally or if we can do something better").

Input: the replay pass of ../assess_2026-11-28_listed/agree.py (one_pass(4): the lots and every listing / price cut with
the live base's parts), its events.pkl and the lean state.db, all in <scratch>.
    python assess.py <scratch> <out dir>
Prints the report's tables; writes bought.csv, near_misses.csv, candidates.json to <out dir>.

The live rule (equip_feed.price): base = min(our list fair, cheapest unsold copy) x N / (N + 2), bid = min(0.80, S(base)) x base,
our list fair 60,000+, 3+ identical sales. Judged "at our list": 0.97 x min(our list price, 0.98 x the middle of the next
5 identical sales by others) - the price paid; no later identical sale = never resold."""
import collections, json, math, os, pickle, sqlite3, sys
from datetime import datetime
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [os.path.join(ROOT, "research", "optimize"), ROOT]
import scurve_cap_fit as CF, equip_feed as EF   # noqa: E402
S, OUT = sys.argv[1], sys.argv[2]
D_, H_, A, Q = 86400e3, 3600e3, EF.CHANCE_A, 0.02
LOT_COLS = ["key", "t", "p", "sale", "F", "N", "cap", "S1", "qcap", "Na", "sd", "sdl", "list", "sell", "sv"]
LIVE = {"floor": EF.CURVE["lo"], "ceiling": EF.CURVE["hi"], "half_way": EF.CURVE["mid"], "steepness": EF.CURVE["g"]}
STARTS = CF.STARTS + [(0.3, 0.87, math.log10(5e5), 4.0), (LIVE["floor"], LIVE["ceiling"], math.log10(LIVE["half_way"]), LIVE["steepness"])]
M = lambda v: f"{v / 1e6:+.2f}M"


def share(c, x):
    """min(0.80, S(x)) of curve c at x mesos."""
    x = np.maximum(np.asarray(x, float), 1.0)
    return np.minimum(0.8, c["floor"] + (c["ceiling"] - c["floor"]) / (1 + (c["half_way"] / x) ** c["steepness"]))


def wq(r, w, q=Q):
    o = np.argsort(r); c = np.cumsum(w[o])
    return float(r[o][min(len(r) - 1, np.searchsorted(c, q * c[-1]))]) if len(r) else float("nan")


def with_base(d):
    d = d.copy()
    d["sell"] = pd.to_numeric(d.sell, errors="coerce"); d["sv"] = pd.to_numeric(d.sv, errors="coerce")
    d["fcap"] = np.fmin(d.sell, d.sv)                      # our list fair, no higher than the cheapest unsold copy
    d["chance"] = d.N / (d.N + A)
    d["base"] = d.fcap * d.chance
    return d


def fit_lots(L, x="base", sales_only=False):
    """The fit's lots as the live fit took them: every identical sale and, per item, the cheapest quarter of the offers
    under the base; our list fair 60k+. r = price / base, weight = base, x = the curve's axis."""
    d = L[(L.base > 0) & (L.sale | (L.p < L.base))].copy()
    d["r"] = d.p / d.base
    off = d[~d.sale]
    keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
    d = d[d.sale] if sales_only else pd.concat([d[d.sale], keep])
    d = d[(d.sell >= EF.MIN_FAIR) & np.isfinite(d.base)].copy()
    d["x"] = d[x]
    return d


def fit(d, q=Q):
    lo, hi, lm, g = CF.fit_capped(np.log10(d.x.values), d.r.values, d.base.values, q, STARTS)
    return {"floor": lo, "ceiling": hi, "half_way": 10 ** lm, "steepness": g}


def took(c, d):
    """(share of the lots' mesos at or under the curve, its pinball loss at 2%)."""
    b = share(c, d.x.values); e = d.r.values - b; w = d.base.values
    return float(w[e <= 0].sum() / w.sum()), float(np.sum(w * np.where(e >= 0, Q * e, (Q - 1) * e)) / w.sum())


def cv(c):
    return f"{c['floor']:.3f} / {c['ceiling']:.3f} / {c['half_way']:>9,.0f} / {c['steepness']:.2f}"


def at(c):
    return "  ".join(f"{float(share(c, v)):.2f}" for v in (60e3, 100e3, 200e3, 300e3, 500e3, 1e6, 3e6))


# ---------------------------------------------------------------- the data
D = pickle.load(open(f"{S}/agree/pass_h4.pkl", "rb"))
L = with_base(pd.DataFrame(D["lots"], columns=LOT_COLS))
R = pd.DataFrame([{"copy": z["copy"], "item": z["copy"][0], "j": z["j"], "t": z["t"], "p": z["p"], "v": z["x"][0], "N": z["x"][1], "n": len(z["sales"]),
                   "R": z["R"], "next_h": z["next_h"], "list": z["list"], "sell": z["sell"], "sv": z["sv"]} for z in D["rows"]]).sort_values("t", kind="stable")
del D
R = with_base(R)
R["list"] = pd.to_numeric(R["list"], errors="coerce")
R["gain"] = np.where(R.R.notna(), 0.97 * np.fmin(R["list"], 0.98 * R.R) - R.p, np.nan)   # at our list; NaN: no later identical sale
R = R[R.sell >= EF.MIN_FAIR].reset_index(drop=True)
days = (R.t.max() - R.t.min()) / D_
names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
print(f"lots: {len(L):,} ({int(L.sale.sum()):,} sales); replay rows (our list fair 60k+, price <= 0.8 x value): {len(R):,} of {R['copy'].nunique():,} copies, "
      f"{datetime.fromtimestamp(R.t.min() / 1e3):%m-%d} to {datetime.fromtimestamp(R.t.max() / 1e3):%m-%d} ({days:.1f} days)")

# ---------------------------------------------------------------- 1. the refit
d = fit_lots(L)
mid_t = np.median(d.t)
print(f"\n1. REFIT (the cheapest 2% of the mesos of price / base under the 0.80 cap; {len(d):,} lots, {int(d.sale.sum()):,} sales, {d.base.sum() / 1e9:.2f}B)")
print(f"   {'':22s} floor / top / half-way / steep     share at 60k 100k 200k 300k 500k 1M 3M      lots' mesos taken  pinball")
fits = {"live": LIVE, "refit, all days": fit(d), "refit, first half": fit(d[d.t < mid_t]), "refit, second half": fit(d[d.t >= mid_t])}
for k, c in fits.items():
    s, l = took(c, d)
    print(f"   {k:22s} {cv(c)}   {at(c)}   {s:6.2%}  {l:.5f}")
print(f"   live curve by period: first half takes {took(LIVE, d[d.t < mid_t])[0]:.2%}, second half {took(LIVE, d[d.t >= mid_t])[0]:.2%}")
print("   by base band: the lots' own 2% point of price / base (no curve), all days / first half / second half, against the live share")
BANDS = [(0, 60e3), (60e3, 100e3), (100e3, 200e3), (200e3, 400e3), (400e3, 800e3), (800e3, 2e6), (2e6, 1e12)]
for lo, hi in BANDS:
    g = d[(d.base >= lo) & (d.base < hi)]
    if len(g) < 50: continue
    h1, h2 = g[g.t < mid_t], g[g.t >= mid_t]
    xm = float(np.average(g.base, weights=g.base))
    print(f"     base {lo / 1e3:>5,.0f}k-{min(hi, 99e6) / 1e3:>6,.0f}k: {len(g):6,} lots ({int(g.sale.sum()):6,} sales)  2% point {wq(g.r.values, g.base.values):.2f} / "
          f"{wq(h1.r.values, h1.base.values):.2f} / {wq(h2.r.values, h2.base.values):.2f}   live share {float(share(LIVE, xm)):.2f}   live takes {took(LIVE, g)[0]:.2%}")

# ---------------------------------------------------------------- 2. why so low
print("\n2. WHY LOWER: the 2% point of the sales alone (no offers), by our list fair, against three bases")
ds = L[L.sale & (L.sell >= EF.MIN_FAIR) & (L.base > 0)].copy()
print("     list fair band      sales   price/list fair   price/min(fair, unsold)   price/base (x chance)   10% point of price/list fair   middle")
for lo, hi in [(60e3, 100e3), (100e3, 200e3), (200e3, 400e3), (400e3, 800e3), (800e3, 2e6), (2e6, 1e12)]:
    g = ds[(ds.sell >= lo) & (ds.sell < hi)]
    w = g.sell.values
    print(f"     {lo / 1e3:>5,.0f}k-{min(hi, 99e6) / 1e3:>6,.0f}k  {len(g):7,}   {wq((g.p / g.sell).values, w):.2f}              {wq((g.p / g.fcap).values, w):.2f}"
          f"                      {wq((g.p / g.base).values, w):.2f}                    {wq((g.p / g.sell).values, w, 0.10):.2f}                          {wq((g.p / g.sell).values, w, 0.5):.2f}")
print("   the same 2% point of price / list fair by the group's recent sales N (sales, list fair 60k+)")
for lo, hi in [(0, 1), (1, 2), (2, 4), (4, 8), (8, 99)]:
    g = ds[(ds.N >= lo) & (ds.N < hi)]
    print(f"     N {lo}-{hi}: {len(g):7,} sales   2% {wq((g.p / g.sell).values, g.sell.values):.2f}   10% {wq((g.p / g.sell).values, g.sell.values, 0.1):.2f}   "
          f"middle {wq((g.p / g.sell).values, g.sell.values, 0.5):.2f}   on the base: 2% {wq((g.p / g.base).values, g.base.values):.2f}")
tail = d[d.r <= share(LIVE, d.x.values)]
print(f"   what sits under the live curve: {len(tail):,} lots, {tail.base.sum() / 1e6:.1f}M of base; sales {tail[tail.sale].base.sum() / tail.base.sum():.0%} of it, offers the rest")
# were the cheap offers real? The replay's rows priced under half their base: what the next identical sales say
t5 = R[(R.p <= 0.5 * R.base)].drop_duplicates("copy")
for lab, g in (("base under 200k", t5[t5.base < 2e5]), ("base 200k-800k", t5[(t5.base >= 2e5) & (t5.base < 8e5)]), ("base 800k+", t5[t5.base >= 8e5])):
    if not len(g): continue
    ok = g[g.R.notna()]
    print(f"   offers under half their base, {lab}: {len(g):,}; no later identical sale {g.R.isna().mean():.0%}; the next sales' middle / our list fair: "
          f"middle {np.median(ok.R / ok.sell):.2f}, a quarter under {np.quantile(ok.R / ok.sell, 0.25):.2f}; losing at our list {float((ok.gain < 0).mean()):.0%}")

# ---------------------------------------------------------------- 3. what the live rule buys, and the near misses
ev = pickle.load(open(f"{S}/events.pkl", "rb"))
seen = collections.defaultdict(list)                       # (item, serial, seller) -> [(first, last, cell)]
for (item, cell), cl in ev.items():
    for ser, seller, first, last, _e, _f in cl:
        seen[(item, ser, seller)].append((first, last, cell))
del ev
st = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True)
sold = collections.defaultdict(list)
for item, ser, s, t in st.execute("SELECT item, serial, seller, t FROM e_sale WHERE serial IS NOT NULL ORDER BY t"):
    sold[(item, ser, s)].append(t)
cellkey = {(i, c): k for i, c, k in st.execute("SELECT item, cell, key FROM e_cell")}


def fate(copy, t):
    """(the copy's stats, what became of the offer): seen sold after h hours, or on offer h hours and gone / still up."""
    ss = seen.get(copy, [])
    cur = next((x for x in ss if x[0] <= t <= x[1]), ss[0] if ss else None)
    stats = ""
    if cur:
        k = json.loads(cellkey.get((copy[0], cur[2]), "[[],null]"))
        stats = " ".join(f"{a}{b:g}" for a, b in k[0]) + f" s{k[1]}"
    ts = next((x for x in sold.get(copy, []) if x >= t), None)
    if ts is not None: return stats, f"seen sold after {(ts - t) / H_:.0f}h", (ts - t) / H_
    last = max((x[1] for x in ss), default=t)
    return stats, ("read once, then gone" if last <= t else f"on offer {(last - t) / H_:.0f}h more, no sale seen"), None


def bought(bid, mult=1.0):
    """The copies bought: each copy's first listing or price cut at or under its bid (mult: the S that much looser, the
    0.80 cap kept)."""
    return R[R.p <= np.minimum(mult * bid, 0.8 * R.base)].drop_duplicates("copy", keep="first")


def score(b):
    ok = b[b.R.notna()]; un = b[b.R.isna()]; lose = ok[ok.gain < 0]
    return {"buys": len(b), "paid": float(b.p.sum()), "gain": float(ok.gain.sum()), "losing": len(lose), "lost": float(-lose.gain.sum()),
            "unsold": len(un), "unsold_paid": float(un.p.sum()), "net": float(ok.gain.sum() - un.p.sum()),
            "next_h": float(ok.next_h.median()) if len(ok) else None}


def line(s):
    return (f"{s['buys']:4d} buys, paid {s['paid'] / 1e6:6.2f}M, at our list {M(s['gain'])}, losing {s['losing']} ({s['lost'] / 1e6:.2f}M), "
            f"never resold {s['unsold']} ({s['unsold_paid'] / 1e6:.2f}M), net {M(s['net'])} = {s['net'] / days / 1e6:+.2f}M a day")


def table(b, path):
    out = []
    for z in b.itertuples():
        stats, what, _ = fate(z.copy, z.t)
        out.append({"when": f"{datetime.fromtimestamp(z.t / 1e3):%m-%d %H:%M}", "item": names.get(z.item, str(z.item)), "stats": stats, "seller": z.copy[2],
                    "n": z.n, "N": round(z.N, 1), "list_fair": round(z.sell), "unsold": None if pd.isna(z.sv) else round(z.sv), "base": round(z.base),
                    "price": round(z.p), "bid": round(z.bid), "price_over_bid": round(z.p / z.bid, 2), "our_list": None if pd.isna(z.list) else round(z.list),
                    "next5_middle": None if pd.isna(z.R) else round(z.R), "profit_at_list": None if pd.isna(z.gain) else round(z.gain),
                    "next_sale_h": None if pd.isna(z.next_h) else round(z.next_h, 1), "the_offer": what, "cut": int(z.j > 0)})
    if not out: return pd.DataFrame()
    t = pd.DataFrame(out); t.to_csv(path, index=False)
    return t


R["bid"] = share(LIVE, R.base.values) * R.base
R["capped"] = share(LIVE, R.base.values) >= 0.8 - 1e-9          # the base high enough for the 0.80 cap (about 700k up)
B = bought(R.bid)
print(f"\n3. THE LIVE RULE on every listing and price cut ({days:.1f} days): " + line(score(B)))
TB = table(B, f"{OUT}/bought.csv")
print(f"   of the {len(TB)}: read once and gone by the next visit {int((TB.the_offer == 'read once, then gone').sum())}, seen sold {int(TB.the_offer.str.startswith('seen sold').sum())}, "
      f"still on offer a day later {int((TB.the_offer.str.extract(r'on offer (\d+)h')[0].astype(float) > 24).sum())}")
rest = R[~R["copy"].isin(set(B["copy"]))].copy()
rest["ratio"], rest["rb"] = rest.p / rest.bid, rest.p / rest.base
best = rest.sort_values("ratio", kind="stable").drop_duplicates("copy", keep="first")   # each copy at its closest to the bid
NM = best[(best.ratio > 1) & (best.ratio <= 1.25)].sort_values("t")
TN = table(NM, f"{OUT}/near_misses.csv")
print(f"   near misses (bid < price <= 1.25 x bid): " + line(score(NM)))
for lab, g in (("the S under 0.80 (base under ~700k)", NM[~NM.capped]), ("at the 0.80 cap", NM[NM.capped])):
    print(f"     {lab:38s} " + line(score(g)))
print("   every copy the live rule leaves, by price / base (each at its lowest):")
over = {}
for lab, g0 in (("S under 0.80", best[~best.capped]), ("at the cap", best[best.capped])):
    for lo, hi in [(0, 0.4), (0.4, 0.5), (0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0)]:
        g = g0[(g0.rb > lo) & (g0.rb <= hi)]
        if not len(g): continue
        over[f"{lab} {lo}-{hi}"] = sc = score(g)
        print(f"     {lab:13s} {lo:.1f}-{hi:.1f} of base: " + line(sc) + (f"; next identical sale in {sc['next_h']:.1f} h (middle)" if sc["next_h"] is not None else ""))

# the sales seen (a sold slot read, two in three with no listing read before it): those at or under the bid of that moment
sales = collections.defaultdict(list)
for item, c, t, p, s_, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s_, ser))
where = {}
for (item, c), G in sales.items():
    for i, (t, p, s_, ser) in enumerate(G):
        where.setdefault((item, t, p), (c, i))
SL = L[L.sale & (L.sell >= EF.MIN_FAIR) & (L.base > 0)].copy()
SL["bid"] = share(LIVE, SL.base.values) * SL.base
SL = SL[SL.p <= 1.25 * SL.bid].copy()
t_last = max(G[-1][0] for G in sales.values())
quotes = set(B["copy"])
out = []
for z in SL.itertuples():
    c, i = where[(z.key, z.t, z.p)]
    G = sales[(z.key, c)]; _, _, s_, ser = G[i]
    n = sum(1 for _, _, s2, ser2 in G[max(0, i - 60):i] if s2 != s_ and ser2 != ser)
    nx = [(tt, q) for tt, q, s2, ser2 in G[i + 1:] if s2 != s_ and ser2 != ser][:5]
    Rn = sorted(q for _, q in nx)[len(nx) // 2] if nx else None
    lst = None if pd.isna(z.list) else float(z.list)
    k = json.loads(cellkey.get((z.key, c), "[[],null]"))
    out.append({"when": f"{datetime.fromtimestamp(z.t / 1e3):%m-%d %H:%M}", "t": z.t, "item": names.get(z.key, str(z.key)), "stats": " ".join(f"{a}{b:g}" for a, b in k[0]) + f" s{k[1]}",
                "seller": s_, "n": n, "N": round(z.N, 1), "list_fair": round(z.sell), "unsold": None if pd.isna(z.sv) else round(z.sv), "base": round(z.base),
                "price": round(z.p), "bid": round(z.bid), "price_over_bid": round(z.p / z.bid, 2), "our_list": lst and round(lst), "next5_middle": Rn,
                "profit_at_list": None if Rn is None or lst is None else round(0.97 * min(lst, 0.98 * Rn) - z.p),
                "next_sale_h": round((nx[0][0] - z.t) / H_, 1) if nx else None, "also_a_quote_bought": int((z.key, ser, s_) in quotes),
                "capped": bool(share(LIVE, z.base) >= 0.8 - 1e-9), "late": z.t > t_last - 48 * H_})
SS = pd.DataFrame(out).sort_values("t")
SS.drop(columns=["t"]).to_csv(f"{OUT}/sales_seen.csv", index=False)


def sline(g):
    ok = g[g.profit_at_list.notna()]; un = g[g.next5_middle.isna() & ~g.late]; lose = ok[ok.profit_at_list < 0]
    return (f"{len(g):4d} sales, {g.price.sum() / 1e6:6.2f}M paid, at our list {M(ok.profit_at_list.sum())}, losing {len(lose)} ({-lose.profit_at_list.sum() / 1e6:.2f}M), "
            f"no later identical sale {len(un)} ({un.price.sum() / 1e6:.2f}M)")


sdays = (SS.t.max() - L[L.sale].t.min()) / D_
print(f"   SALES SEEN at or under the bid of that moment ({sdays:.1f} days of sales): " + sline(SS[SS.price_over_bid <= 1]))
print(f"     of them also bought above as a quote: {int(SS[SS.price_over_bid <= 1].also_a_quote_bought.sum())}; with 3+ identical sales before: {int((SS[SS.price_over_bid <= 1].n >= 3).sum())}")
sn = SS[SS.price_over_bid > 1]
print(f"     sold within 25% over the bid: " + sline(sn))
print(f"       the S under 0.80: " + sline(sn[~sn.capped])); print(f"       at the 0.80 cap:  " + sline(sn[sn.capped]))

# ---------------------------------------------------------------- 4. the shortlist
# refit        the live shape, its four numbers refitted on all days
# sales only   the same, fitted on the sales alone (no offers)
# split        the S on the price level (min(list fair, unsold)), the chance outside it: bid = min(0.8, S(F)) x F x N/(N+2)
#              (today a thin group is cut twice: by the chance, and again by the S read at the lower base)
# flat         no S: bid = 0.80 x base (the chance and the unsold copy do all the selecting)
print("\n4. THE SHORTLIST, each on every listing and price cut")
dS = fit_lots(L, sales_only=True); dF = fit_lots(L, x="fcap")
FLAT = {"floor": 0.8, "ceiling": 0.8, "half_way": 1.0, "steepness": 1.0}
C = {"live": (LIVE, "base"), "refit": (fits["refit, all days"], "base"), "sales only": (fit(dS), "base"), "split": (fit(dF), "fcap"), "flat 0.80": (FLAT, "base"),
     "5% curve": (fit(d, 0.05), "base"), "10% curve": (fit(d, 0.10), "base")}   # (the last two: how far towards flat, in the curve's own terms)
res = {}
half = R.t.min() + (R.t.max() - R.t.min()) / 2
for k, (c, x) in C.items():
    bid = share(c, R[x].values) * R.base
    b = bought(bid); s = score(b); s15 = score(bought(bid, 1.5))
    res[k] = {"curve": c, "axis": x, "all": s, "x1.5": s15, "first": score(b[b.t < half]), "second": score(b[b.t >= half]),
              "same_as_live": int(b["copy"].isin(set(B["copy"])).sum()), "lots_taken": took(c, d if x == "base" else dF)[0]}
    print(f"   {k:11s} {cv(c)} on {x:4s}, takes {res[k]['lots_taken']:.1%} of the lots' mesos: " + line(s))
    print(f"   {'':11s} halves: net {M(res[k]['first']['net'])} / {M(res[k]['second']['net'])}; next identical sale {s['next_h']:.1f} h; the S x1.5 (cap kept): " + line(s15))
# out of sample: each fitted on the first half of the days, replayed on the second
print("   fitted on the first half of the days, replayed on the second:")
L1 = L[L.t < half]; R2 = R[R.t >= half]
for k, (c, x) in {"live": (LIVE, "base"), "refit": (fit(fit_lots(L1)), "base"), "sales only": (fit(fit_lots(L1, sales_only=True)), "base"),
                  "split": (fit(fit_lots(L1, x="fcap")), "fcap"), "flat 0.80": (FLAT, "base"), "5% curve": (fit(fit_lots(L1), 0.05), "base")}.items():
    b = R2[R2.p <= share(c, R2[x].values) * R2.base].drop_duplicates("copy", keep="first")
    res[k]["oos"] = {"curve": c, **score(b)}
    print(f"   {k:11s} {cv(c)}: " + line(score(b)))
# the flat rule's extra buys: where they are, how they fare
F8 = bought(0.8 * R.base); X = F8[~F8["copy"].isin(set(B["copy"]))]
table(F8, f"{OUT}/bought_flat.csv")
print(f"   flat 0.80's {len(X)} buys the live rule leaves, by the group's recent sales N:")
for lo, hi in [(0, 2), (2, 4), (4, 8), (8, 999)]:
    g = X[(X.N >= lo) & (X.N < hi)]; sc = score(g)
    print(f"     N {lo}-{hi if hi < 999 else 'up'}: " + line(sc) + (f"; next identical sale {sc['next_h']:.1f} h, a quarter over {g.next_h.quantile(0.75):.0f} h" if len(g) else ""))
print(f"   by our list fair:")
for lo, hi in [(60e3, 100e3), (100e3, 200e3), (200e3, 500e3), (500e3, 1e12)]:
    g = X[(X.sell >= lo) & (X.sell < hi)]
    print(f"     {lo / 1e3:,.0f}k-{min(hi, 99e6) / 1e3:,.0f}k: " + line(score(g)))
bad = X[(X.R.isna()) | (X.gain < 0)]
print("   its losing or never-resold buys: " + "; ".join(f"{names.get(z.item, z.item)} {z.p:,.0f} (list {z.sell:,.0f}, N {z.N:.1f}, {'no later sale' if pd.isna(z.R) else f'{z.gain:,.0f}'})" for z in bad.itertuples()))
json.dump({"days": days, "fits": fits, "candidates": res, "left_by_price_over_base": over}, open(f"{OUT}/candidates.json", "w"), indent=1, default=float)

if __name__ == "__main__":
    assert abs(float(share(LIVE, 1e9)) - 0.8) < 1e-12 and abs(float(share(LIVE, 1e5)) - EF.share(1e5)) < 1e-12   # the live curve, as equip_feed has it
    assert wq(np.array([1.0, 2.0, 3.0, 4.0]), np.ones(4), 0.5) == 2.0

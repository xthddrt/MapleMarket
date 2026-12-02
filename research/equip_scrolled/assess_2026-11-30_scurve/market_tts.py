"""The market's time to sell at our price, one estimator for every kind and N (owner, 2026-12-01: "come up with a better
estimator from market data of time to sell ... you already have sold at first reading ... generalizable to all categories
and n values ... the data of how many scrapers we had going and channel staleness leading up to the re-read ... gives
you an estimate of how long the shop has been open. so with that value and first read sell rate").

    FW=<fair_web folder> MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python market_tts.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

A row = one unit listed at 0.97-0.99 of fair, the first time its shop was read, in the data's last 14 days: already sold
then, or still for sale. How long the shop had been open is bounded per row: it opened some time in the GAP between the
room's previous completed crawl (central.db crawls, as research/sell_price/build.py) and this reading. With a sale time
that is Weibull (scale L hours, shape k), a row is found sold with chance

    1 - average over the shop's possible ages a in (0, gap) of exp(-(a / L)^k)

Per kind one fit over all its rows: L = exp(a) x N^-b (N the rule's own, at that moment), k: so the middle hours to sell
are c x N^-b for ANY N. Equipment the same way (N: identical sales). Writes market_time_to_sell.json for speed_fit.py.
"The share sold within 3 days" is not used: 96% of the copies seen unsold are never read again.
"""
import json, math, os, sqlite3, sys
from datetime import datetime
import numpy as np, pandas as pd
from scipy import optimize, special
import flat_cost_all_kinds as FC
import tabs_basic as TB
import speed_fit as SF

repo = os.path.abspath(sys.argv[1]); FW = os.environ["FW"]
import buy_rule as BR, trade_items            # noqa: E402
from fair_item import assemble                # noqa: E402
import unified as UF                          # noqa: E402

BAND, HL, DAYS, GMIN, GMAX = (0.97, 0.99), FC.HALF_D * 86400e3, float(os.environ.get("SPEED_DAYS", "14")), 1 / 6, float(os.environ.get("GAP_MAX", "12"))
END = json.load(open(os.path.join(FW, "items.json")))["meta"]["snapshot_ms"]; START = END - DAYS * 86400e3
KINDS = ("stat scrolls", "NX", "Etc", "equipment"); NMIN = {"stat scrolls": 1.0, "NX": 1.0, "Etc": 1.0, "equipment": 0.5}
FINE = {"stat scrolls": (0, 25, 50, 100, 150, 250, 500, 750, 1000, 1500, 2500, np.inf), "NX": (0, 25, 50, 100, 200, 300, 450, 600, 900, 1500, np.inf),
        "Etc": (0, 150, 500, 1000, 1500, np.inf), "equipment": (0, 1, 2, 3, 6, 12, 25, 50, np.inf)}
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
iso = datetime.fromtimestamp(START / 1000 - 2 * 86400).isoformat()
ep = lambda col: (pd.to_datetime(col, utc=True).astype("int64") // 10 ** 9).to_numpy()

# every room's crawls: its previous completed one bounds how long a shop first read now has been open
cr = pd.read_sql("SELECT channel ch, room rm, started_at a, finished_at b, shops_found f, shops_logged l, shops_known k FROM crawls WHERE channel IS NOT NULL AND room IS NOT NULL "
                 "AND finished_at IS NOT NULL AND julianday(started_at) >= julianday(?)", db, params=(iso,))
cr["a"], cr["b"] = ep(cr.a), ep(cr.b); cr["done"] = (cr.l.fillna(0) + cr.k.fillna(0)) >= 0.9 * cr.f.fillna(0)
CR = {int(ch) * 100 + int(rm): (g.a.to_numpy(), g.b.to_numpy(), g.done.to_numpy()) for (ch, rm), g in cr.sort_values("a").groupby(["ch", "rm"])}


def gaps(t, ch, rm):
    """Hours from the room's previous completed crawl to the reading at t (epoch seconds); nan: none known."""
    out = np.full(len(t), np.nan); key = ch.astype(int) * 100 + rm.astype(int)
    for kk in np.unique(key):
        c = CR.get(int(kk))
        if c is None: continue
        m = key == kk; a, b, done = c; k = np.searchsorted(a, t[m], "right") - 1; prev = np.clip(k - 1, 0, len(b) - 1)
        ok = (k >= 1) & (t[m] <= b[np.clip(k, 0, len(b) - 1)] + 120) & done[prev]
        out[m] = np.where(ok, (t[m] - b[prev]) / 3600, np.nan)
    return out


# scrolls, NX, Etc: the fair export's single-unit rows at the first reading of their shop
traded = trade_items.tradeable_ids(db, etc=True)
untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
kind_of = lambda i: "Etc" if trade_items.is_etc(i) else ("stat scrolls" if i // 10000 not in (207, 233) and (stack.get(i) or 1) > 1 else "NX")
acc = {k: [] for k in KINDS}
for iid in sorted(set(traded) - untradable):
    if not os.path.exists(os.path.join(FW, "item", f"{iid}.json")): continue
    s = assemble(FW, str(iid)); line = [(r[0], r[1]) for r in s["fair"] if r[1]]
    if UF.DIR: line = UF.line(iid) or []      # (UNIFIED: the unified fair's line)
    if len(s["sales"]) < BR.MIN_SALES or not line: continue
    ft, fv = (np.array(c, float) for c in zip(*line)); T = np.sort(np.array([r[0] for r in s["sales"] if r[3] and r[4]], float))
    cum = np.concatenate([[0.0], np.cumsum(2.0 ** ((T - T[0]) / HL))]); n_at = lambda t: cum[np.searchsorted(T, t, "right")] * 2.0 ** (-(t - T[0]) / HL)
    f = np.array([(r[0], r[3], r[6], r[7]) for r in s["sales"] if r[2] == "f" and r[4] == 1 and r[5] == 1 and r[3] and r[6] is not None and r[7] is not None], float).reshape(-1, 4)
    u = np.array([(r[0], r[2], r[5], r[6]) for r in s["quotes"] if r[3] == 1 and r[4] == 1 and r[2] and r[5] is not None and r[6] is not None], float).reshape(-1, 4)
    for y, x in ((1.0, f), (0.0, u)):
        x = x[x[:, 0] >= START] if len(x) else x
        if not len(x): continue
        i = np.searchsorted(ft, x[:, 0], "right") - 1; r = np.where(i >= 0, x[:, 1] / fv[np.maximum(i, 0)], np.nan); m = (r >= BAND[0]) & (r < BAND[1])
        if m.any(): acc[kind_of(iid)].append(np.column_stack([n_at(x[m, 0]), np.full(m.sum(), y), x[m, 0] / 1000, x[m, 2], x[m, 3], x[m, 1]]))

# equipment: one seller's copy at the first reading of it (3+ identical sales), at 0.97-0.99 of its group's fair
st = sqlite3.connect(f"file:{sys.argv[4]}/state.db?mode=ro", uri=True)
c = pd.read_sql("SELECT item, cell, serial, seller, min(t) t0, price p0, fair f0 FROM e_copy WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3 GROUP BY item, serial, seller", st)
sl = pd.read_sql("SELECT item, cell, serial, seller, t, price, fair, ch, rm FROM e_sale WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3", st).sort_values("t").drop_duplicates(["item", "serial", "seller"])
if UF.DIR:   # (UNIFIED: each copy's fair at its first reading, and at its sale, the unified one; only rows that can fall in the band get their asks read)
    UE = UF.Equip(f"{sys.argv[3]}/state.db", f"{sys.argv[3]}/events.pkl"); lo, hi = math.log10(BAND[0]) - UF.BAND / 2 - 0.01, math.log10(BAND[1]) + UF.BAND / 2 + 0.01
    def _uf(df, tc, pc):
        out = np.full(len(df), np.nan)
        for j, (it, ce, t, se, p) in enumerate(zip(df.item.values, df.cell.values, df[tc].values, df.serial.values, df[pc].values)):
            if ce is None or ce != ce: continue
            y = UE.sales_S(int(it), int(ce), float(t), se)
            if len(y) < UF.MIN_SALES or not lo <= math.log10(p) - UF.fair_log(y, [], UE.last_T, float(t)) <= hi: continue
            out[j] = UF.fair_log(y, UE.asks(int(it), int(ce), float(t), se), UE.last_T, float(t))
        return out
    c["f0"] = _uf(c, "t0", "p0"); sl["fair"] = _uf(sl, "t", "price"); c = c[c.f0.notna()]; sl = sl[sl.fair.notna()]
    print(f"unified fair: {len(c):,} first readings and {len(sl):,} sales can fall in the band", flush=True)
allc = pd.read_sql("SELECT item, serial, seller, min(t) t0 FROM e_copy WHERE serial IS NOT NULL GROUP BY item, serial, seller", st)
m = sl.merge(allc, on=["item", "serial", "seller"], how="left"); first = m[m.t0.isna() | (m.t0 >= m.t)]
first = first[first.t >= START].assign(r=lambda x: x.price / 10 ** x.fair, tt=lambda x: x.t, y=1.0, p=lambda x: x.price)
sc = pd.read_sql("SELECT scanned_at a, seller, channel ch, room rm FROM scans WHERE source = 'server' AND channel IS NOT NULL AND room IS NOT NULL AND julianday(scanned_at) >= julianday(?)", db, params=(iso,))
sc["tt"] = ep(sc.a) * 1000; sc = sc.drop_duplicates(["tt", "seller"])
c = c[c.t0 >= START].assign(r=lambda x: x.p0 / 10 ** x.f0, tt=lambda x: x.t0, y=0.0, p=lambda x: x.p0).merge(sc[["tt", "seller", "ch", "rm"]], on=["tt", "seller"], how="left")
d = pd.concat([first[["item", "cell", "r", "tt", "y", "ch", "rm", "p"]], c[["item", "cell", "r", "tt", "y", "ch", "rm", "p"]]], ignore_index=True)
d = d[(d.r >= BAND[0]) & (d.r < BAND[1]) & d.cell.notna() & d.ch.notna() & d.rm.notna()].reset_index(drop=True)
sales = {k: np.sort(g.t.values.astype(float)) for k, g in pd.read_sql("SELECT item, cell, t FROM e_sale WHERE cell IS NOT NULL", st).groupby(["item", "cell"])}
N = np.zeros(len(d))
for k, idx in d.groupby(["item", "cell"]).indices.items():
    T = sales.get(k)
    if T is None: continue
    cum = np.concatenate([[0.0], np.cumsum(2.0 ** ((T - T[0]) / HL))]); t = d.tt.values[idx].astype(float); N[idx] = cum[np.searchsorted(T, t, "left")] * 2.0 ** (-(t - T[0]) / HL)
acc["equipment"].append(np.column_stack([N, d.y.values, d.tt.values / 1000, d.ch.values, d.rm.values, d.p.values]))

ROWS = {}
for k in KINDS:
    x = np.concatenate(acc[k]); g = gaps(x[:, 2], x[:, 3], x[:, 4]); ok = (g >= GMIN) & (g <= GMAX)
    ROWS[k] = (np.maximum(x[ok, 0], NMIN[k]), x[ok, 1], g[ok], len(x), np.nanmedian(g), x[ok, 5], x[ok, 2])


def p_sold(g, lam, k):
    """The chance a row is found sold: its shop opened at an unknown moment of the g hours before the reading."""
    return 1.0 - lam / (k * g) * special.gamma(1.0 / k) * special.gammainc(1.0 / k, (g / lam) ** k)


def fit(n, y, g, k=None, b=None, w=None):
    """(a, b, k) by maximum likelihood: scale = exp(a) x n^-b hours, shape k; k or b given: held there; w: each row's
    weight (its mesos), None: every row the same."""
    ln = np.log(n); w = np.ones(len(n)) if w is None else w / w.mean()
    def unpack(p):
        p = list(p); a = p.pop(0); bb = p.pop(0) if b is None else b; kk = float(np.clip(math.exp(p.pop(0)), 0.3, 3.0)) if k is None else k
        return a, bb, kk
    def nll(p):
        a, bb, kk = unpack(p); P = np.clip(p_sold(g, np.exp(np.clip(a - bb * ln, -8, 12)), kk), 1e-9, 1 - 1e-9)
        return -(w * (y * np.log(P) + (1 - y) * np.log(1 - P))).sum()
    x0 = [1.0] + ([0.3] if b is None else []) + ([0.0] if k is None else [])
    r = optimize.minimize(nll, x0, method="Nelder-Mead", options=dict(xatol=1e-4, fatol=1e-3, maxiter=4000))
    return unpack(r.x) + (r.fun,)


def fit_ours(S, H, nmin, b=None):
    """Our own lots, meso-weighted: sale time Weibull, scale exp(a) x N^-b, shape k; a lot sold in the store gives its
    hours, one not sold only that it took longer than it has been held. b given: held there (too narrow a range of N)."""
    n = np.maximum(np.r_[S[:, 2], H[:, 2]], nmin); h = np.r_[S[:, 1], H[:, 1]]; d = np.r_[np.ones(len(S)), np.zeros(len(H))]; w = np.r_[S[:, 7], H[:, 7]]; w = w / w.mean(); ln = np.log(n)
    def unpack(p):
        return p[0], (p[1] if b is None else b), float(np.clip(math.exp(p[-1]), 0.3, 3.0))
    def nll(p):
        a, bb, kk = unpack(p); L = np.exp(a - bb * ln); z = (h / L) ** kk
        return -(w * (d * (math.log(kk) - np.log(L) + (kk - 1) * np.log(h / L)) - z)).sum()
    r = optimize.minimize(nll, [0.5] + ([0.3] if b is None else []) + [0.0], method="Nelder-Mead", options=dict(xatol=1e-4, fatol=1e-4, maxiter=4000))
    return unpack(r.x)


mid = lambda a, b, k, n: math.exp(a) * n ** -b * math.log(2) ** (1 / k)       # (the middle hours to sell)
R = {ki: r[r[:, 5] >= START / 1000] for ki, r in SF.real_lots().items()}; HELD = SF.lots(False); OURS = {"stat scrolls": 0, "NX": 1, "Etc": 2, "equipment": 3}
print(f"rows of {datetime.fromtimestamp(START / 1000):%m-%d %H:%M} to {datetime.fromtimestamp(END / 1000):%m-%d %H:%M} at {BAND[0]}-{BAND[1]} of fair; gap = hours since the room's previous completed crawl, {GMIN * 60:.0f} minutes to {GMAX:g} h kept; every fit MESO-WEIGHTED (a market row by its price, a lot of ours by its mesos at fair)")
OUT, PLOT = {}, {}; GB = (GMIN, 0.5, 1, 2, 4, 8, GMAX)
for ki, kind in zip((0, 1, 2, 3), KINDS):
    n, y, g, total, gmed, price, _t = ROWS[kind]; a0, b0, k0, _ = fit(n, y, g); a, b, k, _ = fit(n, y, g, w=price)
    if kind == "Etc" and len(n) < 3000: a0, b0, k0, _ = fit(n, y, g, k=OUT[0]["k0"]); a, b, k, _ = fit(n, y, g, k=OUT[0]["k"], w=price)      # (few rows: the scrolls' shape)
    OUT[ki] = {"c": math.exp(a) * math.log(2) ** (1 / k), "b": b, "k": k, "k0": k0}
    S, H = R[ki], HELD[ki]; narrow = len(S) < 30 or np.quantile(np.maximum(S[:, 2], NMIN[kind]), 0.9) < 3 * np.quantile(np.maximum(S[:, 2], NMIN[kind]), 0.1)
    oa, ob, ok_ = fit_ours(S, H, NMIN[kind], b=b if narrow else None) if len(S) >= 10 else (float("nan"),) * 3
    oc = math.exp(oa) * math.log(2) ** (1 / ok_) if len(S) >= 10 else float("nan")
    ws = lambda v, w_: float((v * w_).sum() / w_.sum())
    print(f"\n===== {kind}: {len(n):,} market rows with a gap ({y.mean():.1%} found sold; by mesos {ws(y, price):.1%}; a row's middle price {np.median(price):,.0f}, mean {price.mean():,.0f})")
    print(f"  THE MARKET, meso-weighted: middle hours to sell = {OUT[ki]['c']:.2f} x N^{-b:.3f} (shape {k:.2f})        [every row the same: {mid(a0, b0, k0, 1):.2f} x N^{-b0:.3f}, shape {k0:.2f}]")
    print(f"  OURS, meso-weighted ({len(S)} lots sold, {len(H)} not; {S[:, 7].sum() / 1e6:.1f}M and {H[:, 7].sum() / 1e6:.1f}M at fair): middle hours to sell = {oc:.2f} x N^{-ob:.3f} (shape {ok_:.2f})" + ("  [N's slope held at the market's: our lots span too little N]" if narrow and len(S) >= 10 else ""))
    e = FINE[kind]; nb = np.searchsorted(e[1:-1], n, "right"); pts = []
    print("  N | market rows | their mesos | found sold, by mesos | the market's middle hours: this group alone, by the formula | OUR lots, their mesos | our middle hours (meso-weighted) | by our formula | ours / the market's (formulas)")
    for j in range(len(e) - 1):
        mk = nb == j
        if mk.sum() < 100: continue
        aj = fit(n[mk], y[mk], g[mk], k=k, b=0.0, w=price[mk])[0]; nm = float(np.exp(ws(np.log(n[mk]), price[mk]))); x = S[(S[:, 2] >= e[j]) & (S[:, 2] < e[j + 1])]; pts.append([round(nm, 1), round(mid(aj, 0.0, k, 1), 2)])
        wm = lambda v, w_: float(v[np.argsort(v)][np.searchsorted(np.cumsum(w_[np.argsort(v)]) / w_.sum(), 0.5)])
        print(f"   {e[j]:>5.0f}-{min(e[j + 1], 9999):<5.0f} | {mk.sum():>6,} | {price[mk].sum() / 1e6:8.1f}M | {ws(y[mk], price[mk]):5.1%} | {mid(aj, 0.0, k, 1):6.2f}, {mid(a, b, k, nm):6.2f} | "
              + (f"{len(x):3d}, {x[:, 7].sum() / 1e6:5.1f}M | {wm(x[:, 1], x[:, 7]):5.2f} | {oc * nm ** -ob:5.2f} | {oc * nm ** -ob / mid(a, b, k, nm):4.2f}" if len(x) else "  0,     - |     - | " + (f"{oc * nm ** -ob:5.2f} | {oc * nm ** -ob / mid(a, b, k, nm):4.2f}" if oc == oc else "    - |    -")))
    PLOT[kind] = {"m": [round(OUT[ki]["c"], 3), round(b, 3)], "o": [round(oc, 3), round(ob, 3)] if oc == oc else None, "grp": pts,
                  "S": [[round(float(max(r[2], NMIN[kind])), 1), round(float(r[1]), 2), round(float(r[7]) / 1000)] for r in S], "H": [[round(float(max(r[2], NMIN[kind])), 1), round(float(r[1]), 2), round(float(r[7]) / 1000)] for r in H]}
if not os.environ.get("NO_WRITE"):
    json.dump({ki: {q: v[q] for q in ("c", "b", "k")} for ki, v in OUT.items()}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "market_time_to_sell.json"), "w"))
    json.dump(PLOT, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tts_plot.json"), "w"))

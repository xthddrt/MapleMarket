"""How much the identical sales agree, in the buy base: five ways against the live one, each with its own refitted 2%
S-curve, replayed on every listing and price cut (as grid_score.py) and on our own buys (Titan, Brown Sonata).
w = a sale's weight by age, N = their sum, value = their weighted median, cap = min(value, the cheapest unsold copy):
  now       base = cap x N / (N + a)
  low       base = sum of w x min(sale, cap) / (N + a)        (a sale under the cap counts as what it was)
  quartile  base = min(the sales' lower quartile, the cheapest unsold copy) x N / (N + a)
  agreeing  base = cap x Na / (Na + a), Na = sum of w x (the smaller of sale and value / the larger)
  sd<k>     base = cap x N / (N + a) x (1 - k x sd), sd = the sales' weighted spread around the value (RMS of sale / value - 1)
  logsd<k>  base = cap x N / (N + a) x exp(-k x the same spread in log)
    python agree.py pass <h>                      (lots and replay rows with every base's parts, to <S>/agree/pass_h<h>.pkl)
    python agree.py score <h,..> <a,..> <out.json> [methods]"""
import bisect, collections, json, math, os, pickle, sqlite3, sys, time
from datetime import datetime
import numpy as np, pandas as pd
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize", "/home/bob/MapleMarket"]
import scurve_cap_fit as CF, equip_feed as EF, buy_rule as BR
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_, D_ = 3600e3, 86400e3
NET = 0.97 * 0.98
METHODS = ("now", "low", "quartile", "agreeing")
LOT_COLS = ["key", "t", "p", "sale", "F", "N", "cap", "S1", "qcap", "Na", "sd", "sdl", "list", "sell", "sv"]


def parts(P, W, stood):
    """(value, N, cap, sum of w x min(sale, cap), the capped lower quartile, Na, sd, sdl) of sales P weighted W."""
    o = np.argsort(P, kind="stable"); Ps, cum = P[o], np.cumsum(W[o]); N = float(cum[-1])
    v = float(Ps[min(len(Ps) - 1, np.searchsorted(cum, N / 2))])
    q = float(Ps[min(len(Ps) - 1, np.searchsorted(cum, N / 4))])
    cap = v if stood is None else min(v, stood)
    sd = math.sqrt(float((W * (P / v - 1) ** 2).sum()) / N)            # (the sales' weighted spread around the value)
    sdl = math.sqrt(float((W * np.log(P / v) ** 2).sum()) / N)         # (the same in log: a sale at half and at double count alike)
    return v, N, cap, float((W * np.minimum(P, cap)).sum()), (q if stood is None else min(q, stood)), float((W * np.minimum(P / v, v / P)).sum()), sd, sdl


def base(m, a, N, cap, S1, qcap, Na, sd=0.0, sdl=0.0):
    if m.startswith("logsd"): return cap * N / (N + a) * np.exp(-float(m[5:]) * sdl)
    if m.startswith("sd"): return cap * N / (N + a) * np.maximum(0.0, 1 - float(m[2:]) * sd)
    return {"now": cap * N / (N + a), "low": S1 / (N + a), "quartile": qcap * N / (N + a), "agreeing": cap * Na / (Na + a)}[m]


def one_pass(h):
    HALF = h * D_; t0 = time.time()
    st = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True)
    sales = collections.defaultdict(list); sold = {}
    for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
        sales[(item, c)].append((t, p, s, ser))
        if ser: sold.setdefault((item, ser, s), t)
    copies = pickle.load(open(f"{S}/events.pkl", "rb"))
    t_end = max(t for g in sales.values() for t, *_ in g)
    lots, rows = [], []
    for (item, c), G in sales.items():
        cl = copies.get((item, c), [])
        first = np.array([x[2] for x in cl]); last = np.array([x[3] for x in cl])
        sold_t = np.array([sold.get((item, x[0], x[1]), np.inf) for x in cl])

        def prior(t, seller, ser):
            k = bisect.bisect_left(G, (t,))
            pr = [(tt, q) for tt, q, s2, ser2 in G[max(0, k - 60):k] if s2 != seller and ser2 != ser]
            if len(pr) < 3: return k, None, None
            return k, np.array([q for _, q in pr], float), 0.5 ** ((t - np.array([tt for tt, _ in pr], float)) / HALF)

        def stood(t, seller, ser, ci, ours):   # (the cheapest identical copy listed in the 3 days before and not sold)
            best = None
            if not cl: return None
            for i in np.flatnonzero((first <= t) & (last >= t - 72 * H_) & (sold_t >= t)).tolist():
                o = cl[i]
                if i == ci or o[0] == ser or o[1] == seller or (ours and o[1] in OURS): continue
                q = o[4][0][1]
                for tt, pp in o[4]:
                    if tt > t: break
                    q = pp
                best = q if best is None or q < best else best
            return best

        def our_list(t, seller, ser, ci, sv):   # (our store's day-one list price for the copy: equip_feed.price's sell, as the feed has it)
            k = bisect.bisect_left(G, (t,))
            a = []
            if cl:
                for i in np.flatnonzero((first <= t) & (last >= t - 6 * H_) & (sold_t >= t)).tolist():   # (live asks: the feed's 6 h)
                    o = cl[i]
                    if i == ci or o[0] == ser or o[1] == seller or o[1] in OURS: continue
                    q = o[4][0][1]
                    for tt, pp in o[4]:
                        if tt > t: break
                        q = pp
                    a.append([q, o[1], o[0]])
            g = {"s": [[q, s2, ser2, tt] for tt, q, s2, ser2 in G[max(0, k - 20):k]], "a": a, "w": [[sv, "", None]] if sv else []}
            pr = EF.price(g, seller, ser, now_ms=t)
            return (BR.store_price(pr["sell"], BR.LIST_AT), pr["sell"]) if pr else (None, None)
        for t, p, s, ser in G:                                      # the lots: every identical sale
            _, P, W = prior(t, s, ser)
            if P is not None:
                sv = stood(t, s, ser, None, False)
                lots.append((item, t, p, True) + parts(P, W, sv) + our_list(t, s, ser, None, sv) + (sv,))
        for ci, (ser, seller, f1, l1, ev, f0) in enumerate(cl):
            t, p = ev[0]                                            # the lots: a copy's first listing under its value
            _, P, W = prior(t, seller, ser)
            if P is not None:
                x = parts(P, W, None)
                if p < x[0]:
                    sv = stood(t, seller, ser, None, False)
                    lots.append((item, t, p, False) + parts(P, W, sv) + our_list(t, seller, ser, ci, sv) + (sv,))
            if seller in OURS: continue
            for j, (t, p) in enumerate(ev):                         # the replay: the first listing and each price cut
                if j and p >= ev[j - 1][1]: continue
                if t > t_end - 48 * H_: break
                k, P, W = prior(t, seller, ser)
                if k < 3 or P is None: continue
                raw = 10 ** f0 if (j == 0 and f0 is not None) else None
                if p > 0.8 * max(parts(P, W, None)[0], raw or 0): continue
                sv = stood(t, seller, ser, ci, True)
                x = parts(P, W, sv)
                nx = [(tt, q) for tt, q, s2, ser2 in G[k:] if s2 != seller and ser2 != ser][:5]
                rows.append({"copy": (item, ser, seller), "j": j, "t": t, "p": p, "x": x, "sales": sorted(zip(P.tolist(), np.round(W, 3).tolist())),
                             "R": sorted(q for _, q in nx)[len(nx) // 2] if nx else None, "next_h": (nx[0][0] - t) / H_ if nx else None,
                             "list": our_list(t, seller, ser, ci, sv)[0], "sell": our_list(t, seller, ser, ci, sv)[1], "sv": sv})
    os.makedirs(f"{S}/agree", exist_ok=True)
    pickle.dump({"lots": lots, "rows": rows}, open(f"{S}/agree/pass_h{h}.pkl", "wb"))
    print(f"h{h}: {len(lots):,} lots, {len(rows):,} replay rows; {time.time() - t0:.0f}s", flush=True)


def score(hs, As, out_path, methods=METHODS):
    names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
    T = lambda s: datetime.fromisoformat(s).timestamp() * 1000
    WG = [(33_000_000, T("2026-11-15T18:15:00")), (28_499_999, T("2026-11-24T01:53:00")), (26_499_999, T("2026-11-25T08:33:00")),
          (26_400_000, T("2026-11-25T23:31:00")), (29_999_999, T("2026-11-25T23:50:00"))]
    cases = pickle.load(open(f"{S}/cases.pkl", "rb"))   # (our own equipment buys, each with its group as known then)
    out = {}
    for h in hs:
        D = pickle.load(open(f"{S}/agree/pass_h{h}.pkl", "rb"))
        L = pd.DataFrame(D["lots"], columns=LOT_COLS)
        rows = sorted(D["rows"], key=lambda z: z["t"])
        cx = []
        for c in cases:
            P = np.array([s[0] for s in c["grp"]["s"]], float)
            W = 0.5 ** (np.maximum(0.0, c["t"] * 1000 - np.array([s[3] for s in c["grp"]["s"]], float)) / (h * D_))
            cx.append(parts(P, W, c["stood"]))
        for m in methods:
            for a in As:
                d = L.copy(); d["base"] = base(m, a, d.N, d.cap, d.S1, d.qcap, d.Na, d.sd, d.sdl)
                d = d[(d.base > 0) & (d.sale | (d.p < d.base))].copy()
                d["x"], d["r"], d["w"], d["t"] = np.log10(d.base), d.p / d.base, d.base, d.t / D_
                off = d[~d.sale]
                keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
                d = pd.concat([d[d.sale], keep]); d = d[d.F >= EF.MIN_FAIR]
                st0 = CF.STARTS + [(0.3, 0.87, math.log10(5e5), 4.0)]
                lo, hi, lm, g = CF.fit_capped(d.x.values, d.r.values, d.w.values, 0.02, st0)
                c = {"floor": lo, "ceiling": hi, "half_way": 10 ** lm, "steepness": g, "cap": 0.8}
                bid = lambda b, mult=1.0: min(0.95, mult * float(CF.bid(math.log10(b), c))) * b
                res = {"curve": c, "shares": [float(CF.bid(math.log10(v), c)) for v in (1e5, 3e5, 1e6)]}
                for mult in (1.0, 1.5):
                    seen, B = set(), []
                    for z in rows:
                        v, *rest = z["x"]
                        if z["copy"] in seen or v < EF.MIN_FAIR: continue
                        b = base(m, a, *rest)
                        if b > 0 and z["p"] <= bid(b, mult):
                            seen.add(z["copy"]); B.append(z)
                    J = [z for z in B if z["R"] is not None]; gg = [NET * z["R"] - z["p"] for z in J]
                    U = [z for z in B if z["R"] is None]; lost = [v for v in gg if v < 0]
                    res[mult] = {"buys": len(B), "paid": sum(z["p"] for z in B), "gain": sum(gg), "losing": len(lost), "lost": -sum(lost),
                                 "unsold": len(U), "unsold_paid": sum(z["p"] for z in U),
                                 "bad": [(names.get(z["copy"][0], "?"), round(z["p"]), "no later sale" if z["R"] is None else f"loss {round(z['p'] - NET * z['R']):,}")
                                         for z in B if z["R"] is None or NET * z["R"] < z["p"]],
                                 "bought": sorted((names.get(z["copy"][0], "?"), round(z["p"]), round(z["t"])) for z in B)}
                wgp = parts(np.array([p for p, _ in WG], float), 0.5 ** ((T("2026-12-04T23:50:00") - np.array([t for _, t in WG])) / (h * D_)), None)
                res["wg"] = round(bid(base(m, a, *wgp[1:])))
                got = []
                for cse, x in zip(cases, cx):
                    b = base(m, a, *x[1:]); cb = bid(b) if b > 0 else 0
                    ok = x[0] >= EF.MIN_FAIR and cse["paid"] <= cb
                    if ok: got.append(cse)
                    if (cse["name"], cse["at"]) in (("Titan", "11-28T09:07"), ("Brown Sonata", "11-27T06:57")):
                        res[cse["name"]] = (bool(ok), round(cb))
                res["ours"] = {"bought": len(got), "profit": sum(0.97 * x["list"] - x["paid"] for x in got if x["sold"]), "unsold_paid": sum(x["paid"] for x in got if not x["sold"]),
                               "unsold": [x["name"] for x in got if not x["sold"]]}
                out[f"{m}_h{h}_a{a}"] = res
                r1, r15 = res[1.0], res[1.5]
                print(f"{m:8s} h{h} a{a}: curve {c['floor']:.3f}/{c['ceiling']:.2f}/{c['half_way']:,.0f}/{c['steepness']:.2f} | {r1['buys']} buys +{r1['gain'] / 1e6:.2f}M bad {r1['bad']} | "
                      f"x1.5 lose {r15['losing']} ({r15['lost'] / 1e6:.2f}M) unsold {r15['unsold']} ({r15['unsold_paid'] / 1e6:.2f}M) | WG {res['wg'] / 1e6:.1f}M | "
                      f"Titan {res['Titan']} Sonata {res['Brown Sonata']} | ours {res['ours']['bought']} +{res['ours']['profit'] / 1e6:.2f}M unsold {res['ours']['unsold_paid'] / 1e3:.0f}k", flush=True)
    json.dump(out, open(out_path, "w"), indent=1, default=str)


if __name__ == "__main__":
    # the parts on a split group and an agreeing one: only "low" and "quartile" tell them apart
    split = parts(np.array([1_000_000, 250_000, 120_000, 1_100_000.0]), np.array([0.3, 0.5, 0.5, 0.9]), None)
    agree = parts(np.array([400_000, 400_000, 275_000, 350_000.0]), np.array([0.1, 0.1, 0.6, 0.7]), 300_000)
    assert split[0] == 1_000_000 and agree[0] == 350_000 and agree[2] == 300_000
    assert base("low", 2, *split[1:]) < 0.75 * base("now", 2, *split[1:]) and base("low", 2, *agree[1:]) > 0.95 * base("now", 2, *agree[1:])
    same = parts(np.array([500.0, 500.0, 500.0]), np.array([1.0, 1.0, 1.0]), None)
    assert len({round(base(m, 2, *same[1:]), 6) for m in METHODS + ("sd1", "logsd1")}) == 1   # (sales that agree: every way is the live base)
    assert base("sd1", 2, *split[1:]) < 0.6 * base("now", 2, *split[1:]) and base("sd1", 2, *agree[1:]) > 0.8 * base("now", 2, *agree[1:])
    if sys.argv[1] == "pass":
        one_pass(int(sys.argv[2]))
    else:
        score([int(v) for v in sys.argv[2].split(",")], [float(v) for v in sys.argv[3].split(",")], sys.argv[4],
              sys.argv[5].split(",") if len(sys.argv) > 5 else METHODS)

"""One sale-time estimate per kind and N from the market's data and ours together, and a backtest of how to combine
them (owner, 2026-12-01: "some sort of average between the market's implied estimated sales time and ours ... run a quick
backtest to see what leads to the most consistent or accurate sales time estimate ... you can directly use the meso
weighted data point for our sales data and markets sales data to find your best fit").

    FW=<fair_web folder> MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python tts_blend.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

Every candidate gives OUR middle hours to sell as c x N^-b per kind (all fits meso-weighted, market_tts.py's):
  market          the market's curve as it is
  market slope    the market's slope in N, the level from our own lots
  ours            our own lots alone
  blend w         the two curves averaged on the log scale, w on ours (25%, 50%, 75%)
  joint           one slope fitted to both data sets at once (each counting the same), the level from our own lots
Backtest: each night of ours left out in turn, every candidate fitted without it, then scored on that night's lots
(sold: their hours; not sold: longer than held), meso-weighted: the log-likelihood (higher = better), the typical
factor a lot's hours are off the estimate by, and realized over estimated hours (1 = no bias).
Writes sale_time.json (the proposal's curve per kind) for speed_fit.py.
"""
import contextlib, io, json, math, os
from datetime import datetime
os.environ["NO_WRITE"] = "1"
with contextlib.redirect_stdout(io.StringIO()):
    import market_tts as MT
np, SF = MT.np, MT.SF

KIND = {0: "stat scrolls", 1: "NX", 2: "Etc", 3: "equipment"}; LN2 = math.log(2)
METHODS = ("market", "market slope", "ours", "blend 25% ours", "blend 50% ours", "blend 75% ours", "joint slope")
BG = np.round(np.arange(-0.3, 1.81, 0.05), 2)        # the slopes tried for the joint fit


def med(a, b, k):
    """(c, b): middle hours = c x N^-b, from a Weibull's scale exp(a) x N^-b and shape k."""
    return math.exp(a) * LN2 ** (1 / k), b


def market_profile(kind, k):
    """The market's weighted mean log-likelihood at each slope of BG (its level free, its shape held)."""
    n, y, g, _, _, price, _t = MT.ROWS[kind]; out = []
    for b in BG:
        out.append(-MT.fit(n, y, g, k=k, b=float(b), w=price)[3] / len(n))
    return np.array(out)


def ours_profile(S, H, nmin):
    """Our lots' weighted mean log-likelihood at each slope of BG (level and shape free), and the fits."""
    w = np.r_[S[:, 7], H[:, 7]]; fits = [MT.fit_ours(S, H, nmin, b=float(b)) for b in BG]
    return np.array([score(S, H, nmin, med(a, bb, k), k)[0] for a, bb, k in fits]), fits


def score(S, H, nmin, cb, k):
    """Lots against the estimate c x N^-b (shape k), meso-weighted: mean log-likelihood, typical factor off, bias."""
    c, b = cb; n = np.maximum(np.r_[S[:, 2], H[:, 2]], nmin); h = np.r_[S[:, 1], H[:, 1]]; d = np.r_[np.ones(len(S)), np.zeros(len(H))]; w = np.r_[S[:, 7], H[:, 7]]
    T = c * n ** -b; L = T / LN2 ** (1 / k); z = (h / L) ** k
    ll = float((w * (d * (math.log(k) - np.log(L) + (k - 1) * np.log(h / L)) - z)).sum() / w.sum())
    ws, e = S[:, 7], np.log(S[:, 1] / (c * np.maximum(S[:, 2], nmin) ** -b))
    return ll, float(np.exp((ws * np.abs(e)).sum() / ws.sum())), float(np.exp((ws * e).sum() / ws.sum()))


def candidates(S, H, kind, ki, mprof):
    """method -> ((c, b), shape) fitted on the lots S (sold) and H (not sold) and the market's rows."""
    nmin = MT.NMIN[kind]; m = MT.OUT[ki]; mk = (m["c"], m["b"]); narrow = len(S) < 30 or np.quantile(np.maximum(S[:, 2], nmin), 0.9) < 3 * np.quantile(np.maximum(S[:, 2], nmin), 0.1)
    a, b, k = MT.fit_ours(S, H, nmin, b=m["b"] if narrow else None); o = med(a, b, k)
    a2, b2, k2 = MT.fit_ours(S, H, nmin, b=m["b"]); out = {"market": (mk, k), "market slope": (med(a2, b2, k2), k2), "ours": (o, k)}
    for lam in (0.25, 0.5, 0.75):
        out[f"blend {lam:.0%} ours"] = ((o[0] ** lam * mk[0] ** (1 - lam), lam * o[1] + (1 - lam) * mk[1]), lam * k + (1 - lam) * m["k"])      # (the shape blended the same way: how wide the sale times spread)
    if narrow: out["joint slope"] = out["market slope"]
    else:
        op, fits = ours_profile(S, H, nmin); j = int(np.argmax(op + mprof)); a3, b3, k3 = fits[j]; out["joint slope"] = (med(a3, b3, k3), k3)
    return out


if __name__ == "__main__":
    night = lambda t: datetime.fromtimestamp(t - 12 * 3600).strftime("%m-%d")
    FINAL, TOT = {}, {m: [0.0, 0.0, 0.0, 0] for m in METHODS}
    print("every fit and score meso-weighted; backtest: each night of ours left out in turn and scored on its lots")
    for ki in (0, 1, 3, 2):
        kind = KIND[ki]; S, H = MT.R[ki], MT.HELD[ki]; nmin = MT.NMIN[kind]; mprof = market_profile(kind, MT.OUT[ki]["k"])
        FINAL[ki] = candidates(S, H, kind, ki, mprof); nights = sorted({night(t) for t in S[:, 5]})
        print(f"\n===== {kind}: {len(S)} lots sold, {len(H)} not, {S[:, 7].sum() / 1e6:.1f}M at fair, nights {', '.join(nights)}")
        print("  the estimate on all the data (middle hours): " + "; ".join(f"{m}: {FINAL[ki][m][0][0]:.2f} x N^{-FINAL[ki][m][0][1]:.2f}" for m in METHODS))
        if len(nights) < 3:
            print("  one or two nights only: no backtest"); continue
        acc = {m: [] for m in METHODS}
        for nt in nights:
            tr_s, te_s = S[[night(t) != nt for t in S[:, 5]]], S[[night(t) == nt for t in S[:, 5]]]; tr_h, te_h = H[[night(t) != nt for t in H[:, 5]]], H[[night(t) == nt for t in H[:, 5]]]
            if len(te_s) < 3 or len(tr_s) < 20: continue
            c = candidates(tr_s, tr_h, kind, ki, mprof); wt = te_s[:, 7].sum() + te_h[:, 7].sum()
            for m in METHODS: acc[m].append((wt,) + score(te_s, te_h, nmin, *c[m]))
        print("  backtest: method | log-likelihood of the left-out lots | a lot's hours are typically off by | realized / estimated hours")
        best = max(METHODS, key=lambda m: sum(w * ll for w, ll, _, _ in acc[m]))
        for m in METHODS:
            W = sum(x[0] for x in acc[m]); ll = sum(x[0] * x[1] for x in acc[m]) / W; off = math.exp(sum(x[0] * math.log(x[2]) for x in acc[m]) / W); bias = math.exp(sum(x[0] * math.log(x[3]) for x in acc[m]) / W)
            for q, v in zip(range(3), (ll, math.log(off), abs(math.log(bias)))): TOT[m][q] += v
            TOT[m][3] += 1
            print(f"    {m:15s} | {ll:7.3f} | x{off:4.2f} | {bias:4.2f}" + ("   <- best log-likelihood" if m == best else ""))
    print("\n===== ALL KINDS BACKTESTED (the mean over scrolls, NX, equipment): method | log-likelihood | typically off by | bias, either way")
    for m in METHODS: print(f"    {m:15s} | {TOT[m][0] / TOT[m][3]:7.3f} | x{math.exp(TOT[m][1] / TOT[m][3]):4.2f} | x{math.exp(TOT[m][2] / TOT[m][3]):4.2f}")
    # the tests that matter for a rule that will buy OTHER items than this week's (owner, 2026-12-01: our sales are "very
    # limited and localized to just this one period with these one sets of items"): lots of an N range or of items the fit
    # never saw; and how far the market's own curve moves from one week to the next
    print("\n===== OUT OF OUR OWN RANGE: fitted on part of our lots, scored on the lots it never saw (the market's rows always in)")
    XT = {m: [0.0, 0.0, 0.0, 0] for m in METHODS}
    for ki in (0, 1, 3):
        kind = KIND[ki]; S, H = MT.R[ki], MT.HELD[ki]; nmin = MT.NMIN[kind]; mprof = market_profile(kind, MT.OUT[ki]["k"])
        o = np.argsort(S[:, 2]); cw = np.cumsum(S[o, 7]) / S[:, 7].sum(); cut = float(S[o, 2][np.searchsorted(cw, 0.5)]); it = np.array([hash(int(i)) % 5 for i in S[:, 6]]); ith = np.array([hash(int(i)) % 5 for i in H[:, 6]])
        tests = [(f"thick N (over {cut:.0f}) -> thin", S[:, 2] >= cut, H[:, 2] >= cut), (f"thin N -> thick (over {cut:.0f})", S[:, 2] < cut, H[:, 2] < cut)] + [(f"items left out, part {j + 1}", it != j, ith != j) for j in range(5)]
        acc = {m: [] for m in METHODS}; lab = {}
        for name, ms, mh in tests:
            if ms.sum() < 20 or (~ms).sum() < 5: continue
            c = candidates(S[ms], H[mh], kind, ki, mprof); wt = S[~ms, 7].sum() + H[~mh, 7].sum(); key = name.split(",")[0] if name.startswith("items") else name
            for m in METHODS: acc[m].append((key, wt) + score(S[~ms], H[~mh], nmin, *c[m]))
        print(f"  {kind}: method | thick -> thin: log-likelihood, typically off by, realized / estimated | thin -> thick: the same | items never seen (5 parts): the same")
        for m in METHODS:
            parts = []
            for grp in ("thick", "thin", "items"):
                x = [q for q in acc[m] if q[0].startswith(grp)]
                if not x: parts.append("      -"); continue
                W = sum(q[1] for q in x); ll = sum(q[1] * q[2] for q in x) / W; off = math.exp(sum(q[1] * math.log(q[3]) for q in x) / W); bias = math.exp(sum(q[1] * math.log(q[4]) for q in x) / W)
                parts.append(f"{ll:7.3f}, x{off:4.2f}, {bias:4.2f}"); XT[m][0] += ll; XT[m][1] += math.log(off); XT[m][2] += abs(math.log(bias)); XT[m][3] += 1
            print(f"    {m:15s} | " + " | ".join(parts))
    print("  ALL (the mean over the three kinds and the three tests): method | log-likelihood | typically off by | bias, either way")
    for m in METHODS: print(f"    {m:15s} | {XT[m][0] / XT[m][3]:7.3f} | x{math.exp(XT[m][1] / XT[m][3]):4.2f} | x{math.exp(XT[m][2] / XT[m][3]):4.2f}")
    print("\n===== THE MARKET'S CURVE, one week against the next (meso-weighted): middle hours at a thin, a middle and a thick N")
    for ki in (0, 1, 3):
        kind = KIND[ki]; n, y, g, _, _, price, t = MT.ROWS[kind]; half = (t.min() + t.max()) / 2; pts = {0: (50, 300, 1500), 1: (50, 300, 1000), 3: (2, 10, 50)}[ki]; row = []
        for lab, mk in (("first week", t < half), ("second week", t >= half), ("both", t > 0)):
            a, b, k, _ = MT.fit(n[mk], y[mk], g[mk], w=price[mk]); c = math.exp(a) * LN2 ** (1 / k); row.append(f"{lab}: {c:.0f} x N^{-b:.2f} -> " + ", ".join(f"{c * q ** -b:.2f}" for q in pts))
        print(f"  {kind} (N {pts[0]}, {pts[1]}, {pts[2]}): " + "; ".join(row))
    pick = os.environ.get("PICK") or max(METHODS, key=lambda m: TOT[m][0])
    print(f"\nPROPOSED: {pick}")
    for ki in (0, 1, 2, 3): print(f"  {KIND[ki]:12s} middle hours to sell = {FINAL[ki][pick][0][0]:.2f} x N^{-FINAL[ki][pick][0][1]:.3f} (shape {FINAL[ki][pick][1]:.2f})   [the market {FINAL[ki]['market'][0][0]:.2f} x N^{-FINAL[ki]['market'][0][1]:.3f}; ours {FINAL[ki]['ours'][0][0]:.2f} x N^{-FINAL[ki]['ours'][0][1]:.3f}]")
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump({str(ki): {"c": FINAL[ki][pick][0][0], "b": FINAL[ki][pick][0][1], "k": FINAL[ki][pick][1], "ours": True, "calibrate": os.environ.get("CALIBRATE", "0") == "1", "method": pick} for ki in (0, 1, 2, 3)}, open(os.path.join(here, "sale_time.json"), "w"))
    json.dump({KIND[ki]: {m: [round(FINAL[ki][m][0][0], 4), round(FINAL[ki][m][0][1], 4)] for m in METHODS} for ki in (0, 1, 2, 3)}, open(os.path.join(here, "tts_blend_curves.json"), "w"))

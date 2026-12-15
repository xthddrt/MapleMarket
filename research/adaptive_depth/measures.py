"""Which spread should set the sales median's depth? Each measure on this glove (through its week), on a made-up tight
item with one typo sale, on a made-up tight item whose price doubles, and across the non-equipment items of the tape.
All in log10 (0.041 = 10%, 0.30 = x2). Local research only."""
import bisect, json, math, sys, time
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import fair_formula as F
S = sys.argv[1]
R2 = math.sqrt(2)
def sd_levels(lp):   return float(np.std(lp[-20:]))                                   # textbook SD of the last 20 prices
def sd_steps(lp):    return float(np.sqrt(np.mean(np.diff(lp[-21:]) ** 2))) / R2      # textbook SD of the last 20 steps
def band_steps(lp):  lo, hi = np.percentile(np.diff(lp[-21:]), [16, 84]); return float(hi - lo) / 2 / R2   # middle 68% of the steps
def p75_steps(lp):   return float(np.percentile(np.abs(np.diff(lp[-21:])), 75))       # (the first proposal's)
def band_miss(m):    lo, hi = np.percentile(m[-50:], [16, 84]); return float(hi - lo) / 2   # the Fair tab's ±1σ (sales_fair.sigma)
def ew_steps(lp, k=20):                                                               # running SD of steps: one number, no list
    v = 0.0
    for d in np.diff(lp):
        v += (d * d - v) / k
    return math.sqrt(v) / R2
M = {"SD of prices": sd_levels, "SD of steps": sd_steps, "running SD of steps": ew_steps, "68% band of steps": band_steps, "75th pct step": p75_steps}

def misses(lp, t):
    """Each sale's miss against today's sales median of the ones before it (N halving in a day, half every N/8, 2-10)."""
    out, n, nt = [], None, None
    for i in range(len(lp)):
        if i >= 3:
            out.append(lp[i] - F.wmedian(list(lp[max(0, i - 60):i]), F.half_n(n, F.SALES)))
        n, nt = F.add_n(n or 0.0, nt, t[i])
    return np.array(out)

# 1. the glove
d = json.load(open(f"{S}/wg.json")); ts = json.load(open(f"{S}/tape_sales.json")); last = ts[-1][0]
gs = sorted([(t, p) for t, p, *_ in ts] + [(r[0], r[2]) for r in d["chart"]["s"] if r[0] > last + 1])
gt, glp = np.array([x[0] for x in gs]), np.log10([x[1] for x in gs])
wk = [i for i in range(len(gs)) if gt[i] >= gt[-1] - 7 * 864e5]
gm = misses(glp, gt)
print(f"{'':22}{'glove now':>10}{'glove, week low':>17}{'one typo':>10}{'price x2':>10}{'items median':>14}{'items 90th':>12}{'glove low / items 90th':>24}")
rng = np.random.default_rng(1)
tight = np.log10(100_000) + rng.normal(0, 0.0086, 60)          # a tight item: 2% scatter
typo = tight.copy(); typo[50] -= 2                             # ... one sale at a hundredth of the price, 10 sales ago
ramp = tight + np.r_[np.zeros(40), np.linspace(0, 0.301, 20)]  # ... its price doubles over the last 20 sales

# 2. the tape's items
T = "/home/bob/MapleMarket/central/tape"
item = np.load(f"{T}/sales/item_id.npy"); t = np.load(f"{T}/sales/t.npy") * 1000; up = np.load(f"{T}/sales/unit_price.npy").astype(float); b = np.load(f"{T}/sales/bundle_size.npy").astype(float)
rc = (item // 10000 == 207) | (item // 10000 == 233)
pe = np.where(rc | (b <= 0), up, up / np.where(b > 0, b, 1))
ok = (item // 1000000 != 1) & (pe > 0)
item, t, pe = item[ok], t[ok], pe[ok]
o = np.lexsort((t, item)); item, t, pe = item[o], t[o], pe[o]
cut = np.nonzero(np.diff(item))[0] + 1
groups = [(a, z) for a, z in zip(np.r_[0, cut], np.r_[cut, len(item)]) if z - a >= 80 and t[z - 1] >= t.max() - 7 * 864e5]
vals = {k: [] for k in list(M) + ["Fair tab's ±1σ band"]}
t0 = time.time()
for a, z in groups:
    lp = np.log10(pe[max(a, z - 120):z])
    for k, f in M.items():
        vals[k].append(f(lp))
    vals["Fair tab's ±1σ band"].append(band_miss(misses(lp, t[max(a, z - 120):z])))
took = time.time() - t0
for k in vals:
    if k in M:
        g_now, g_low = M[k](glp), min(M[k](glp[:i + 1]) for i in wk)
        ty, rp = M[k](typo), M[k](ramp)
    else:
        g_now, g_low = band_miss(gm), min(band_miss(gm[:i - 2]) for i in wk)
        ty, rp = band_miss(misses(typo, np.arange(60) * 36e5)), band_miss(misses(ramp, np.arange(60) * 36e5))
    v = np.array(vals[k]); p50, p90 = np.percentile(v, [50, 90])
    print(f"{k:22}{g_now:10.3f}{g_low:17.3f}{ty:10.3f}{rp:10.3f}{p50:14.3f}{p90:12.3f}{g_low / p90:24.1f}")
print(len(groups), "items with 80+ sales and a sale this week;", f"{took / len(groups) * 1e3:.2f} ms an item for all six measures here")
# cost of one update
lp = glp[-61:]
for name, f in (("68% band of 20 steps", lambda: band_steps(lp)), ("sorted 20 steps, plain Python", lambda: sorted(float(x) for x in np.diff(lp[-21:]))), ("weighted median the fair already does", lambda: F.wmedian(list(lp), 5.0))):
    t0 = time.perf_counter()
    for _ in range(2000): f()
    print(f"  {name}: {(time.perf_counter() - t0) / 2000 * 1e6:.0f} µs")

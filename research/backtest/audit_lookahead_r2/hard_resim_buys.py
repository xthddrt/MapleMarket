"""Full (not sampled) independent re-simulation of every buy decision and every listing / reprice ask with the hard
cutoff of hard_recompute.py (raw db tables; no engine arrays except row key / universe / lineage).
Compares the set of buys and every epoch's ask and queue ahead with the engine's default run."""
import bisect
import math
import sys
import time

import numpy as np
import pandas as pd

t00 = time.time()
src = open("/Users/sallyliu/MapleMarket/research/backtest/audit_lookahead_r2/hard_recompute.py").read()
src = src.split("def hard_sales")[0]          # raw tables, book rows R with 'sup', sales S (no engine run yet)
sys.argv = ["x", "0"]
g = {}
exec(compile(src, "hr", "exec"), g)
engine, R, S, data = g["engine"], g["R"], g["S"], g["data"]
TRIM = math.log10(3)

# clean sales per key: stable (ts, id) order, causal fat-finger flags on all rows of the key
clean = {}
for k, h in S.sort_values(["ts", "id"], kind="mergesort").groupby("key", sort=False):
    lpk = np.log10(h.unit_price_key.clip(lower=1e-3).values)
    flag = np.zeros(len(h), bool)
    hist = []
    for i, x in enumerate(lpk):
        if len(hist) >= 3 and abs(x - np.median(hist)) > 1:
            flag[i] = True
        else:
            hist.append(x)
    c = h[~flag & h.universe.notna().values]
    clean[k] = (c.ts.values, np.log10(c.pe.values.astype(float)))


def sales_f(key, t):
    ts, lp = clean.get(key, (np.array([]), np.array([])))
    n = bisect.bisect_left(ts, t)
    if n == 0:
        return 0, np.nan, np.nan
    x = lp[:n]
    Sm = float(np.median(x[-20:]))
    kk = x[np.abs(x - np.median(x)) <= TRIM]
    sd = kk.std(ddof=1) if len(kk) >= 2 else 0.03
    return n, Sm, max(sd, 0.03) * math.sqrt(1 + 1 / n)


class B:
    pass


books = {}
for k, b in R.sort_values(["t", "listing_id"], kind="mergesort").groupby("key", sort=False):
    o = B()
    o.t, o.sup, o.pe, o.ch, o.items = b.t.values, b.sup.values, b.pe.values, b.channel.values, b["items"].values
    o.lin = b.lineage_id.values
    o.df = b
    books[k] = o


def book_mask(o, t, lifted):
    m = (o.t < t) & ((t - o.t) * 24 <= 3.0 + 1e-12) & ~(o.sup <= t)
    if lifted:
        m &= ~np.isin(o.lin, list(lifted))
    return m


def fair(key, t, lifted):
    n, Sm, sg = sales_f(key, t)
    o = books[key]
    m = book_mask(o, t, lifted)
    nb = int(m.sum())
    if n == 0:
        return n, nb, np.nan, np.nan, m
    fl = 0.6 * Sm + 0.4 * float(np.quantile(np.log10(o.pe[m]), 0.2)) if nb >= 3 else Sm
    return n, nb, 10 ** fl, sg, m


W = R[(R.t >= engine.T_START) & (R.t <= engine.T_END)].sort_values(["t", "pe", "listing_id"], kind="mergesort")
mine = []
lifted_by_key = {}
for (key, t), grp in W.groupby(["key", "t"], sort=True):
    lifted = lifted_by_key.setdefault(key, set())
    n, nb, f, sg, m = fair(key, t, lifted)
    if n < 10:
        continue
    thr = f * 10 ** (-sg)
    o = books[key]
    for r in grp.itertuples():
        if r.lineage_id in lifted or not (r.pe <= thr):
            continue
        cm = m & (o.ch == r.channel)
        smin = float(o.pe[cm].min()) if cm.any() else None
        tgt = f * 10 ** (0.5 * sg)
        if smin is not None:
            tgt = min(tgt, smin - 1)
        planned = math.ceil(tgt - 1e-9)
        if not (0.97 * planned > r.pe):
            continue
        lifted.add(r.lineage_id)
        mine.append(dict(key=key, t=t, scan_id=r.scan_id, listing_id=r.listing_id, lineage_id=r.lineage_id, pe=r.pe,
                         ch=r.channel, fair=f, sigma=sg, smin=smin, planned=planned))
M = pd.DataFrame(mine)
res = engine.run(data, {"record": True})
E = res["buys"].merge(data["ev"][["scan_id", "quote_id", "listing_id"]], on=["scan_id", "quote_id"])
km, ke = set(zip(M.key, M.listing_id)), set(zip(E.key, E.listing_id))
print(f"independent buys: {len(M)}  engine buys: {len(E)}  only independent: {len(km - ke)}  only engine: {len(ke - km)}")
J = M.merge(E, on=["key", "listing_id"], suffixes=("_h", "_e"))
print("common buys with fair rel diff > 1e-9:", int((np.abs(J.fair_h / J.fair_e - 1) > 1e-9).sum()),
      " sigma diff:", int((np.abs(J.sigma_h - J.sigma_e) > 1e-9).sum()),
      " planned diff:", int((J.planned != J.planned_ask).sum()))

# epochs: every engine epoch, recomputed
ep = res["epochs"]
lots = res["buys"].set_index("lot_id")
eb = {k: g for k, g in res["buys"].groupby("key")}
bad = 0
qa_bad = 0
for r in ep.itertuples():
    key = r.key
    gk = eb[key]
    lifted = set(gk.lineage_id[gk.t <= r.start + 1e-12])
    n, nb, f, sg, m = fair(key, r.start, lifted)
    o = books[key]
    ch = lots.loc[r.lot_id, "ch"]
    cm = m & (o.ch == ch)
    smin = float(o.pe[cm].min()) if cm.any() else None
    tgt = f * 10 ** (0.5 * sg)
    if smin is not None:
        tgt = min(tgt, smin - 1)
    ask = float(math.ceil(max(r.floor, tgt) - 1e-9))
    qa = float(o.items[cm & (o.pe <= ask + 1e-9)].sum())
    bad += ask != r.ask
    qa_bad += abs(qa - r.q_ahead) > 1e-9
print(f"epochs: {len(ep)}  ask mismatches: {bad}  q_ahead mismatches: {qa_bad}")
print(f"done in {time.time() - t00:.0f} s")

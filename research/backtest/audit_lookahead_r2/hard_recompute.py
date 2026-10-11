"""Look-ahead audit, round 2: recompute decision inputs with a HARD cutoff straight from the read-only db and diff.

Independent of the engine's precomputed arrays (valid_until_hard, prefix stats, fat-finger flags, quote_events
next_t). Only intrinsic per-row attributes are borrowed from the prepared frames: the item key / universe of a
sale or a listing row, and the lineage id of a listing row (to drop our own lifted quotes).

Knowledge rules used here ("known at t" means the information exists in the db strictly before t, or at t for
the shop being read at t):
  sales      : julianday(seen_at) < t ; fat-finger flags recomputed on the history TRUNCATED at t
               (running median of >= 3 earlier unflagged sales of the key, stable (t_seen, id) order)
  book       : listing rows of usable scans, liftable (recomputed from raw columns), not placeholder, scanned_at < t,
               t - scanned_at <= 3 h, minus our lifted lineages (lots bought strictly before t), minus readings
               SUPERSEDED as known at t:
                 (a) the seller (lower-case) has a later usable scan with scanned_at <= t (any room), or
                 (b) ANY complete crawl (finished_all = 1, channel not shown wrong) of the reading's room that started
                     after the reading and FINISHED at or before t, with no scan of the seller (any kind) between the
                     reading and that crawl's finish.
               Rule (b) checks every later crawl, not just the next one (the engine checks only the next one).
Decision inputs recomputed: n (K rule), S, sigma, nb, Q, fair, channel_min, planned ask, buy test, q_ahead, ask.
Also run with lag = 2 min (the data_lag_2min variant) to check that variant's implementation.
"""
import bisect
import math
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine  # noqa: E402

OUT = "/Users/sallyliu/MapleMarket/research/backtest/audit_lookahead_r2"
LAG = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0     # minutes
TRIM = math.log10(3)
t0 = time.time()
db = engine.connect()
scans = pd.read_sql("""SELECT s.id AS scan_id, julianday(s.scanned_at) AS t, lower(s.seller) AS who, s.channel, s.room,
                       s.machine, (s.excluded IS NULL AND s.complete IS NOT 0) AS usable, c.channel_confirmed
                       FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id""", db)
lst = pd.read_sql("""SELECT id AS listing_id, scan_id, quantity, bundle_size, price, name_checked, price_checked,
                     item_id, item_id_checked FROM listings WHERE sold = 0""", db)
crawls = pd.read_sql("""SELECT channel, room, julianday(started_at) AS t0, julianday(finished_at) AS t1 FROM crawls
                        WHERE finished_all = 1 AND (channel_confirmed IS NULL OR channel_confirmed != 0)
                        AND finished_at IS NOT NULL""", db)
sales_db = pd.read_sql("""SELECT id, kind, julianday(seen_at) AS ts, unit_price, bundle_size, quantity, channel
                          FROM sales""", db)
db.close()

data = engine.load_data()
ev, ps = data["ev"], data["sales"]
attr = ev.set_index("listing_id")[["key", "universe", "lineage_id"]]
sattr = ps.set_index("id")[["key", "universe", "unit_price_key"]]

# ------------------------------------------------------------------ book readings from raw columns
R = lst.merge(scans, on="scan_id")
R = R[R.usable == 1]
bs = R.bundle_size.where(R.bundle_size > 0, 1)
R = R.assign(pe=R.price / bs, items=R.quantity)
ok = ((R.name_checked == 1) & (R.price_checked == 1) & R.item_id.notna() & (R.item_id_checked == 1)
      & (R.quantity >= bs) & (R.price <= 2_147_483_647) & ~(R.channel_confirmed == 0) & (R.price < engine.PLACEHOLDER))
R = R[ok].join(attr, on="listing_id", how="left")
R = R[R.universe.notna()].copy()
n_engine = sum(len(k.bt) for k in data["keys"].values())
print(f"book rows rebuilt: {len(R)} (rows of window keys in engine: {n_engine})")

# supersession time as known (hard): earliest of (a) and (b)
sc = scans.sort_values(["t", "scan_id"], kind="mergesort")
usable_t = {w: g.t.values for w, g in sc[sc.usable == 1].groupby("who")}
any_t = {w: g.t.values for w, g in sc.groupby("who")}
cr = {}
for k, g in crawls.groupby(["channel", "room"]):
    g = g.sort_values("t0", kind="mergesort")
    cr[k] = (g.t0.values, g.t1.values)


def sup_hard(t, who, ch, room):
    best = np.inf
    a = usable_t.get(who)
    if a is not None:
        i = bisect.bisect_right(a, t)
        if i < len(a):
            best = a[i]
    c = cr.get((ch, room))
    if c is not None:
        b = any_t.get(who, np.array([]))
        k = bisect.bisect_right(b, t)
        nxt_seen = b[k] if k < len(b) else np.inf
        j = bisect.bisect_right(c[0], t)
        # every complete crawl starting after the reading, finishing before the seller's next scan of any kind
        fins = c[1][j:]
        st = c[0][j:]
        m = fins < nxt_seen
        if m.any():
            best = min(best, float(fins[m].min()))
    return best


rs = R[["scan_id", "t", "who", "channel", "room"]].drop_duplicates("scan_id")
supm = {s: sup_hard(t, w, c, r) for s, t, w, c, r in zip(rs.scan_id, rs.t, rs.who, rs.channel, rs.room)}
R["sup"] = R.scan_id.map(supm)
book = {k: g.sort_values(["t", "listing_id"]) for k, g in R.groupby("key")}

# ------------------------------------------------------------------ sales
S = sales_db.join(sattr, on="id", how="left")
S = S[~S.id.isin(engine.DROP_SALES) & S.key.notna()].copy()
S["pe"] = S.unit_price / S.bundle_size
sales_by_key = {k: g.sort_values(["ts", "id"], kind="mergesort") for k, g in S.groupby("key")}


def hard_sales(key, t):
    g = sales_by_key.get(key)
    if g is None:
        return 0, np.nan, np.nan
    h = g[g.ts < t]
    lpk = np.log10(h.unit_price_key.clip(lower=1e-3).values)
    flag = np.zeros(len(h), bool)
    hist = []
    for i, x in enumerate(lpk):
        if len(hist) >= 3 and abs(x - np.median(hist)) > 1:
            flag[i] = True
        else:
            hist.append(x)
    c = h[~flag & h.universe.notna().values]
    n = len(c)
    if n == 0:
        return 0, np.nan, np.nan
    lp = np.log10(c.pe.values.astype(float))
    Sm = float(np.median(lp[-20:]))
    k = lp[np.abs(lp - np.median(lp)) <= TRIM]
    sd = k.std(ddof=1) if len(k) >= 2 else 0.03
    return n, Sm, max(sd, 0.03) * math.sqrt(1 + 1 / n)


def hard_book(key, t, lifted):
    b = book.get(key)
    if b is None:
        return b
    m = (b.t.values < t) & ((t - b.t.values) * 24 <= 3.0 + 1e-12) & ~(b.sup.values <= t)
    x = b[m]
    if lifted:
        x = x[~x.lineage_id.isin(lifted)]
    return x


# ------------------------------------------------------------------ engine run with records
cfg = {"record": True, "data_lag_min": LAG}
res = engine.run(data, cfg)
lag = LAG / 1440
buys, fair, ep = res["buys"], res["fair"], res["epochs"]
lots = buys.set_index("lot_id")
bykey = {k: g for k, g in buys.groupby("key")}


def lifted_before(key, t):
    g = bykey.get(key)
    return set() if g is None else set(g.lineage_id[g.t < t - 1e-12])


def inputs(key, t_dec, lifted_t):
    ti = t_dec - lag
    n, Sm, sg = hard_sales(key, ti)
    bk = hard_book(key, ti, lifted_before(key, lifted_t))
    nb = 0 if bk is None else len(bk)
    Q = float(np.quantile(np.log10(bk.pe.values), 0.2)) if nb >= 3 else np.nan
    fl = (0.6 * Sm + 0.4 * Q) if nb >= 3 else Sm
    return n, Sm, sg, nb, Q, 10 ** fl if n else np.nan, bk


def chan_min(bk, ch):
    if bk is None:
        return None
    x = bk[bk.channel == ch]
    return float(x.pe.min()) if len(x) else None


rng = np.random.default_rng(7)
rows = []
# 1) buy checks: 50 eligible, 20 ineligible (K rule)
fb = fair[fair.purpose == "buy_check"]
for r in pd.concat([fb[fb.eligible == 1].sample(50, random_state=11), fb[fb.eligible == 0].sample(20, random_state=12)]).itertuples():
    n, Sm, sg, nb, Q, f, bk = inputs(r.key, r.t, r.t)
    rows.append(dict(kind="buy_check", key=r.key, t=r.t, elig_e=r.eligible, elig_h=int(n >= 10), n_e=r.n_sales, n_h=n,
                     nb_e=r.n_book, nb_h=nb, S_e=r.S_log10, S_h=Sm, Q_e=r.Q_log10, Q_h=Q, fair_e=r.fair, fair_h=f,
                     sig_e=r.sigma_log10, sig_h=sg))
# 2) buys: 50 random
for r in buys.sample(50, random_state=13).itertuples():
    n, Sm, sg, nb, Q, f, bk = inputs(r.key, r.t, r.t)
    sm = chan_min(bk, r.ch)
    tgt = f * 10 ** (0.5 * sg)
    if sm is not None:
        tgt = min(tgt, sm - 1)
    planned = math.ceil(tgt - 1e-9)
    still = (n >= 10) and (r.price_each <= f * 10 ** (-sg)) and (0.97 * planned > r.price_each)
    rows.append(dict(kind="buy", key=r.key, t=r.t, n_e=r.n_sales, n_h=n, nb_e=r.n_book, nb_h=nb, fair_e=r.fair,
                     fair_h=f, sig_e=r.sigma, sig_h=sg, smin_e=r.scope_min, smin_h=sm, planned_e=r.planned_ask,
                     planned_h=planned, still_buy=still))
# 3) epochs: 30 listings, 30 reprices
e0, e1 = ep[ep.epoch == 0], ep[ep.epoch > 0]
for r in pd.concat([e0.sample(30, random_state=14), e1.sample(30, random_state=15)]).itertuples():
    lot = lots.loc[r.lot_id]
    n, Sm, sg, nb, Q, f, bk = inputs(r.key, r.start, r.start + 1e-9)
    sm = chan_min(bk, lot.ch)
    tgt = f * 10 ** (0.5 * sg)
    if sm is not None:
        tgt = min(tgt, sm - 1)
    ask = float(math.ceil(max(r.floor, tgt) - 1e-9))
    qa = 0.0 if bk is None else float(bk[(bk.channel == lot.ch) & (bk.pe <= ask + 1e-9)]["items"].sum())
    rows.append(dict(kind="epoch" if r.epoch == 0 else "reprice", key=r.key, t=r.start, n_h=n, nb_h=nb, fair_e=r.fair,
                     fair_h=f, sig_e=r.sigma, sig_h=sg, smin_e=r.scope_min, smin_h=sm, ask_e=r.ask, ask_h=ask,
                     qa_e=r.q_ahead, qa_h=qa))
# 4) end marks: 20 keys with leftovers (lag does not apply at T_END in the engine)
fe = fair[(fair.purpose == "end_mark") & fair.key.isin(set(buys.key))].sample(20, random_state=16)
for r in fe.itertuples():
    ti_save = lag
    n, Sm, sg = hard_sales(r.key, engine.T_END)
    bk = hard_book(r.key, engine.T_END, lifted_before(r.key, engine.T_END + 1))
    nb = 0 if bk is None else len(bk)
    Q = float(np.quantile(np.log10(bk.pe.values), 0.2)) if nb >= 3 else np.nan
    f = 10 ** ((0.6 * Sm + 0.4 * Q) if nb >= 3 else Sm)
    rows.append(dict(kind="end_mark", key=r.key, t=r.t, n_e=r.n_sales, n_h=n, nb_e=r.n_book, nb_h=nb, fair_e=r.fair,
                     fair_h=f, sig_e=r.sigma_log10, sig_h=sg))
D = pd.DataFrame(rows)


def neq(a, b, tol=1e-9):
    a, b = pd.to_numeric(a, errors="coerce"), pd.to_numeric(b, errors="coerce")
    both_nan = a.isna() & b.isna()
    return ~both_nan & ~((a - b).abs() <= tol * np.maximum(1, b.abs()))


D["d_fair"] = neq(D.fair_e, D.fair_h, 1e-9)
D["d_sig"] = neq(D.sig_e, D.sig_h, 1e-9)
D["d_n"] = neq(D.n_e, D.n_h) if "n_e" in D else False
D["d_nb"] = neq(D.nb_e, D.nb_h)
D["d_smin"] = neq(D.smin_e.astype(float), D.smin_h.astype(float)) if "smin_e" in D else False
D["d_ask"] = neq(D.get("ask_e"), D.get("ask_h"))
D["d_qa"] = neq(D.get("qa_e"), D.get("qa_h"))
D["d_planned"] = neq(D.get("planned_e"), D.get("planned_h"))
D["d_elig"] = neq(D.get("elig_e"), D.get("elig_h"))
D.to_csv(f"{OUT}/hard_sample_lag{LAG:g}.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
print(f"\nlag = {LAG:g} min; sample {len(D)} decisions: {D.kind.value_counts().to_dict()}")
cols = ["d_n", "d_nb", "d_fair", "d_sig", "d_smin", "d_planned", "d_ask", "d_qa", "d_elig"]
print(D.groupby("kind")[cols].sum().astype(int).to_string())
if "still_buy" in D:
    print("buys not made under the hard cutoff:", int((D.still_buy == False).sum()))  # noqa: E712
bad = D[D[cols].any(axis=1)]
print("decisions with any diff:", len(bad))
show = ["kind", "key", "t", "n_e", "n_h", "nb_e", "nb_h", "fair_e", "fair_h", "smin_e", "smin_h", "ask_e", "ask_h", "qa_e", "qa_h"]
print(bad[[c for c in show if c in bad]].to_string())

# ------------------------------------------------------------------ book membership diffs, classified
lid_by_key = {}
for k, kd in data["keys"].items():
    pass
evb = ev[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder].sort_values(["t", "listing_id"], kind="mergesort")
lid_arr = {k: g.listing_id.values for k, g in evb.groupby("key", sort=False)}
evi = ev.set_index("listing_id")
diag = []
for r in D.itertuples():
    kd = data["keys"][r.key]
    lt = r.t + (1e-9 if r.kind in ("epoch", "reprice") else 0) if r.kind != "end_mark" else engine.T_END + 1
    lifted = lifted_before(r.key, lt)
    ti = r.t - (lag if r.kind != "end_mark" else 0)
    mask = np.array([l in lifted for l in kd.lin_names])
    e = set(lid_arr[r.key][engine.book_at(kd, ti, mask, 3.0)])
    hb = hard_book(r.key, ti, lifted)
    h = set() if hb is None else set(hb.listing_id)
    for lid in e ^ h:
        x = evi.loc[lid]
        diag.append(dict(kind=r.kind, key=r.key, t=ti, listing_id=lid, side="engine_only" if lid in e else "hard_only",
                         age_h=(ti - x.t) * 24, vu_hard_min=(x.valid_until_hard - ti) * 1440,
                         sup_hard_min=(supm.get(x.scan_id, np.nan) - ti) * 1440, outcome=x.outcome))
G = pd.DataFrame(diag)
G.to_csv(f"{OUT}/book_diffs_lag{LAG:g}.csv", index=False)
print("\nbook membership diffs:", len(G))
if len(G):
    print(G.groupby(["side", "outcome"]).size().to_string())
    print(G.head(20).to_string())
print(f"done in {time.time() - t0:.0f} s")

"""Look-ahead audit: recompute decision inputs with a HARD time cutoff, independently of the engine's
precomputed arrays (valid_until, flags, prefix stats), straight from the read-only database.

For a random sample of 200 decisions of the default run (buy checks, buys, epoch starts) we recompute:
  sales side : n (clean sales with julianday(seen_at) < t), S (median of last 20 log10), sigma (trimmed,
               floored, sqrt(1+1/n)), with fat-finger flags recomputed on the history TRUNCATED at t.
  book side  : readings of usable scans with scanned_at < t, age <= 3 h, liftable, not placeholder, key,
               universe, minus lifted lineages (lots bought strictly before t) and minus readings that are
               superseded AS KNOWN AT t:  the seller (lower-case name) has a later usable scan with
               scanned_at < t, or a complete crawl of the room that started after the reading has FINISHED
               before t and the seller had no scan of any kind in between.
               -> nb, Q (20th pct), channel_min (channel of the lot / quote), q_ahead (items <= ask).
Then the diffs are classified. Run: .venv/bin/python research/backtest/audit_lookahead/hard_cutoff_check.py
"""
import bisect
import math
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/deepdive/item_identity")
import engine  # noqa: E402
import eligibility  # noqa: E402

rng = np.random.default_rng(20261010)
db = engine.connect()

# ------------------------------------------------------------------ raw tables (read-only)
scans = pd.read_sql("""SELECT s.id AS scan_id, julianday(s.scanned_at) AS t, lower(s.seller) AS who, s.channel, s.room,
                       (s.excluded IS NULL AND s.complete IS NOT 0) AS usable, s.crawl_id, c.channel_confirmed
                       FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id""", db)
lst = pd.read_sql("""SELECT id AS listing_id, scan_id, quantity, bundle_size, price, sold, name_checked, price_checked,
                     item_id, item_id_checked FROM listings WHERE sold = 0""", db)
crawls = pd.read_sql("""SELECT id, channel, room, julianday(started_at) AS t0, julianday(finished_at) AS t1 FROM crawls
                        WHERE finished_all = 1 AND channel_confirmed IS NOT 0""", db)
sales_db = pd.read_sql("SELECT id, julianday(seen_at) AS t_seen_db, unit_price, bundle_size FROM sales", db)

data = engine.load_data()
prep_s, ev = data["sales"], data["ev"]
# intrinsic per-row attributes only (key, universe, lineage) are taken from the prepared frames
key_of = ev.set_index("listing_id")[["key", "universe", "lineage_id"]]
sk = prep_s.set_index("id")[["key", "universe", "unit_price_key"]]

# ---- book readings, rebuilt from the db
R = lst.merge(scans, on="scan_id")
R = R[R.usable == 1].copy()
R["pe"] = R.price / R.bundle_size.replace(0, 1)
R["liftable"] = ((R.name_checked == 1) & (R.price_checked == 1) & R.item_id.notna() & (R.item_id_checked == 1)
                 & (R.quantity >= R.bundle_size) & (R.price <= 2_147_483_647) & (R.channel_confirmed != 0)
                 & (R.price < engine.PLACEHOLDER))
R = R.join(key_of, on="listing_id", how="left")
R = R[R.liftable & R.universe.notna()].copy()
print("book readings rebuilt from db:", len(R), " engine book rows:", sum(len(k.bt) for k in data["keys"].values()))

# hard supersede time per reading
sc_all = scans.sort_values("t")
by_who_usable = {w: g.t.values for w, g in sc_all[sc_all.usable == 1].groupby("who")}
by_who_any = {w: g.t.values for w, g in sc_all.groupby("who")}
cr = {k: (g.sort_values("t0").t0.values, g.sort_values("t0").t1.values) for k, g in crawls.groupby(["channel", "room"])}


def sup_time(t, who, ch, room):
    nxt = np.inf
    a = by_who_usable.get(who)
    if a is not None:
        i = bisect.bisect_right(a, t)
        if i < len(a):
            nxt = a[i]
    c = cr.get((ch, room))
    if c is not None:
        j = bisect.bisect_right(c[0], t)
        if j < len(c[0]):
            fin = c[1][j]
            b = by_who_any.get(who)
            k = bisect.bisect_right(b, t)
            seen_between = k < len(b) and b[k] <= fin
            if not seen_between:
                nxt = min(nxt, fin)
    return nxt


rs = R[["scan_id", "t", "who", "channel", "room"]].drop_duplicates("scan_id")
st = {sid: sup_time(t, w, c, r) for sid, t, w, c, r in zip(rs.scan_id, rs.t, rs.who, rs.channel, rs.room)}
R["sup"] = R.scan_id.map(st)
book_by_key = {k: g.sort_values("t") for k, g in R.groupby("key")}

# ---- sales, rebuilt: seen_at from db, key from prepared frame; drop the double count
S = sales_db.join(sk, on="id", how="left")
S = S[~S.id.isin(engine.DROP_SALES) & S.key.notna()].copy()
S["price_each"] = S.unit_price / S.bundle_size
sales_by_key = {k: g.sort_values("t_seen_db", kind="mergesort") for k, g in S.groupby("key")}


def hard_sales(key, t):
    g = sales_by_key.get(key)
    if g is None:
        return 0, np.nan, np.nan
    h = g[g.t_seen_db < t]
    if len(h) == 0:
        return 0, np.nan, np.nan
    # fat-finger flags recomputed on the history truncated at t (running median of earlier sales, >= 3)
    lpk = np.log10(h.unit_price_key.clip(lower=1e-3).values)
    flag = np.zeros(len(h), bool)
    hist = []
    for i, x in enumerate(lpk):
        if len(hist) >= 3 and abs(x - np.median(hist)) > 1:
            flag[i] = True
        else:
            hist.append(x)
    c = h[(~flag) & h.universe.notna().values]
    n = len(c)
    if n == 0:
        return 0, np.nan, np.nan
    lp = np.log10(c.price_each.values.astype(float))
    Sm = float(np.median(lp[-20:]))
    med = np.median(lp)
    k = lp[np.abs(lp - med) <= engine.TRIM]
    sd = k.std(ddof=1) if len(k) >= 2 else 0.03
    return n, Sm, max(sd, 0.03) * math.sqrt(1 + 1 / n)


def hard_book(key, t, lifted_lins):
    b = book_by_key.get(key)
    if b is None:
        return b
    m = (b.t.values < t) & (b.t.values >= t - 3 / 24) & ~(b.sup.values < t)
    x = b[m]
    if lifted_lins:
        x = x[~x.lineage_id.isin(lifted_lins)]
    return x


# ------------------------------------------------------------------ default run with records
res = engine.run(data, {"record": True})
buys, fair, ep = res["buys"], res["fair"], res["epochs"]
lot_ch = buys.set_index("lot_id").ch.to_dict()


def lifted_before(key, t):
    b = buys[(buys.key == key) & (buys.t < t - 1e-12)]
    return set(b.lineage_id)


rows = []
# 70 buy checks (fair record purpose buy_check), 60 buys, 70 epoch starts
bc = fair[fair.purpose == "buy_check"].sample(70, random_state=1)
for r in bc.itertuples():
    n, Sm, sg = hard_sales(r.key, r.t)
    bk = hard_book(r.key, r.t, lifted_before(r.key, r.t))
    nb = len(bk)
    Q = float(np.quantile(np.log10(bk.pe.values), 0.2)) if nb >= 3 else np.nan
    fl = 0.6 * Sm + 0.4 * Q if nb >= 3 else Sm
    rows.append(dict(kind="buy_check", key=r.key, t=r.t, n_e=r.n_sales, n_h=n, nb_e=r.n_book, nb_h=nb,
                     S_e=r.S_log10, S_h=Sm, Q_e=r.Q_log10, Q_h=Q, fair_e=r.fair, fair_h=10 ** fl,
                     sig_e=r.sigma_log10, sig_h=sg))
bs = buys.sample(60, random_state=2)
for r in bs.itertuples():
    n, Sm, sg = hard_sales(r.key, r.t)
    bk = hard_book(r.key, r.t, lifted_before(r.key, r.t))
    nb = len(bk)
    Q = float(np.quantile(np.log10(bk.pe.values), 0.2)) if nb >= 3 else np.nan
    fl = 0.6 * Sm + 0.4 * Q if nb >= 3 else Sm
    chb = bk[bk.channel == r.ch]
    smin = float(chb.pe.min()) if len(chb) else None
    f = 10 ** fl
    thr = f * 10 ** (-1.0 * sg)
    tgt = f * 10 ** (0.5 * sg)
    if smin is not None:
        tgt = min(tgt, smin - 1)
    planned = math.ceil(tgt - 1e-9)
    still_buy = (r.price_each <= thr) and (0.97 * planned > r.price_each) and n >= 10
    rows.append(dict(kind="buy", key=r.key, t=r.t, n_e=r.n_sales, n_h=n, nb_e=r.n_book, nb_h=nb, fair_e=r.fair,
                     fair_h=f, sig_e=r.sigma, sig_h=sg, smin_e=r.scope_min, smin_h=smin,
                     planned_e=r.planned_ask, planned_h=planned, still_buy=still_buy))
es = ep.sample(70, random_state=3)
for r in es.itertuples():
    ch = lot_ch[r.lot_id]
    n, Sm, sg = hard_sales(r.key, r.start)
    bk = hard_book(r.key, r.start, lifted_before(r.key, r.start + 1e-9))
    nb = len(bk)
    Q = float(np.quantile(np.log10(bk.pe.values), 0.2)) if nb >= 3 else np.nan
    fl = 0.6 * Sm + 0.4 * Q if nb >= 3 else Sm
    chb = bk[bk.channel == ch]
    smin = float(chb.pe.min()) if len(chb) else None
    qa = float(chb.quantity[chb.pe <= r.ask + 1e-9].sum())
    rows.append(dict(kind="epoch", key=r.key, t=r.start, n_h=n, nb_h=nb, fair_e=r.fair, fair_h=10 ** fl,
                     sig_e=r.sigma, sig_h=sg, smin_e=r.scope_min, smin_h=smin, qa_e=r.q_ahead, qa_h=qa))
D = pd.DataFrame(rows)


def rel(a, b):
    return np.abs(np.asarray(a, float) - np.asarray(b, float)) / np.maximum(1e-9, np.abs(np.asarray(b, float)))


D["fair_relerr"] = rel(D.fair_e, D.fair_h)
D["sig_abserr"] = (D.sig_e - D.sig_h).abs()
D["smin_diff"] = [(a is None or (isinstance(a, float) and np.isnan(a))) != (b is None or (isinstance(b, float) and np.isnan(b)))
                  or (a is not None and b is not None and not (isinstance(a, float) and np.isnan(a)) and abs(a - b) > 1e-6)
                  for a, b in zip(D.get("smin_e"), D.get("smin_h"))]
D.to_csv("/Users/sallyliu/MapleMarket/research/backtest/audit_lookahead/hard_cutoff_sample.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 30)
print(f"\nsample: {len(D)} decisions ({D.kind.value_counts().to_dict()})")
for k, g in D.groupby("kind"):
    print(f"\n== {k}: n={len(g)}")
    if "n_e" in g and g.n_e.notna().any():
        print("  n_sales mismatches:", int((g.n_e != g.n_h).sum()))
        print("  n_book mismatches :", int((g.nb_e != g.nb_h).sum()), " engine<hard (engine dropped more):",
              int((g.nb_e < g.nb_h).sum()), " engine>hard:", int((g.nb_e > g.nb_h).sum()))
    print("  fair rel err max:", float(g.fair_relerr.max()), " >1e-9:", int((g.fair_relerr > 1e-9).sum()))
    print("  sigma abs err max:", float(g.sig_abserr.max()), " >1e-9:", int((g.sig_abserr > 1e-9).sum()))
    if k != "buy_check":
        print("  channel_min mismatches:", int(g.smin_diff.sum()))
    if k == "epoch":
        print("  q_ahead mismatches:", int(((g.qa_e - g.qa_h).abs() > 1e-6).sum()),
              " engine<hard:", int((g.qa_e < g.qa_h - 1e-6).sum()))
    if k == "buy":
        print("  buys that would NOT be made under the hard cutoff:", int((g.still_buy == False).sum()))
bad = D[(D.fair_relerr > 1e-9) | (D.sig_abserr > 1e-9) | D.smin_diff | ((D.get("qa_e") - D.get("qa_h")).abs() > 1e-6)]
print("\nmismatching decisions:", len(bad))
print(bad.drop(columns=[c for c in ("S_e", "S_h") if c in bad]).head(40).to_string())


# ------------------------------------------------------------------ diagnosis of book differences
ev_b = ev[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder].sort_values(["t", "listing_id"], kind="mergesort")
lid_by_key = {k: g.listing_id.values for k, g in ev_b.groupby("key", sort=False)}
evi = ev.set_index("listing_id")


def engine_book_lids(key, t, lifted_lins):
    kd = data["keys"][key]
    lm = np.array([l in lifted_lins for l in kd.lin_names])
    idx = engine.book_at(kd, t, lm, 3.0)
    return set(lid_by_key[key][idx])


diag = []
for r in D.itertuples():
    lifted = lifted_before(r.key, r.t + (1e-9 if r.kind == "epoch" else 0))
    e = engine_book_lids(r.key, r.t, lifted)
    h = set(hard_book(r.key, r.t, lifted).listing_id)
    for lid in e ^ h:
        x = evi.loc[lid]
        rr = R.set_index("listing_id").loc[lid] if lid in set(R.listing_id) else None
        diag.append(dict(kind=r.kind, key=r.key, t=r.t, listing_id=lid, side="engine_only" if lid in e else "hard_only",
                         read_t=x.t, outcome=x.outcome, next_t=x.next_t, valid_until=x.valid_until,
                         hard_sup=(rr.sup if rr is not None else np.nan),
                         vu_minus_t_min=(x.valid_until - r.t) * 1440, sup_minus_t_min=((rr.sup if rr is not None else np.nan) - r.t) * 1440,
                         age_h=(r.t - x.t) * 24))
G = pd.DataFrame(diag)
G.to_csv("/Users/sallyliu/MapleMarket/research/backtest/audit_lookahead/book_diffs.csv", index=False)
print("\nbook membership differences (readings):", len(G))
print(G.groupby(["side", "outcome"]).size())
print(G.groupby("side")[["vu_minus_t_min", "sup_minus_t_min", "age_h"]].describe().T.to_string())
print(G.head(30).to_string())

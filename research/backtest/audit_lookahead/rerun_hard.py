"""Look-ahead audit, impact runs: re-run the default backtest with the engine's book/sales inputs replaced by
hard-cutoff versions, and compare totals (the engine itself is not modified; arrays are swapped in memory).

  base          the engine as built
  vu_finish     shop_gone / shop_not_opened readings expire at the FINISH of the complete crawl that did not find
                them (the earliest moment that is known), not at its start
  vu_hard       valid_until rebuilt independently: the seller's next usable scan (by name) or the finish of the
                next complete crawl of the room when the seller was not seen in between (both only once known)
  lag2 / lag5   every book reading and every sale enters the decision inputs 2 / 5 minutes after its scan
                (upload latency between the two PCs, as the sales lens measured it); the lifted quote itself is
                read live
  excl_auto     the 2 test-window scans that were auto-excluded because of the scan AFTER them: what they did
"""
import bisect
import copy
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine  # noqa: E402

data = engine.load_data()
ev = data["ev"]
db = engine.connect()
crawls = pd.read_sql("""SELECT channel, room, julianday(started_at) AS t0, julianday(finished_at) AS t1 FROM crawls
                        WHERE finished_all = 1 AND channel_confirmed IS NOT 0""", db)
scans = pd.read_sql("""SELECT id AS scan_id, julianday(scanned_at) AS t, lower(seller) AS who, channel, room,
                       (excluded IS NULL AND complete IS NOT 0) AS usable FROM scans""", db)
cr_all = {k: (g.t0.values, g.t1.values) for k, g in crawls.groupby(["channel", "room"])}
fin = {(c, r, round(t0, 9)): t1 for c, r, t0, t1 in zip(crawls.channel, crawls.room, crawls.t0, crawls.t1)}

bu = ev[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder].sort_values(["t", "listing_id"], kind="mergesort")
lid_by_key = {k: g.listing_id.values for k, g in bu.groupby("key", sort=False)}

# vu_finish: map each shop_gone / shop_not_opened valid_until (a crawl start) to that crawl's finish
gone = ev.outcome.isin(["shop_gone", "shop_not_opened"]) & ev.valid_until.notna()
vf = ev.valid_until.copy()
miss = 0
for i in np.nonzero(gone.values)[0]:
    c = cr_all.get((ev.channel.iat[i], ev.room.iat[i]))
    j = None if c is None else int(np.argmin(np.abs(c[0] - ev.valid_until.iat[i])))
    if j is not None and abs(c[0][j] - ev.valid_until.iat[i]) < 1e-6:
        vf.iat[i] = c[1][j]
    else:
        miss += 1
print("shop_gone/not_opened readings:", int(gone.sum()), "crawl not matched:", miss,
      " median delay start->finish (min):", float(((vf - ev.valid_until)[gone] * 1440).median()))
vu_finish = dict(zip(ev.listing_id, vf))

# vu_hard (independent): next usable scan of the same seller name, or the finish of the next complete room crawl
# when the seller had no scan at all between the reading and that finish
sc_all = scans.sort_values("t")
by_who_u = {w: g.t.values for w, g in sc_all[sc_all.usable == 1].groupby("who")}
by_who_a = {w: g.t.values for w, g in sc_all.groupby("who")}
cr = {k: (g.sort_values("t0").t0.values, g.sort_values("t0").t1.values) for k, g in crawls.groupby(["channel", "room"])}
sc_i = scans.set_index("scan_id")


def sup_time(t, who, ch, room):
    nxt = np.inf
    a = by_who_u.get(who)
    if a is not None:
        i = bisect.bisect_right(a, t)
        if i < len(a):
            nxt = a[i]
    c = cr.get((ch, room))
    if c is not None:
        j = bisect.bisect_right(c[0], t)
        if j < len(c[0]):
            f = c[1][j]
            b = by_who_a.get(who)
            k = bisect.bisect_right(b, t)
            if not (k < len(b) and b[k] <= f):
                nxt = min(nxt, f)
    return nxt


ss = ev[["scan_id"]].drop_duplicates().join(sc_i, on="scan_id")
st = {s: sup_time(t, w, c, r) for s, t, w, c, r in zip(ss.scan_id, ss.t, ss.who, ss.channel, ss.room)}
vu_hard = dict(zip(ev.listing_id, ev.scan_id.map(st)))


def with_vu(d, m):
    d2 = dict(d)
    d2["keys"] = {}
    for k, kd in d["keys"].items():
        kd2 = copy.copy(kd)
        v = np.array([m[l] for l in lid_by_key[k]], dtype=float)
        kd2.bvu = np.where(np.isnan(v), np.inf, v)
        d2["keys"][k] = kd2
    return d2


def with_lag(d, lag_min):
    lag = lag_min / 1440
    d2 = dict(d)
    d2["keys"] = {}
    for k, kd in d["keys"].items():
        kd2 = copy.copy(kd)
        kd2.ts = kd.ts + lag
        kd2.ts_all = kd.ts_all + lag
        kd2.bt = kd.bt + lag
        kd2.bvu = kd.bvu + lag
        d2["keys"][k] = kd2
    return d2


def summary(name, res):
    out = []
    for r in engine.totals(res):
        out.append(dict(run=name, universe=r["universe"], buys=r["buys"], items_traded=r["items_traded"],
                        units_sold=r["units_sold"], realized=round(r["realized"]), net=round(r["net"]),
                        leftover_cost=round(r["leftover_cost"]), tape_sales_filled=r["tape_sales_filled"]))
    return out


rows = []
base = engine.run(data)
rows += summary("base", base)
r_fin = engine.run(with_vu(data, vu_finish))
rows += summary("vu_finish", r_fin)
r_hard = engine.run(with_vu(data, vu_hard))
rows += summary("vu_hard", r_hard)
for lag in (2, 5) if "--quick" not in sys.argv else ():
    rows += summary(f"lag{lag}", engine.run(with_lag(data, lag)))
if "--quick" not in sys.argv: rows += summary("vu_finish+lag2", engine.run(with_lag(with_vu(data, vu_finish), 2)))
T = pd.DataFrame(rows)
b = T[T.run == "base"].set_index("universe")
T["d_realized"] = [r.realized - b.loc[r.universe, "realized"] for r in T.itertuples()]
T["d_net"] = [r.net - b.loc[r.universe, "net"] for r in T.itertuples()]
pd.set_option("display.width", 250)
print(T.to_string(index=False))
T.to_csv("/Users/sallyliu/MapleMarket/research/backtest/audit_lookahead/rerun_totals%s.csv" % ("_quick" if "--quick" in sys.argv else ""), index=False)

# which buys differ between base and vu_finish
kb = set(zip(base["buys"].key, base["buys"].lineage_id))
kf = set(zip(r_fin["buys"].key, r_fin["buys"].lineage_id))
print("\nbuys only in base:", len(kb - kf), " only in vu_finish:", len(kf - kb))
bb = base["buys"].set_index(["key", "lineage_id"])
for k in sorted(kb - kf)[:15]:
    x = bb.loc[k]
    print("  base-only buy", k[0], "pe", x.price_each, "planned", x.planned_ask, "scope_min", x.scope_min, "lot_pnl",
          round(x.lot_pnl))
# per-buy planned ask / scope_min changes for common buys
fb = r_fin["buys"].set_index(["key", "lineage_id"])
com = sorted(kb & kf)
ch = [(k, bb.loc[k].scope_min, fb.loc[k].scope_min, bb.loc[k].planned_ask, fb.loc[k].planned_ask) for k in com
      if not (pd.isna(bb.loc[k].scope_min) and pd.isna(fb.loc[k].scope_min)) and bb.loc[k].scope_min != fb.loc[k].scope_min]
print("common buys whose channel_min changed:", len(ch))
for c in ch[:10]:
    print("  ", c)

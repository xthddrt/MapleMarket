"""Reproduces the QUOTES / ORDER BOOK lens numbers from the quote events (run quote_book.py first).
Writes summary CSVs next to this file. Read-only on the research snapshot. Needs quote_book.py as it was before
2026-11-24 (git 0d7a899^): quotes, book_at, MESO_CAP and many of the columns used here are gone from it since.

    /Users/sallyliu/MapleMarket/.venv/bin/python analyze_quotes.py
"""
import os
import warnings

import numpy as np
import pandas as pd

import quote_book as qb

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
KNOWN = ["still_listed", "partial", "sold", "relisted_then_sold", "relisted_same_price",
         "repriced_down", "repriced_up", "withdrawn", "shop_gone"]
SOLD = ["partial", "sold", "relisted_then_sold"]


def sales_frame(db):
    s = pd.read_sql("SELECT id AS sale_id, kind, quantity, quantity_assumed, unit_price, bundle_size, item_id, "
                    "item_id_verified, name_verified, item_name, julianday(seen_at) AS t_seen, "
                    "julianday(sold_after) AS t_after, channel, room, lower(seller) AS who, stats, category FROM sales", db)
    s["item_key"] = [qb.item_key(i, c, n, nm) for i, c, n, nm in
                     zip(s.item_id, s.item_id_verified, s.name_verified, s.item_name)]
    s["pe"] = s.unit_price / s.bundle_size
    s["equip_with_stats"] = ((s.category == "Equip") & s.stats.notna()).astype(int)
    return s


def prior_median(ev, s):
    """Median price each of the item's sales SEEN before each observation (no look-ahead)."""
    s = s.sort_values("t_seen")
    H = {k: (g.t_seen.values, g.pe.values) for k, g in s.groupby("item_key")}
    med = np.full(len(ev), np.nan)
    n = np.zeros(len(ev), int)
    tv = ev.t.values
    for k, idx in ev.groupby("item_key").indices.items():
        if k not in H:
            continue
        ts, ps = H[k]
        cut = np.searchsorted(ts, tv[idx], side="left")
        for j, c in zip(idx, cut):
            n[j] = c
            if c:
                med[j] = np.median(ps[:c])
    return med, n


def book_rank(e, max_age_h=3.0):
    """Rank of each observation's price among OTHER shops' quotes of the item in the book as known
    at its time (valid, <= max_age_h old). 0 = cheaper than all of them."""
    rank = pd.Series(np.nan, index=e.index)
    depth = pd.Series(0, index=e.index)
    for _, g in e.groupby("item_key"):
        if len(g) < 5:
            continue
        t, vu, p, w = g.t.values, g.valid_until.values, g.price_each.values, g.who.values
        for j, ix in enumerate(g.index):
            m = (t <= t[j]) & ~(vu <= t[j]) & ((t[j] - t) * 24 <= max_age_h) & (w != w[j])
            depth[ix] = m.sum()
            if m.sum() >= 3:
                rank[ix] = (p[m] < p[j]).mean()
    return rank, depth


def main():
    db = qb.connect()
    ev = qb.read_events()
    s = sales_frame(db)
    print(f"quote observations {len(ev):,}; quotes {ev.quote_id.nunique():,}; lineages {ev.lineage_id.nunique():,}; "
          f"items {ev.item_key.nunique()}")
    print("liftable share", ev.liftable.mean().round(4), "| reasons:", ev.not_liftable_why.value_counts().to_dict())
    print("equipment-with-stats share of observations", ev.equip_with_stats.mean().round(3))
    print("outcome counts:", ev.outcome.value_counts().to_dict())

    # 1. outcome by price relative to the prior sales median (non-equip, >= 5 prior sales)
    ev["med_prior"], ev["n_prior"] = prior_median(ev, s[s.equip_with_stats == 0])
    k = ev[ev.outcome.isin(KNOWN) & (ev.n_prior >= 5) & (ev.equip_with_stats == 0)].copy()
    k["ratio_bucket"] = pd.cut(k.price_each / k.med_prior, [0, .5, .8, .95, 1.05, 1.25, 2, 5, np.inf])
    tab = pd.crosstab(k.ratio_bucket, k.outcome, normalize="index")[KNOWN] * 100
    tab["n"] = k.ratio_bucket.value_counts()
    tab["sold_by_next_look_%"] = tab[SOLD].sum(1)
    tab.round(1).to_csv(os.path.join(HERE, "outcome_by_price_ratio.csv"))
    print("\noutcome at next look (%) by price / prior sales median:\n", tab.round(1).to_string())

    # 2. outcome by rank in the book (3 h fresh, other shops)
    e = ev[(ev.liftable == 1) & (ev.equip_with_stats == 0) & (ev.price_bundle <= qb.MESO_CAP)].copy()
    e["book_rank"], e["book_depth"] = book_rank(e)
    k = e[e.outcome.isin(KNOWN)].dropna(subset=["book_rank"]).copy()
    k["rank_bucket"] = pd.cut(k.book_rank, [-.01, 0, .1, .25, .5, .75, 1.0],
                              labels=["cheapest", "<10%", "10-25%", "25-50%", "50-75%", "75-100%"])
    k["sold"] = k.outcome.isin(SOLD)
    k["gone_no_sale"] = k.outcome.isin(["withdrawn", "shop_gone"])
    k["repriced_up"] = k.outcome == "repriced_up"
    rk = k.groupby("rank_bucket").agg(n=("sold", "size"), sold_by_next_look=("sold", "mean"),
                                      gone_no_sale=("gone_no_sale", "mean"), repriced_up=("repriced_up", "mean"),
                                      median_gap_h=("gap_h", "median"))
    seen_again = k[k.outcome != "shop_gone"]
    rk["sold_given_shop_seen_again"] = seen_again.groupby("rank_bucket").sold.mean()
    rk.round(3).to_csv(os.path.join(HERE, "outcome_by_book_rank.csv"))
    print("\nby rank in the 3h book:\n", rk.round(3).to_string())
    t = e[e.in_test == 1]
    print("book depth (other shops' quotes, <=3h) at a test-window observation:",
          t.book_depth.describe(percentiles=[.1, .5, .9]).round(0).to_dict())

    # 3. counts per item, total and test window
    tt = ev[ev.in_test == 1]
    per = ev.groupby("item_key").agg(item_name=("item_name", "first"), obs_all=("t", "size"),
                                     quotes_all=("quote_id", "nunique")).join(
        tt.groupby("item_key").agg(obs_test=("t", "size"), quotes_test=("quote_id", "nunique"),
                                   sellers_test=("who", "nunique"), liftable_obs_test=("liftable", "sum"))).fillna(0)
    per.sort_values("quotes_test", ascending=False).to_csv(os.path.join(HERE, "per_item_quote_counts.csv"))
    print("\nper item quotes in test window: ", per.quotes_test.describe(percentiles=[.25, .5, .75, .9]).round(0).to_dict())

    # 4. quote lifetimes
    q = qb.quotes(ev)
    print("quotes seen once:", (q.n_obs == 1).mean().round(3), "| seen span h (seen >1):",
          q[q.n_obs > 1].seen_h.describe(percentiles=[.25, .5, .75, .9]).round(2).to_dict())
    print("terminal outcomes %:", (q.terminal.value_counts(normalize=True) * 100).round(1).to_dict())

    # 5. the book a backtest would read for "current lowest offer"
    x = ev[(ev.liftable == 1) & (ev.equip_with_stats == 0) & (ev.price_bundle <= qb.MESO_CAP)]
    for max_age in (None, 6, 3):
        ages, low = [], []
        for tq in np.linspace(qb.TEST_START + 1 / 24, qb.T_END, 24):
            b = qb.book_at(x, tq, max_age_h=max_age)
            ages.append(b.age_h.values)
            low.append(b.loc[b.groupby("item_key").price_each.idxmin()].age_h.values)
        print(f"book max_age={max_age}: quote age p50/p90 {np.percentile(np.concatenate(ages), [50, 90]).round(2)}, "
              f"lowest-offer age p50/p90 {np.percentile(np.concatenate(low), [50, 90]).round(2)}")

    # 6. sales <-> quotes
    sl = qb.link_sales(db, ev)
    sl.to_csv(os.path.join(HERE, "sales_linked.csv.gz"), index=False)
    g = sl.assign(linked=sl.quote_id.notna(), in_test=sl.t_seen >= qb.TEST_START).groupby("kind")
    print("\nsales linked to an observed quote:", g.linked.mean().round(3).to_dict(), "| in test:", g.in_test.sum().to_dict())

    # 7. does the book predict the next sale price better than past sales? (info strictly before sold_after)
    sn = s[s.equip_with_stats == 0].sort_values("t_seen")
    H = {k: (g.t_seen.values, np.log(g.pe.values)) for k, g in sn.groupby("item_key")}
    E = {k: g for k, g in x.groupby("item_key")}
    rows = []
    for r in sn[sn.t_after.notna() & (sn.t_seen >= qb.TEST_START)].itertuples():
        hs, b = H.get(r.item_key), E.get(r.item_key)
        if hs is None or b is None:
            continue
        c = np.searchsorted(hs[0], r.t_after, side="left")
        b = b[(b.t < r.t_after) & ~(b.valid_until <= r.t_after) & ((r.t_after - b.t) * 24 <= 3)]
        if c < 3 or len(b) < 3:
            continue
        lp = np.log(b.price_each.values)
        rows.append(dict(sale_id=r.sale_id, kind=r.kind, item_key=r.item_key, y=np.log(r.pe),
                         sales_median_all=np.median(hs[1][:c]), sales_median_last20=np.median(hs[1][max(0, c - 20):c]),
                         ask_min=lp.min(), ask_p10=np.quantile(lp, .1), ask_p25=np.quantile(lp, .25), ask_median=np.median(lp),
                         book_n=len(b), prior_sales_n=c))
    P = pd.DataFrame(rows)
    P["blend_last20_askp25"] = (P.sales_median_last20 + P.ask_p25) / 2
    P.to_csv(os.path.join(HERE, "fair_price_predictor_test.csv"), index=False)
    cols = ["sales_median_all", "sales_median_last20", "ask_min", "ask_p10", "ask_p25", "ask_median", "blend_last20_askp25"]
    for kind in ("ALL", "sold_on_first_sight"):
        d = P if kind == "ALL" else P[P.kind == kind]
        print(f"\npredicting log sale price each ({kind}, n={len(d)}): median |error| / median bias")
        for c in cols:
            print(f"   {c:22s} {np.median(np.abs(d[c] - d.y)):.3f} / {np.median(d[c] - d.y):+.3f}")

    # 8. search friction: a strictly cheaper quote of the item provably on sale (seen unsold before the
    # sale's window opened, still unsold at a look after it closed; 10 min tolerance) somewhere else
    iv = x[x.outcome.isin(["still_listed", "partial"])]
    I = {k: g for k, g in iv.groupby("item_key")}
    tol = 10 / 1440
    st = s[s.kind.isin(["sold", "partial"]) & (s.t_seen >= qb.TEST_START) & (s.equip_with_stats == 0)].copy()
    res = []
    for r in st.itertuples():
        g = I.get(r.item_key)
        if g is None:
            res.append((0, 0, 0))
            continue
        cv = g[(g.t <= r.t_after + tol) & (g.next_t >= r.t_seen - tol) & (g.who != r.who) & (g.price_each < r.pe)]
        res.append((len(cv), int((cv.channel == r.channel).sum()),
                    int(((cv.channel == r.channel) & (cv.room == r.room)).sum())))
    st[["cheaper_anywhere", "cheaper_same_channel", "cheaper_same_room"]] = res
    st[["sale_id", "kind", "item_key", "item_name", "pe", "channel", "room", "cheaper_anywhere",
        "cheaper_same_channel", "cheaper_same_room"]].to_csv(os.path.join(HERE, "search_friction_by_sale.csv"), index=False)
    print(f"\nTEST sold/partial sales (n={len(st)}) while a cheaper quote was provably on sale: "
          f"anywhere {(st.cheaper_anywhere > 0).mean():.3f}, same channel {(st.cheaper_same_channel > 0).mean():.3f}, "
          f"same room {(st.cheaper_same_room > 0).mean():.3f}")

    # 9. units: rechargeable stars (one set per row, shown as N for X or 1 for X)
    rech = ev.item_id.between(2070000, 2079999) | ev.item_id.between(2330000, 2339999)
    print("rechargeable quote observations:", int(rech.sum()), "items:", ev[rech].item_key.nunique())


if __name__ == "__main__":
    main()

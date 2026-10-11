"""Per-sale capture of REAL listings, by how many cheaper live offers sat below them (code review 1.1).

Owner's question (2026-10-10): "if you see sells at or above your price, you would have sold" -- does the data agree?
For every REAL listing interval with a known outcome (a quote reading seen unsold, then the same shop session seen
again: sold / partial / still listed), count
  n_ge, u_ge   the item's other sales (sold or partial, any channel, sold_after known) whose window midpoint falls
               inside the interval at a price per item >= the reading's, and their units (the listing's own sale is
               not counted: same prev_listing_id or the same lineage);
  k_cheaper    the other live offers of the item priced strictly below the reading at its scan instant: the rows of
               the engine's as-of book (liftable, no placeholders, valid_until_hard, at most book_age_h old, scan
               time < t; the reading's own lineage out) = engine.K_DEF, the same count the engine's fill="A_rank"
               makes for our ask at each listing / reprice epoch;
and whether the listing itself sold.

The capture table: on single-unit listings with n_ge >= 1, P(sold) = 1 - (1 - p)^n_ge, p fitted by maximum likelihood
per k bin (engine.K_BINS: 0, 1-2, 3-4, 5-9, 10-19, 20+). Only intervals that END strictly before the cutoff are used,
and only sales seen before it, so a table with cutoff <= a run's buy_start uses nothing the run could not have known.
Two rules keep n_ge from being undercounted (which inflates p; verifier follow-up to review 1.1):
  coverage  an interval is used only when every clock hour it touches is a FULL-COVERAGE hour: at least
            FULL_SCANS_H (1,000) shop scans, about 60% of a full crawl hour (~1,700). The snapshot's pilot period
            (11-58 rooms in 6 h) and crawler pauses are left out: fewer rooms scanned means fewer of the market's
            sales seen. Known at the end of each hour, so causal.
  censoring an interval must end at least lag_h before the cutoff: the 90th percentile of the half sale window
            (seen_at - midpoint) of the qualifying sales seen before the cutoff in full-coverage hours (about 1.4 h
            on 2026-10-10), so that its qualifying sales are (almost all) seen by the cutoff.
A table whose data cannot fit every bin is written with valid = false and the reason; engine.run refuses it. A bin
fitted on fewer than MIN_BIN intervals is listed in thin_bins, and engine.run refuses the table when the run's epochs
reach such a bin (strict mode).
The JSON records the cutoff, the snapshot's mm_paths.fingerprint() and the k definition; engine.run refuses a table
whose cutoff is after buy_start or whose k was counted on another book. An out-of-sample check (intervals after the
cutoff) compares the sold units the engine's rule predicts (min(units, share x qualifying sale units)) with the
units that really sold, for the old constant share 0.35 and for the table.

    python research/optimize/fill_check.py [--cutoff JD | --cutoff-h-before-end H (default 12)] [--since-h H]
                                           [--book hard|quote_book] [--out PATH] [--no-pickle]
                                           [--no-coverage] [--min-scans-h N] [--lag-h H]   (the rules above)

Read-only on the snapshot (via engine.load_prepared: the stamped prepared.pkl of the same snapshot). Writes the
table (default mm_paths.work_dir(this folder)/fill_table_T-<H>h.json[.<MM_TAG>]) and fill_check_intervals.pkl[.TAG]
(stamped; no seller names).
"""
import bisect
import json
import math
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(RESEARCH, "backtest"))
import engine     # noqa: E402
import mm_paths   # noqa: E402  (engine puts research/ on sys.path)

T_END = engine.T_END
OUT_DIR = mm_paths.work_dir(HERE, "optimize")
TAG = ("." + mm_paths.TAG) if mm_paths.TAG else ""
SHARE_OLD = 0.35          # the constant per-interval share the Scalp config used (review 1.1)
MIN_BIN = 100             # a k bin fitted on fewer intervals is listed in thin_bins; engine.run refuses the table when
                          # its epochs reach such a bin
FULL_SCANS_H = 1000       # a full-coverage clock hour has at least this many (non-excluded) shop scans
LAG_Q = 0.90              # censoring lag: this quantile of the qualifying sales' half window (seen_at - midpoint)
FIT_VERSION = 2           # 2: coverage + censoring rules, valid / reason / min_bin recorded (engine strict mode needs 2)


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def _books(prep, valid_until="hard"):
    """Per key: the engine's book arrays (bt, bvu, bpe, blin), sorted by (t, listing_id) as build_keys sorts them."""
    ev = prep["ev"]
    col = {"hard": "valid_until_hard", "quote_book": "valid_until"}[valid_until]
    bu = ev.loc[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder,
                ["key", "t", "listing_id", col, "price_each", "lineage_id"]].sort_values(["t", "listing_id"],
                                                                                     kind="mergesort")
    out = {}
    for key, b in bu.groupby("key", sort=False):
        vu = b[col].values.astype(float)
        out[key] = (b.t.values.astype(float), np.where(np.isnan(vu), np.inf, vu), b.price_each.values.astype(float),
                    b.lineage_id.values)
    return out


def k_cheaper(book, t, price, lineage, age_h):
    """engine.K_DEF: book rows live at t (scan time < t, valid_until > t, <= age_h old) priced strictly below price,
    the given lineage out (as engine.book_at + the epoch count kd.bpe[bidx] < ask - EPS)."""
    bt, bvu, bpe, blin = book
    i0 = bisect.bisect_left(bt, t - age_h / 24)
    i1 = bisect.bisect_left(bt, t)
    if i1 <= i0:
        return 0
    m = (bvu[i0:i1] > t) & (bpe[i0:i1] < price - engine.EPS) & (blin[i0:i1] != lineage)
    return int(m.sum())


def full_hours(cutoff, min_scans=FULL_SCANS_H, db_uri=None):
    """The clock hours (int(julian day x 24)) that end at or before cutoff and have >= min_scans non-excluded scans."""
    db = sqlite3.connect(db_uri or engine.DB_URI, uri=True)
    try:
        rows = db.execute("SELECT CAST(julianday(scanned_at) * 24 AS INTEGER) h, COUNT(*) FROM scans "
                          "WHERE excluded IS NULL GROUP BY h").fetchall()
    finally:
        db.close()
    return {int(h) for h, n in rows if n >= min_scans and (h + 1) / 24 <= cutoff + 1e-12}


def _in_hours(t0, t1, hours):
    """Boolean per interval: every clock hour from t0's to t1's is in `hours`."""
    h0 = np.floor(np.asarray(t0, float) * 24).astype(int)
    h1 = np.floor(np.asarray(t1, float) * 24).astype(int)
    return np.array([all(h in hours for h in range(a, b + 1)) for a, b in zip(h0, h1)], bool)


def censor_lag_h(prep, cutoff, hours, q=LAG_Q):
    """The q quantile (hours) of the half sale window (seen_at - midpoint) of the qualifying sales (sold / partial,
    sold_after known) seen before the cutoff with their midpoint in a full-coverage hour; None when there are none."""
    s = prep["sales"]
    s = s[s.universe.notna() & s.kind.isin(["sold", "partial"]) & s.t_after.notna() & (s.t_seen < cutoff)]
    mid = (s.t_after + s.t_seen) / 2
    m = _in_hours(mid, mid, hours)
    if not m.any():
        return None
    return float(np.quantile(((s.t_seen - mid) * 24).values[m], q))


def intervals(prep, cutoff=None, since=None, valid_until="hard", age_h=3.0, end=None, hours=None, lag_h=0.0):
    """Real listing intervals that end strictly before `cutoff` (and start at or after `since`; or, with end, those
    that start at or after cutoff and end by `end`: the out-of-sample set), with k_cheaper, n_ge, u_ge, n_ge_ch, n_lt,
    sold_units and filled. Sales count only when seen before the interval set's own limit (cutoff, or end).
    hours: keep only intervals inside these full-coverage clock hours (full_hours); lag_h: (fit set) intervals must
    end at least this long before the cutoff (censor_lag_h)."""
    ev = prep["ev"]
    need = {"outcome", "next_t", "next_qty_items", "lineage_id", "valid_until_hard"}
    if not need <= set(ev.columns):
        raise RuntimeError(f"prepared quote table lacks {sorted(need - set(ev.columns))} (MM_LEAN cache?): run "
                           "fill_check on a full cache")
    lim = cutoff if end is None else end
    iv = ev[ev.outcome.isin(["sold", "partial", "still_listed"]) & (ev.liftable == 1) & ev.universe.notna()
            & ~ev.placeholder & ev.next_t.notna()]
    if end is None:
        iv = iv[iv.next_t < cutoff - lag_h / 24]
        if since is not None:
            iv = iv[iv.t >= since]
    else:
        iv = iv[(iv.t >= cutoff) & (iv.next_t <= end)]
    if hours is not None:
        iv = iv[_in_hours(iv.t.values, iv.next_t.values, hours)]
    iv = iv.drop(columns=[c for c in ("seller", "who") if c in iv.columns]).copy()
    iv["sold_units"] = np.where(iv.outcome == "sold", iv.qty_items,
                                iv.qty_items - iv.next_qty_items.fillna(iv.qty_items))
    iv["filled"] = iv.outcome.isin(["sold", "partial"])
    s = prep["sales"]
    s = s[s.universe.notna() & s.kind.isin(["sold", "partial"]) & s.t_after.notna() & (s.t_seen < lim)]
    db = sqlite3.connect(engine.DB_URI, uri=True)
    prev = pd.read_sql("SELECT id, prev_listing_id FROM sales", db).set_index("id").prev_listing_id
    db.close()
    s = s.assign(prev=s.id.map(prev), mid=(s.t_after + s.t_seen) / 2)
    books = _books(prep, valid_until)
    out = []
    for key, q in iv.groupby("key", sort=False):
        ss = s[s.key == key]
        mid, pe, qty, ch = ss.mid.values, ss.price_each.values, ss.quantity.values.astype(float), ss.channel.values
        pv, sl = ss.prev.values, ss.lineage.values
        bk = books.get(key)
        cols = {c: [] for c in ("k_cheaper", "n_ge", "u_ge", "n_ge_ch", "n_lt")}
        for t0, t1, p, lid, lin, c in zip(q.t.values, q.next_t.values, q.price_each.values, q.listing_id.values,
                                          q.lineage_id.values, q.channel.values):
            inside = (mid >= t0) & (mid <= t1) & (pv != lid) & (sl != lin)
            ge = inside & (pe >= p - 1e-9)
            cols["n_ge"].append(int(ge.sum()))
            cols["u_ge"].append(float(qty[ge].sum()))
            cols["n_ge_ch"].append(int((ge & (ch == c)).sum()))
            cols["n_lt"].append(int((inside & (pe < p - 1e-9)).sum()))
            cols["k_cheaper"].append(k_cheaper(bk, t0, p, lin, age_h) if bk is not None else 0)
        out.append(q.assign(**cols))
    iv = pd.concat(out) if out else iv.iloc[0:0].assign(k_cheaper=0, n_ge=0, u_ge=0.0, n_ge_ch=0, n_lt=0)
    iv["gap_h"] = (iv.next_t - iv.t) * 24
    iv["k_bin"] = pd.cut(iv.k_cheaper, [-1] + [b - 1 for b in engine.K_BINS[1:]] + [1e9], labels=list(engine.K_LABELS))
    return iv


def _mle(n, y):
    """p maximizing sum_y log(1-(1-p)^n) + sum_not_y n log(1-p); and its standard error (observed information)."""
    from scipy.optimize import minimize_scalar
    n, y = np.asarray(n, float), np.asarray(y, bool)
    if len(n) == 0:
        return float("nan"), float("nan")

    def nll(p):
        return -(np.log1p(-(1 - p) ** n[y]).sum() + (n[~y] * np.log1p(-p)).sum())
    r = minimize_scalar(nll, bounds=(1e-9, 1 - 1e-9), method="bounded", options=dict(xatol=1e-10))
    p, h = float(r.x), 1e-5
    lo, hi = max(p - h, 1e-9), min(p + h, 1 - 1e-9)
    d2 = (nll(hi) - 2 * nll(p) + nll(lo)) / ((hi - p) * (p - lo))
    return p, (1 / math.sqrt(d2) if d2 > 0 else float("nan"))


def fit_set(prep, cutoff, since=None, valid_until="hard", age_h=3.0, coverage=True, lag_h=None,
            min_scans=FULL_SCANS_H):
    """The listing intervals a table is fitted on, and the rules used: (iv, rules). coverage: only intervals inside
    full-coverage hours before the cutoff; lag_h: None = censor_lag_h (0 without coverage: the rule before)."""
    hours = full_hours(cutoff, min_scans) if coverage else None
    if lag_h is None:
        lag_h = (censor_lag_h(prep, cutoff, hours) if hours else None) if coverage else 0.0
    iv = intervals(prep, cutoff, since, valid_until, age_h, hours=hours, lag_h=lag_h or 0.0)
    rules = dict(coverage=bool(coverage), min_scans_h=int(min_scans) if coverage else None,
                 full_hours_n=None if hours is None else len(hours),
                 first_full_hour_t=None if not hours else min(hours) / 24,
                 lag_h=None if lag_h is None else float(lag_h), lag_q=LAG_Q if coverage else None)
    return iv, rules


def fit_table(prep, cutoff, since=None, valid_until="hard", age_h=3.0, iv=None, rules=None, coverage=True,
              lag_h=None, min_scans=FULL_SCANS_H):
    """The capture table (a dict engine.load_fill_table accepts): p per engine.K_BINS bin, fitted by MLE on
    single-unit listing intervals with >= 1 qualifying sale that end strictly before cutoff (and, by default, inside
    full-coverage hours and at least the censoring lag before it: fit_set). iv: those intervals, already selected
    (rules: how). A bin with no data makes the table invalid (valid False, reason; p None there): engine.run
    refuses it."""
    if iv is None:
        iv, rules = fit_set(prep, cutoff, since, valid_until, age_h, coverage, lag_h, min_scans)
    if len(iv) and not (iv.next_t < cutoff).all():
        raise AssertionError("an interval ends at or after the cutoff")
    d = iv[(iv.qty_items == 1) & (iv.n_ge >= 1)]
    p, se, n_iv, n_sold, n_sales = [], [], [], [], []
    for lab in engine.K_LABELS:
        g = d[d.k_bin == lab]
        pi, si = _mle(g.n_ge.values, g.filled.values)
        p.append(pi if math.isfinite(pi) else None)
        se.append(si if math.isfinite(si) else None)
        n_iv.append(int(len(g)))
        n_sold.append(int(g.filled.sum()))
        n_sales.append(int(g.n_ge.sum()))
    empty = [lab for lab, x in zip(engine.K_LABELS, p) if x is None]
    reason = None
    if empty:
        reason = (f"no usable listing intervals before the cutoff for k {', '.join(empty)} "
                  f"({sum(n_iv)} intervals in all; full-coverage hours before it: "
                  f"{(rules or {}).get('full_hours_n')})")
    by_group = {}
    for gname, cats in (("Etc/Use/Setup", ("Etc", "Use", "Setup")), ("Cash/NX", ("Cash/NX",)), ("Equip", ("Equip",))):
        gg = d[d.universe.isin(cats)] if "universe" in d.columns else d.iloc[0:0]
        by_group[gname] = [(_mle(gg[gg.k_bin == lab].n_ge.values, gg[gg.k_bin == lab].filled.values)[0],
                            int((gg.k_bin == lab).sum())) for lab in engine.K_LABELS]
    nan0 = lambda x: x if math.isfinite(x) else None   # noqa: E731  (JSON has no NaN)
    return dict(
        fit_version=FIT_VERSION, valid=not empty, reason=reason,
        k_def=engine.K_DEF, bins=list(engine.K_BINS), labels=list(engine.K_LABELS), p=p, se=se,
        n_intervals=n_iv, n_sold=n_sold, n_qualifying_sales=n_sales, min_bin=MIN_BIN,
        thin_bins=[lab for lab, n in zip(engine.K_LABELS, n_iv) if n < MIN_BIN],   # fewer than MIN_BIN intervals
        p_by_group={g: [nan0(x[0]) for x in v] for g, v in by_group.items()},
        n_by_group={g: [x[1] for x in v] for g, v in by_group.items()},
        cutoff=float(cutoff), since=None if since is None else float(since), rules=rules,
        intervals_first_t=float(d.t.min()) if len(d) else None, intervals_last_end=float(d.next_t.max()) if len(d) else None,
        valid_until=valid_until, book_age_h=float(age_h),
        model="single-unit listing intervals with n_ge >= 1: P(sold) = 1 - (1 - p)^n_ge, MLE per k bin",
        fingerprint=mm_paths.fingerprint(mm_paths.DB), snapshot_t_end=T_END,
        created=time.strftime("%Y-%m-%d %H:%M:%S"))


def predicted_units(iv, share):
    """The engine's A rule on a real interval: each qualifying sale of q units gives min(left, share x q):
    min(listing units, share x u_ge). share: a number, or a Series aligned with iv."""
    return np.minimum(iv.qty_items.values.astype(float), np.asarray(share, dtype=float) * iv.u_ge.values)


def save_table(table, path):
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w") as fh:
        json.dump(table, fh, indent=1)
    os.replace(tmp, path)
    return path


def _tab(g, by):
    r = g.groupby(by, observed=True).agg(intervals=("filled", "size"), sold_some=("filled", "mean"),
                                         units_sold=("sold_units", "sum"), units_ge=("u_ge", "sum"))
    r["sold_some"] = (100 * r.sold_some).round(1)
    r["units_sold / units at>=price"] = (r.units_sold / r.units_ge.replace(0, np.nan)).round(3)
    return r


def main():
    t0 = time.time()
    if "--cutoff" in sys.argv:
        cutoff = float(_arg("--cutoff"))
        name = f"fill_table_{cutoff:.6f}.json"
    else:
        h = float(_arg("--cutoff-h-before-end", 12))
        cutoff = T_END - h / 24
        name = f"fill_table_T-{h:g}h.json"
    since = T_END - float(_arg("--since-h")) / 24 if "--since-h" in sys.argv else None
    vu = _arg("--book", "hard")
    out = _arg("--out", os.path.join(OUT_DIR, name + TAG))
    prep = engine.load_prepared()
    age = engine.DEFAULT["book_age_h"]
    cov = "--no-coverage" not in sys.argv
    lag = float(_arg("--lag-h")) if "--lag-h" in sys.argv else None
    iv, rules = fit_set(prep, cutoff, since, vu, age, coverage=cov, lag_h=lag,
                        min_scans=int(_arg("--min-scans-h", FULL_SCANS_H)))
    table = fit_table(prep, cutoff, since, vu, age, iv=iv, rules=rules)
    pd.set_option("display.width", 200)
    print(f"snapshot {mm_paths.DB}: T_END {T_END:.6f}; cutoff {cutoff:.6f} (T_END - {(T_END - cutoff) * 24:.2f} h); "
          f"{len(iv):,} real listing intervals ending before it (book {vu}, k: {engine.K_DEF}); rules {rules}")
    print("\nper-sale capture p(k), single-unit listings with >= 1 qualifying sale (MLE, P(sold) = 1-(1-p)^n):")
    rnd = lambda v, n: [None if x is None else round(x, n) for x in v]   # noqa: E731
    print(pd.DataFrame(dict(k=table["labels"], p=rnd(table["p"], 4), se=rnd(table["se"], 4),
                            intervals=table["n_intervals"], sold=table["n_sold"],
                            qualifying_sales=table["n_qualifying_sales"],
                            **{f"p {g}": rnd(v, 3) for g, v in table["p_by_group"].items()})).to_string(index=False))
    if not table["valid"]:
        print(f"NOT USABLE (engine.run refuses it): {table['reason']}")
    if table["thin_bins"]:
        print(f"WARNING: k bins fitted on fewer than {MIN_BIN} intervals: {table['thin_bins']} (engine.run refuses "
              f"the table when its epochs reach one of them)")
    save_table(table, out)
    print(f"-> {out}")
    # out of sample: intervals after the cutoff (to T_END); the engine's rule with the old constant vs the table
    oos = intervals(prep, cutoff, valid_until=vu, age_h=age, end=T_END)
    if len(oos) and table["valid"]:
        pk = np.array([engine.p_of_k(engine.load_fill_table(table), k) for k in oos.k_cheaper.values])
        oos = oos.assign(pred_old=predicted_units(oos, SHARE_OLD), pred_rank=predicted_units(oos, pk),
                         size=np.where(oos.qty_items == 1, "1 unit", "more units"))
        print(f"\nout of sample ({len(oos):,} intervals starting after the cutoff, ending by T_END): sold units "
              f"predicted by the engine's rule (min(units, share x qualifying sale units)) vs sold:")
        for size, g in [("all listings", oos)] + list(oos.groupby("size")):
            r = g.groupby("k_bin", observed=True).agg(intervals=("filled", "size"), sold_units=("sold_units", "sum"),
                                                      pred_rank=("pred_rank", "sum"), pred_old=("pred_old", "sum"))
            r.loc["all"] = r.sum()
            r["rank / actual"] = (r.pred_rank / r.sold_units).round(2)
            r[f"{SHARE_OLD} / actual"] = (r.pred_old / r.sold_units).round(2)
            print(f"  {size}:")
            print(r.round(1).to_string())
    if "--no-pickle" not in sys.argv:
        pk_path = os.path.join(OUT_DIR, "fill_check_intervals.pkl" + TAG)
        tmp = f"{pk_path}.tmp{os.getpid()}"
        iv.to_pickle(tmp)
        os.replace(tmp, pk_path)
        mm_paths.stamp_pickle(pk_path, dict(mm_paths.fingerprint(mm_paths.DB), cutoff=cutoff, since=since, book=vu,
                                            rules=rules))
    # the owner's original tables (on the fit intervals)
    iv["sales_at_or_above"] = pd.cut(iv.n_ge, [-1, 0, 1, 2, 4, 9, 1e9], labels=["0", "1", "2", "3-4", "5-9", "10+"])
    print("\nDid the listing sell, by how many of the item's sales printed at or above its price during the interval:")
    print(_tab(iv, "sales_at_or_above").to_string())
    print("\n...by k (other live offers below it), intervals with >= 1 sale at or above:")
    print(_tab(iv[iv.n_ge >= 1], "k_bin").to_string())
    print(f"\n{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()

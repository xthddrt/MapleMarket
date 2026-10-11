"""How fast do REAL listings sell, by their price relative to fair (fair_v3 when first seen)? Every listing row
(quote_id = shop session + slot) seen in the last 24 h: time from first seen to the look that found it sold or
partly sold, or relisted and then found sold (relisted_then_sold); the sale time is the midpoint between that look and
the one before. A listing without a sale is censored at the midpoint between its last unsold look and the next look
(the same convention as the sale time; at its last look when there is no next look). Kaplan-Meier P(sold within h)
per price bucket and kind (stackable per store18_peritem.stackable(), NX pieces, equipment pieces). Read-only.

Code review 1.12 OPT-5 (2026-10-10): non-sales were censored at the NEXT look while sales sat at the midpoint (12 h
sell probability 8-12 points too low), relisted_then_sold counted as censored, the kind ignored max_stack, and fair_v3
was fitted on data up to T - 0.5 (inside the window). Now: midpoint censoring, relisted_then_sold is a sale, kinds from
stackable(), fair_v3 fitted on data before T - 1.0. Review 2.3/2.4: reads quote_book.quote_events_path() (MM_TAG) and
refuses a table not stamped for this snapshot; writes sell_curve.csv[.TAG] / sell_curve_listings.pkl[.TAG] stamped.
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
for p_ in (RESEARCH, os.path.join(RESEARCH, "fairprice"), os.path.join(RESEARCH, "deepdive", "quotes"), HERE):
    if p_ not in sys.path:
        sys.path.insert(0, p_)
import mm_paths                              # noqa: E402
import quote_book                            # noqa: E402  (quote_events_path)
from fair_v3 import FairModel                # noqa: E402
from store18_peritem import stackable        # noqa: E402

OUT_DIR = mm_paths.work_dir(HERE, "optimize")
TAG = ("." + mm_paths.TAG) if mm_paths.TAG else ""
WINDOW = 1.0                                 # listings first seen in the last 24 h
SALE_OUTCOMES = ("sold", "partial", "relisted_then_sold")
BINS = [0, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.5, 2.0, 1e9]
LABELS = ["<0.8", "0.8-0.9", "0.9-1.0", "1.0-1.1", "1.1-1.2", "1.2-1.35", "1.35-1.5", "1.5-2", ">2"]


def listings(ev, t_end):
    """One row per quote_id seen in [t_end - WINDOW, t_end] (its readings there, as before: t = its first reading in
    the window): price_each, event (sold), dur_h (to the sale midpoint, or to the censoring midpoint)."""
    ev = ev[(ev.liftable == 1) & ev.item_id.notna() & (ev.price_bundle < 10_000_000)
            & (ev.t >= t_end - WINDOW)].copy()
    ev["key"] = ev.item_id.astype(int).astype(str)
    ev = ev.sort_values(["quote_id", "t"], kind="mergesort")
    first = ev.groupby("quote_id").first()
    soldobs = ev[ev.outcome.isin(SALE_OUTCOMES)].groupby("quote_id").first()
    lastobs = ev.groupby("quote_id").last()                   # the last look that saw it unsold
    q = first[["key", "t", "price_each", "category", "is_cash"]].copy()
    q["t_sale"] = ((soldobs.t + soldobs.next_t) / 2).reindex(q.index)
    q["sale_outcome"] = soldobs.outcome.reindex(q.index)
    q["event"] = q.t_sale.notna()
    lt, lnt = lastobs.t.reindex(q.index), lastobs.next_t.reindex(q.index)
    q["t_cens"] = np.where(lnt.notna(), (lt + lnt) / 2, lt)
    q["dur_h"] = np.where(q.event, q.t_sale - q.t, q.t_cens - q.t) * 24
    if (q.event & q.t_sale.isna()).any() or (q.dur_h < 0).any():
        raise AssertionError("a sale without a time, or a negative duration")
    return q[q.dur_h > 0]


def km(d, hs=(2, 6, 12)):
    t, e = d.dur_h.values, d.event.values
    surv, S = [], 1.0
    for u in np.unique(t[e]):
        S *= 1 - ((t == u) & e).sum() / (t >= u).sum()
        surv.append((u, S))
    out = {}
    for h in hs:
        s = 1.0
        for u, v in surv:
            if u <= h:
                s = v
        out[f"sold within {h} h"] = round(100 * (1 - s), 1)
    return out


def main():
    t_end = mm_paths.last_scan_jd()
    fp = mm_paths.fingerprint(mm_paths.DB)
    qpath = quote_book.quote_events_path()
    if not mm_paths.check_stamp(qpath, fp):
        raise RuntimeError(f"{qpath} is not stamped for {mm_paths.DB} ({mm_paths.stamp_diff(qpath, fp)}): rebuild it "
                           "with research/deepdive/quotes/quote_book.py")
    q = listings(pd.read_pickle(qpath), t_end)
    m = FairModel.from_db(t_fit=t_end - WINDOW)                # constants fitted before the window (no look-ahead)
    fair = pd.Series(np.nan, index=q.index)
    for key, g in q.groupby("key"):
        f, _ = m.predict(key, g.t.values)                       # data strictly before each listing's first look
        fair.loc[g.index] = 10 ** np.asarray(f)
    q["r"] = q.price_each / fair
    n_unpriced = int(q.r.isna().sum())
    q = q[q.r.notna()].copy()
    stack = stackable(set(q.key))
    q["kind"] = np.where(q.key.isin(stack), "stackable",
                         np.where((q.is_cash == 1) | (q.category == "Cash"), "NX", "equip"))
    q["rb"] = pd.cut(q.r, BINS, labels=LABELS)
    rows = []
    for kd in ("all", "stackable", "equip", "NX"):
        d0 = q if kd == "all" else q[q.kind == kd]
        for b in LABELS:
            d = d0[d0.rb == b]
            if len(d) >= 50:
                rows.append(dict(kind=kd, price_vs_fair=b, listings=len(d), **km(d)))
    R = pd.DataFrame(rows)
    out_csv = os.path.join(OUT_DIR, "sell_curve.csv" + TAG)
    out_pkl = os.path.join(OUT_DIR, "sell_curve_listings.pkl" + TAG)
    R.to_csv(out_csv, index=False)
    q.to_pickle(out_pkl)
    for p_ in (out_csv, out_pkl):
        mm_paths.stamp_pickle(p_, fp)
    pd.set_option("display.width", 200)
    print(f"{len(q):,} listings seen in [T - {WINDOW * 24:g} h, T] ({n_unpriced} unpriced); sold "
          f"{int(q.event.sum()):,} (relisted_then_sold {int((q.sale_outcome == 'relisted_then_sold').sum()):,}); "
          f"kinds {q.kind.value_counts().to_dict()}")
    for kd in ("all", "stackable", "equip", "NX"):
        print(R[R.kind == kd].drop(columns="kind").to_string(index=False))
        print()
    print("->", out_csv, out_pkl)


if __name__ == "__main__":
    main()

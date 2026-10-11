"""Score the equipment fair price with and without stats (owner, 2026-10-11: equipment pricing from sales AND quotes,
stat-adjusted; fair_v3.EQUIP_STATS): both fair_v3 versions are fitted on data strictly before the test start and
predict each later regular-equipment sale 1 s before it was seen. Every test sale is an unscrolled copy with verified
stats and a known typical copy, and is judged against ITS COPY's fair: error = log10(sale price) - log10(fair x copy
factor), i.e. the sale's typical-copy price against the model's fair.
    old: fair_v3 on every sale and ask of the item as it is (all copies mixed), x the copy factor
    new: fair_v3 on stat-adjusted sales and asks (scrolled / unknown-stats copies left out), x the copy factor
    none: the old fair without the copy factor (the item's one price for every copy)
Reports median / mean |error|, bias, the share within the model's +-1 sigma, by copy-factor bucket and kind, and the
share of items where the new one is closer.

    .venv-research/Scripts/python.exe research/fairprice/equip_stats_eval.py [--hours 24]
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "harness"), os.path.dirname(HERE)]
import data as H  # noqa: E402
import fair_v3  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--hours", type=float, default=24.0, help="test period: the last N hours of the snapshot")
args = ap.parse_args()
t_fit = H.T_END - args.hours / 24
raw = H.load_events(index=False)
ev_old = fair_v3.item_events(raw, equip_stats=False)
ev_new = fair_v3.item_events(raw, equip_stats=True)
models = {}
for name, ev in (("old", ev_old), ("new", ev_new)):
    m = fair_v3.FairModel()
    m.fit(ev.truncate(t_fit), t_fit)
    m.prepare(ev)
    models[name] = m
s = ev_new.sales
test = s[s.eq_adj & (s.t_known > t_fit) & (s.t_known <= H.T_END)].copy()
test["factor_l"] = test.lp_raw - test.lp                     # log10 copy factor (score - typical)
rows = []
for key, g in test.groupby("key"):
    t = g.t_known.values.astype(float) - H.ONE_SECOND
    out = {}
    for name, m in models.items():
        fl, sg = m.predict(key, t)
        out[name] = (np.asarray(fl, float), np.asarray(sg, float))
    for i in range(len(g)):
        r = g.iloc[i]
        rows.append(dict(key=key, sale_id=r.sale_id, kind=r.kind, factor=10 ** r.factor_l, lp_raw=r.lp_raw,
                         old=out["old"][0][i] + r.factor_l, old_sig=out["old"][1][i],
                         new=out["new"][0][i] + r.factor_l, new_sig=out["new"][1][i], none=out["old"][0][i]))
d = pd.DataFrame(rows).dropna(subset=["old", "new"])
for m in ("old", "new", "none"):
    d[f"e_{m}"] = d.lp_raw - d[m]


def summary(x, label):
    def one(m):
        e = x[f"e_{m}"]
        cov = (e.abs() <= x[f"{m}_sig"]).mean() if f"{m}_sig" in x else np.nan
        return (f"{m}: median |e| {e.abs().median():.4f} ({10 ** e.abs().median() - 1:.1%}), mean |e| {e.abs().mean():.4f}, "
                f"bias {e.median():+.4f}" + ("" if np.isnan(cov) else f", within 1 sigma {cov:.0%}"))
    print(f"  {label} (n {len(x):,}): " + " | ".join(one(m) for m in ("new", "old", "none")))


print(f"test: the last {args.hours:g} h; {len(d):,} equipment sales of {d.key.nunique()} items (unscrolled, verified stats, "
      f"typical known), both models fitted before {t_fit:.4f}")
summary(d, "all")
d["bucket"] = pd.cut(d.factor, [0, 0.7, 0.9, 1.1, 1.25, 1.45, 1.7, 9], labels=["<0.7", "0.7-0.9", "0.9-1.1", "1.1-1.25",
                                                                              "1.25-1.45", "1.45-1.7", ">1.7"])
for b, x in d.groupby("bucket", observed=True):
    summary(x, f"copy factor {b}")
for k, x in d.groupby(d.kind.isin(["sold", "partial"])):
    summary(x, "seen happening" if k else "sold on first sight")
per = d.groupby("key").apply(lambda x: (x.e_new.abs().mean() < x.e_old.abs().mean()), include_groups=False)
print(f"items where new is closer on average: {per.mean():.0%} of {len(per)}")
# the stat-adjusted model's inputs: how much data it used vs left out
for name, ev in (("old", ev_old), ("new", ev_new)):
    eq = ev.sales.item_id.isin(set(test.item_id))
    print(f"{name} model inputs for these items: {int(eq.sum()):,} sales, {int(ev.quotes.item_id.isin(set(test.item_id)).sum()):,} quote readings")

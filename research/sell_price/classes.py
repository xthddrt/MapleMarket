"""Sell-price study, step 4: does the price-speed curve differ by the item's liquidity, value or kind?
Per class: the share of single-unit rows sold by store age, for prices under, at and over fair; and a median time to sell."""
import os
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
df = pd.read_pickle(os.path.join(D, "df.pkl"))
days = (df.t.max() - df.t.min()) / 86400
it = df.groupby("item").agg(units_sold=("units_sold", "sum"), rows=("sold", "size"), sold_rows=("sold", "sum"), fair=("ref", "median"), kind=("kind", "first"))
it["sales_day"] = it.units_sold / days
it["rows_day"] = it.rows / days
it["sold_rows_day"] = it.sold_rows / days
it["sell_through"] = it.sold_rows / it.rows
df = df.merge(it[["sales_day", "rows_day", "sold_rows_day", "sell_through"]], left_on="item", right_index=True)
one = df[(df.listed == 1) & df.age.notna()].copy()
AB = [0, .5, 1, 2, 3, 4, 6, 9, 14, 1e9]
AMID = np.array([.25, .75, 1.5, 2.5, 3.5, 5, 7.5, 11.5, 19])
ZONES = [("deep under (0.5-0.9)", .5, .9), ("just under (0.9-1.0)", .9, 1.0), ("just over (1.0-1.05)", 1.0, 1.05), ("over (1.05-1.2)", 1.05, 1.2)]


def median_hours(g):
    """Hours until half are sold: from the share sold per age bucket (kept non-decreasing, each bucket weighted by its rows)."""
    c = g.assign(ab=pd.cut(g.age, AB)).groupby("ab", observed=False).sold.agg(["mean", "size"])
    ok = c["size"].to_numpy() >= 40
    if ok.sum() < 3:
        return np.nan, int(len(g))
    f = np.maximum.accumulate(c["mean"].to_numpy()[ok]); a = AMID[ok]
    if f[-1] < 0.5:      # not reached: carried on at the last buckets' rate (a constant hazard from there)
        h = -np.log(max(1 - f[-1], 1e-6)) / a[-1]
        return float(np.log(2) / h), int(len(g))
    k = int(np.argmax(f >= 0.5))
    if k == 0:
        return float(a[0] * 0.5 / f[0]), int(len(g))
    return float(a[k - 1] + (0.5 - f[k - 1]) / max(f[k] - f[k - 1], 1e-9) * (a[k] - a[k - 1])), int(len(g))


def table(name, col, bins, labels=None):
    one["cls"] = pd.cut(one[col], bins, labels=labels) if bins is not None else one[col]
    out = []
    for cls, g in one.groupby("cls", observed=True):
        row = {name: cls, "rows": len(g)}
        for z, lo, hi in ZONES:
            m, n = median_hours(g[(g.r > lo) & (g.r <= hi)])
            row[z] = round(m, 1) if m == m else None
        out.append(row)
    t = pd.DataFrame(out)
    t["under vs at"] = (t["deep under (0.5-0.9)"] / t["just under (0.9-1.0)"]).round(2)
    t["over vs at"] = (t["just over (1.0-1.05)"] / t["just under (0.9-1.0)"]).round(2)
    print(f"\nmedian hours to sell a single unit, by {name} (columns: price / fair)")
    print(t.to_string(index=False))


table("kind", "kind", None)
q = it.sold_rows_day[it.sold_rows_day > 0]
table("item's sold rows a day", "sold_rows_day", [0, 1, 3, 10, 30, 100, 1e9], ["<1", "1-3", "3-10", "10-30", "30-100", "100+"])
table("fair value", "ref", [0, 1e3, 1e4, 3e4, 1e5, 3e5, 1e6, 1e12], ["<1k", "1k-10k", "10k-30k", "30k-100k", "100k-300k", "300k-1M", "1M+"])
table("item's sell-through (sold rows / rows)", "sell_through", [0, .05, .1, .2, .3, .5, 1], None)
df.to_pickle(os.path.join(D, "df.pkl"))
it.to_pickle(os.path.join(D, "items.pkl"))

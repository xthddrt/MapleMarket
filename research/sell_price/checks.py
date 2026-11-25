"""Sell-price study, step 6: checks. Equipment with a well-known copy price; stacks; where today's rounding rule lands;
how fast rows still unsold after some hours go on to sell."""
import os, sys
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
sys.path.insert(0, os.path.join(D, "..", "..", ".."))
df = pd.read_pickle(os.path.join(D, "df.pkl"))
AB = [0, .5, 1, 2, 3, 4, 6, 9, 14, 1e9]
AMID = np.array([.25, .75, 1.5, 2.5, 3.5, 5, 7.5, 11.5, 19])


def med(g, col="sold"):
    c = g.assign(ab=pd.cut(g.age, AB)).groupby("ab", observed=False)[col].agg(["mean", "size"])
    ok = c["size"].to_numpy() >= 30
    if ok.sum() < 3:
        return None
    f, a = np.maximum.accumulate(c["mean"].to_numpy()[ok]), AMID[ok]
    if f[-1] < .5:
        return round(float(np.log(2) / (-np.log(max(1 - f[-1], 1e-6)) / a[-1])), 1)
    k = int(np.argmax(f >= .5))
    return round(float(a[0] * .5 / f[0] if k == 0 else a[k - 1] + (.5 - f[k - 1]) / max(f[k] - f[k - 1], 1e-9) * (a[k] - a[k - 1])), 1)


RB = [.7, .9, .95, .99, 1.01, 1.05, 1.2]
lab = ["0.70-0.90", "0.90-0.95", "0.95-0.99", "0.99-1.01", "1.01-1.05", "1.05-1.20"]
one = df[(df.listed == 1) & df.age.notna()]
# equipment: how many identical copies had sold before (the precision of its fair)
z = np.load(os.path.join(D, "rows.npz"))
print("median hours to sell, single units, by price/fair:")
out = {}
out["all but equipment"] = [med(one[(one.kind != "equip") & (one.r > lo) & (one.r <= hi)]) for lo, hi in zip(RB[:-1], RB[1:])]
out["equipment"] = [med(one[(one.kind == "equip") & (one.r > lo) & (one.r <= hi)]) for lo, hi in zip(RB[:-1], RB[1:])]
eq = one[one.kind == "equip"]
n_ref = eq.groupby(["item", "ref"]).size()          # (rows sharing one reference value: a proxy for how settled the copy's price is)
big_items = eq.groupby("item").sold.sum()
out["equipment, item with 300+ sold rows"] = [med(eq[eq.item.isin(big_items[big_items >= 300].index) & (eq.r > lo) & (eq.r <= hi)]) for lo, hi in zip(RB[:-1], RB[1:])]
st = df[(df.listed > 1) & df.age.notna()].assign(frac=lambda d: d.units_sold / d.listed)
out["stacks: half the UNITS sold"] = [med(st[(st.r > lo) & (st.r <= hi)], "frac") for lo, hi in zip(RB[:-1], RB[1:])]
print(pd.DataFrame(out, index=lab).T.to_string())

# rows still unsold: the share sold in the next hours, by how old the store already is (price 0.95-1.01 of fair)
g = one[(one.r > .95) & (one.r <= 1.01)]
c = g.assign(ab=pd.cut(g.age, AB)).groupby("ab", observed=False).sold.agg(["mean", "size"])
f = np.maximum.accumulate(c["mean"].to_numpy()); a = AMID
print("\nprice 0.95-1.01 of fair: share sold by age:", dict(zip(a.tolist(), f.round(3).tolist())))
haz = [(f"{a[i]:g}-{a[i+1]:g} h", round(float(-np.log((1 - f[i + 1]) / (1 - f[i])) / (a[i + 1] - a[i])), 3)) for i in range(len(a) - 1)]
print("  hourly chance that a row still unsold sells:", haz)

# today's rounding rule on our traded items: where does price / fair land?
def two(x):          # (store.sell_price: the first two digits of fair, then 9s)
    p = int(x)
    if p < 100:
        return max(1, p)
    unit = 10 ** (len(str(p + 1)) - 2)
    return (p + 1) // unit * unit - 1
it = pd.read_pickle(os.path.join(D, "items.pkl"))
tr = it[it.kind.isin(["scroll", "NX", "equip"]) & (it.fair >= 1000) & (it.sold_rows >= 20)]
r = np.array([two(x) / x for x in tr.fair])
print(f"\ntoday's rule (two leading digits, then 9s) on {len(tr)} traded items: price/fair mean {r.mean():.3f}; "
      f"over 0.99: {np.mean(r > .99):.0%}; 0.95-0.99: {np.mean((r > .95) & (r <= .99)):.0%}; under 0.95: {np.mean(r <= .95):.0%}; lowest {r.min():.3f}")
def three(x, k=0.98):
    p = int(x * k)
    if p < 1000:
        return p
    unit = 10 ** (len(str(p + 1)) - 3)
    return (p + 1) // unit * unit - 1
r3 = np.array([three(x) / x for x in tr.fair])
print(f"2% under fair, three leading digits then 9s: price/fair mean {r3.mean():.3f}; range {r3.min():.3f}-{r3.max():.3f}")

import os
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
df = pd.read_pickle(os.path.join(D, "df.pkl"))
eq = df[(df.kind == "equip") & (df.listed == 1) & df.age.notna() & (df.r > 0.9) & (df.r <= 1.0)]
AB = [0, 1, 2, 4, 6, 9, 1e9]
B = [40e3, 100e3, 300e3, 1e6, 3e6, 1e12]
eq = eq.assign(band=pd.cut(eq.ref, B, labels=["40k-100k", "100k-300k", "300k-1M", "1M-3M", "3M+"]), ab=pd.cut(eq.age, AB))
print("equipment at 0.90-1.00 of its copy's fair: share sold by store age (hours)")
print(eq.pivot_table(index="band", columns="ab", values="sold", aggfunc="mean", observed=True).round(3).to_string())
print(eq.pivot_table(index="band", columns="ab", values="sold", aggfunc="size", observed=True).to_string())
print("\nitems and identical-copy groups per band, and the share of rows from the top 3 items:")
for b, g in eq.groupby("band", observed=True):
    top = g.groupby("name").size().sort_values(ascending=False)
    print(f"  {b}: {g.item.nunique()} items, {g.groupby(['item', 'ref']).ngroups} price groups, top 3: " +
          ", ".join(f"{n} {c} ({g[g.name == n].sold.mean():.0%} sold)" for n, c in top.head(3).items()), f"= {top.head(3).sum() / len(g):.0%} of rows")
# the same by the item's own sell-through, the liquidity measure
it = pd.read_pickle(os.path.join(D, "items.pkl"))
eq = eq.assign(st=pd.cut(eq.sell_through, [0, .05, .1, .2, .3, 1]))
print("\nequipment, share sold within 2-6 h of store age, by the item's sell-through and value band:")
m = eq[(eq.age > 2) & (eq.age <= 6)]
print(m.pivot_table(index="band", columns="st", values="sold", aggfunc="mean", observed=True).round(2).to_string())
print(m.pivot_table(index="band", columns="st", values="sold", aggfunc="size", observed=True).to_string())

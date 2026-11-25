"""Sell-price study, step 2: how the share sold depends on price vs fair, on the store's age and on the kind of row."""
import os, sqlite3
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
z = np.load(os.path.join(D, "rows.npz"))
df = pd.DataFrame({k: z[k] for k in z.files})
gi = pd.read_sql("select item_id item, name, category, is_cash from game_items", sqlite3.connect(os.path.join(D, "..", "..", "..", "market.db")))
df = df.merge(gi, on="item", how="left")
df["kind"] = np.select([df.equip, df.is_cash == 1, df.item.between(2040000, 2049999), df.item // 10000 == 207],
                       ["equip", "NX", "scroll", "stars"], "other")
df = df[df.r.notna() & df.gap.notna() & (df.gap > 600) & (df.exp == 0)]
df["gh"] = df.gap / 3600
print(len(df), "rows with r and a gap;", df.store.nunique(), "stores")
print(df.kind.value_counts().to_string())
RB = [0, .5, .7, .8, .9, .95, 1.0, 1.05, 1.1, 1.2, 1.5, 2, 1e9]
GB = [0, 1.5, 2.5, 3.5, 5, 8, 14, 1e9]
one = df[df.listed == 1]
print("\\nsingle-unit rows: share sold, by price/fair (down) and hours since the room's previous crawl (across)")
print(one.assign(rb=pd.cut(one.r, RB), gb=pd.cut(one.gh, GB)).pivot_table(index="rb", columns="gb", values="sold", aggfunc="mean", observed=True).round(3).to_string())
print(one.assign(gb=pd.cut(one.gh, GB)).groupby("gb", observed=True).size().to_string())
for kind in ("scroll", "NX", "equip", "other"):
    k = one[one.kind == kind]
    print(f"\\n{kind}: single-unit rows, share sold by price/fair and gap")
    print(k.assign(rb=pd.cut(k.r, RB), gb=pd.cut(k.gh, [0, 2.5, 4, 8, 1e9])).pivot_table(index="rb", columns="gb", values="sold", aggfunc="mean", observed=True).round(3).to_string())
    print("  rows:", len(k))
st = df[df.listed > 1]
st = st.assign(frac=st.units_sold / st.listed)
print("\\nstacks (2+ units listed): share of UNITS sold and share sold out, by price/fair")
print(st.assign(rb=pd.cut(st.r, RB)).groupby("rb", observed=True).agg(units_share=("frac", "mean"), sold_out=("sold", "mean"), rows=("sold", "size"), med_listed=("listed", "median")).round(3).to_string())
df.to_pickle(os.path.join(D, "df.pkl"))

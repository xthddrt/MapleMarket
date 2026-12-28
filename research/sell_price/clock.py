"""Is a store's shop id a clock? Channel 7's shop ids by day, and its newest id (98th percentile) per 6 hours."""
import os
import pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
df = pd.read_pickle(os.path.join(D, "df.pkl"))
st = df.groupby("store").agg(t=("t", "first"), ch=("ch", "first"), shop=("shop", "first")).reset_index()
st = st.sort_values(["ch", "t"])
print("shop id range:", st.shop.min(), st.shop.max())
one = st[st.ch == 7].copy()
one["day"] = pd.to_datetime(one.t, unit="s").dt.strftime("%m-%d %H")
print(one.groupby(one.day.str[:5]).shop.agg(["min", "median", "max", "count"]).to_string())
# per channel and 6 h window: the 98th percentile of ids read (a robust "newest id" clock)
st["w"] = st.t // (6 * 3600)
clock = st.groupby(["ch", "w"]).shop.quantile(0.98).rename("top").reset_index()
c7 = clock[clock.ch == 7]
print(c7.assign(when=pd.to_datetime(c7.w * 6 * 3600, unit="s").dt.strftime("%m-%d %H")).tail(40)[["when", "top"]].to_string(index=False))

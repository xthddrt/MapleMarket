"""Is a store's shop id a clock? Per channel: the running maximum of shop ids over time, each store's distance below it."""
import os
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
df = pd.read_pickle(os.path.join(D, "df.pkl"))
st = df.groupby("store").agg(t=("t", "first"), ch=("ch", "first"), room=("room", "first"), shop=("shop", "first"), gap=("gap", "first")).reset_index()
st = st.sort_values(["ch", "t"])
print("shop id range:", st.shop.min(), st.shop.max())
one = st[st.ch == 7].copy()
one["day"] = pd.to_datetime(one.t, unit="s").dt.strftime("%m-%d %H")
print(one.groupby(one.day.str[:5]).shop.agg(["min", "median", "max", "count"]).to_string())
# resets: where the running max would have to drop (a server restart renumbers)
st["cummax"] = st.groupby("ch").shop.cummax()
# per channel and 6 h window: the 95th percentile of ids read (a robust "newest id" clock) 
st["w"] = st.t // (6 * 3600)
clock = st.groupby(["ch", "w"]).shop.quantile(0.98).rename("top").reset_index()
c7 = clock[clock.ch == 7]
print(c7.assign(when=pd.to_datetime(c7.w * 6 * 3600, unit="s").dt.strftime("%m-%d %H")).tail(40)[["when", "top"]].to_string(index=False))

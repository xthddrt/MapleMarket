"""Per-item fill-relevant summary for the test window (fungible items, rechargeables excluded) -> item_fill_stats.csv"""
import numpy as np
import pandas as pd

import book
import calibrate
import load

ev = book.sale_events()
ev = ev[(ev.se >= load.T_TEST) & ev.category.isin(calibrate.FUNG) & ~calibrate.rechargeable(ev.item_id)].copy()
ev["timed"] = ev.kind.isin(["sold", "partial"])
H = 12.0
iv = pd.read_pickle(load.CACHE + "/calib.pkl")


def haz(x):
    return x.event.sum() / x.dt_h.sum() if x.dt_h.sum() > 0 else np.nan


rows = []
for name, s in ev.groupby("item_name"):
    t = s[s.timed]
    q = iv[iv.item_name == name]
    c1 = q[q.rank_chan == 1]
    rows.append(dict(
        item_name=name, item_id=s.item_id.iloc[0], category=s.category.iloc[0],
        timed_events_per_h=len(t) / H, timed_items_per_h=t.quantity.sum() / H,
        all_events_per_h=len(s) / H, first_sight_share=1 - len(t) / len(s),
        median_items_per_timed_event=t.quantity.median() if len(t) else np.nan,
        median_sale_pe=t.pe.median() if len(t) else s.pe.median(),
        sale_pe_iqr_ratio=(t.pe.quantile(.75) / t.pe.quantile(.25)) if len(t) >= 4 else np.nan,
        channels_with_timed_sales=t.channel.nunique(),
        median_asks_market=q.nask_any.median(), median_asks_channel=q.nask_chan.median(),
        hazard_all_per_h=haz(q), hazard_cheapest_in_channel_per_h=haz(c1),
        hazard_below_085_fair_per_h=haz(q[q.rel_fair <= 0.85]),
        p_sold_3h_if_cheapest_in_channel=1 - np.exp(-3 * haz(c1)) if len(c1) else np.nan,
        quote_intervals=len(q),
    ))
out = pd.DataFrame(rows).sort_values("timed_events_per_h", ascending=False)
out.to_csv(load.HERE + "/item_fill_stats.csv", index=False)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 30)
print(out.head(25).round(3).to_string(index=False))
print(len(out))

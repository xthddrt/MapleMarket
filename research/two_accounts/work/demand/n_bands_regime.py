import numpy as np, pandas as pd
from common import OUTD
rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
lt = rd.t - 2440587.5 - 6/24
day = pd.to_datetime(lt*86400, unit="s").dt.strftime("%m-%d")
rd["regime"] = np.select([day.isin(["10-10","10-11"]), day.eq("10-12"), day.eq("10-13")], ["Sat-Sun 10-10/11","Mon 10-12","Tue 10-13"], "early")
rd = rd[rd.regime != "early"]
rd["band"] = pd.cut(rd.r, [0.8, 0.9, 0.96, 1.04, 1.15], right=False, labels=["0.80-0.90","0.90-0.96","0.96-1.04","1.04-1.15"])
d = rd[rd.band.notna() & ((rd.kind=="NX") | (rd.qty_items==1))]
out=[]
for (k,b,reg), x in d.groupby(["kind","band","regime"], observed=True):
    out.append(dict(kind=k, band=b, regime=reg, readings=len(x), listings=x.lineage_id.nunique(), purchases=int(x.purchase.sum()),
                    units=int(x.units_sold.sum()), listing_h=round(x.hours.sum()), units_per_listing_h=x.units_sold.sum()/x.hours.sum(),
                    mean_h=x.hours.sum()/max(x.purchase.sum(),1)))
for (k,b), x in d.groupby(["kind","band"], observed=True):
    out.append(dict(kind=k, band=b, regime="all 4 days", readings=len(x), listings=x.lineage_id.nunique(), purchases=int(x.purchase.sum()),
                    units=int(x.units_sold.sum()), listing_h=round(x.hours.sum()), units_per_listing_h=x.units_sold.sum()/x.hours.sum(),
                    mean_h=x.hours.sum()/max(x.purchase.sum(),1)))
T = pd.DataFrame(out)
T["regime"] = pd.Categorical(T.regime, ["all 4 days","Sat-Sun 10-10/11","Mon 10-12","Tue 10-13"])
T = T.sort_values(["kind","regime","band"])
pd.set_option("display.width",250)
print(T.round(3).to_string(index=False))
T.to_csv(OUTD+"/a_band_regime.csv", index=False)

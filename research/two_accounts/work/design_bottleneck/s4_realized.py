"""(d) realized margin of hypothetical buys (deals.pkl, buy-list items) at <= 0.6 / 0.6-0.7 / 0.7-0.8 x fair, resold by
our store later at OUR price at that later time: 0.97 x store_price(fair(t_sell), 0.94). Compared with the margin expected
at the buy (fair at the buy). Nominal (market drift included) and deflated by the item group's price index (drift out).
Also: did the item's real sales after the deal support the fair (fair error / adverse selection)?"""
import math
import sys

import numpy as np
import pandas as pd

import sys; sys.path.insert(0,"/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/demand")
from common import OUTD, MF, ro, store_price
sys.path.insert(0,"/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck")
import importlib.util
spec=importlib.util.spec_from_file_location("bc","/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/common.py"); bc=importlib.util.module_from_spec(spec); spec.loader.exec_module(bc)
OUT2="/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck"

sys.path.insert(0, "/Users/sallyliu/MapleMarket")
import trade_items

LOC, FEE, D = 0.94, 0.03, 1.0
fg = pd.read_pickle(MF + "/fair_grid.pkl")
grid, FG, IDX, GRP = fg["grid"], fg["fair"], fg["index_grp"], fg["grp_of"]
T_END = fg["t_end"]
deals = pd.read_pickle(MF + "/deals.pkl")
B = trade_items.buy_ids(ro())
deals = deals[deals.key.astype(str).isin(bc.TRADED)].reset_index(drop=True)
T0 = pd.Timestamp("2026-10-10 06:00", tz="UTC").value / 1e9 / 86400 + 2440587.5
deals = deals[deals.t >= T0].reset_index(drop=True)
deals["kind"] = np.where(deals.grp == "stat scroll", "scroll", "NX")
deals["band"] = pd.cut(deals.r, [0, 0.6, 0.7, 0.75, 0.8], labels=["<=0.60", "0.60-0.70", "0.70-0.75", "0.75-0.80"])


def gi(t):
    return np.clip(np.searchsorted(grid, t, side="right") - 1, 0, len(grid) - 1)


def fair_at(key, t):
    return 10 ** FG[key][gi(t)]


def idx_at(key, t):
    return IDX[GRP[key]][gi(t)]


sales = pd.read_pickle(OUTD + "/sales_fair.pkl")
sales_by = {k: g.sort_values("t") for k, g in sales.groupby("key")}

rows = []
for d in deals.itertuples():
    F0 = d.fair
    p = d.price_each
    sp0 = store_price(F0, LOC)
    exp_m = (1 - FEE) * sp0 - p
    rec = dict(kind=d.kind, band=d.band, key=d.key, t=d.t, p=p, F0=F0, exp_margin=exp_m, exp_roi=exp_m / p)
    for T in [3, 6, 12, 24]:
        te = d.t + (D + T) / 24
        if te > T_END:
            rec[f"real_{T}"] = np.nan; rec[f"defl_{T}"] = np.nan; rec[f"fratio_{T}"] = np.nan
            continue
        F1 = fair_at(d.key, te)
        defl = 10 ** (idx_at(d.key, d.t) - idx_at(d.key, te))
        rec[f"fratio_{T}"] = F1 / F0
        rec[f"real_{T}"] = (1 - FEE) * store_price(F1, LOC) - p
        rec[f"defl_{T}"] = (1 - FEE) * store_price(F1, LOC) * defl - p
        rec[f"idx_{T}"] = 1 / defl
    # the item's real sales in the 24 h after the deal (all sellers): median price / fair at the deal, and the share
    # of those sales at or above our price then
    g = sales_by.get(d.key)
    if g is not None:
        w = g[(g.t > d.t) & (g.t <= d.t + 1)]
        if len(w) >= 3:
            rec["n_sales_24h"] = len(w)
            rec["med_sale_over_F0"] = float(np.median(w.each)) / F0
            rec["share_sales_ge_ourprice"] = float((w.each >= sp0).mean())
            rec["sale_over_fair_then"] = float(np.median(w.each / w.fair))
    rows.append(rec)
R = pd.DataFrame(rows)
R.to_pickle(OUT2 + "/s4_realized.pkl")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)


def agg(x):
    out = {"deals": len(x), "exp_roi": x.exp_roi.median()}
    for T in [6, 12, 24]:
        ok = x[f"real_{T}"].notna()
        out[f"n_{T}h"] = int(ok.sum())
        out[f"exp_m/p_{T}h"] = (x.exp_margin[ok].sum() / x.p[ok].sum()) if ok.any() else np.nan
        out[f"real_m/p_{T}h"] = (x[f"real_{T}"][ok].sum() / x.p[ok].sum()) if ok.any() else np.nan
        out[f"defl_m/p_{T}h"] = (x[f"defl_{T}"][ok].sum() / x.p[ok].sum()) if ok.any() else np.nan
        out[f"fair_move_{T}h"] = x[f"fratio_{T}"][ok].median() if ok.any() else np.nan
        out[f"index_move_{T}h"] = x[f"idx_{T}"][ok].median() if ok.any() and f"idx_{T}" in x else np.nan
        out[f"loss_share_{T}h"] = float((x[f"defl_{T}"][ok] < 0).mean()) if ok.any() else np.nan
    return pd.Series(out)


print("== margin per mesos paid (sum margin / sum price) expected at the buy vs realized at our price T h after listing")
print("   real = nominal (market drift included), defl = drift removed with the group's price index")
A = R.groupby(["kind", "band"], observed=True).apply(agg, include_groups=False)
print(A.round(3).to_string())
A.to_csv(OUT2 + "/s4_realized_bands.csv")

print("\n== the item's own sales in the 24 h after the deal (all sellers): did they support the fair at the deal?")
S = R[R.n_sales_24h.notna()].groupby(["kind", "band"], observed=True).agg(
    deals=("p", "size"), med_n_sales=("n_sales_24h", "median"),
    median_sale_over_F0=("med_sale_over_F0", "median"),
    share_sales_ge_ourprice=("share_sales_ge_ourprice", "mean"),
    sale_over_fair_at_sale=("sale_over_fair_then", "median"))
print(S.round(3).to_string())
S.to_csv(OUT2 + "/s4_fair_support.csv")

# the fair's error at the deal: by the fair's own sigma bucket? (simple: by deal depth only, above) and by regime
R["day"] = pd.to_datetime((R.t - 2440587.5 - 6 / 24) * 86400, unit="s").dt.strftime("%m-%d")
print("\n== by day, deflated realized m/p at 12 h vs expected (all bands <= 0.75)")
q = R[R.band.isin(["<=0.60", "0.60-0.70", "0.70-0.75"]) & R.real_12.notna()]
print(q.groupby(["kind", "day"]).apply(lambda x: pd.Series(dict(n=len(x), exp=x.exp_margin.sum() / x.p.sum(),
      real=x.real_12.sum() / x.p.sum(), defl=x.defl_12.sum() / x.p.sum(), fair_move=x.fratio_12.median(),
      index_move=x.idx_12.median())), include_groups=False).round(3).to_string())

"""(b) our store's expected hours to sell a unit and the share sold within 1/3/6/12/24 h.
Model per kind (scroll stack-1 / NX piece), listings in spots like ours (channel >= 4, room >= 4):
    purchases per listing-hour = exp(a_regime + b x log(rl) + age_bucket)
rl = ask / (fair x L of its spot); our store lists at rl ~ 0.98 (store_price rounding, measured on the deal mix).
Survival of a unit listed fresh: S(T) = exp(-sum of hazard over age buckets up to T)."""
import math

import numpy as np
import pandas as pd

OUTD="/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck"

rd = pd.read_pickle(OUTD + "/rd_joined_traded.pkl")
rd = rd[rd.L.notna()].copy()
lt = rd.t - 2440587.5 - 6 / 24
rd["day"] = pd.to_datetime(lt * 86400, unit="s").dt.strftime("%m-%d")
rd["regime"] = np.select([rd.day.isin(["10-10", "10-11"]), rd.day.eq("10-12"), rd.day.eq("10-13")],
                         ["wkend", "mon", "tue"], "early")
first = rd.groupby("lineage_id").t.transform("min")
rd["age_h"] = (rd.t - first) * 24
AGE = [0, 1, 3, 6, 12, 24, 1e9]
rd["ageb"] = pd.cut(rd.age_h, AGE, right=False, labels=False)
RL_OUR = 0.98


def pfit(X, y, h, iters=80):
    X = np.column_stack([np.ones(len(y))] + list(X))
    beta = np.zeros(X.shape[1]); beta[0] = math.log(max(y.sum(), .5) / h.sum())
    for _ in range(iters):
        mu = h * np.exp(X @ beta)
        g = X.T @ (y - mu)
        Hm = (X * mu[:, None]).T @ X + 1e-9 * np.eye(X.shape[1])
        st = np.linalg.solve(Hm, g)
        beta += st
        if np.abs(st).max() < 1e-9:
            break
    mu = h * np.exp(X @ beta)
    cov = np.linalg.inv((X * mu[:, None]).T @ X)
    return beta, cov


def surv_table(beta, regimes, label, n):
    """beta layout: [const, logrl, regime dummies (mon, tue, early), age dummies 1..5]"""
    out = []
    for reg in regimes:
        a = beta[0] + beta[1] * math.log(RL_OUR) + {"wkend": 0, "mon": beta[2], "tue": beta[3]}[reg]
        haz = [math.exp(a + (beta[4 + k - 1] if k > 0 else 0)) for k in range(6)]
        # cumulative hazard at T
        def cum(T):
            c = 0
            for k in range(6):
                lo, hi = AGE[k], min(AGE[k + 1], T)
                if hi > lo:
                    c += haz[k] * (hi - lo)
            return c
        row = {"kind": label, "regime": reg, "n_readings": n, "rate_first_h": haz[0], "rate_after_24h": haz[5]}
        for T in [1, 3, 6, 12, 24, 48]:
            row[f"sold_by_{T}h"] = 1 - math.exp(-cum(T))
        # mean time to sale: integral of S(T), tail beyond 200 h with the last hazard
        ts = np.linspace(0, 200, 4001)
        S = np.exp(-np.array([cum(t) for t in ts]))
        row["mean_h"] = float(np.trapz(S, ts) + S[-1] / haz[5])
        row["median_h"] = float(ts[np.argmax(S <= 0.5)]) if (S <= 0.5).any() else np.inf
        out.append(row)
    return out


rows = []
coef_rows = []
for kind in ["scroll", "NX"]:
    for spot_name, spot in [("like ours (ch>=4, room>=4)", (rd.channel >= 4) & (rd.room >= 4)), ("all spots", rd.L > 0)]:
        d = rd[(rd.kind == kind) & spot & (rd.qty_items == 1) & rd.rl.between(0.75, 1.35) & (rd.regime != "early")]
        X = [np.log(d.rl.values), (d.regime == "mon").values * 1.0, (d.regime == "tue").values * 1.0]
        X += [(d.ageb == k).values * 1.0 for k in range(1, 6)]
        beta, cov = pfit(X, d.purchase.values.astype(float), d.hours.values)
        se = np.sqrt(np.diag(cov))
        coef_rows.append(dict(kind=kind, spots=spot_name, n=len(d), listings=d.lineage_id.nunique(),
                              purchases=int(d.purchase.sum()),
                              rate_wkend_fresh_at_rl1=math.exp(beta[0]), slope_b=beta[1], b_se=se[1],
                              mon_x=math.exp(beta[2]), tue_x=math.exp(beta[3]),
                              **{f"age{AGE[k]}-{AGE[k+1] if AGE[k+1] < 1e8 else 'inf'}_x": math.exp(beta[3 + k]) for k in range(1, 6)}))
        if spot_name.startswith("like"):
            rows += surv_table(beta, ["wkend", "mon", "tue"], kind, len(d))
C = pd.DataFrame(coef_rows)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
print(C.round(3).to_string())
S = pd.DataFrame(rows)
print(f"\nour store: a unit listed fresh at rl = {RL_OUR} (fair x our spot's L, rounded down), spots like ours")
print(S.round(3).to_string())
C.to_csv(OUTD + "/s3_coefs.csv", index=False)
S.to_csv(OUTD + "/s3_store_survival.csv", index=False)

# a model-free check: listings first seen in a spot like ours at rl 0.93-1.03, seen again in the same session:
# share sold by T hours after first seen (Kaplan-Meier on the reading intervals, sold at mid-gap)
print("\nmodel-free Kaplan-Meier, listings first seen at rl 0.93-1.03 in spots like ours, stack 1 / pieces")
km_rows = []
for kind in ["scroll", "NX"]:
    for reg in ["wkend", "mon", "tue"]:
        d = rd[(rd.kind == kind) & (rd.channel >= 4) & (rd.room >= 4) & (rd.qty_items == 1) & (rd.regime == reg)]
        f = d.sort_values("t").groupby("lineage_id").head(1)
        f = f[f.rl.between(0.93, 1.03)]
        ids = set(f.lineage_id)
        dd = d[d.lineage_id.isin(ids)].sort_values(["lineage_id", "t"])
        t0 = dd.groupby("lineage_id").t.transform("min")
        dd = dd.assign(end_h=(dd.t - t0) * 24 + np.where(dd.purchase, dd.hours, dd.hours))
        last = dd.groupby("lineage_id").agg(end=("end_h", "max"), sold=("purchase", "max"))
        # time of event: sold -> (start of last gap + half gap) = end_h (hours already gap/2); censored -> end
        T, E = last.end.values, last.sold.values.astype(bool)
        order = np.argsort(T)
        T, E = T[order], E[order]
        n_at = len(T) - np.arange(len(T))
        s, curve = 1.0, {}
        for tt, ee, nn in zip(T, E, n_at):
            if ee:
                s *= 1 - 1 / nn
            for H in [1, 3, 6, 12, 24]:
                if tt <= H:
                    curve[H] = s
        km_rows.append(dict(kind=kind, regime=reg, listings=len(T), sold=int(E.sum()),
                            **{f"sold_by_{H}h": 1 - curve.get(H, 1.0) for H in [1, 3, 6, 12, 24]},
                            followed_past_24h=int((T > 24).sum())))
print(pd.DataFrame(km_rows).round(3).to_string())

# The 8-day test (sessions.npz from msess.py: every shop session read since 12-05 13:33 CST). Per seller signal: the
# rate of large-deal sessions and any-deal sessions per 1,000, the lift, n, and the two halves apart (before / from
# 12-09 00:00 CST). Then a ranking fitted on one half and scored on the other, both ways, and the capture curve.
import sys, math, collections
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
A = dict(np.load(D + "agents/signals/sessions.npz")); N = len(A["t"])
SPLIT = ts("2026-12-09T06:00:00Z"); H = (A["t"] >= SPLIT).astype(int); big = A["big"].astype(bool); deal = A["n_deals"] > 0
days = (A["t"].max() - A["t"].min()) / 86400
print(f"sessions {N} over {days:.1f} days ({N/days:.0f} a day); large-deal sessions {big.sum()} ({1000*big.mean():.2f} per 1,000; {big.sum()/days:.0f} a day); any-deal {deal.sum()} ({1000*deal.mean():.2f} per 1,000)")
print(f"halves: before 12-09: {int((H==0).sum())} sessions, {int(big[H==0].sum())} large, {int(deal[H==0].sum())} any | from 12-09: {int((H==1).sum())}, {int(big[H==1].sum())}, {int(deal[H==1].sum())}")
print(f"per day: large ep {A['big_ep'].sum()/days/1e6:.1f}M, of it missed {A['big_missed'].sum()/days/1e6:.1f}M; all-deal ep {A['ep'].sum()/days/1e6:.1f}M, missed {A['ep_missed'].sum()/days/1e6:.1f}M")
def binned(v, edges, labels, none=None):
    """-> (codes, labels): code 0 = the 'none' group (v < 0) when none is given."""
    c = np.searchsorted(np.asarray(edges, float), v, side="right")
    if none is None: return c, list(labels)
    return np.where(v < 0, 0, c + 1), [none] + list(labels)
hour = ((A["t"] - 6 * 3600) % 86400 // 3600).astype(int)
rate = A["pdeals"] / np.maximum(A["sessions"], 1)
B = {
    "sessions": binned(A["sessions"], [1, 3, 10, 50], ["a 0 (never seen)", "b 1-2", "c 3-9", "d 10-49", "e 50+"]),
    "days_active": binned(A["days_active"], [1, 2, 6, 15], ["a 0", "b 1", "c 2-5", "d 6-14", "e 15+"]),
    "gap": binned(A["gap_h"], [1 / 6, 1, 24, 168, 336], ["b under 10 min", "c 10-60 min", "d 1-24 h", "e 1-7 days", "f 7-14 days", "g 14+ days"], "a never seen"),
    "sess_24h": binned(A["sess_24h"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]),
    "n_rooms": binned(A["n_rooms"], [1, 2, 4, 10], ["a never seen", "b 1", "c 2-3", "d 4-9", "e 10+"]),
    "same_room": binned(A["same_room"], [1], ["b other room", "c same room"], "a never seen"),
    "pdeals": binned(A["pdeals"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]),
    "pbig": binned(A["pbig"], [1, 2], ["a 0", "b 1", "c 2+"]),
    "pdeals_3d": binned(A["pdeals_3d"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]),
    "deal_rate": (np.where(A["pdeals"] == 0, 0, 1 + np.searchsorted([0.05, 0.2, 0.5], rate, side="right")), ["a no deal before", "b under 0.05", "c 0.05-0.2", "d 0.2-0.5", "e 0.5+"]),
    "p_last": binned(A["p_last_h"], [24, 72, 168], ["b under 24 h", "c 1-3 days", "d 3-7 days", "e 7+ days"], "a no deal before"),
    "st_top": binned(A["st_top"], [3e5, 1e6, 3e6, 1e7], ["b under 300k", "c 300k-1M", "d 1-3M", "e 3-10M", "f 10M+"], "a unknown"),
    "st_n1m": binned(A["st_n1m"], [1, 3, 8], ["b 0", "c 1-2", "d 3-7", "e 8+"], "a unknown"),
    "st_items": binned(A["st_items"], [4, 10, 16], ["b 1-3", "c 4-9", "d 10-15", "e 16+"], "a unknown"),
    "st_topmax": binned(A["st_topmax"], [3e5, 1e6, 3e6, 1e7], ["b under 300k", "c 300k-1M", "d 1-3M", "e 3-10M", "f 10M+"], "a unknown"),
    "hour": (hour // 3, [f"{3*i:02d}-{3*i+3:02d}" for i in range(8)]),
    "room": (np.clip(A["room"], 0, 22), [f"{i:02d}" for i in range(23)]),
    "chan": binned(A["ch"], [2, 6, 11, 21], ["a 1", "b 2-5", "c 6-10", "d 11-20", "e 21-40"]),
}
TITLE = {"sessions": "seller's earlier shop sessions read by us", "days_active": "days on which we read this seller before", "gap": "time since the seller's last shop session",
         "sess_24h": "seller's sessions in the last 24 h", "n_rooms": "rooms the seller used before", "same_room": "same room as the seller's last shop",
         "pdeals": "deals found in this seller's shops before", "pbig": "LARGE deals found in this seller's shops before", "pdeals_3d": "deals in the last 3 days",
         "deal_rate": "deals per earlier session", "p_last": "time since the last deal found at this seller", "st_top": "dearest item in the seller's last shop we read (reads to 12-09 only)",
         "st_n1m": "items at 1M+ in that shop", "st_items": "items in that shop", "st_topmax": "dearest item ever seen from the seller", "hour": "hour (CST)", "room": "room", "chan": "channel"}
def lift(f, mask=None, note=""):
    c, labels = B[f]; m = np.ones(N, bool) if mask is None else mask; n = m.sum(); nb = big[m].sum(); nd = deal[m].sum()
    print(f"\n{TITLE[f]}{note}\n   {'group':20s} {'sessions':>8s} {'share':>6s} | large: n (exp)   /1000  lift  h1+h2   | any: n   /1000  lift | large missed M (share)")
    tm = A["big_missed"][m].sum()
    for g, l in enumerate(labels):
        q = m & (c == g); k = q.sum()
        if not k: continue
        b = big[q].sum(); d = deal[q].sum(); b1 = big[q & (H == 0)].sum(); b2 = big[q & (H == 1)].sum(); ms = A["big_missed"][q].sum()
        print(f"   {l:20s} {k:8d} {100*k/n:5.1f}% | {b:4d} ({nb*k/n:6.1f}) {1000*b/k:6.2f} x{(b/k)/(nb/n):4.1f}  {b1:3d}+{b2:<3d} | {d:5d} {1000*d/k:6.1f} x{(d/k)/(nd/n):4.1f} | {ms/1e6:6.1f} ({100*ms/tm:3.0f}%)")
for f in ("sessions", "days_active", "gap", "sess_24h", "n_rooms", "same_room", "pdeals", "pbig", "pdeals_3d", "deal_rate", "p_last"): lift(f)
fresh = A["t"] < ts("2026-12-09T15:50:00Z")
for f in ("st_top", "st_n1m", "st_items", "st_topmax"): lift(f, fresh, " [sessions to 12-09 09:50 CST only: the stock record is fresh]")
lift("st_top", ~fresh, " [sessions after 12-09 09:50 CST: the stock record is 0-4 days old]")
for f in ("hour", "room", "chan"): lift(f)
# --- the strongest groups day by day
print("\nday by day: large-deal sessions in the group / all large that day (the group's share of the day's sessions)")
day = ((A["t"] - 6 * 3600) // 86400).astype(int)
G = {"back after 7+ days": B["gap"][0] >= 5, "regular (15+ days read)": B["days_active"][0] == 4, "1-9 earlier sessions": (B["sessions"][0] == 1) | (B["sessions"][0] == 2),
     "never seen": B["sessions"][0] == 0, "a large deal before": A["pbig"] >= 1, "hour 21-03": (hour >= 21) | (hour < 3), "5+ deals before": A["pdeals"] >= 5}
for name, g in G.items():
    out = []
    for dd in range(day.min(), day.max() + 1):
        q = day == dd; out.append(f"{int(big[q & g].sum())}/{int(big[q].sum())} ({100*g[q].mean():.0f}%)")
    print(f"   {name:24s} " + "  ".join(out) + f" | all: {int(big[g].sum())}/{int(big.sum())} = {100*big[g].sum()/big.sum():.0f}% of large in {100*g.mean():.1f}% of sessions, lift x{big[g].mean()/big.mean():.1f}")
# --- rankings: nothing fitted, then fitted on one half and scored on the other
TOPS = (0.01, 0.05, 0.10, 0.25, 0.50); rng = np.random.default_rng(1)
def capture(idx, score):
    o = idx[np.lexsort((rng.random(len(idx)), -score))]; out = []
    for p in TOPS:
        k = int(math.ceil(p * len(o))); q = o[:k]; out.append((big[q].sum(), A["big_missed"][q].sum(), deal[q].sum(), A["ep_missed"][q].sum()))
    return out
I0 = np.where(H == 0)[0]; I1 = np.where(H == 1)[0]
tot = lambda i: (big[i].sum(), A["big_missed"][i].sum(), deal[i].sum(), A["ep_missed"][i].sum())
def show(name, caps):
    print(f"\n{name}\n   {'':16s} top slice: large sessions n/all, share | share of large missed mesos . share of any-deal sessions | share of all missed deal mesos")
    al = [np.zeros(4) for _ in TOPS]; ta = np.zeros(4)
    for tag, i in (("first half", I0), ("second half", I1)):
        t = tot(i); c = caps[tag]; ta += np.array(t, float)
        for j, x in enumerate(c): al[j] += np.array(x, float)
        print(f"   {tag:16s} " + " | ".join(f"{100*p:>3g}%: {int(x[0]):3d}/{int(t[0])} {100*x[0]/t[0]:3.0f}% {100*x[1]/t[1]:3.0f}% . {100*x[2]/t[2]:3.0f}% {100*x[3]/t[3]:3.0f}%" for p, x in zip(TOPS, c)))
    print(f"   {'BOTH':16s} " + " | ".join(f"{100*p:>3g}%: {int(x[0]):3d}/{int(ta[0])} {100*x[0]/ta[0]:3.0f}% {100*x[1]/ta[1]:3.0f}% . {100*x[2]/ta[2]:3.0f}% {100*x[3]/ta[3]:3.0f}%" for p, x in zip(TOPS, al)))
def rule(name, s): show(name, {"first half": capture(I0, s[I0]), "second half": capture(I1, s[I1])})
print("\n######## rankings with nothing fitted ########")
rule("random order", np.zeros(N))
rule("fewest earlier sessions first (the lead's)", -A["sessions"].astype(float))
rule("fewest days read before first", -A["days_active"].astype(float))
rule("longest since the seller's last shop first, never-seen sellers last", np.where(A["gap_h"] < 0, -1, A["gap_h"]))
rule("longest since the last shop first, never seen on top", np.where(A["gap_h"] < 0, 1e9, A["gap_h"]))
rule("a large deal before first, then longest since the last shop", A["pbig"].clip(0, 1) * 1e6 + np.where(A["gap_h"] < 0, -1, A["gap_h"]))
rule("most deals before first, then fewest sessions", A["pdeals"] * 1e4 - A["sessions"])
rule("most deals in the last 3 days, then deals per session", A["pdeals_3d"] * 1e3 + rate)
FE = ["sessions", "days_active", "gap", "sess_24h", "n_rooms", "same_room", "pdeals", "pbig", "pdeals_3d", "deal_rate", "p_last", "hour", "room", "chan"]
def design(idx, feats):
    cols = [(f, g) for f in feats for g in range(len(B[f][1]))]; X = np.zeros((len(idx), len(cols) + 1), dtype="f4"); X[:, 0] = 1; j = 1
    for f in feats:
        c = B[f][0][idx]
        for g in range(len(B[f][1])): X[:, j] = c == g; j += 1
    return X, cols
def fit(X, y, lam):
    p = X.shape[1]; w = np.zeros(p); w[0] = math.log(y.mean() / (1 - y.mean())); P = np.eye(p) * lam; P[0, 0] = 0
    for _ in range(40):
        g = P @ w; Hs = P.copy()
        for a in range(0, len(y), 50000):
            Xc = X[a:a + 50000].astype("f8"); pr = 1 / (1 + np.exp(-(Xc @ w))); g += Xc.T @ (pr - y[a:a + 50000]); Hs += (Xc * (pr * (1 - pr))[:, None]).T @ Xc
        step = np.linalg.solve(Hs, g); w -= step
        if np.abs(step).max() < 1e-6: break
    return w
def score(X, w): return np.concatenate([X[a:a + 50000].astype("f8") @ w for a in range(0, len(X), 50000)])
print("\n######## fitted on one half, scored on the other (logistic on the binned signals, ridge 10) ########")
W = {}
for name, feats, lab in (("all seller signals + place and hour -> LARGE deal", FE, big), ("seller history only (no deals, no place) -> LARGE deal", FE[:6], big),
                         ("all seller signals + place and hour -> ANY deal", FE, deal), ("deals before only -> ANY deal", ["pdeals", "pbig", "pdeals_3d", "deal_rate", "p_last"], deal)):
    X0, cols = design(I0, feats); X1, _ = design(I1, feats); y = lab.astype(float)
    w0 = fit(X0, y[I0], 10); w1 = fit(X1, y[I1], 10); W[name] = (cols, w0, w1)
    show(name + " [held out]", {"first half": capture(I0, score(X0, w1)), "second half": capture(I1, score(X1, w0))})
    if feats is FE: show(name + " [IN-SAMPLE, optimistic]", {"first half": capture(I0, score(X0, w0)), "second half": capture(I1, score(X1, w1))})
    del X0, X1
print("\nweights both halves agree on (log-odds; + = more):")
for name, (cols, w0, w1) in W.items():
    both = sorted(((w0[j + 1] + w1[j + 1]) / 2, f, g, w0[j + 1], w1[j + 1]) for j, (f, g) in enumerate(cols) if w0[j + 1] * w1[j + 1] > 0 and min(abs(w0[j + 1]), abs(w1[j + 1])) > 0.2)
    print(f"  {name}: " + "; ".join(f"{f}={B[f][1][g]} {a:+.2f}/{b:+.2f}" for m, f, g, a, b in both[::-1]))

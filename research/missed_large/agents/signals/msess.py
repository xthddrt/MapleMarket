# The better-powered test: EVERY shop session we read since the no-order record starts (12-05) -- about 8 days instead
# of the 2 days with visit history -- with what was known about the seller before that session and what its read held.
# A session = one (seller, channel, shop id) as in build.py. Not known here: whether the shop was seen being set up
# (visit history exists for two days only) and the title. -> agents/signals/sessions.npz (columns) in the data folder.
import sys, json, collections, bisect, os
from array import array
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
OUT = D + "agents/signals/"; os.makedirs(OUT, exist_ok=True)
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
# --- sessions of every seller over the month
T = array("d"); SID = array("q"); CH = array("h"); RM = array("h"); lastkey = {}; n = 0
for (_, t, ch, room, seller, sid, shop, machine) in scans():
    n += 1
    if sid is None or ch is None: continue
    k2 = (ch, shop)
    if lastkey.get(sid) != k2:
        lastkey[sid] = k2; T.append(t); SID.append(sid); CH.append(ch); RM.append(room if room is not None else -1)
del lastkey
T = np.frombuffer(T, dtype="f8"); SID = np.frombuffer(SID, dtype="i8"); CH = np.frombuffer(CH, dtype="i2"); RM = np.frombuffer(RM, dtype="i2")
o = np.lexsort((T, SID)); T, SID, CH, RM = T[o], SID[o], CH[o], RM[o]
print("reads", n, "sessions", len(T), "sellers", len(np.unique(SID)), cst(T.min()), "->", cst(T.max()), flush=True)
# --- deals by seller
deals = [d for d in json.load(open(D + "deals.json")) if d["seller_id"] is not None and not crash(d)
         and not (d["outcome"] == "skipped" or d["outcome"].startswith("no order: fewer") or d["outcome"].startswith("no order: an NX"))]
P0 = min(d["t"] for d in deals if d["src"] == "noorder"); P1 = float(T.max())
print("first no-order", cst(P0), "| deals kept", len(deals), flush=True)
by = collections.defaultdict(list)
for d in deals: by[d["seller_id"]].append((d["t"], d["ep"], d["outcome"] == "bought", d["src"] == "noorder"))
for v in by.values(): v.sort()
st = json.load(open(D + "stock.json"))
# --- one pass per seller
cols = collections.defaultdict(list); lo = 0; N = len(T); unm = 0; off = []
while lo < N:
    hi = lo + 1; sid = int(SID[lo])
    while hi < N and SID[hi] == sid: hi += 1
    tt = T[lo:hi].tolist(); cc = CH[lo:hi].tolist(); rr = RM[lo:hi].tolist(); dl = by.get(sid, ()); dts = [x[0] for x in dl]
    sv = st.get(str(sid), ()); svt = [x[0] for x in sv]
    lab = collections.defaultdict(list)                     # session index -> its deals
    for x in dl:
        if x[0] < P0 - 60: continue
        j = bisect.bisect_right(tt, x[0] + 90) - 1
        if j < 0: unm += 1; continue
        lab[j].append(x); off.append(x[0] - tt[j])
    days = set(); rooms = collections.Counter()
    for i in range(hi - lo):
        t = tt[i]
        if t >= P0:
            a = bisect.bisect_left(tt, t - 86400, 0, i); pd = bisect.bisect_left(dts, t - 120); p3 = bisect.bisect_left(dts, t - 3 * 86400)
            k = bisect.bisect_left(svt, t - 120); L = lab.get(i, ()); big = [x for x in L if x[1] >= BIG]
            cols["sid"].append(sid); cols["t"].append(t); cols["ch"].append(cc[i]); cols["room"].append(rr[i])
            cols["sessions"].append(i); cols["age_d"].append((t - tt[0]) / 86400 if i else -1); cols["gap_h"].append((t - tt[i - 1]) / 3600 if i else -1)
            cols["sess_24h"].append(i - a); cols["days_active"].append(len(days)); cols["n_rooms"].append(len(rooms))
            cols["same_room"].append(int(cc[i - 1] == cc[i] and rr[i - 1] == rr[i]) if i else -1)
            cols["pdeals"].append(pd); cols["pbig"].append(sum(1 for x in dl[:pd] if x[1] >= BIG)); cols["pdeals_3d"].append(pd - p3)
            cols["p_last_h"].append((t - dts[pd - 1]) / 3600 if pd else -1); cols["p_bought"].append(sum(1 for x in dl[:pd] if x[2]))
            cols["st_top"].append(sv[k - 1][1] if k else -1); cols["st_n1m"].append(sv[k - 1][2] if k else -1); cols["st_items"].append(sv[k - 1][4] if k else -1)
            cols["st_topmax"].append(max(x[1] for x in sv[:k]) if k else -1); cols["st_age_h"].append((t - svt[k - 1]) / 3600 if k else -1)
            cols["n_deals"].append(len(L)); cols["ep"].append(sum(x[1] for x in L)); cols["ep_missed"].append(sum(x[1] for x in L if not x[2]))
            cols["big"].append(int(bool(big))); cols["big_ep"].append(sum(x[1] for x in big)); cols["big_missed"].append(sum(x[1] for x in big if not x[2]))
            cols["n_bought"].append(sum(1 for x in L if x[2])); cols["n_noorder"].append(sum(1 for x in L if x[3]))
        days.add(int((t - 6 * 3600) // 86400)); rooms[(cc[i], rr[i])] += 1
    lo = hi
A = {k: np.array(v, dtype="f8" if k in ("t", "age_d", "gap_h", "p_last_h", "st_age_h", "ep", "ep_missed", "big_ep", "big_missed", "st_top", "st_topmax") else "i8") for k, v in cols.items()}
np.savez_compressed(OUT + "sessions.npz", **A)
off = np.array(off); m = len(A["t"])
print(f"sessions since {cst(P0)}: {m}; with a deal {int((A['n_deals'] > 0).sum())}; with a large deal {int(A['big'].sum())}; deals matched {len(off)}, not matched {unm}")
print("deal time minus its session's first read (s): 5% {:.0f}, 25% {:.0f}, median {:.0f}, 75% {:.0f}, 95% {:.0f}; over 10 min after: {}".format(*np.percentile(off, [5, 25, 50, 75, 95]), int((off > 600).sum())))
day = ((A["t"] - 6 * 3600) // 86400).astype(int); d0 = day.min()
for dd in range(d0, day.max() + 1):
    q = day == dd
    print(f"  {cst(dd * 86400 + 6 * 3600 + 1, '%m-%d')}: sessions {int(q.sum()):6d}, any-deal {int((A['n_deals'][q] > 0).sum()):4d}, large {int(A['big'][q].sum()):3d}, large ep {A['big_ep'][q].sum()/1e6:5.1f}M missed {A['big_missed'][q].sum()/1e6:5.1f}M, all ep {A['ep'][q].sum()/1e6:5.1f}M missed {A['ep_missed'][q].sum()/1e6:5.1f}M")

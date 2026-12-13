# One row per NEW shop instance of the two visit-history days, with everything that is known at its FIRST closed sighting
# (before it opens) and the labels (what its first read held). -> agents/signals/feat.json (local data folder).
# Labels are rebuilt from the shops_*.json deal lists: only deals found at the shop's first read (cls "set-up seen" /
# "new since the last visit": a deal added to a shop we had already read is not there when the shop opens), not skipped
# on purpose, not thin history / untradable NX; day-1 stars left out (crash).
import sys, json, collections, bisect, gzip, csv, os, re
from array import array
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
OUT = D + "agents/signals/"; os.makedirs(OUT, exist_ok=True)
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
def real(x):       # x = [src, ep, outcome, kind, cls]
    o = x[2]
    return not (o == "skipped" or o.startswith("no order: fewer") or o.startswith("no order: an NX"))
R = []; lead = collections.Counter()
for name in ("crawls_1209", "crawls_25h"):
    w = json.load(open(D + f"shops_{name}.json"))
    for s in w["shops"]:
        if s["edge"]: continue
        dl0 = [x for x in s["deals"] if not (name == "crawls_1209" and x[3] == "stars")]
        dl = [x for x in dl0 if real(x) and x[4] in ("set-up seen", "new since the last visit")]
        big = [x for x in dl if x[1] >= BIG]; un = s["unread"]; fr = s["first_read"]
        if un and any(x[1] >= BIG for x in dl0):
            for x in dl0:
                if x[1] >= BIG: lead[(x[4], x[2][:28])] += 1
        R.append({"win": name, "w0": w["w0"], "owner": s["owner"], "shop": s["shop"], "channel": s["channel"], "room": s["room"], "title": s["title"] or "",
                  "t0": s["first"], "last": s["last"], "n_list": s["n"], "first_read": fr, "setup": bool(un), "n_unread": len(un),
                  "closed_s": (max(un) - s["first"]) if un else None, "wait": (fr - s["first"]) if (fr and un) else None,
                  "deal": bool(dl), "big": bool(big), "mid": any(x[1] >= 100_000 for x in dl), "ep": sum(x[1] for x in dl),
                  "ep_missed": sum(x[1] for x in dl if x[2] != "bought"), "big_ep": sum(x[1] for x in big),
                  "big_missed": sum(x[1] for x in big if x[2] != "bought"), "n_deals": len(dl), "kinds": sorted({x[3] for x in dl}),
                  "lead_big": any(x[1] >= BIG for x in dl0), "lead_deal": bool(dl0)})
    del w
S = [r for r in R if r["setup"]]
print("new instances", len(R), "set-up seen", len(S))
print("lead's labels (set-up): big", sum(r["lead_big"] for r in S), "deal", sum(r["lead_deal"] for r in S), "| mine: big", sum(r["big"] for r in S), "mid", sum(r["mid"] for r in S),
      "deal", sum(r["deal"] for r in S), f"| big ep {sum(r['big_ep'] for r in S)/1e6:.1f}M missed {sum(r['big_missed'] for r in S)/1e6:.1f}M")
print("large deals in the lead's set-up big shops by (class, outcome):", sorted(lead.items(), key=lambda kv: -kv[1]))
own = {r["owner"] for r in R}
# --- the seller's shop sessions read by us before (sellers.json)
sess = json.load(open(D + "sellers.json"))
for r in R:
    ss = sess.get(str(r["owner"]), ()); t0 = r["t0"]; nb = bisect.bisect_left(ss, t0 - 120)
    r["sessions"] = nb; r["age_d"] = (t0 - ss[0]) / 86400 if nb else None; r["gap_h"] = (t0 - ss[nb - 1]) / 3600 if nb else None
    r["sess_24h"] = nb - bisect.bisect_left(ss, t0 - 86400); r["sess_7d"] = nb - bisect.bisect_left(ss, t0 - 7 * 86400)
    r["days_active"] = len({int((x - 6 * 3600) // 86400) for x in ss[:nb]})
del sess
# --- deals found in the seller's shops before (deals.json: orders from 11-12, no-orders from 12-05)
prior = collections.defaultdict(list)
for d in json.load(open(D + "deals.json")):
    if d["seller_id"] is None or crash(d): continue
    o = d["outcome"]
    if o == "skipped" or o.startswith("no order: fewer") or o.startswith("no order: an NX"): continue
    prior[d["seller_id"]].append((d["t"], d["ep"], o == "bought", (d["each"] / d["fair"]) if d.get("fair") else None, d["kind"]))
for v in prior.values(): v.sort(key=lambda x: x[0])
for r in R:
    pd = [x for x in prior.get(r["owner"], ()) if x[0] < r["t0"] - 120]
    r["pdeals"] = len(pd); r["pbig"] = sum(1 for x in pd if x[1] >= BIG); r["p_ep"] = sum(x[1] for x in pd); r["p_bought"] = sum(1 for x in pd if x[2])
    r["pdeals_24h"] = sum(1 for x in pd if x[0] >= r["t0"] - 86400); r["pdeals_3d"] = sum(1 for x in pd if x[0] >= r["t0"] - 3 * 86400)
    r["p_days"] = len({int((x[0] - 6 * 3600) // 86400) for x in pd}); r["p_last_h"] = (r["t0"] - pd[-1][0]) / 3600 if pd else None
    q = sorted(x[3] for x in pd if x[3]); r["p_ratio"] = q[len(q) // 2] if q else None
del prior
# --- the seller's earlier stock (stock.json: reads 11-27 .. 12-09 09:50 CST only)
st = json.load(open(D + "stock.json"))
for r in R:
    v = [x for x in st.get(str(r["owner"]), ()) if x[0] < r["t0"] - 120]
    r["st_top"] = v[-1][1] if v else None; r["st_n1m"] = v[-1][2] if v else None; r["st_n300"] = v[-1][3] if v else None
    r["st_items"] = v[-1][4] if v else None; r["st_topmax"] = max((x[1] for x in v), default=None); r["st_age_h"] = (r["t0"] - v[-1][0]) / 3600 if v else None
    r["st_reads"] = len(v); r["st_n300max"] = max((x[3] for x in v), default=None)
del st
# --- every shop read of the month: where the seller's earlier shops stood
T = array("d"); SID = array("q"); CH = array("h"); RM = array("h")
for (_, t, ch, room, seller, sid, shop, machine) in scans():
    if sid in own and ch is not None and room is not None: T.append(t); SID.append(sid); CH.append(ch); RM.append(room)
T = np.frombuffer(T, dtype="f8"); SID = np.frombuffer(SID, dtype="i8"); CH = np.frombuffer(CH, dtype="i2"); RM = np.frombuffer(RM, dtype="i2")
o = np.lexsort((T, SID)); T, SID, CH, RM = T[o], SID[o], CH[o], RM[o]; print("reads of these sellers", len(T), flush=True)
for r in R:
    lo = np.searchsorted(SID, r["owner"], "left"); hi = np.searchsorted(SID, r["owner"], "right"); j = lo + np.searchsorted(T[lo:hi], r["t0"] - 120)
    n = int(j - lo); r["reads"] = n
    if n:
        same = (CH[lo:j] == r["channel"]) & (RM[lo:j] == r["room"])
        r["same_room_last"] = bool(same[-1]); r["same_room_share"] = float(same.mean()); r["same_ch_last"] = bool(CH[j - 1] == r["channel"])
        r["n_rooms"] = len(set(zip(CH[lo:j].tolist(), RM[lo:j].tolist())))
    else: r["same_room_last"] = r["same_room_share"] = r["same_ch_last"] = r["n_rooms"] = None
del T, SID, CH, RM
# --- the day's room visits: the room at the first sighting; the seller's other shops the same day
for name in ("crawls_1209", "crawls_25h"):
    vis = collections.defaultdict(list); inst = collections.defaultdict(list)
    for x in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
        if x[0] == "C": vis[(int(x[4]), int(x[5]))].append((ts(x[2]), int(x[8]) if x[8] else -1, int(x[9]) if x[9] else -1, int(x[6] or 0)))
        elif x[3] and x[4]: inst[int(x[3])].append((ts(x[6]), ts(x[7]), int(x[1]), int(x[2]), int(x[4])))
    for v in vis.values(): v.sort()
    for v in inst.values(): v.sort()
    over = 0
    for r in R:
        if r["win"] != name: continue
        v = vis.get((r["channel"], r["room"]), []); j = bisect.bisect_left(v, (r["t0"] - 0.5,))
        c = None
        for k in (j, j - 1, j + 1):
            if 0 <= k < len(v) and abs(v[k][0] - r["t0"]) <= 100 and (c is None or abs(v[k][0] - r["t0"]) < abs(v[c][0] - r["t0"])): c = k
        if c is not None:
            r["room_shops"] = v[c][1]; r["room_unread"] = (v[c][1] - v[c][2]) if v[c][1] >= 0 and v[c][2] >= 0 else None
            r["prev_visit_s"] = (v[c][0] - v[c - 1][0]) if c > 0 else None
        else: r["room_shops"] = r["room_unread"] = r["prev_visit_s"] = None
        prev = [i for i in inst.get(r["owner"], ()) if i[0] < r["t0"] - 1 and not (i[2] == r["channel"] and i[4] == r["shop"])]
        r["inst_today"] = len(prev)
        if prev:
            p = max(prev, key=lambda i: i[1]); r["prev_close_min"] = (r["t0"] - p[1]) / 60; r["prev_same_room"] = (p[2] == r["channel"] and p[3] == r["room"])
            r["prev_life_min"] = (p[1] - p[0]) / 60; over += p[1] > r["t0"] + 60
        else: r["prev_close_min"] = r["prev_same_room"] = r["prev_life_min"] = None
        r["day_h"] = (r["t0"] - r["w0"]) / 3600
    print(name, "rooms", len(vis), "visits", sum(len(v) for v in vis.values()), "sellers", len(inst), "| new instances whose seller still had another shop listed:", over, flush=True)
    del vis, inst
json.dump(R, open(OUT + "feat.json", "w"), separators=(",", ":"))
print("wrote", OUT + "feat.json", len(R), "keys", len(R[0]))

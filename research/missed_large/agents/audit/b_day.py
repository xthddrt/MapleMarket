"""Audit build B: one visit-history day (argv[1] = crawls_1209 or crawls_25h). Every shop instance the day's room visits
listed, its reads (scans rows, any day), and my deals of the day tied to their instance. Writes day_<name>.json (deals with
their class, instances compact). Reads no derived table of the lead's.

Class of a deal (by the read that found it and that read's room visit):
  set-up seen   the instance was listed at 1+ visits BEFORE the visit that read it, and that read is its first read
  new           first listed at the very visit that read it (first read)
  known shop    the instance had been read before (a re-read)
  edge          first listing = the room's first visit of the day's history (what came before is not known)
  no instance   the read's (channel, seller id, shop id) is not among the day's listed instances
"""
import csv, gzip, json, collections, bisect, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml
D = ml.D
OUT = D + "agents/audit/"
C = collections.Counter
name = sys.argv[1]
NOM = {"crawls_1209": ("2026-12-08T08:57:00-06:00", "2026-12-09T09:00:30-06:00"), "crawls_25h": ("2026-12-12T13:19:00-06:00", "2026-12-13T13:23:30-06:00")}
W0, W1 = (ml.ts(x) for x in NOM[name])

V = {}; inst = {}; room_vis = collections.defaultdict(list); early = late = 0; noend = 0
for r in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
    if r[0] == "C":
        t = ml.ts(r[2]); te = ml.ts(r[3]) if r[3] else None
        if t < W0 - 300: early += 1
        if t > W1 + 300: late += 1
        V[int(r[1])] = (t, te, int(r[4]), int(r[5]), int(r[6] or 0), int(r[7] or 0), int(r[8]) if r[8] else None, int(r[9]) if r[9] else None, r[10])
        room_vis[(int(r[4]), int(r[5]))].append(t)
    else:
        inst[(int(r[1]), int(r[3]), int(r[4]))] = {"room": int(r[2]), "first": ml.ts(r[6]), "last": ml.ts(r[7]), "n": int(r[8]),
                                                    "times": [ml.ts(x) for x in r[9].split("|") if x], "title": r[5], "reads": []}
for v in room_vis.values(): v.sort()
vt = sorted(v[0] for v in V.values())
print(name, "visits", len(V), "before the nominal start", early, "after the nominal end", late, "| 0.1 / 1 / 99 / 99.9 pct visit time CST:",
      ml.cst(vt[len(vt) // 1000], "%m-%d %H:%M:%S"), ml.cst(vt[len(vt) // 100], "%m-%d %H:%M:%S"), ml.cst(vt[-len(vt) // 100], "%m-%d %H:%M:%S"), ml.cst(vt[-len(vt) // 1000], "%m-%d %H:%M:%S"))
print(" earliest 5 visits:", [ml.cst(x, "%m-%d %H:%M:%S") for x in vt[:5]], "latest:", ml.cst(vt[-1], "%m-%d %H:%M:%S"))
print(" instances", len(inst), "first listing before the nominal start:", sum(i["first"] < W0 - 300 for i in inst.values()),
      "earliest", ml.cst(min(i["first"] for i in inst.values()), "%m-%d %H:%M:%S"))
room_first = {k: next((t for t in v if t >= W0 - 300), v[-1]) for k, v in room_vis.items()}
print(" rooms visited", len(room_vis), "room's first visit later than 30 min after the start:", sum(t > W0 + 1800 for t in room_first.values()))

# every read (any day) of the day's instances
nread = 0
for r in csv.reader(gzip.open(D + "scans_all.csv.gz", "rt", newline="")):
    if not r[6] or not r[7] or not r[3]: continue
    i = inst.get((int(r[3]), int(r[6]), int(r[7])))
    if i is None: continue
    i["reads"].append((ml.ts(r[1]), int(r[8]) if r[8] else None, r[9], int(r[4]) if r[4] else None)); nread += 1
for i in inst.values(): i["reads"].sort()
print(" reads of these instances", nread, "instances read 0 / 1 / 2 / 3+ times:", dict(sorted(C(min(len(i["reads"]), 3) for i in inst.values()).items())))
print(" read in another room than listed:", sum(any(rd[3] != i["room"] for rd in i["reads"]) for i in inst.values()))

# the first read of each instance against its listings
chk = C(); gap_fr = C()
for k, i in inst.items():
    i["edge"] = i["first"] <= room_first.get((k[0], i["room"]), 0) + 1 or i["first"] < W0 - 300
    if not i["reads"]:
        i["cls"] = "never read"; i["n_unread"] = i["n"]; continue
    t1, cid, mach, _ = i["reads"][0]
    v = V.get(cid)
    i["first_read"] = t1
    if t1 < i["first"] - 1:
        i["cls"] = "read before its first listing"; i["n_unread"] = 0
        gap_fr["%d h" % min((i["first"] - t1) // 3600, 99)] += 1
        continue
    if v is None: chk["first read's visit not in the day's visits"] += 1
    else:
        chk["visit found"] += 1
        if (v[2], v[3]) != (k[0], i["room"]): chk["visit in another room"] += 1
        if not (v[0] - 1 <= t1 <= (v[1] or v[0]) + 5): chk["read outside its visit's start..end+5"] += 1
        if v[0] not in i["times"] and i["n"] <= 40: chk["reading visit's start not among the listing times"] += 1
    tv = v[0] if v else t1
    unread = [x for x in i["times"] if x < tv - 0.5]
    i["n_unread"] = len(unread) if (i["n"] <= 40 or (unread and len(unread) < 40)) else None   # None: 40+ (the list is cut at 40)
    if i["n"] > 40 and len(unread) == 40: i["n_unread"] = 40
    i["last_unread"] = max(unread) if unread and len(unread) < 40 else None
    i["t_visit"] = tv
    i["cls"] = "set-up seen" if unread else "new"
print(" first-read checks:", dict(chk))
print(" read before first listing, hours before:", dict(sorted(gap_fr.items(), key=lambda x: int(x[0].split()[0]))))
print(" instances by class:", dict(C(i["cls"] for i in inst.values())), "| edge:", dict(C(i["cls"] for i in inst.values() if i["edge"])))

# cross-check against the visits' own counters: listed - known - read in the visit = listed, unread
tot_cnt = sum(max((v[6] or 0) - (v[7] or 0) - v[5], 0) for v in V.values() if v[0] >= W0 - 300)
neg = sum(((v[6] or 0) - (v[7] or 0) - v[5]) < 0 for v in V.values())
mine = 0; capped = 0
for i in inst.values():
    if i["cls"] == "never read": mine += i["n"]
    elif i["cls"] in ("set-up seen",):
        if i["n_unread"] == 40 and i["n"] > 40: capped += 1
        mine += i["n_unread"]
print(" unread listings: visits' counters (listed - known - read) %d; from my instances %d (+ %d instances cut at 40 listings); visits with a negative count %d" % (tot_cnt, mine, capped, neg))
print(" visits: sum listed %d, known %d, read %d; visits with 1+ unread %d of %d" % (sum(v[6] or 0 for v in V.values()), sum(v[7] or 0 for v in V.values()), sum(v[5] for v in V.values()),
      sum(((v[6] or 0) - (v[7] or 0) - v[5]) > 0 for v in V.values()), len(V)))

# deals of the day
deals = [d for d in json.load(open(OUT + "deals_audit.json")) if W0 <= d["t"] <= W1]
out = []
for d in deals:
    k = (d["channel"], d.get("sid"), d.get("shop_id"))
    i = inst.get(k)
    v = V.get(d.get("crawl_id"))
    rv = room_vis.get((d["channel"], d["room"]), [])
    if v is not None:
        j = bisect.bisect_left(rv, v[0] - 0.5)
        d["t_visit"] = v[0]; d["t_prev_visit"] = rv[j - 1] if j > 0 else None
    if i is None: d["icls"] = "no instance"
    else:
        first_read = i["reads"][0][0] if i["reads"] else None
        d["i_first"] = i["first"]; d["i_n"] = i["n"]; d["i_first_read"] = first_read; d["i_edge"] = i["edge"]
        tv = v[0] if v else d["t_read"]
        unread = [x for x in i["times"] if x < tv - 0.5]
        if first_read is not None and first_read < d["t_read"] - 1:
            d["icls"] = "known shop"; d["prev_read"] = max(rd[0] for rd in i["reads"] if rd[0] < d["t_read"] - 1)
        elif i["edge"]: d["icls"] = "edge"
        elif unread: d["icls"] = "set-up seen"
        else: d["icls"] = "new"
        d["n_unread"] = len(unread); d["cut40"] = i["n"] > 40 and len(unread) >= 40
        d["last_unread"] = max(unread) if unread and not d["cut40"] else None
        d["first_unread"] = min(unread) if unread else None
    out.append(d)
print(" deals of the day", len(out), dict(C(d["src"] for d in out)), "| class:", dict(C(d["icls"] for d in out)),
      "| the read's visit not in the day's visits:", sum(d.get("t_visit") is None for d in out))
comp = {}
for k, i in inst.items():
    comp["%d|%d|%d" % k] = [i["room"], i["first"], i["last"], i["n"], i["cls"], i["edge"], i.get("first_read"), i.get("n_unread"), i.get("last_unread"), len(i["reads"])]
json.dump({"w0": W0, "w1": W1, "deals": out, "inst": comp}, open(OUT + "day_" + name + ".json", "w"))
print(" written", OUT + "day_" + name + ".json")

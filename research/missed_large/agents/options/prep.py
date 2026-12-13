# One compact file per visit-history day for the options replay (written to the local data folder, never the repo):
# the room visits, and every NEW shop instance (not read before its first listing, not there when the day starts) with
# its closed sightings (listed, unread) before the visit that read it, the room's visit before that one, its first read,
# the seller's earlier shop sessions, and the deals found in it. Prints the checks the replay leans on.
import sys, json, gzip, csv, bisect, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
OUT = D + "agents/options/"
sess = json.load(open(D + "sellers.json"))
q = lambda v, p: v[min(int(p * len(v)), len(v) - 1)] if v else float("nan")
for name in ("crawls_1209", "crawls_25h"):
    w = json.load(open(D + f"shops_{name}.json")); w0, w1 = w["w0"], w["w1"]
    S = {(s["channel"], s["owner"], s["shop"]): s for s in w["shops"] if not s["edge"]}
    del w
    vis = collections.defaultdict(list); times = {}; mach = {}
    for r in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
        if r[0] == "C":
            t = ts(r[2])
            if t < w0 - 3600: continue                      # (a few stray rows carry an old clock)
            m = mach.setdefault(r[10], len(mach))
            vis[(int(r[4]), int(r[5]))].append((t, ts(r[3]) or t, m, int(r[7] or 0), int(r[8]) if r[8] else -1, int(r[9]) if r[9] else 0))
        elif r[3] and r[4]:
            k = (int(r[1]), int(r[3]), int(r[4]))
            if k in S: times[k] = ([ts(x) for x in r[9].split("|") if x], int(r[8]))
    for v in vis.values(): v.sort()
    starts = {k: [x[0] for x in v] for k, v in vis.items()}
    rows = []; chk = collections.Counter(); gS, gN, into, late = [], [], [], 0
    for k, s in S.items():
        tm, n = times.get(k, ([], 0)); st = starts.get((k[0], s["room"]), []); fr = s["first_read"]
        ss = sess.get(str(k[1]), []); nb = bisect.bisect_left(ss, s["first"] - 120)
        if fr is None:
            closed, tv, prev = tm, None, None
        else:
            j = bisect.bisect_right(st, fr + 5)
            tv = st[j - 1] if j else None; prev = st[j - 2] if j > 1 else None
            closed = [x for x in tm if tv is not None and x < tv - 1]
            if tv is not None:
                into.append(fr - tv); late += fr > vis[(k[0], s["room"])][j - 1][1] + 5
        lo = max(closed) if closed else None
        if fr is not None and closed and len(closed) == len(tm) == 40 and n > 40 and prev is not None: lo = max(lo, prev)   # (40 listings kept: still listed at the visit before)
        cls = "S" if closed else "N"
        deals = [x for x in s["deals"] if not (name == "crawls_1209" and x[3] == "stars")]
        rows.append([k[0], s["room"], k[1], k[2], closed[0] if closed else None, lo, len(closed), prev, tv, fr, s["last"], nb, cls, deals,
                     [round(x - closed[0]) for x in closed[1:]] if closed else []])
        chk[(cls, fr is not None)] += 1
        if fr is not None and cls == "S":
            gS.append(fr - lo); chk["S lo is the visit before"] += (prev is not None and abs(lo - prev) < 1)
            chk["S file says set-up"] += bool(s["unread"])
        elif fr is not None:
            chk["N file says set-up"] += bool(s["unread"])
            if prev is not None: gN.append(fr - prev)
            else: chk["N no visit before"] += 1
    gS.sort(); gN.sort(); into.sort()
    print(f"\n== {name}: {cst(w0)} -> {cst(w1)} CST, {(w1 - w0) / 3600:.1f} h; rooms {len(vis)}, visits {sum(len(v) for v in vis.values())}, scraper PCs {len(mach)}")
    print("   new instances:", len(rows), {f"{c} {'read' if rd else 'never read'}": n for (c, rd), n in sorted((k, v) for k, v in chk.items() if isinstance(k, tuple))})
    print("   checks:", {k: v for k, v in chk.items() if not isinstance(k, tuple)}, "| read after its visit ended:", late)
    print(f"   read comes this long after its visit starts (s): 25% {q(into, .25):.0f}, median {q(into, .5):.0f}, 90% {q(into, .9):.0f}, 99% {q(into, .99):.0f}")
    print(f"   set-up seen: last closed sighting -> read (min): 10% {q(gS, .1)/60:.1f}, 25% {q(gS, .25)/60:.1f}, median {q(gS, .5)/60:.1f}, 75% {q(gS, .75)/60:.1f}, 90% {q(gS, .9)/60:.1f} (n {len(gS)})")
    print(f"   never seen closed: the room's visit before -> read (min): 10% {q(gN, .1)/60:.1f}, 25% {q(gN, .25)/60:.1f}, median {q(gN, .5)/60:.1f}, 75% {q(gN, .75)/60:.1f}, 90% {q(gN, .9)/60:.1f} (n {len(gN)})")
    dc = collections.defaultdict(lambda: [0, 0, 0, 0.0, 0.0])
    for r in rows:
        for src, ep, out, kind, c in r[13]:
            if out == "skipped" or "thin" in out or "fewer" in out or "NX item" in out: continue
            x = dc[(c, "250k+" if ep >= BIG else "under")]; x[0] += 1; x[1] += src == "order"; x[2] += out == "bought"; x[3] += ep; x[4] += ep * (src != "order")
    for kk, x in sorted(dc.items(), key=str): print(f"   deals {str(kk):44s} n {x[0]:4d} read unsold {x[1]:4d} bought {x[2]:4d} | {x[3]/1e6:6.1f}M, sold before read {x[4]/1e6:6.1f}M")
    json.dump({"w0": w0, "w1": w1, "machines": len(mach), "rows": rows,
               "visits": {f"{c},{r}": [[round(x[0], 1), round(x[1] - x[0], 1), x[2], x[3], x[4], x[5]] for x in v] for (c, r), v in vis.items()}},
              open(OUT + f"day_{name}.json", "w"), separators=(",", ":"))
# the deals of the two days by class, from deals.json (what is outside the new-instance rows)
deals = json.load(open(D + "deals.json"))
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
c = collections.defaultdict(lambda: [0, 0, 0, 0.0])
for d in deals:
    if not d["win"] or crash(d) or d["outcome"] == "skipped" or "thin" in d["outcome"] or "fewer" in d["outcome"] or "NX item" in d["outcome"]: continue
    x = c[(d["win"], d["cls"], "250k+" if d["ep"] >= BIG else "under")]; x[0] += 1; x[1] += d["src"] == "order"; x[2] += d["outcome"] == "bought"; x[3] += d["ep"]
print("\ndeals.json inside the two days (crash stars, skipped, thin history out): n / read unsold / bought / M")
for k, x in sorted(c.items(), key=str): print(f"   {str(k):62s} {x[0]:4d} {x[1]:4d} {x[2]:4d} {x[3]/1e6:6.1f}M")
# orders of the two days: the buyers' trips (for the interruptions) and the read -> inside time
O = [d for d in deals if d["src"] == "order" and d["win"] and d.get("claimed") and d.get("done")]
json.dump([[d["win"], d["claimed"], d["done"] - d["claimed"]] for d in O if 0 < d["done"] - d["claimed"] < 900], open(OUT + "trips.json", "w"))
tr = sorted((d["entered"] or d["bought"]) - d["t"] for d in deals if d["src"] == "order" and d["win"] and (d.get("entered") or d.get("bought")) and d["t"])
print(f"orders in the two days with a trip: {len(O)}; read -> buyer inside (s): 25% {q(tr, .25):.0f}, median {q(tr, .5):.0f}, 75% {q(tr, .75):.0f}, 90% {q(tr, .9):.0f} (n {len(tr)})")

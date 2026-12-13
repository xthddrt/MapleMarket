"""Audit, step 4: the raw scan and crawl files: time-zone forms, columns, keys, day edges (streamed)."""
import csv, gzip, collections, re, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml
D = ml.D
C = collections.Counter
tzform = lambda s: "empty" if not s else "Z" if s.endswith("Z") else s[-6:] if re.search(r"[+-]\d\d:\d\d$", s) else "NAIVE/other:" + s[-8:]

SKIP_SCANS = len(sys.argv) > 1
n = 0; tz = C(); comp = C(); excl = C(); mach = C(); nosid = 0; first_sid = None; nocrawl = 0; dt = C(); last_t = None; unsorted = 0; maxback = 0
tmin = tmax = None; perday = C(); started_after = 0; dup = C(); lastid = 0; idgaps = 0
for r in ([] if SKIP_SCANS else csv.reader(gzip.open(D + "scans_all.csv.gz", "rt", newline=""))):
    n += 1
    if n == 1: print("scan cols", len(r), r)
    tz[tzform(r[1])] += 1; tz["started " + tzform(r[2])] += 1
    comp[r[10]] += 1; excl[r[11]] += 1
    t = ml.ts(r[1]); s = ml.ts(r[2]) if r[2] else None
    if tmin is None: tmin = t
    tmax = t if tmax is None else max(tmax, t)
    if last_t is not None and t < last_t: unsorted += 1; maxback = max(maxback, last_t - t)
    last_t = t
    if not r[6]: nosid += 1
    elif first_sid is None: first_sid = r[1]
    if not r[8]: nocrawl += 1
    if s is not None:
        d = t - s
        dt["<0" if d < 0 else "0-5" if d < 5 else "5-15" if d < 15 else "15-60" if d < 60 else "60+"] += 1
    perday[ml.cst(t, "%m-%d")] += 1
    if int(r[0]) != lastid + 1: idgaps += 1
    lastid = int(r[0])
if not SKIP_SCANS: print("scans", n, "time", ml.cst(tmin), "..", ml.cst(tmax), "CST; tz", dict(tz))
if not SKIP_SCANS: print(" complete", dict(comp), "excluded", dict(excl))
if not SKIP_SCANS: print(" no seller id", nosid, "first with one", first_sid, "no crawl id", nocrawl, "rows out of time order", unsorted, "max step back s %.0f" % maxback, "id gaps", idgaps)
if not SKIP_SCANS: print(" read - started", dict(dt))
if not SKIP_SCANS: print(" per CST day", dict(sorted(perday.items())))

for name in ("crawls_1209", "crawls_25h"):
    tz = C(); nc = ns = 0; ck = C(); sk = C(); skr = C(); cmin = cmax = None; ntimes = C(); nmis = 0; dur = C(); nserv_none = 0; mach = set()
    first_lt = 0; ids = set(); dupid = 0; s_first_min = None; nover40 = 0; n_ne = 0; firstne = 0; lastne = 0; noowner = 0
    for r in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
        if r[0] == "C":
            nc += 1
            if nc == 1: print(name, "C cols", len(r), r)
            tz["C " + tzform(r[2])] += 1; tz["C end " + tzform(r[3])] += 1
            t, te = ml.ts(r[2]), ml.ts(r[3])
            cmin = t if cmin is None else min(cmin, t); cmax = t if cmax is None else max(cmax, t)
            d = None if te is None else te - t; dur["no end" if d is None else "<0" if d < 0 else "0" if d == 0 else "0-10" if d < 10 else "10-60" if d < 60 else "60+"] += 1
            if r[8] == "": nserv_none += 1
            mach.add(r[10])
            if r[1] in ids: dupid += 1
            ids.add(r[1])
        else:
            ns += 1
            if ns == 1: print(name, "S cols", len(r), [x[:60] for x in r])
            tz["S " + tzform(r[6])] += 1
            times = r[9].split("|") if r[9] else []
            for x in times[:2]: tz["S times " + tzform(x)] += 1
            k = (r[1], r[3], r[4]); sk[k] += 1; skr[(r[1], r[2], r[3], r[4])] += 1
            nt = int(r[8]); ntimes[min(nt, 41)] += 1
            if nt != len(times) and nt <= 40: nmis += 1
            if nt > 40: nover40 += 1
            if times and times[0] != r[6]: firstne += 1
            if times and nt <= 40 and times[-1] != r[7]: lastne += 1
            if not r[3]: noowner += 1
    print(name, "visits", nc, ml.cst(cmin), "..", ml.cst(cmax), "CST; machines", len(mach), "dup visit ids", dupid, "no n_server", nserv_none)
    print("  visit duration", dict(dur), "tz", dict(tz))
    print("  S rows", ns, "distinct (channel, owner, shop)", len(sk), "distinct with room", len(skr), "keys in 2+ rooms", sum(v > 1 for v in sk.values()),
          "no owner", noowner, "n != len(times) (n<=40)", nmis, "n>40", nover40, "times[0] != first", firstne, "times[-1] != last (n<=40)", lastne)
    print("  listings per instance: 1: %d, 2: %d, 3-5: %d, 6-40: %d, 41+: %d" % (ntimes[1], ntimes[2], sum(ntimes[i] for i in (3, 4, 5)),
          sum(ntimes[i] for i in range(6, 41)), ntimes[41]))

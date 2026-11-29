"""Channel staleness and allocation over the last H hours, from central.db (crawls + origin + crawl_shops + pc_log)."""
import re, sqlite3, sys, statistics as st
from collections import defaultdict, Counter
from datetime import datetime, timezone
H = float(sys.argv[1]) if len(sys.argv) > 1 else 6
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
ts = lambda s: datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() if s else None
NOW = max(ts(r[0]) for r in db.execute("SELECT max(started_at) FROM crawls"))
T0 = NOW - H * 3600
PRE = T0 - 3 * 3600   # history for the ages at the window start
FRESH = ("(COALESCE(c.shops_found, 0) = 0 OR COALESCE(c.shops_logged, 0) + COALESCE(c.shops_known, 0) >= 0.75 * (c.shops_found - "
         "(SELECT COUNT(*) FROM crawl_shops f WHERE f.crawl_id = c.id AND f.outcome IN ('full', 'being_set_up'))))")
rows = db.execute(f"SELECT o.machine, c.channel, c.room, c.started_at, c.finished_at, {FRESH}, COALESCE(c.channel_confirmed, 1), "
                  "c.shops_found, c.shops_logged, c.shops_known FROM crawls c JOIN origin o ON o.tbl='crawls' AND o.central_id=c.id "
                  "WHERE c.channel IS NOT NULL AND c.room BETWEEN 1 AND 20 AND julianday(c.started_at) >= julianday(?, 'unixepoch')",
                  (PRE,)).fetchall()
cr = sorted([(m, ch, rm, ts(s), ts(f), fr and conf != 0 and f is not None, sf or 0, sl or 0, sk or 0)
             for m, ch, rm, s, f, fr, conf, sf, sl, sk in rows], key=lambda r: r[3])
win = [r for r in cr if r[3] >= T0]
print(f"window {datetime.fromtimestamp(T0):%H:%M}-{datetime.fromtimestamp(NOW):%H:%M} local; {len(win)} room crawls,"
      f" {sum(r[5] for r in win)} fresh; machines: {dict(Counter(r[0] for r in win))}")

# --- passes: a machine's consecutive crawls in one channel
passes = []
for m in sorted({r[0] for r in cr}):
    cur = None
    for r in (x for x in cr if x[0] == m):
        if cur and cur["ch"] == r[1] and r[3] - cur["end"] < 600:
            cur["rooms"].append(r); cur["end"] = max(cur["end"], r[4] or r[3])
        else:
            cur and passes.append(cur)
            cur = {"m": m, "ch": r[1], "start": r[3], "end": r[4] or r[3], "rooms": [r]}
    cur and passes.append(cur)
wp = [p for p in passes if p["start"] >= T0]
dur = [(p["end"] - p["start"]) / 60 for p in wp]
nro = [len(p["rooms"]) for p in wp]
print(f"\nPASSES: {len(wp)}; rooms per pass median {st.median(nro):.0f} (mean {st.mean(nro):.1f}, 1-3 rooms: "
      f"{sum(n <= 3 for n in nro)}), minutes per pass median {st.median(dur):.1f}")
gaps = []
for m in {p["m"] for p in wp}:
    ps = [p for p in passes if p["m"] == m]
    gaps += [(b["start"] - a["end"]) / 60 for a, b in zip(ps, ps[1:]) if b["start"] >= T0]
print(f"  between passes (channel change etc.): median {st.median(gaps):.1f} min, mean {st.mean(gaps):.1f}, >3 min: {sum(g > 3 for g in gaps)}")

# --- overlaps: two machines in one channel at once
ov = []
for i, a in enumerate(wp):
    for b in passes:
        if b is a or b["m"] == a["m"] or b["ch"] != a["ch"] or b["start"] > a["start"]:
            continue
        o = min(a["end"], b["end"]) - max(a["start"], b["start"])
        if o > 0:
            ov.append((a, b, o))
print(f"\nOVERLAPS (two PCs in one channel at once): {len(ov)}, {sum(o for *_, o in ov) / 60:.1f} min in all")
for a, b, o in ov[:12]:
    print(f"  ch {a['ch']:2d} {datetime.fromtimestamp(a['start']):%H:%M} {a['m']} joined {b['m']} "
          f"(there since {datetime.fromtimestamp(b['start']):%H:%M}) for {o / 60:.1f} min")
dup, last_by = 0, {}
for r in cr:
    k = (r[1], r[2]); p = last_by.get(k)
    if r[3] >= T0 and p and p[0] != r[0] and r[3] - p[3] < 5 * 60:
        dup += 1
    last_by[k] = r
print(f"  rooms crawled by another PC under 5 min after the last: {dup}")
soon = []
for a in wp:
    prev = [b for b in passes if b["ch"] == a["ch"] and b["m"] != a["m"] and b["end"] <= a["start"]]
    if prev:
        soon.append((a["start"] - max(b["end"] for b in prev)) / 60)
print(f"  a pass starting after another PC's pass of that channel ended: median {st.median(soon):.0f} min later, "
      f"under 10 min: {sum(s < 10 for s in soon)} of {len(soon)}")

# --- ages: last fresh crawl per room; channel age = 3rd-stalest room (the runner's), stalest room (the PCs tab)
fresh = [r for r in cr if r[5]]
def ages_at(t):
    last = {}
    for r in fresh:
        if r[4] > t:
            break
        last[(r[1], r[2])] = r[4]
    out = {}
    for ch in range(1, 41):
        a = sorted(t - last.get((ch, rm), PRE) for rm in range(1, 21))[::-1]   # oldest first
        out[ch] = (a[0] / 60, a[2] / 60, st.median(a) / 60)
    return out
fresh.sort(key=lambda r: r[4])
samp = [T0 + i * 300 for i in range(int(H * 12) + 1)]
A = {t: ages_at(t) for t in samp}
worst = [max(v[0] for v in A[t].values()) for t in samp]
med_stalest = [st.median(v[0] for v in A[t].values()) for t in samp]
med_room = [st.median(v[2] for v in A[t].values()) for t in samp]
print(f"\nSTALENESS (every 5 min; ages in minutes):")
print(f"  stalest room of the stalest channel (PCs tab 'worst'): median {st.median(worst):.0f}, max {max(worst):.0f}")
print(f"  median channel's stalest room (PCs tab 'median'): median {st.median(med_stalest):.0f}, max {max(med_stalest):.0f}")
print(f"  a typical room's age: median {st.median(med_room):.0f}")
per = {ch: st.mean(A[t][ch][0] for t in samp) for ch in range(1, 41)}
print("  channels stalest on average (stalest room):", ", ".join(f"{ch}: {a:.0f}" for ch, a in sorted(per.items(), key=lambda kv: -kv[1])[:8]))
print("  freshest:", ", ".join(f"{ch}: {a:.0f}" for ch, a in sorted(per.items(), key=lambda kv: kv[1])[:5]))
# per-room: rooms whose average age is far above the rest
rooms_old = Counter()
for t in samp[::3]:
    last = {}
    for r in fresh:
        if r[4] > t: break
        last[(r[1], r[2])] = r[4]
    for ch in range(1, 41):
        for rm in range(1, 21):
            if t - last.get((ch, rm), PRE) > 60 * 60:
                rooms_old[(ch, rm)] += 1
print(f"  rooms over 60 min old at a 15-min sample (of {len(samp[::3])}): " + ", ".join(f"ch{c}r{r}:{n}" for (c, r), n in rooms_old.most_common(12)))

# --- the pick: rank of the chosen channel among those free (no other PC's pass in it then), by the 3rd-stalest
ranks, lost = [], []
for p in wp:
    ag = ages_at(p["start"] - 1)
    busy = {b["ch"] for b in passes if b["m"] != p["m"] and b["start"] <= p["start"] <= b["end"] + 60}
    free = sorted((c for c in ag if c not in busy), key=lambda c: -ag[c][1])
    if p["ch"] in free:
        k = free.index(p["ch"]); ranks.append(k + 1); lost.append(ag[free[0]][1] - ag[p["ch"]][1])
rk = Counter(min(r, 6) for r in ranks)
print(f"\nPICKS: the chosen channel's rank among free channels by 3rd-stalest room: " +
      ", ".join(f"{'6+' if k == 6 else k}: {rk[k]}" for k in sorted(rk)) + f"  (of {len(ranks)})")
print(f"  minutes staler the stalest free channel was than the one taken: median {st.median(lost):.1f}, mean {st.mean(lost):.1f}")
taken_age = [ages_at(p['start'] - 1)[p['ch']][1] for p in wp]
print(f"  the taken channel's 3rd-stalest room: median {st.median(taken_age):.0f} min old")

# --- rooms skipped / visited per pass: rooms visited that were already fresh (< 5 min) or recently (< 15)
young = []
last = {}
for r in sorted(cr, key=lambda r: r[3]):
    k = (r[1], r[2])
    if r[3] >= T0 and k in last:
        young.append((r[3] - last[k]) / 60)
    if r[5] and r[4]:
        last[k] = r[4]
print(f"\nROOM VISITS: age of the room when visited: median {st.median(young):.0f} min; under 5 min: "
      f"{sum(y < 5 for y in young)}, under 15: {sum(y < 15 for y in young)} of {len(young)}")
shops = Counter()
for r in win:
    shops["found"] += r[6]; shops["logged"] += r[7]; shops["known"] += r[8]
print(f"  shops: {shops['found']} found, {shops['logged']} read, {shops['known']} skipped as read before")

# --- blocks: the game server refusing channels, from every PC's log
lg = db.execute("SELECT machine, at, line FROM pc_log WHERE julianday(at) >= julianday(?, 'unixepoch')", (T0,)).fetchall()
ref, tries, couldnt, taken, notcl, gaveup = Counter(), Counter(), Counter(), 0, 0, 0
for m, at, line in lg:
    if (x := re.search(r"channel (\d+): the server refused it", line)): ref[int(x[1])] += 1
    elif (x := re.search(r"channel (\d+): up to (\d+) tr", line)): tries[int(x[1])] += 1
    elif (x := re.search(r"couldn't change to channel (\d+)", line)): couldnt[int(x[1])] += 1
    elif "every channel is taken" in line: taken += 1
    elif "NOT claimed on the server" in line: notcl += 1
    elif "No channel let us in" in line: gaveup += 1
print(f"\nBLOCKS: {sum(ref.values())} refusals by the game server, {sum(couldnt.values())} channels given up on after their tries; "
      f"'every channel is taken' {taken}, not claimed {notcl}, no channel let us in {gaveup}")
print("  refusals by channel:", ", ".join(f"{c}: {n}" for c, n in ref.most_common(10)))
print("  given up by channel:", ", ".join(f"{c}: {n}" for c, n in couldnt.most_common(10)))
print(f"  log lines from: {dict(Counter(m for m, *_ in lg))}")

"""Channel staleness per night (CST), from central.db: each night's full-run hours (crawls per hour at least 60% of
that night's busiest hour), sampled every 5 min. A room's age = minutes since its last fresh crawl ended (stale6h.py's
rule). Prints per night: hours, scrapers, room crawls per hour, the average room age, the median channel's stalest
room, the stalest channel's stalest room."""
import sqlite3, statistics as st
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
CST = timezone(timedelta(hours=-6))
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
ts = lambda s: datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() if s else None
FRESH = ("(COALESCE(c.shops_found, 0) = 0 OR COALESCE(c.shops_logged, 0) + COALESCE(c.shops_known, 0) >= 0.75 * (c.shops_found - "
         "(SELECT COUNT(*) FROM crawl_shops f WHERE f.crawl_id = c.id AND f.outcome IN ('full', 'being_set_up'))))")
rows = db.execute(f"SELECT o.machine, c.channel, c.room, c.started_at, c.finished_at, {FRESH}, COALESCE(c.channel_confirmed, 1) "
                  "FROM crawls c JOIN origin o ON o.tbl='crawls' AND o.central_id=c.id WHERE c.channel BETWEEN 1 AND 40 "
                  "AND c.room BETWEEN 1 AND 20 AND c.started_at >= '2026-11-26T12:00'").fetchall()
cr = sorted((m, ch, rm, ts(s), ts(f), bool(fr) and conf != 0 and f is not None) for m, ch, rm, s, f, fr, conf in rows)
cr.sort(key=lambda r: r[3])
# nights: 12:00 CST to 12:00 CST next day, named by both dates (evening/morning)
hours = defaultdict(Counter); machines = defaultdict(set)
for m, ch, rm, s, f, fr in cr:
    h = int(s // 3600) * 3600
    hours[datetime.fromtimestamp(s - 12 * 3600, CST).date()][h] += 1
    machines[h].add(m)
fresh = sorted((r for r in cr if r[5]), key=lambda r: r[4])
print(f"{'night':<16}{'full-run hours (CST)':<22}{'scrapers':>9}{'crawls/h':>9}{'avg room age':>14}{'median ch stalest':>19}{'worst ch stalest':>18}")
for day in sorted(hours):
    hc = hours[day]
    peak = max(hc.values())
    full = sorted(h for h, n in hc.items() if n >= 0.6 * peak)
    if not full:
        continue
    t0, t1 = full[0], full[-1] + 3600
    samp = [t0 + i * 300 for i in range(int((t1 - t0) / 300) + 1)]
    last, k, avg, med, worst = {}, 0, [], [], []
    for t in samp:
        while k < len(fresh) and fresh[k][4] <= t:
            last[(fresh[k][1], fresh[k][2])] = fresh[k][4]; k += 1
        ages = {(ch, rm): (t - last.get((ch, rm), t0 - 3 * 3600)) / 60 for ch in range(1, 41) for rm in range(1, 21)}
        avg.append(st.mean(ages.values()))
        stalest = [max(ages[(ch, rm)] for rm in range(1, 21)) for ch in range(1, 41)]
        med.append(st.median(stalest)); worst.append(max(stalest))
    nm = st.median(len(machines[h]) for h in full)
    rate = sum(hc[h] for h in full) / len(full)
    span = f"{datetime.fromtimestamp(t0, CST):%H:%M}-{datetime.fromtimestamp(t1, CST):%H:%M}"
    print(f"{day:%m-%d}/{day + timedelta(days=1):%d}        {span:<22}{nm:>9.0f}{rate:>9.0f}{st.mean(avg):>11.1f} min{st.median(med):>15.1f} min{st.median(worst):>14.1f} min")

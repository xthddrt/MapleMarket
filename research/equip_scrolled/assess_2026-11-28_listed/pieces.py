import sys, json
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
now = json.load(open(f"{S}/store_now.json"))
D = lambda t: datetime.fromtimestamp(t).strftime("%m-%d %H:%M")
for it in now:
    if not it["key"]: continue
    iid, k = it["item_id"], json.dumps(it["key"])
    g = G[iid].get(k)
    allk = G[iid]
    print("=" * 110)
    print(f"{it['name']}  key {k}  OUR LIST {it['price']:,}")
    tot_sales = sum(len(v["sales"]) for v in allk.values()); s7 = sum(1 for v in allk.values() for s in v["sales"] if s[0] > END - 7 * DAY)
    print(f"  the item, any stats: {len(allk)} stat groups, {tot_sales} sales in 18 days ({s7} in the last 7)")
    if g is None:
        print("  NO identical group in the data"); continue
    sa = g["sales"]
    w = lambda dd: [s for s in sa if s[0] > END - dd * DAY]
    print(f"  identical sales: {len(sa)} in 18 d; last 14 d {len(w(14))}, 7 d {len(w(7))}, 3 d {len(w(3))}, 1 d {len(w(1))}")
    if sa:
        ps = [s[1] for s in sa]
        print(f"    prices: median all {st.median(ps):,.0f}; last 7 d {st.median([s[1] for s in w(7)]) if w(7) else 0:,.0f}; min {min(ps):,} max {max(ps):,}")
        print("    last sales: " + "; ".join(f"{D(s[0])} {s[1]:,} ({s[2]})" for s in sa[-12:]))
        # by week
        for lo, hi, lab in ((18, 12, "11-10..15"), (12, 6, "11-16..21"), (6, 0, "11-22..28")):
            x = [s[1] for s in sa if END - lo * DAY < s[0] <= END - hi * DAY]
            if x: print(f"    {lab}: {len(x)} sales, median {st.median(x):,.0f}")
    # copies listed
    cop = g["copies"]
    rows = []
    for ser, sight in cop.items():
        for (seller, first, last, p0, p1, n) in stints(sight):
            sold = next((s for s in sa if s[3] == ser and s[2] == seller and first - 3600 <= s[0] <= last + 3 * DAY), None) if not ser.startswith("?") else None
            rows.append((seller, first, last, p0, p1, n, ser, sold))
    live = [r for r in rows if r[2] > END - 1 * DAY and r[0] != "Brahma" and not r[7]]
    print(f"  identical copies listed by others in the last day of data ({len(live)}):")
    for r in sorted(live, key=lambda r: r[4])[:12]:
        print(f"    {r[4]:>10,} {r[0]:14s} listed since {D(r[1])} ({(r[2]-r[1])/DAY:.1f} d seen){'' if r[3]==r[4] else f', was {r[3]:,}'}")
    ours = [r for r in rows if r[0] == "Brahma"]
    for r in ours:
        print(f"  OURS seen {D(r[1])} .. {D(r[2])} ({r[5]} sightings): {r[3]:,} -> {r[4]:,}")
    # how long identical copies took to sell / share sold
    done = [r for r in rows if r[0] != "Brahma" and r[1] < END - 3 * DAY]
    soldr = [r for r in done if r[7]]
    if done:
        tts = sorted((r[7][0] - r[1]) / DAY for r in soldr)
        print(f"  identical listings started 3+ days ago: {len(done)}; seen sold {len(soldr)} ({len(soldr)/len(done):.0%})" + (f"; days listed before the sale: median {st.median(tts):.1f}, 25-75% {tts[len(tts)//4]:.1f}-{tts[3*len(tts)//4]:.1f}" if tts else ""))
        un = [r for r in done if not r[7]]
        if un: print(f"    not seen sold: {len(un)}, listed a median {st.median((r[2]-r[1])/DAY for r in un):.1f} d, asking a median {st.median(r[4] for r in un):,.0f}")
        if soldr: print(f"    sold ones asked a median {st.median(r[7][1] for r in soldr):,.0f}")

"""Channel passes in the window (Q/data.json): how long one takes, how often a channel is passed, and whether the
shops a pass saw being set up predict the deals the channel's NEXT pass finds. out: Q/passes.json"""
import json, collections, statistics as st
Q = "/tmp/claude-1000/s/478660907750/scratchpad/q"
D = json.load(open(f"{Q}/data.json")); T0, T1 = D["T0"], D["t_end"]
V = D["visits"]                 # [t, end, channel, room, machine, crawl id, shop ids, ids not read yet, being_set_up count]
first_seen, prev_room = {}, {}
for v in V:                     # a shop's first sighting
    known = (v[2], v[3]) in prev_room
    fresh = {x for x in v[6] or [] if (v[2], v[3], x) not in first_seen}
    for x in fresh:
        first_seen[(v[2], v[3], x)] = v[0]
    v.append([x for x in v[7] if x in fresh] if known else [])                         # [9] first seen at this visit, not open
    v.append([x for x in v[7] if v[0] - first_seen[(v[2], v[3], x)] < 600] if known else [])   # [10] not open, first seen < 10 min ago
    prev_room[(v[2], v[3])] = v[0]
by_m = collections.defaultdict(list)
for v in V:
    by_m[v[4]].append(v)
passes = []                     # dict(ch, machine, t, end, rooms, shops, new_setup, recent_setup, all_setup)
for m, vs in by_m.items():
    cur = None
    for v in vs:
        if cur is None or v[2] != cur["ch"] or v[0] - cur["end"] > 120:
            cur = dict(ch=v[2], machine=m, t=v[0], end=v[1], rooms=0, shops=0, new_setup=0, recent_setup=0, all_setup=0, setup_rooms=set())
            passes.append(cur)
        cur["end"] = max(v[1], v[0]); cur["rooms"] += 1; cur["shops"] += len(v[6] or [])
        cur["new_setup"] += len(v[9]); cur["recent_setup"] += len(v[10]); cur["all_setup"] += len(v[7])
        if v[10]: cur["setup_rooms"].add(v[3])
for p in passes: p["setup_rooms"] = len(p["setup_rooms"])
passes.sort(key=lambda p: p["t"])
W = [p for p in passes if p["t"] >= T0]
by_ch = collections.defaultdict(list)
for p in W: by_ch[p["ch"]].append(p)
for ps in by_ch.values():
    for a, b in zip(ps, ps[1:]):
        a["next_t"], a["gap"] = b["t"], (b["t"] - a["t"]) / 60
nxt = {}
for m in by_m:                  # a pass's cost: to the same scraper's next pass start
    ps = [p for p in W if p["machine"] == m]
    for a, b in zip(ps, ps[1:]):
        if b["t"] - a["t"] < 600: a["cost"] = b["t"] - a["t"]
cost = [p["cost"] for p in W if "cost" in p]; gaps = [p["gap"] for p in W if "gap" in p]
q = lambda xs, f: sorted(xs)[int(len(xs) * f)]
print(f"window {(T1 - T0) / 3600:.1f} h: passes {len(W):,} by {len({p['machine'] for p in W})} scrapers; a pass with its channel change: median {st.median(cost):.0f} s "
      f"(25% {q(cost, .25):.0f}, 75% {q(cost, .75):.0f}), rooms entered median {st.median(p['rooms'] for p in W):.0f}")
print(f"a channel's time between passes, min: 10% {q(gaps, .1):.1f}  median {q(gaps, .5):.1f}  90% {q(gaps, .9):.1f}  99% {q(gaps, .99):.1f}")
xs = [(p["rooms"], p["cost"]) for p in W if "cost" in p]
n = len(xs); mx = sum(a for a, _ in xs) / n; my = sum(b for _, b in xs) / n
b = sum((a - mx) * (c - my) for a, c in xs) / sum((a - mx) ** 2 for a, _ in xs)
print(f"pass seconds = {my - b * mx:.0f} + {b:.1f} x rooms entered")
live = collections.Counter()
for t in range(int(T0), int(T1), 60):
    live[len({p["machine"] for p in W if p["t"] <= t <= p["t"] + p.get("cost", 90)})] += 1
print("scrapers passing at a random minute:", sorted(live.items()))
# deals at the next pass, by what this pass saw
deals = D["deals"]
for d in deals:                 # the pass that read it; the channel's pass before it
    ps = by_ch[d["ch"]]
    i = max((k for k, p in enumerate(ps) if p["t"] <= d["visit_t"] + 1), default=None)
    d["pass_prev"] = ps[i - 1] if i else None
for key, label in (("new_setup", "shops first seen at this pass, not open"), ("recent_setup", "shops not open, first seen under 10 min ago"), ("all_setup", "all shops listed, not open")):
    print(f"\nby {label}:   passes   share   deals at the channel's next pass   per pass   profit   per pass   missed profit")
    cuts = ((0, 0), (1, 1), (2, 2), (3, 4), (5, 99)) if key != "all_setup" else ((0, 4), (5, 9), (10, 14), (15, 24), (25, 999))
    have = [p for p in W if "gap" in p]
    for a, b_ in cuts:
        g = [p for p in have if a <= p[key] <= b_]
        dd = [d for d in deals if d["pass_prev"] and a <= d["pass_prev"][key] <= b_]
        if g:
            print(f"   {a}-{b_:<4}{len(g):>10,}{len(g) / len(have):>8.0%}{len(dd):>14}{len(dd) / len(g):>24.3f}{sum(d['profit'] for d in dd) / 1e6:>9.1f}M"
                  f"{sum(d['profit'] for d in dd) / len(g) / 1e3:>9.1f}k{sum(d['profit'] for d in dd if d['cls'] == 'missed') / 1e6:>10.1f}M")
ch_deals = collections.Counter(d["ch"] for d in deals); ch_profit = collections.Counter()
for d in deals: ch_profit[d["ch"]] += d["profit"]
top = sorted(by_ch, key=lambda c: -ch_profit[c])
print("\nchannels by deal profit: top 10 of 40 hold", f"{sum(ch_profit[c] for c in top[:10]) / sum(ch_profit.values()):.0%} of the profit, {sum(ch_deals[c] for c in top[:10]) / len(deals):.0%} of the deals;",
      "top 20:", f"{sum(ch_profit[c] for c in top[:20]) / sum(ch_profit.values()):.0%}")
print("channel: deals, new setup shops per pass, pass s  ->", "  ".join(f"{c}: {ch_deals[c]}, {sum(p['new_setup'] for p in by_ch[c]) / len(by_ch[c]):.1f}, {st.median([p.get('cost', 90) for p in by_ch[c]]):.0f}" for c in sorted(by_ch)))
json.dump([{k: v for k, v in p.items() if k != "next_t"} for p in W], open(f"{Q}/passes.json", "w"))

"""One buy trip's store downtime, from the buyer PC's log: close -> trip -> spot -> listing -> open."""
import gzip, json, re, statistics as st
from datetime import datetime
L = [(datetime.fromisoformat(a.replace("Z", "+00:00")).timestamp(), l.rstrip()) for a, l in (json.loads(x) for x in gzip.open("mm_l4.jsonl.gz", "rt"))]
num = lambda s: int(s.replace(",", ""))
cyc, cur = [], None
plan_cost, open_at, up, sales, profit, big = {}, None, 0.0, 0, 0.0, []
for t, s in L:
    m = re.match(r"\s+(equip|scroll|NX|other)\s+(.+?)\s+x(\d+)\s+at\s+([\d,]+) \(fair ([\d,]+), cost ([\d,]+)", s)
    if m: plan_cost[m.group(2).strip()] = num(m.group(6))
    m = re.search(r"our store sold (\d+) x (.+) at ([\d,]+) to ", s)
    if m:
        u, name, p = int(m.group(1)), m.group(2), num(m.group(3))
        sales += u * p; profit += u * (0.97 * p - plan_cost.get(name, 0)); big.append(u * p)
    # the store's standing time
    if s.strip() == "OPENED" or "STORE ALREADY OPEN" in s or "our store stands" in s:
        if open_at is None: open_at = t
    elif any(k in s for k in ("our store closed first", "our store is gone", "the store closed again", "logging out", "store closed: True")):
        if open_at is not None: up += t - open_at; open_at = None
    # a closure for an order, to the store standing again
    if "our store closed first" in s:
        if cur is None: cur = {"close": t, "orders": 0, "nostore": 0, "other": 0, "stopped": 0, "setup": None, "spot": None, "n": None}
    if cur is not None:
        if "=== buy order trip" in s: cur["orders"] += 1
        if "back to waiting for buy orders" in s and "back" not in cur: cur["back"] = t
        if "=== no store now" in s: cur["nostore"] += 1
        if "STOPPED: a buy order came" in s: cur["stopped"] += 1
        if "login limit" in s or "logging out" in s or s.startswith("Started ") or "not in the game" in s: cur["other"] += 1
        m = re.match(r"PLAN: (\d+) listings", s)
        if m: cur["n"] = int(m.group(1))
        m = re.search(r"\[\s*([\d.]+)s\] store window up \(spot, permit, name\) \(([\d.]+)s\)", s)
        if m: cur["spot"] = float(m.group(1))
        m = re.search(r"\[\s*([\d.]+)s\] open \(", s)
        if m: cur["setup"] = float(m.group(1))
        if "our store stands" in s or "STORE ALREADY OPEN" in s:
            cur["stand"] = t; cyc.append(cur); cur = None
if open_at is not None: up += L[-1][0] - open_at
span = L[-1][0] - L[0][0]
print(f"log: {span/3600:.1f} h; store standing {up/3600:.1f} h; sales {sales:,} ({len(big)} sales), profit over cost {profit:,.0f}")
print(f"  a standing hour: {sales/(up/3600):,.0f} of sales, {profit/(up/3600):,.0f} of profit; a standing minute: {sales/(up/60):,.0f} / {profit/(up/60):,.0f}")
b2 = sorted(big)[:-2]
print(f"  without the two biggest sales ({sorted(big)[-2:]}): {sum(b2)/(up/3600):,.0f} of sales a standing hour, {sum(b2)/(up/60):,.0f} a minute")
print(f"\nclosures for a buy order that ended with the store standing again: {len(cyc)}; orders served in them: {sum(c['orders'] for c in cyc)}")
clean = [c for c in cyc if not c["nostore"] and not c["other"]]
nosp = [c for c in cyc if c["nostore"] and not c["other"]]
oth = [c for c in cyc if c["other"]]
q = lambda v: f"median {st.median(v):6.0f} s, mean {st.mean(v):6.0f} s, range {min(v):.0f}-{max(v):.0f}" if v else "none"
print(f"  a spot found at once ({len(clean)}): down {q([c['stand'] - c['close'] for c in clean])}")
print(f"     close -> back from the trip:   {q([c['back'] - c['close'] for c in clean if 'back' in c])}")
print(f"     the store's setup, start->open: {q([c['setup'] for c in clean if c['setup']])}")
print(f"       of it, to the spot and the store window up: {q([c['spot'] for c in clean if c['spot']])}")
print(f"       listings then: {q([c['n'] for c in clean if c['n'] is not None])}".replace(" s,", ",").replace(" s", ""))
per = [(c["setup"] - c["spot"] - 2.5) / c["n"] for c in clean if c["setup"] and c["spot"] and c["n"]]
print(f"       per listing: {st.median(per):.1f} s (median)")
print(f"  no spot at first, tried again later ({len(nosp)}): down {q([c['stand'] - c['close'] for c in nosp])}")
print(f"  with a logout, the login limit or a runner restart in between ({len(oth)}): down {q([c['stand'] - c['close'] for c in oth])}  (not the trip's doing)")
both = clean + nosp
d = [c["stand"] - c["close"] for c in both]
print(f"\nper closure, spot found or not ({len(both)}): mean {st.mean(d):.0f} s = {st.mean(d)/60:.1f} min; per order served: {sum(d)/sum(c['orders'] for c in both):.0f} s")
for lab, rate in (("sales", sales / up), ("sales without the two biggest", sum(b2) / up), ("profit", profit / up)):
    print(f"  worth, at the store's {lab} rate: typical trip ({st.median([c['stand'] - c['close'] for c in clean]):.0f} s) {rate * st.median([c['stand'] - c['close'] for c in clean]):,.0f}; average with the no-spot cases {rate * st.mean(d):,.0f}")
for c in nosp + oth:
    print("   ", datetime.fromtimestamp(c["close"]).strftime("%m-%d %H:%M"), {k: (round(v) if isinstance(v, float) else v) for k, v in c.items() if k not in ("close", "back", "stand")}, f"down {(c['stand']-c['close'])/60:.1f} min")

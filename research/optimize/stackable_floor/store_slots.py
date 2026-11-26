"""Our store, from the buyer PC's log: what stood listed for how long, and what sold (by fair)."""
import gzip, json, re, collections
from datetime import datetime, timezone
P = [json.loads(l) for l in gzip.open("mm_l4.jsonl.gz", "rt")]
lines = [(datetime.fromisoformat(p[1].replace("Z", "+00:00")).timestamp(), p[2].rstrip()) for p in P if p[0] == "P"]
item_re = re.compile(r"^\s+(equip|scroll|NX|other)\s+(.+?)\s+x(\d+)\s+at\s+([\d,]+) \(fair ([\d,]+), cost ([\d,]+)")
sold_re = re.compile(r"our store sold (\d+) x (.+) at ([\d,]+) to ")
n = lambda s: int(s.replace(",", ""))
plan, open_at, stock = {}, None, {}
slot_h = collections.defaultdict(float); sold = collections.defaultdict(lambda: [0, 0, 0]); opens = closes = 0
setup = []; plan_at = None
BANDS = [(0, 10_000, "scroll, fair under 10k"), (10_000, 1e12, "scroll, fair 10k+")]
def key(kind, fair):
    return kind if kind != "scroll" else next(l for a, b, l in BANDS if a <= fair < b)
def close(t):
    global open_at
    if open_at is not None:
        for name, (kind, units, price, fair) in stock.items():
            if units > 0:
                slot_h[key(kind, fair)] += (t - open_at) / 3600
        open_at = None
last_t = lines[0][0]
for t, s in lines:
    if open_at is not None and stock:   # (accrue up to this line, so a sell-out stops its item's clock)
        for name, (kind, units, price, fair) in stock.items():
            if units > 0:
                slot_h[key(kind, fair)] += (t - last_t) / 3600
    last_t = t
    if s.startswith("PLAN:"):
        plan, plan_at = {}, t
    m = item_re.match(s)
    if m and open_at is None:
        plan[m.group(2).strip()] = [m.group(1), int(m.group(3)), n(m.group(4)), n(m.group(5))]
    if s.strip() == "OPENED" or "STORE ALREADY OPEN" in s:
        if open_at is None:
            open_at, opens = t, opens + 1
            if s.strip() == "OPENED": stock = {k: list(v) for k, v in plan.items()}
    elif "our store closed first" in s or "our store is gone" in s or "the store closed again" in s or "logging out" in s:
        if open_at is not None: closes += 1
        open_at = None
    m = sold_re.search(s)
    if m:
        u, name, price = int(m.group(1)), m.group(2), n(m.group(3))
        e = stock.get(name)
        k = key(e[0], e[3]) if e else "not in the plan read"
        sold[k][0] += 1; sold[k][1] += u; sold[k][2] += u * price
        if e: e[1] -= u
span = (lines[-1][0] - lines[0][0]) / 3600
print(f"log span {span:.1f} h; store opened {opens} times")
print(f"{'':26} {'slot-hours':>10} {'sales':>6} {'units':>6} {'mesos':>11} {'hours per sale':>14}")
for k in sorted(set(slot_h) | set(sold)):
    s = sold[k]
    print(f"{k:26} {slot_h[k]:10.1f} {s[0]:6} {s[1]:6} {s[2]:11,} {slot_h[k]/s[0] if s[0] else float('nan'):14.1f}")
tot_h = sum(slot_h.values()); tot_s = sum(v[0] for v in sold.values())
print(f"{'all':26} {tot_h:10.1f} {tot_s:6} {sum(v[1] for v in sold.values()):6} {sum(v[2] for v in sold.values()):11,} {tot_h/max(tot_s,1):14.1f}")
# time per listing added, and the spot search
added = [float(m.group(1)) for t, s in lines for m in [re.search(r"ADDED .*\((\d+\.\d)s\)$", s)] if m]
up = [float(m.group(1)) for t, s in lines for m in [re.search(r"store window up \(spot, permit, name\) \((\d+\.\d)s\)", s)] if m]
import statistics as st
print(f"adding one listing: median {st.median(added):.1f} s (n {len(added)}); finding a spot and putting the store up: median {st.median(up):.0f} s, mean {st.mean(up):.0f} s (n {len(up)})")
plans = [int(m.group(1)) for t, s in lines for m in [re.match(r"PLAN: (\d+) listings", s)] if m]
print("listings per opening:", collections.Counter(plans).most_common(), "mean", round(st.mean(plans), 1))

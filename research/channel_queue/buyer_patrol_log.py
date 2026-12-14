"""The buyer's patrol from a trader's crawl logs (python buyer_patrol_log.py crawl_*.log): stops, rooms, shops read first, time shares."""
import re, sys
from datetime import datetime
files = sys.argv[1:]
day = "2026-12-13"
T = lambda s: datetime.fromisoformat(f"{day}T{s}").timestamp()
stops = []      # dict per stop
cur = None
order_trips = []
first_t = last_t = None
for f in files:
    for line in open(f, errors="replace"):
        m = re.match(r"=== the buyer's patrol, (\d\d:\d\d:\d\d): channel (\d+) rooms \[([^\]]*)\] \((\d+) shops seen being set up (\d+)-(\d+) s ago\)", line)
        if m:
            cur = {"t": T(m[1]), "ch": int(m[2]), "rooms_planned": len(m[3].split(",")), "due": int(m[4]), "rooms": 0,
                   "logged": 0, "before": 0, "setup": 0, "notopen": 0, "full": 0, "shops": 0, "dur": None, "cut": False}
            stops.append(cur)
            first_t = first_t or cur["t"]
            continue
        if cur is not None:
            m = re.match(r"Done: (\d+) of (\d+) shops logged, (\d+) read before \(skipped\), (\d+) didn't open, (\d+) full", line)
            if m:
                cur["rooms"] += 1; cur["logged"] += int(m[1]); cur["shops"] += int(m[2]); cur["before"] += int(m[3])
                cur["notopen"] += int(m[4]); cur["full"] += int(m[5])
                continue
            if "is still being set up (the server's list); not clicked" in line:
                cur["setup"] += 1
            m = re.match(r"=== the buyer's patrol done \((\d+) s\)(.*)", line)
            if m:
                cur["dur"] = int(m[1]); cur["cut"] = "order" in m[2]; cur = None
        m = re.match(r"=== buy order trip, (\d\d:\d\d:\d\d)", line)
        if m:
            order_trips.append(T(m[1]))
        m = re.match(r".*?(\d\d:\d\d:\d\d)", line)
last = stops[-1]
span = (last["t"] + (last["dur"] or 0) - first_t) / 3600
done = [s for s in stops if s["dur"] is not None]
S = lambda k: sum(s[k] for s in done)
print(f"window {datetime.fromtimestamp(first_t):%H:%M:%S} - {datetime.fromtimestamp(last['t']):%H:%M:%S}: {span*60:.0f} min")
print(f"stops {len(done)} ({len(done)/span:.0f}/h), cut by an order {sum(s['cut'] for s in done)}; order trips {len(order_trips)}")
print(f"time patrolling {S('dur')/60:.1f} min = {S('dur')/span/36:.0f}% of the span; mean stop {S('dur')/len(done):.1f} s, "
      f"{S('rooms')/len(done):.2f} rooms a stop, {S('dur')/max(1,S('rooms')):.1f} s a room (channel change included)")
print(f"rooms entered {S('rooms')} ({S('rooms')/span:.0f}/h); shops in them {S('shops')} ({S('shops')/span:.0f}/h)")
print(f"read first by the patrol (logged): {S('logged')} = {S('logged')/span:.0f}/h; read before (skipped) {S('before')}; "
      f"still being set up {S('setup')}; didn't open {S('notopen')}; full {S('full')}")
print(f"due set-up shops named at the stops: {S('due')} ({S('due')/span:.0f}/h)")
import collections
print("stops by due shops:", sorted(collections.Counter(min(s['due'], 8) for s in done).items()))
gaps = [b["t"] - (a["t"] + a["dur"]) for a, b in zip(done, done[1:])]
print(f"gap between stops: median {sorted(gaps)[len(gaps)//2]:.0f} s")

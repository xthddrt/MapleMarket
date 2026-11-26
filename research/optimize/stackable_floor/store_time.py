import gzip, json, re, statistics as st
from datetime import datetime
P = [json.loads(l) for l in gzip.open("mm_l4.jsonl.gz", "rt")]
lines = [(datetime.fromisoformat(p[1].replace("Z", "+00:00")).timestamp(), p[2].rstrip()) for p in P if p[0] == "P"]
open_at, up, sales, cyc, closed_at, n_list = None, 0.0, 0, [], None, None
for t, s in lines:
    m = re.match(r"PLAN: (\d+) listings", s)
    if m: n_list = int(m.group(1))
    if s.strip() == "OPENED" or "STORE ALREADY OPEN" in s:
        if open_at is None: open_at = t
        if closed_at is not None: cyc.append((t - closed_at, n_list)); closed_at = None
    elif "our store closed first" in s or "our store is gone" in s or "the store closed again" in s or "logging out" in s:
        if open_at is not None: up += t - open_at; open_at = None
        if "closed first" in s and closed_at is None: closed_at = t
    m = re.search(r"our store sold (\d+) x .+ at ([\d,]+) to ", s)
    if m: sales += int(m.group(1)) * int(m.group(2).replace(",", ""))
if open_at is not None: up += lines[-1][0] - open_at
span = lines[-1][0] - lines[0][0]
print(f"span {span/3600:.1f} h, store standing {up/3600:.1f} h ({100*up/span:.0f}%), sales {sales:,} = {sales/(up/3600):,.0f} per standing hour")
print(f"order close -> standing again: n {len(cyc)}, median {st.median(c for c, n in cyc)/60:.1f} min, mean {st.mean(c for c, n in cyc)/60:.1f} min")
for lo, hi in ((0, 4), (4, 7), (7, 99)):
    v = [c for c, n in cyc if n is not None and lo <= n < hi]
    if v: print(f"   with {lo}-{hi-1} listings: n {len(v)}, median {st.median(v)/60:.1f} min")
lim = sum("login limit" in s for t, s in lines); print("lines naming the login limit:", lim)
for t, s in lines:
    if "login limit" in s or "hours in the game" in s or "16 h" in s:
        print("  ", datetime.fromtimestamp(t).strftime("%m-%d %H:%M"), s[:170]); break

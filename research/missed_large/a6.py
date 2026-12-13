# (1) Does the seller's earlier stock predict a 250k+ deal? top-slice capture. (2) The buyer's busy share. (3) Is a patrol
# drawing jobs now? (4) Items that show up again and again among the large misses (a wrong fair?).
import sys, json, collections, bisect
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
NOW = ts("2026-12-13T19:25:00Z")
R = json.load(open(D + "instances.json")); stock = json.load(open(D + "stock.json")); deals = json.load(open(D + "deals.json"))
shops = {}
for name in ("crawls_1209", "crawls_25h"):
    for s in json.load(open(D + f"shops_{name}.json"))["shops"]:
        if not s["edge"]: shops[(name, s["first"], s["channel"], s["room"])] = s["owner"]
for r in R:
    sid = shops.get((r["win"], r["t0"], r["channel"], r["room"])); st = [x for x in stock.get(str(sid), ()) if x[0] < r["t0"] - 120]
    r["top"] = st[-1][1] if st else None; r["n1m"] = st[-1][2] if st else None; r["n300"] = st[-1][3] if st else None; r["items"] = st[-1][4] if st else None
    r["topmax"] = max((x[1] for x in st), default=None)
S = [r for r in R if r["setup"]]
def lift(title, key, rows=S):
    base = sum(r["big"] for r in rows) / len(rows); g = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
    for r in rows:
        x = g[key(r)]; x[0] += 1; x[1] += r["big"]; x[2] += r["big_ep"]; x[3] += r["big_missed"]
    print(f"\n{title} (share of set-up shops | 250k+ shops | per 1,000 | lift | large missed M)")
    for k, (n, b, ep, ms) in sorted(g.items(), key=lambda kv: str(kv[0])):
        print(f"   {str(k)[:30]:30s} {100*n/len(rows):5.1f}% | {b:3d} | {1000*b/n:5.2f} | x{(b/n)/base:4.1f} | {ms/1e6:5.1f}")
lift("dearest item in the seller's last shop we read", lambda r: "a unknown" if r["top"] is None else "b under 300k" if r["top"] < 3e5 else "c 300k-1M" if r["top"] < 1e6 else "d 1-3M" if r["top"] < 3e6 else "e 3-10M" if r["top"] < 1e7 else "f 10M+")
lift("items at 1M+ in the seller's last shop", lambda r: "a unknown" if r["n1m"] is None else "b 0" if r["n1m"] == 0 else "c 1-2" if r["n1m"] <= 2 else "d 3-7" if r["n1m"] <= 7 else "e 8+")
lift("items in the seller's last shop", lambda r: "a unknown" if r["items"] is None else "b 1-3" if r["items"] <= 3 else "c 4-9" if r["items"] <= 9 else "d 10-15" if r["items"] <= 15 else "e 16")
def capture(name, score, rows=S):
    rk = sorted(rows, key=lambda r: -score(r)); tb = sum(r["big"] for r in rows); tm = sum(r["big_missed"] for r in rows); out = []
    for p in (0.01, 0.05, 0.10, 0.25, 0.50):
        q = rk[:int(p * len(rk))]; out.append(f"top {100*p:g}%: {100*sum(r['big'] for r in q)/tb:3.0f}% / {100*sum(r['big_missed'] for r in q)/tm:3.0f}%")
    print(f"   {name:44s} " + " | ".join(out))
print("\nshare of the 250k+ deal shops / of the large missed mesos in the best-ranked slice of set-up shops:")
import random; random.seed(1)
capture("random order", lambda r: random.random())
capture("dearest item in the seller's last shop", lambda r: r["top"] or 0)
capture("dearest item ever seen from the seller", lambda r: r["topmax"] or 0)
capture("items at 1M+ in the last shop", lambda r: r["n1m"] or 0)
capture("few earlier sessions first", lambda r: -r["sessions"])
capture("dear stock x few sessions", lambda r: (r["top"] or 3e5) / (5 + r["sessions"]))
for w in ("crawls_1209", "crawls_25h"): capture(f"  dearest item, {w} only", lambda r: r["top"] or 0, [r for r in S if r["win"] == w])
# (2) the buyers' busy share
O = [d for d in deals if d["src"] == "order" and d["t"] >= NOW - 7 * 86400 and d.get("claimed") and d.get("done")]
busy = collections.defaultdict(float); trips = collections.Counter()
for d in O:
    dur = d["done"] - d["claimed"]
    if 0 < dur < 900: busy[cst(d["claimed"], "%m-%d")] += dur; trips[cst(d["claimed"], "%m-%d")] += 1
print("\nbuyers: trips a day and time on trips (claimed -> done), all buyer accounts together:", {k: (trips[k], f"{busy[k]/60:.0f} min", f"{100*busy[k]/86400:.1f}% of the day") for k in sorted(busy)})
dd = sorted(d["done"] - d["claimed"] for d in O if 0 < d["done"] - d["claimed"] < 900); print(f"a trip: median {dd[len(dd)//2]:.0f} s, 90% {dd[int(.9*len(dd))]:.0f} s")
# (3) patrol
su = json.load(open(D + "setup_shops.json")); la = [x for x in su if x.get("looked_at")]
print(f"\nserver's set-up list now: {len(su)} shops; handed to a patrol (looked_at set): {len(la)}; newest hand-out: {max((x['looked_at'] for x in la), default='never')}; newest sighting: {max(x['last_seen'] for x in su)}")
# (4) repeat items among the large misses
miss = [d for d in deals if d["src"] == "noorder" and d["ep"] >= BIG and d["t"] >= NOW - 7 * 86400 and "sold before" in d["outcome"]]
by = collections.defaultdict(list)
for d in miss: by[d["item"]].append(d)
print(f"\nlarge no-orders: {len(miss)} ({sum(d['ep'] for d in miss)/1e6:.0f}M) over {len(by)} items; items seen 3+ times:")
for it, v in sorted(by.items(), key=lambda kv: -sum(d["ep"] for d in kv[1])):
    if len(v) >= 3:
        r = sorted(d["each"] / d["fair"] for d in v)
        print(f"   {str(it)[:36]:36s} {len(v):2d} times, {sum(d['ep'] for d in v)/1e6:5.1f}M, price / fair: {r[0]:.2f} .. {r[len(r)//2]:.2f} .. {r[-1]:.2f}, sellers {len({d['seller'] for d in v})}, kind {v[0]['kind']}")
r = sorted(d["each"] / d["fair"] for d in miss); print("price / fair of all large no-orders: 10% {:.2f}, median {:.2f}, 90% {:.2f}; under 0.25 of fair: {} deals, {:.0f}M".format(
    r[len(r)//10], r[len(r)//2], r[9*len(r)//10], sum(1 for d in miss if d["each"] / d["fair"] < 0.25), sum(d["ep"] for d in miss if d["each"] / d["fair"] < 0.25) / 1e6))
bo = [d for d in deals if d["src"] == "order" and d["outcome"] == "bought" and d["ep"] >= BIG and d["t"] >= NOW - 7 * 86400 and d["fair"]]
rb = sorted(d["each"] / d["fair"] for d in bo); print("price / fair of the large deals we bought: 10% {:.2f}, median {:.2f}, 90% {:.2f}; under 0.25 of fair: {}".format(rb[len(rb)//10], rb[len(rb)//2], rb[9*len(rb)//10], sum(1 for x in rb if x < 0.25)))

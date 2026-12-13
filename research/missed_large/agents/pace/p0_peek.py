# Peek at the structures (no heavy load).
import sys, json, collections, gzip, itertools
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
ws = json.load(open(D + "winstats.json"))
for name, w in ws.items():
    hs = sorted(w["hours"], key=int)
    print(name, cst(w["w0"]), cst(w["w1"]), "hours", len(hs), "first", cst(int(hs[0]) * 3600), "last", cst(int(hs[-1]) * 3600))
    print("  sample hour", hs[3], w["hours"][hs[3]])
deals = json.load(open(D + "deals.json"))
print("deals", len(deals)); print("keys order:", sorted(deals[-2000].keys()) if deals[-2000]["src"] == "order" else "")
o = [d for d in deals if d["src"] == "order"][-1]; n = [d for d in deals if d["src"] == "noorder"][-1]
def anon(d): return {k: ("<hidden>" if k in ("seller", "seller_id", "buyer") else v) for k, v in d.items()}
print("order sample:", anon(o)); print("noorder sample:", anon(n))
print("outcomes:", collections.Counter(d["outcome"] for d in deals).most_common(40))
print("win:", collections.Counter((d["win"], d["cls"]) for d in deals).most_common())
V = json.load(open(D + "order_verdicts.json"))
print("verdicts", len(V), "keys", sorted(V[-1].keys()))
v = dict(V[-1]); 
for k in ("others",): v[k] = "<hidden %s>" % type(v.get(k)).__name__
print(v)
print(collections.Counter(x["verdict"] for x in V).most_common())
T = json.load(open(D + "order_tries.json")); print("tries", len(T), sorted(T[-1].keys()) if isinstance(T, list) else type(T))
t = dict(T[-1]) if isinstance(T, list) else None; print({k: (v if k not in ("seller", "others", "account", "by") else "<hidden>") for k, v in (t or {}).items()})
with gzip.open(D + "scans_all.csv.gz", "rt") as f:
    for r in itertools.islice(f, 2): print("scan row cols:", len(r.split(",")), [("<h>" if i in (5, 6) else x) for i, x in enumerate(r.strip().split(","))])
with gzip.open(D + "crawls_25h.csv.gz", "rt") as f:
    seen = set()
    for r in f:
        if r[0] not in seen:
            seen.add(r[0]); c = r.strip().split(","); print("crawl row", c[0], len(c), c[:5] + ["..."] + c[6:9] if c[0] == "S" else c)
        if len(seen) == 2: break
tr = json.load(open(D + "traders.json")); print("traders:", type(tr), len(tr)); 
su = json.load(open(D + "setup_shops.json")); print("setup shops:", len(su), sorted(su[0].keys()))

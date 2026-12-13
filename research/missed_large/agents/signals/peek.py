# Shapes of the derived tables and what the venv offers (nothing written).
import sys, json, collections, os
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
for m in ("numpy", "sklearn", "scipy", "pandas"):
    try: __import__(m); print(m, "yes", __import__(m).__version__)
    except Exception as e: print(m, "NO", e)
R = json.load(open(D + "instances.json"))
print("instances", len(R), "keys", sorted(R[0]))
print(R[0]); print(R[len(R) // 2])
c = collections.Counter((r["win"], r["setup"]) for r in R); print(c)
S = [r for r in R if r["setup"]]
for w in ("crawls_1209", "crawls_25h"):
    q = [r for r in S if r["win"] == w]
    print(w, "set-up", len(q), "deal", sum(r["deal"] for r in q), "big", sum(r["big"] for r in q), f"big_ep {sum(r['big_ep'] for r in q)/1e6:.1f}M missed {sum(r['big_missed'] for r in q)/1e6:.1f}M",
          "t0", cst(min(r["t0"] for r in q)), cst(max(r["t0"] for r in q)), "never read", sum(r["first_read"] is None for r in q))
    q = [r for r in R if r["win"] == w and not r["setup"]]
    print("   not set-up", len(q), "deal", sum(r["deal"] for r in q), "big", sum(r["big"] for r in q), f"big_ep {sum(r['big_ep'] for r in q)/1e6:.1f}M missed {sum(r['big_missed'] for r in q)/1e6:.1f}M")
del R, S
w = json.load(open(D + "shops_crawls_25h.json")); print("shops keys", sorted(w["shops"][0]), cst(w["w0"]), cst(w["w1"]), len(w["shops"]))
ex = [s for s in w["shops"] if s["deals"]][:3]
for s in ex: s = dict(s); s["owner"] = "x"; s["title"] = "(" + str(len(s["title"])) + " chars)"; print(s)
ttl = collections.Counter(s["title"] for s in w["shops"]); print("distinct titles", len(ttl), "empty", ttl.get("", 0))
del w
st = json.load(open(D + "stock.json")); print("stock sellers", len(st)); k = next(iter(st)); print(st[k][:3])
mx = max(x[0] for v in st.values() for x in v); mn = min(x[0] for v in st.values() for x in v); print("stock from", cst(mn), "to", cst(mx)); del st
se = json.load(open(D + "sellers.json")); print("sellers", len(se), "sessions", sum(len(v) for v in se.values())); del se
dl = json.load(open(D + "deals.json")); print("deals", len(dl), sorted(dl[0])); print(collections.Counter(d["src"] for d in dl))
print("with seller_id", sum(d["seller_id"] is not None for d in dl), "noorder with id", sum(d["seller_id"] is not None for d in dl if d["src"] == "noorder"))
print("outcomes", collections.Counter(d["outcome"] for d in dl).most_common(30))
print("win/cls", collections.Counter((d["win"], d["cls"]) for d in dl if d["win"]).most_common())
for p in ("/home/bob/MapleMarket/central/central.db",):
    print(p, os.path.getsize(p) / 1e9 if os.path.exists(p) else "missing")

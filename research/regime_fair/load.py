"""extract_pts.py's lines into one sorted file of arrays (pts.npz), the traded non-equipment items only.
    python load.py <repo> <feed items.json> <out.npz> <lines.csv.gz> [more.csv.gz ...]"""
import gzip
import json
import sys
from array import array

import numpy as np

repo, feed, out = sys.argv[1:4]
sys.path.insert(0, repo)
import fair_formula as F  # noqa: E402
import trade_items  # noqa: E402

items = {r["item_id"] for r in json.load(open(feed))["items"] if r["kind"] != "equip piece" and not trade_items.not_traded(r["item_id"])}
S = {k: array(c) for k, c in (("id", "q"), ("item", "q"), ("t", "q"), ("pe", "d"), ("qty", "q"), ("sk", "q"), ("shop", "q"), ("lid", "q"), ("exp", "b"))}
Q = {k: array(c) for k, c in (("id", "q"), ("item", "q"), ("t", "q"), ("pe", "d"), ("sk", "q"), ("exp", "b"))}
L_id, L_pos, perm = array("q"), array("q"), set()
for path in sys.argv[4:]:
    for line in gzip.open(path, "rt"):
        p = line.rstrip("\n").split(",")
        if p[0] == "Q":
            item = int(p[2])
            if item in items:
                for k, v in zip(("id", "item", "t", "pe", "sk", "exp"), (int(p[1]), item, int(p[3]), float(p[4]), int(p[5]), int(p[6]))):
                    Q[k].append(v)
        elif p[0] == "L":
            L_id.append(int(p[1])), L_pos.append(int(p[2]))
        elif p[0] == "S":
            item = int(p[2])
            if item in items:
                for k, v in zip(("id", "item", "t", "pe", "qty", "sk", "shop", "lid", "exp"),
                                (int(p[1]), item, int(p[3]), float(p[4]), int(float(p[5])), int(p[6]), int(p[7]), int(p[8]), int(p[9]))):
                    S[k].append(v)
        elif p[0] == "P":
            perm.add(int(p[1]))
    print(path, len(S["id"]), "sales", len(Q["id"]), "quotes", flush=True)
S = {k: np.frombuffer(v, dtype=v.typecode) for k, v in S.items()}
Q = {k: np.frombuffer(v, dtype=v.typecode) for k, v in Q.items()}
L_id, L_pos = np.frombuffer(L_id, dtype="q"), np.frombuffer(L_pos, dtype="q")
o = np.argsort(L_id)
L_id, L_pos = L_id[o], L_pos[o]
j = np.clip(np.searchsorted(L_id, S["lid"]), 0, max(len(L_id) - 1, 0))
pos = np.where((S["lid"] > 0) & (L_id[j] == S["lid"]), L_pos[j], -1)
slot = np.where(pos >= 0, (S["sk"] * 1_000_003 + S["shop"]) * 1009 + pos, 0)     # (0: no slot known)
permv = np.array(sorted(perm), dtype="q")
cap = np.array([F.PRICE_MAX.get(int(i), np.inf) for i in S["item"]])
ks = ~((S["exp"] == 1) & np.isin(S["item"], permv)) & (S["pe"] > 0) & (S["pe"] <= cap) & (S["t"] > 0)
capq = np.array([F.PRICE_MAX.get(int(i), np.inf) for i in np.unique(Q["item"])])
capq = capq[np.searchsorted(np.unique(Q["item"]), Q["item"])]
kq = ~((Q["exp"] == 1) & np.isin(Q["item"], permv)) & (Q["pe"] > 0) & (Q["pe"] <= capq) & (Q["t"] > 0)
os_ = np.lexsort((S["id"][ks], S["t"][ks], S["item"][ks]))
oq = np.lexsort((Q["id"][kq], Q["t"][kq], Q["item"][kq]))
np.savez(out, s_item=S["item"][ks][os_], s_t=S["t"][ks][os_], s_lp=np.log10(S["pe"][ks][os_]), s_qty=S["qty"][ks][os_],
         s_sk=S["sk"][ks][os_], s_slot=slot[ks][os_], q_item=Q["item"][kq][oq], q_t=Q["t"][kq][oq],
         q_lp=np.log10(Q["pe"][kq][oq]).astype("f4"), q_sk=Q["sk"][kq][oq])
print(f"kept {ks.sum():,} sales and {kq.sum():,} quotes of {len(np.unique(S['item'][ks])):,} items; "
      f"{np.datetime64(int(S['t'][ks].min()), 'ms')} to {np.datetime64(int(S['t'][ks].max()), 'ms')}")

import sys; sys.path.insert(0, "/home/bob/MapleMarket")
"""Shared: the pulled market data by item and identical-copy group."""
import json, collections, statistics as st
from datetime import datetime
import equip_feed as EF
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
T = lambda s: datetime.fromisoformat(s).timestamp()
d = json.load(open(f"{S}/market.json"))
END = max(T(r[7]) for r in d["listings"])
DAY = 86400.0
K = lambda stats: json.dumps(EF.copy_key(stats)) if stats else None
_kc = {}
def key(stats):
    if stats not in _kc: _kc[stats] = K(stats)
    return _kc[stats]
# item -> key -> {"sales": [(t, price, seller, serial)], "copies": {(serialkey or seller): [(t, price, seller)]}}
G = collections.defaultdict(lambda: collections.defaultdict(lambda: {"sales": [], "copies": collections.defaultdict(list)}))
for _id, iid, price, sold, stats, serial, upg, at, seller, ch, room, sess in d["listings"]:
    k = key(stats)
    if k is None or k == "null": continue
    G[iid][k]["copies"][EF.serial_key(serial) or f"?{seller}"].append((T(at), price, seller))
for iid, price, seller, stats, serial, sold_after, seen_at, ch, room in d["sales"]:
    k = key(stats)
    if k is None or k == "null" or not seen_at: continue
    G[iid][k]["sales"].append((T(seen_at), price, seller, EF.serial_key(serial)))
for iid in G:
    for k in G[iid]:
        G[iid][k]["sales"].sort()
        for c in G[iid][k]["copies"].values(): c.sort()
def stints(sight):
    """A copy's sightings split by seller: [(seller, first, last, first price, last price, n)]."""
    out = []
    for t, p, s in sight:
        if out and out[-1][0] == s and t - out[-1][2] < 3 * DAY:
            o = out[-1]; out[-1] = (s, o[1], t, o[3], p, o[5] + 1)
        else:
            out.append((s, t, t, p, p, 1))
    return out

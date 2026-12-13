# Lean build (under 900 MB): every deal (an offer the buy rule takes: ordered, or already sold when we read the shop) tied
# to the shop read that found it and, inside the two days that still have room-visit history, to our earlier sightings of
# that shop instance. Also every shop instance of those two days, each seller's shop sessions over the month, and the
# fleet's room-visit pace by hour. Outputs in ml.D: deals.json, shops_<window>.json, sellers.json, winstats.json.
import sys, json, collections, bisect, gzip, csv
from array import array
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
NOW = ts("2026-12-13T19:25:00Z"); T0 = NOW - 8 * 86400
def kind_of(i):
    if i is None: return "?"
    if i // 10000 in (207, 233): return "stars"
    if i // 10000 == 204: return "stat scroll"
    if i // 1000000 == 1: return "equipment"
    if i // 1000000 == 5: return "NX"
    return "etc" if i // 1000000 == 4 else "use"
# --- deals: every order since 11-12, every no-order since 12-05
deals = []
for o in orders():
    deals.append({"src": "order", "id": o["id"], "t": o["seen"] or o["created"], "ep": o["ep"], "kind": kind_of(o["item_id"]), "item_id": o["item_id"],
                  "item": o["item_name"], "each": (o["price"] or 0) / (o["bundle_size"] or 1), "units": o["units"], "fair": o["fair"], "seller": o["seller"],
                  "seller_id": o["seller_id"], "channel": o["channel"], "room": o["room"], "outcome": o["outcome"], "purpose": o["purpose"], "machine": o["machine"],
                  "created": o["created"], "claimed": o["claimed"], "entered": o["entered"], "bought": o["bought"], "done": o["done"],
                  "buyer": o["claimed_by"] or o["for_account"], "sold_after_s": o["sold_after_s"], "result": (o["result"] or "")[:90], "detail": o["detail"]})
cut = ts("2026-12-09T16:17:00Z")
for e in edge():
    no = bool(e["why"]) or (e["first_seen"] < cut and e["sold_at"] is not None and abs(e["sold_at"] - e["first_seen"]) < 1)
    if not no: continue                               # (read unsold: it is in the orders)
    deals.append({"src": "noorder", "id": e["rid"], "t": e["first_seen"], "ep": e["ep"], "kind": e["kind"], "item_id": e["item_id"], "item": e["name"],
                  "each": e["each"], "units": e["units"], "fair": e["fair"], "seller": e["seller"], "seller_id": None, "channel": e["channel"], "room": e["room"],
                  "outcome": "no order: " + (e["why"] or "sold before we read it")[:26]})
names = {(d["seller"] or "").lower() for d in deals}
print("deals", len(deals), collections.Counter(d["src"] for d in deals), "seller names", len(names), flush=True)
# --- the two days of room visits
WIN = {}
for name in ("crawls_1209", "crawls_25h"):
    vis = collections.defaultdict(lambda: array("d")); inst = {}; hours = collections.defaultdict(set); nvis = collections.Counter(); w0 = w1 = None
    for r in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
        if r[0] == "C":
            t = ts(r[2]); vis[(int(r[4]), int(r[5]))].append(t); h = int(t // 3600); hours[h].add(r[10]); nvis[h] += 1
            w0 = t if w0 is None else min(w0, t); w1 = t if w1 is None else max(w1, t)
        elif r[3] and r[4]:
            inst[(int(r[1]), int(r[3]), int(r[4]))] = [int(r[2]), r[5], ts(r[6]), ts(r[7]), int(r[8]), array("d", [ts(x) for x in r[9].split("|")[:16] if x])]
    gaps = collections.defaultdict(lambda: [0] * 41)
    for k in vis:
        v = array("d", sorted(vis[k])); vis[k] = v
        for i in range(1, len(v)): gaps[int(v[i] // 3600)][min(int((v[i] - v[i - 1]) // 30), 40)] += 1
    allt = sorted(x for v in vis.values() for x in v); w0 = allt[len(allt) // 500]; del allt   # (a few stray rows carry an old clock)
    WIN[name] = {"vis": vis, "inst": inst, "w0": w0, "w1": w1,
                 "hours": {h: {"visits": nvis[h], "machines": len(hours[h]), "gaps30s": gaps[h]} for h in sorted(nvis)}}
    print(name, cst(w0), "->", cst(w1), "rooms", len(vis), "instances", len(inst), flush=True)
instkeys = set().union(*[set(w["inst"]) for w in WIN.values()])
# --- one pass over the month's shop reads
first_read = {}; sessions = {}; lastkey = {}; by_name = collections.defaultdict(list); name_id = collections.defaultdict(collections.Counter); n = 0
for (sid_, t, ch, room, seller, sid, shop, machine) in scans():
    n += 1
    if sid is not None:
        k2 = (ch, shop)
        if lastkey.get(sid) != k2:
            lastkey[sid] = k2; a = sessions.get(sid)
            if a is None: sessions[sid] = a = array("d")
            a.append(t)
        k = (ch, sid, shop)
        if k in instkeys and k not in first_read: first_read[k] = t
    nm = (seller or "").lower()
    if nm in names:
        if sid is not None: name_id[nm][sid] += 1
        if t >= T0 - 86400: by_name[(ch, room, nm)].append((t, sid_, sid, shop, machine))
del lastkey
print("scans", n, "sellers with sessions", len(sessions), "instances read", len(first_read), flush=True)
# --- deals -> the read that found them -> the shop instance and what we saw of it before
def find_scan(d, tol=180):
    best = None
    for s in by_name.get((d["channel"], d["room"], (d["seller"] or "").lower()), ()):
        if abs(s[0] - d["t"]) <= tol and (best is None or abs(s[0] - d["t"]) < abs(best[0] - d["t"])): best = s
    return best
for d in deals:
    nm = (d["seller"] or "").lower()
    if d["seller_id"] is None and name_id.get(nm): d["seller_id"] = name_id[nm].most_common(1)[0][0]
    d.update(shop_id=None, t_read=None, win=None, cls=None)
    if d["t"] < T0 - 86400: continue
    s = find_scan(d)
    if s is None: continue
    d.update(t_read=s[0], shop_id=s[3], scan_machine=s[4])
    if s[2] is not None: d["seller_id"] = s[2]
    for name, w in WIN.items():
        if not (w["w0"] + 1200 <= s[0] <= w["w1"] + 60): continue
        d["win"] = name; k = (d["channel"], d["seller_id"], d["shop_id"]); i = w["inst"].get(k)
        v = w["vis"].get((d["channel"], d["room"]), ()); j = bisect.bisect_right(v, s[0] + 5)
        d["t_visit"] = v[j - 1] if j else None; d["t_prev_visit"] = v[j - 2] if j > 1 else None
        fr = first_read.get(k); d["first_read"] = fr
        if i is None: d["cls"] = "not listed"; continue
        tv = d["t_visit"] if d["t_visit"] is not None else s[0]
        d["title"] = i[1]; d["listed_first"] = i[2]
        if fr is not None and fr < s[0] - 30:                       # the shop had been read before: an item added or re-priced later
            d["cls"] = "known shop"; d["known_for_s"] = s[0] - fr; continue
        un = [x for x in i[5] if x < tv - 1]
        d["unread"] = un; d["n_unread"] = len(un)
        d["cls"] = "edge" if i[2] <= w["w0"] + 600 else "set-up seen" if un else "new since the last visit"
# --- every shop instance of the two days
dk = collections.defaultdict(list)
for d in deals:
    if d["win"] and d["shop_id"] is not None: dk[(d["win"], d["channel"], d["seller_id"], d["shop_id"])].append(d)
for name, w in WIN.items():
    rows = []
    for k, i in w["inst"].items():
        fr = first_read.get(k)
        if fr is not None and fr < i[2] - 30: continue               # read before its first listing here: an old shop
        un = [x for x in i[5] if fr is None or x < fr - 90]         # listings before the visit that read it (a visit lasts up to ~90 s)
        ds = dk.get((name, *k), [])
        rows.append({"channel": k[0], "room": i[0], "owner": k[1], "shop": k[2], "title": i[1], "first": i[2], "last": i[3], "n": i[4], "first_read": fr,
                     "unread": un, "edge": i[2] <= w["w0"] + 600,
                     "deals": [[d["src"], round(d["ep"]), d["outcome"], d["kind"], d["cls"]] for d in ds]})
    json.dump({"w0": w["w0"], "w1": w["w1"], "shops": rows}, open(D + f"shops_{name}.json", "w"), separators=(",", ":"))
    new = [r for r in rows if not r["edge"]]
    print(name, "new shop instances", len(new), "| never read", sum(r["first_read"] is None for r in new), "| listed unread first", sum(bool(r["unread"]) for r in new),
          "| with a deal", sum(bool(r["deals"]) for r in new), "| with a 250k+ deal", sum(any(x[1] >= BIG for x in r["deals"]) for r in new), flush=True)
json.dump(deals, open(D + "deals.json", "w"))
keep = {k[1] for w in WIN.values() for k in w["inst"]} | {d["seller_id"] for d in deals if d["seller_id"] is not None}
json.dump({str(s): [round(x) for x in a] for s, a in sessions.items() if s in keep}, open(D + "sellers.json", "w"), separators=(",", ":"))
json.dump({name: {"w0": w["w0"], "w1": w["w1"], "hours": w["hours"]} for name, w in WIN.items()}, open(D + "winstats.json", "w"))
big = [d for d in deals if d["ep"] >= BIG and d["t"] >= NOW - 7 * 86400]
print("\n250k+ deals, last 7 days:", len(big), f"{sum(d['ep'] for d in big)/1e6:.0f}M", "| read found for", sum(d["t_read"] is not None for d in big),
      "| inside a visit-history day", sum(d["win"] is not None for d in big))
print("class of the ones inside:", collections.Counter(d["cls"] for d in big if d["win"]).most_common())

"""Every equipment copy the old rule or the new one buys in the replay (replay2.pkl: every listing and price cut, the last
48 h of data held back), with its stats, value, list price, identical-sales history and what identical copies did next."""
import bisect, collections, json, math, pickle, sqlite3, sys
from datetime import datetime
sys.path[:0] = ["/home/bob/MapleMarket", "/home/bob/MapleMarket/research/optimize"]
import equip_feed as EF, buy_rule as BR
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
R = pickle.load(open(sys.argv[4] if len(sys.argv) > 4 else f"{S}/replay2.pkl", "rb")); rows = R["rows"]
ev = pickle.load(open(f"{S}/events.pkl", "rb"))
A = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
fit = json.load(open(sys.argv[2] if len(sys.argv) > 2 else f"{S}/scurve_new.json"))
st = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True)
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
names = dict(db.execute("SELECT item_id, name FROM game_items"))
keys = {(i, c): json.loads(k) for i, c, k in st.execute("SELECT item, cell, key FROM e_cell")}
H_, D_ = 3600e3, 86400e3
OLD = {"lo": 0.28, "hi": 1.06, "mid": 3_578_400, "g": 1.63, "cap": 0.80}
NEW = {"lo": fit["new"]["floor"], "hi": fit["new"]["ceiling"], "mid": fit["new"]["half_way"], "g": fit["new"]["steepness"], "cap": 0.80}
sh = lambda C, f: min(C["cap"], C["lo"] + (C["hi"] - C["lo"]) / (1 + (C["mid"] / f) ** C["g"]))
def old_bid(x):
    b = x["raw"] or x["F"]
    dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"]); fair = b * dd
    if fair < EF.MIN_FAIR: return None
    fu = min(fair, x["stood"] * dd) if x["stood"] is not None else fair
    if x["age_h"] > EF.STALE_H: fu = min(fu, x["low3"])
    return sh(OLD, fu) * fu
def new_base(x): return (min(x["F"], x["stood"]) if x["stood"] is not None else x["F"]) * x["N"] / (x["N"] + A)
def new_bid(x):
    if x["F"] < EF.MIN_FAIR: return None
    b = new_base(x); return sh(NEW, b) * b
picked = {}   # copy -> (row, old?, new?)
for name, f in (("old", old_bid), ("new", new_bid)):
    for x in sorted(rows, key=lambda z: z["t"]):
        b = f(x)
        if b is None or x["p"] > b: continue
        c = x["copy"]
        if c not in picked: picked[c] = {"row": x, "old": None, "new": None}
        if picked[c][name] is None: picked[c][name] = x
        if x["t"] < picked[c]["row"]["t"]: picked[c]["row"] = x
cell_of = {}
for (item, c), cl in ev.items():
    for o in cl: cell_of[(item, o[0], o[1])] = (c, cl)
sales = collections.defaultdict(list)
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
sold = {(item, ser, s): t for (item, c), G in sales.items() for t, p, s, ser in G if ser}
def label(k):
    final, L = k
    return (", ".join(f"{s} {v}" for s, v in final) or "no stats") + f" · {L} slots left"
out = []
for c, P in picked.items():
    x = P["row"]; item, ser, seller = c; t = x["t"]
    cell, cl = cell_of[c]
    G = sales[(item, cell)]; k = bisect.bisect_left(G, (t,))
    prior = [(tt, p, s2, sr) for tt, p, s2, sr in G[:k] if s2 != seller and sr != ser]
    # the list price the store would set: equip_feed.price on the group as known then (its last 20 sales, the copies listed
    # in the last 6 h as its asks, the ones listed in 3 days and not sold as its unsold copies), 0.98 x its sell, rounded
    def latest(o):
        q = o[4][0][1]
        for tt, pp in o[4]:
            if tt > t: break
            q = pp
        return q
    def up(o, hours):
        return o[2] <= t and o[3] >= t - hours * H_ and sold.get((item, o[0], o[1]), float("inf")) >= t and o[0] != ser and o[1] != seller
    asks = [[latest(o), o[1], o[0]] for o in cl if up(o, 6)]
    w = [[latest(o), o[1], o[0]] for o in cl if up(o, 72)]
    grp = {"s": [[p, s2, sr or "", tt] for tt, p, s2, sr in prior[-20:]], "a": asks, "w": w}
    pr = EF.price(grp, None, None, now_ms=t)
    lst = BR.store_price(pr["sell"], BR.LIST_AT) if pr else None
    after = [(tt, p) for tt, p, s2, sr in G[k:] if s2 != seller and sr != ser]
    nx = [p for _, p in after[:5]]
    R_ = sorted(nx)[len(nx) // 2] if nx else None
    gain = 0.97 * 0.98 * R_ - x["p"] if R_ else None
    out.append({"item": names.get(item, str(item)), "stats": label(keys[(item, cell)]), "seen": datetime.fromtimestamp(t / 1e3).strftime("%m-%d %H:%M"),
                "rule": "both" if P["old"] and P["new"] else "old only" if P["old"] else "new only", "cut": x["j"] > 0,
                "price": x["p"], "value": x["F"], "N": x["N"], "n_all": len(prior), "n7": sum(1 for z in prior if z[0] > t - 7 * D_),
                "unsold": x["stood"], "list": lst, "old_bid": old_bid(x), "new_bid": new_bid(x), "next5": R_,
                "next_h": (after[0][0] - t) / H_ if after else None, "n_after": len(after), "gain": gain,
                "days_after": (max(tt for G2 in sales.values() for tt, *_ in G2[-1:]) - t) / D_})
out.sort(key=lambda r: (r["rule"] != "both", r["rule"], -r["value"]))
json.dump(out, open(sys.argv[3] if len(sys.argv) > 3 else f"{S}/buys_table.json", "w"), indent=1)
fm = lambda v: "–" if v is None else f"{v:,.0f}"
print(f"{len(out)} copies: both {sum(r['rule']=='both' for r in out)}, old only {sum(r['rule']=='old only' for r in out)}, new only {sum(r['rule']=='new only' for r in out)}")
for r in out:
    print(f"{r['rule']:8s} | {r['item'][:22]:22s} | {r['stats'][:44]:44s} | {r['seen']} {'cut' if r['cut'] else ''} | {fm(r['price'])} | val {fm(r['value'])} N {r['N']:.1f} | "
          f"{r['n_all']} sales ({r['n7']} in 7d) | unsold {fm(r['unsold'])} | list {fm(r['list'])} | bids {fm(r['old_bid'])} / {fm(r['new_bid'])} | "
          f"next5 {fm(r['next5'])} first in {fm(r['next_h'])} h, {r['n_after']} after | gain {fm(r['gain'])} | {r['days_after']:.1f} d of data after")

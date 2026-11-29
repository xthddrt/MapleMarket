"""Our real equipment buys under each grid cell (half-life h, chance N / (N + a), its own refitted 2% curve): which of
them the cell would have bought (Titan and Brown Sonata named), the profit of those sold at our list price, the money in
those unsold; with the cell's market replay (bad trades at its bids and at x1.5)."""
import sys, importlib.util, glob
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
import buy_rule as BR
import equip_feed as NEW
cop = json.load(open(f"{S}/our_copies.json"))
sales = [s for s in map(json.loads, open("/home/bob/MapleMarket-4/logs/store_sales.jsonl"))]
buys = sorted((r for r in map(json.loads, open("/home/bob/MapleMarket-4/logs/buys.jsonl")) if r.get("outcome") == "bought" and r.get("kind") == "equip piece"), key=lambda r: r["at"])
# each of our buys with its group as known then (as our_buys_rules.py: unsold = listed in 3 days, not sold since its latest listing)
cases, used_c, used_s = [], set(), set()
for b in buys:
    tb = T(b["at"])
    c = min((x for x in cop if x["item_id"] == b["item_id"] and id(x) not in used_c and x["first"] >= tb - 120), key=lambda x: x["first"], default=None)
    if c is None: continue
    used_c.add(id(c))
    iid, k, ser, seller = c["item_id"], c["key"], c["serial"], b["seller"]
    g = G[iid].get(k, {"sales": [], "copies": {}})
    t = min(tb, END)
    prior = [(tt, p, sl, sr) for tt, p, sl, sr in g["sales"] if tt < t and sl != seller and sr != ser]
    live, unsold = [], []
    mine = {x["serial"] for x in cop if x["first"] <= t + 3600}
    for sr, sight in g["copies"].items():
        if sr == ser or sr in mine: continue
        seen = [x for x in sight if x[0] <= t and x[2] != seller and x[2] != "Brahma"]
        if not seen or seen[-1][0] < t - 3 * DAY: continue
        last_sale = max((s_[0] for s_ in g["sales"] if s_[3] == sr and s_[0] < t), default=None)
        if last_sale is not None and seen[-1][0] <= last_sale: continue
        unsold.append([seen[-1][1], seen[-1][2], sr])
        if seen[-1][0] >= t - 6 * 3600: live.append([seen[-1][1], seen[-1][2], sr])
    if len(prior) < 3: continue
    grp = {"s": [[p, sl, sr or "", tt * 1000] for tt, p, sl, sr in prior[-20:]], "a": live, "w": unsold}
    prices = [p for _, p in c["prices"]]
    sale = next((s_ for s_ in sales if s_["item_id"] == iid and id(s_) not in used_s and T(s_["at"][:19]) >= c["first"] - 60 and s_["paid"] in prices), None)
    if sale: used_s.add(id(sale))
    lst = BR.store_price(NEW.price(grp, None, None, now_ms=t * 1000)["sell"], BR.LIST_AT)   # (the list side: the same under every cell)
    cases.append({"name": b["name"], "at": b["at"][5:16], "paid": b["price_each"], "grp": grp, "t": t, "sold": sale is not None, "list": lst})
def cell(h, a, curve):
    NEW.HALF_D, NEW.CHANCE_A = h, a
    NEW.CURVE = {"lo": curve["floor"], "hi": curve["ceiling"], "mid": curve["half_way"], "g": curve["steepness"], "cap": 0.80}
    out = {}
    for c in cases:
        p = NEW.price(c["grp"], None, None, now_ms=c["t"] * 1000)
        out[(c["name"], c["at"])] = (p["value"] >= NEW.MIN_FAIR and c["paid"] <= p["bid"], p["bid"], p["N"])
    return out
scores = {}
for fn in sorted(glob.glob(f"{S}/grid/score*.json")):
    for k, v in json.load(open(fn)).items():
        scores[k] = v
print(f"{'cell':8s} | {'Titan bid (paid 49,999)':>24s} | {'Brown Sonata bid (paid 155,555)':>31s} | our buys: bought, sold profit, unsold paid | replay: buys gain bad | x1.5 lose/unsold")
res = {}
for k in sorted(scores, key=lambda k: (float(k.split('_a')[0][1:]), float(k.split('_a')[1]))):
    h, a = float(k.split("_a")[0][1:]), float(k.split("_a")[1])
    r = scores[k]; o = cell(h, a, r["curve"])
    ti = o[("Titan", "11-28T09:07")]; bs = o[("Brown Sonata", "11-27T06:57")]
    got = [c for c in cases if o[(c["name"], c["at"])][0]]
    prof = sum(0.97 * c["list"] - c["paid"] for c in got if c["sold"]); un = sum(c["paid"] for c in got if not c["sold"])
    m1, m15 = r["1.0"], r["1.5"]
    res[k] = (ti, bs, len(got), prof, un)
    print(f"{k:8s} | {('BUY' if ti[0] else 'no '):3s} {ti[1]:>10,.0f} (N {ti[2]:4.2f}) | {('BUY' if bs[0] else 'no '):3s} {bs[1]:>10,.0f} (N {bs[2]:5.2f})          | "
          f"{len(got):2d}, +{prof/1e6:.2f}M, {un/1e3:,.0f}k | {m1['buys']} +{m1['gain']/1e6:.2f}M {len(m1['bad'])} | {m15['losing']} ({m15['lost']/1e6:.2f}M) / {m15['unsold']} ({m15['unsold_paid']/1e6:.2f}M)")
print("our 35 buys as made:", len(cases), "priced;", f"+{sum(0.97 * c['list'] - c['paid'] for c in cases if c['sold'])/1e6:.2f}M sold, {sum(c['paid'] for c in cases if not c['sold'])/1e3:,.0f}k unsold")
# the three pieces the question turns on, at each half-life: value, N, the cheapest unsold copy
for name, at in (("Titan", "11-28T09:07"), ("Brown Sonata", "11-27T06:57")):
    c = next(x for x in cases if x["name"] == name and x["at"] == at)
    print(f"\n{name} (paid {c['paid']:,.0f}): identical sales before: " + ", ".join(f"{datetime.fromtimestamp(s_[3] / 1000).strftime('%m-%d')} {s_[0]:,}" for s_ in c["grp"]["s"][-8:]) +
          f"; cheapest unsold {min((w[0] for w in c['grp']['w']), default=None)}")
    for h in (3, 4, 5, 8):
        NEW.HALF_D = h
        v, N = NEW.value([(p, t) for p, _, _, t in c["grp"]["s"]], c["t"] * 1000)
        print(f"   half-life {h} d: value {v:,.0f}, N {N:.2f}")

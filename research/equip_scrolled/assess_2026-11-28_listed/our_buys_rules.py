"""Our real equipment buys (since 11-25) under the old rule and the new one: would the new rule have bought it, the list
price each formula gives, sold or not (store_sales), and profit if sold = 0.97 x list - paid (unsold: held, no profit)."""
import sys, importlib.util
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
import buy_rule as BR
import equip_feed as NEW
spec = importlib.util.spec_from_file_location("equip_feed_old", f"{S}/equip_feed_old.py"); OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
cop = json.load(open(f"{S}/our_copies.json"))
sales = [s for s in map(json.loads, open("/home/bob/MapleMarket-4/logs/store_sales.jsonl"))]
buys = sorted((r for r in map(json.loads, open("/home/bob/MapleMarket-4/logs/buys.jsonl")) if r.get("outcome") == "bought" and r.get("kind") == "equip piece"), key=lambda r: r["at"])
used_c, used_s, rows = set(), set(), []
for b in buys:
    tb = T(b["at"])
    c = min((x for x in cop if x["item_id"] == b["item_id"] and id(x) not in used_c and x["first"] >= tb - 120), key=lambda x: x["first"], default=None)
    if c is None:
        rows.append({"name": b["name"], "paid": b["price_each"], "at": b["at"], "note": "never listed by us (no packet record)"}); continue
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
        if last_sale is not None and seen[-1][0] <= last_sale: continue   # (sold since its latest listing; relisted after: unsold)
        unsold.append([seen[-1][1], seen[-1][2], sr])
        if seen[-1][0] >= t - 6 * 3600: live.append([seen[-1][1], seen[-1][2], sr])
    grp = {"s": [[p, sl, sr or "", tt * 1000] for tt, p, sl, sr in prior[-20:]], "a": live, "w": unsold}
    po = OLD.price(grp, None, None, now_ms=t * 1000) if len(prior) >= 3 else None
    pn = NEW.price(grp, None, None, now_ms=t * 1000) if len(prior) >= 3 else None
    new_buy = bool(pn and pn["value"] >= NEW.MIN_FAIR and b["price_each"] <= pn["bid"])
    lo = BR.store_price(po["sell"], BR.LIST_AT) if po else None
    ln = BR.store_price(pn["sell"], BR.LIST_AT) if pn else None
    prices = [p for _, p in c["prices"]]
    sale = next((s_ for s_ in sales if s_["item_id"] == iid and id(s_) not in used_s and T(s_["at"][:19]) >= c["first"] - 60 and s_["paid"] in prices), None)
    if sale: used_s.add(id(sale))
    rows.append({"name": b["name"], "stats": k, "at": b["at"][5:16], "late": tb > END, "paid": b["price_each"], "n": len(prior),
                 "value": pn["value"] if pn else None, "N": pn["N"] if pn else None, "bid_new": pn["bid"] if pn else None, "new_buy": new_buy,
                 "list_old": lo, "list_new": ln, "sold": sale["paid"] if sale else None, "sold_at": sale["at"][5:16] if sale else None})
json.dump(rows, open(f"{S}/our_buys_rules.json", "w"), indent=1, default=str)
f = lambda v: "–" if v is None else f"{v:,.0f}"
tot = {"old": [0, 0, 0, 0], "new": [0, 0, 0, 0]}   # profit of the sold, paid for the unsold, count bought, count sold
for r in rows:
    if "note" in r:
        print("  ", r["name"], r["paid"], r["note"]); continue
    for rule, lst, take in (("old", r["list_old"], True), ("new", r["list_new"], r["new_buy"])):
        if not take: continue
        tot[rule][2] += 1
        if r["sold"] is not None and lst is not None:
            tot[rule][0] += 0.97 * lst - r["paid"]; tot[rule][3] += 1
        elif r["sold"] is None:
            tot[rule][1] += r["paid"]
    print(f"{r['name'][:22]:22s} {r['at']}{'*' if r['late'] else ' '} paid {f(r['paid']):>9s} | sales {r['n']:3d} value {f(r['value']):>10s} N {r['N'] or 0:5.2f} new bid {f(r['bid_new']):>10s} -> {'BUY' if r['new_buy'] else 'no '} | "
          f"list old {f(r['list_old']):>10s} new {f(r['list_new']):>10s} | {'sold ' + f(r['sold']) + ' ' + r['sold_at'] if r['sold'] is not None else 'NOT SOLD'}")
for rule, (p, u, n, s_) in tot.items():
    print(f"{rule}: {n} bought, {s_} sold for a profit of {p:,.0f} at that rule's list price; {n - s_} unsold, {u:,.0f} paid for them")

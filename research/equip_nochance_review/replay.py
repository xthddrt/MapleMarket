# Every equipment offer and sale in the refresh's state, judged as it came on what was known before it: the live bid
# (S-curve on fair x N/(N+2)) and the same without the chance (S-curve on the fair). Writes the no-chance buys.
import json, math, sys, time
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF, fair_formula as F, buy_rule as BR
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
EXCL = EF.excluded()
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json"))}
out, stats = [], dict(variants=0, offers=0, sales=0, judged=0, items=set(), first=9e18, last=0)
seen_keys = set()

def judge(key, sales, quotes):
    iid = int(key.split("|", 1)[0])
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, ns, nt, nq, nqt, top = [], [], None, None, 0.0, None, 0.0
    for t, kind, i in ev:
        price = sales[i][1] if kind == 0 else quotes[i][1]
        seller = sales[i][2] if kind == 0 else None
        stats["first"] = min(stats["first"], t); stats["last"] = max(stats["last"], t)
        if len(known) >= EF.IDENT_MIN and price <= 0.8 * top and iid not in EXCL:
            stats["judged"] += 1
            q = 10 ** F.wmedian(q_lps, F.half_n(nq, F.QUOTES)) if q_lps else None
            g = {"s": known, "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}
            p = EF.price(g, seller, None, t, (), min_n=EF.IDENT_MIN)
            if p:
                ff = p["fair_formula"]
                bid_nc = EF.share(ff) * ff
                pays = BR.lot_pays(False, p["sell"], price, equip=True)
                if price <= bid_nc and pays:
                    out.append({"key": key, "item": iid, "t": t, "price": price, "kind": "sale" if kind == 0 else "offer",
                                "n": p["n"], "fair": round(ff), "chance": round(p["chance"], 3), "bid_live": round(p["bid"]),
                                "bid_nc": round(bid_nc), "live": price <= p["bid"], "s_med": round(p["s_med"]),
                                "q_med": round(q) if q else None})
        if kind == 0:
            _, pr, sl, se = sales[i]
            known.append([pr, sl, se, t]); ns, nt = F.add_n(ns or 0.0, nt, t); top = max(top, pr)
        else:
            q_lps.append(math.log10(price)); nq, nqt = F.add_n(nq, nqt, t)

t0 = time.time()
with open(D + "quote.tsv") as f:
    for line in f:
        key, pts = line.rstrip("\n").split("\t", 1)
        s = grp.get(key)
        seen_keys.add(key)
        if not s:
            continue
        sales = [(r[0], round(10 ** r[1]), r[3], r[4]) for r in s]
        quotes = [(t, round(10 ** lp)) for t, _, lp in json.loads(pts)]
        stats["variants"] += 1; stats["offers"] += len(quotes); stats["sales"] += len(sales); stats["items"].add(key.split("|")[0])
        judge(key, sales, quotes)
for key, s in grp.items():   # variants with sales and no offers kept
    if key in seen_keys:
        continue
    sales = [(r[0], round(10 ** r[1]), r[3], r[4]) for r in s]
    stats["variants"] += 1; stats["sales"] += len(sales); stats["items"].add(key.split("|")[0])
    judge(key, sales, [])
stats["items"] = len(stats["items"])
stats["first"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(stats["first"] / 1000)); stats["last"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(stats["last"] / 1000))
stats["secs"] = round(time.time() - t0)
json.dump({"stats": stats, "buys": out}, open(D + "nochance.json", "w"))
nl = [b for b in out if not b["live"]]
print(stats)
print("no-chance buys", len(out), "of which live buys too", len(out) - len(nl), "new", len(nl))
for k in ("offer", "sale"):
    x = [b for b in nl if b["kind"] == k]; print(k, len(x), "mesos", f"{sum(b['price'] for b in x):,}", "at fair", f"{sum(b['fair'] for b in x):,}")

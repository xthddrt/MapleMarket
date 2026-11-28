"""The equipment still held: the buy trigger as logged at the buy, the live rule (today's code) and the simple rule, each
on what the market data held at the buy (to 11-28 08:18: a later buy is judged as of then)."""
import sys, math
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
K = float(sys.argv[1]) if len(sys.argv) > 1 else 0.4
FORM = sys.argv[2] if len(sys.argv) > 2 else 'root'
cop = json.load(open(f"{S}/our_copies.json"))
buys = [r for r in map(json.loads, open("/home/bob/MapleMarket-4/logs/buys.jsonl")) if r.get("outcome") == "bought" and r.get("kind") == "equip piece"]
HELD = [("Cromi", 178000), ("Steel Slain", 499999), ("Titan", 49999), ("Blue Calas", 21999), ("Brown Pilfer", 30000), ("Umber Shouldermail", 9999), ("Meba", 12000)]
def wmed(y, w):
    o = sorted(zip(y, w)); tot = sum(w); acc = 0
    for v, x in o:
        acc += x
        if acc >= tot / 2: return v
for name, paid in HELD:
    b = next(r for r in buys if r["name"] == name and round(r["price_each"]) == paid)
    c = max((x for x in cop if x["name"] == name and x["first"] >= T(b["at"]) - 60), key=lambda x: -x["first"])
    iid, k, ser, seller = c["item_id"], c["key"], c["serial"], b["seller"]
    g = G[iid][k]
    t = min(T(b["at"]), END)
    prior = [(tt, p, sl, sr) for tt, p, sl, sr in g["sales"] if tt < t and sl != seller and sr != ser]
    unsold, live = [], []
    mine = {x["serial"] for x in cop if x["first"] <= t + 3600}
    for sr, sight in g["copies"].items():
        if sr == ser or sr in mine: continue   # (a copy we had bought by then is no unsold copy: its latest listing is ours)
        seen = [x for x in sight if x[0] <= t and x[2] != seller and x[2] != "Brahma"]
        if not seen or seen[-1][0] < t - 3 * DAY: continue
        if any(s[3] == sr and s[0] < t for s in g["sales"]): continue
        unsold.append(seen[-1][1])
        if seen[-1][0] >= t - 0.5 * DAY: live.append([seen[-1][1], seen[-1][2], sr])
    print("=" * 100)
    print(f"{name}: bought {b['at'][5:16]} at {paid:,} from {seller}" + ("" if T(b["at"]) <= END else "  (market data to 11-28 08:18)"))
    print(f"  logged at the buy:  fair {b['fair']:,.0f}, bid {b['buy_limit']:,.0f}  -> paid {paid/b['fair']:.0%} of fair")
    if len(prior) < 3:
        print(f"  only {len(prior)} identical sales by others before the buy in this data"); continue
    grp = {"s": [[p, sl, sr or "", tt * 1000] for tt, p, sl, sr in prior[-20:]], "a": live, "w": [[p, "x", ""] for p in unsold]}
    cur = EF.price(grp, None, None, now_ms=t * 1000)
    print(f"  live rule today:    fair {cur['fair']:,.0f} (before the demand cut {cur['raw']['fair']:,.0f}; {cur['n3']} sales in 3 d), base {cur['fair_used']:,.0f}"
          f"{' (stale: lowest of the last 3)' if cur['stale'] else ''}, bid {cur['bid']:,.0f} -> {'no: fair under the 60k floor' if cur['fair'] < EF.MIN_FAIR else 'BUY' if paid <= cur['bid'] else 'no: over the bid'}")
    w = [0.5 ** ((t - tt) / (3 * DAY)) for tt, *_ in prior]; N = sum(w)
    F = 10 ** wmed([math.log10(p) for _, p, *_ in prior], w)
    cut = N / (N + K) if FORM == 'frac' else 1 - K / math.sqrt(1 + N)
    U = min(unsold) if unsold else None
    base = min(F, U) * cut if U is not None else F * cut
    bid = EF.share(base) * base
    print(f"  simple rule:        fair {F:,.0f}; recent sales N {N:.1f} -> cut x {cut:.2f}; cheapest unsold copy {f'{U:,}' if U else 'none'}; base {base:,.0f}, bid {bid:,.0f}"
          f" -> {'no: fair under the 60k floor' if F < EF.MIN_FAIR else 'BUY' if paid <= bid else 'no: over the bid'}")
    print(f"  identical sales before the buy: {len(prior)} ({sum(1 for x in prior if x[0] > t - 7 * DAY)} in 7 d); last: " + ", ".join(f"{p:,}" for _, p, *_ in prior[-5:]))

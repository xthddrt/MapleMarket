"""Work Gloves WDEF 6 CR 2, 5 left: the fair and our bid over time, live vs a bid on the blend. Local research only."""
import json, math, sys, datetime as dt
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF, fair_formula as F, pricing as P, trade_items
S = sys.argv[1]
d = json.load(open(f"{S}/wg.json"))
ours = set(trade_items.OUR_SELLERS)
sales = sorted((r[0], r[2], "ours" if r[4] == "ours" else "x", str(i)) for i, r in enumerate(d["chart"]["s"]))   # (t, price, seller, serial)
kept_q = sorted((x[0], round(10 ** x[2])) for x in d["qpts"])
tape = json.load(open(f"{S}/tape_listings.json"))
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
raw = [(r[1] * 1000, r[3], r[2], r[4]) for r in tape if not r[5]] + \
      [(iso(r[1]) * 1000, r[3], r[2], r[4]) for r in d["listings"] if not r[5]]
t0 = sales[0][0] - 2 * 86400e3
all_q = sorted((t, p) for t, p, s, _ in raw if t >= t0 and s not in ours and p)

def run(quotes):
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, out = [], [], []
    ns = nt = nqt = None
    nq = 0.0
    for t, kind, i in ev:
        if kind == 0:
            _, price, seller, serial = sales[i]
            known.append([price, seller, serial, t]); ns, nt = F.add_n(ns or 0.0, nt, t)
        else:
            q_lps.append(math.log10(quotes[i][1])); nq, nqt = F.add_n(nq, nqt, t)
        if not known:
            continue
        q = 10 ** F.wmedian(q_lps[-F.keep(F.QUOTES):], F.half_n(nq, F.QUOTES)) if q_lps else None
        p = EF.price({"s": known, "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}, None, None, t, (), min_n=1)
        if not p:
            continue
        ff, bl, cn = p["fair_formula"], p["blend"], p["chance_n"]
        cb = cn * bl / (cn * bl + P.CHANCE_BAR)
        out.append({"t": t, "S": p["s_med"], "Q": q, "ff": ff, "blend": bl, "chance": p["chance"],
                    "bid_ff": P.bid(EF.K, ff, p["chance"], fair=ff), "bid_blend": P.bid(EF.K, bl, cb), "chance_blend": cb})
    return out

live, full = run(kept_q), run(all_q)
json.dump({"sales": sales, "all_q": all_q, "kept_q": kept_q, "live": live, "full": full, "level": d["level"]["pts"] + [d["level"]["now"]]},
          open(f"{S}/series.json", "w"))
print("offer reads used", len(all_q), "kept", len(kept_q))
for name, r in (("live quotes", live[-1]), ("every offer", full[-1])):
    print(f"{name}: S {r['S']:,.0f}  Q {r['Q'] or 0:,.0f}  lower {r['ff']:,.0f}  blend {r['blend']:,.0f}  chance {r['chance']:.2f}/{r['chance_blend']:.2f}"
          f"  bid on lower {r['bid_ff']:,.0f}  bid on blend {r['bid_blend']:,.0f}")

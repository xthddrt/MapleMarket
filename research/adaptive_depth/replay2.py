"""Work Gloves WDEF 6 CR 2, 5 left: the blend with the old fair parameters (fair_formula at 309c9fe, until 2026-12-14) vs
today's, both on every sale and every other seller's offer read since 11-10 (no ask cap). Local research only."""
import importlib.util, json, math, sys, datetime as dt
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF, fair_formula as F, pricing as P, trade_items
S = sys.argv[1]
spec = importlib.util.spec_from_file_location("ff_old", f"{S}/fair_formula_old.py"); OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
NEW = {n: getattr(F, n) for n in ("HALF_D", "HALF_MS", "N_PER", "SALES", "QUOTES", "Q_SAY", "keep", "half_n", "wmedian", "n_at", "add_n", "weight", "fair", "fair_min")}
NEW_PREM = P.KINDS[EF.K]["premium"]
def use(old):
    for n, v in NEW.items():
        setattr(F, n, getattr(OLD, n) if old else v)
    P.KINDS[EF.K]["premium"] = 1.10 if old else NEW_PREM   # (equipment's until 2026-12-14: dd219a3)
d = json.load(open(f"{S}/wg.json"))
ours = set(trade_items.OUR_SELLERS)
tape_s = json.load(open(f"{S}/tape_sales.json"))
last = tape_s[-1][0]
sales = [(t, p, s or "x", ser or str(i)) for i, (t, p, s, ser, q) in enumerate(tape_s)] + \
        [(r[0], r[2], "ours" if r[4] == "ours" else "x", f"c{i}") for i, r in enumerate(d["chart"]["s"]) if r[0] > last + 1]
sales.sort()
tape = json.load(open(f"{S}/tape_listings.json"))
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
raw = [(r[1] * 1000, r[3], r[2]) for r in tape if not r[5]] + [(iso(r[1]) * 1000, r[3], r[2]) for r in d["listings"] if not r[5]]
quotes = sorted((t, p) for t, p, s in raw if s not in ours and p)

def run(old):
    use(old)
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
        if not known or t < 1796688000000:   # (kept from 12-08 00:00 UTC on: the plot's week; the history before only warms it up)
            continue
        q = 10 ** F.wmedian(q_lps[-F.keep(F.QUOTES):], F.half_n(nq, F.QUOTES)) if q_lps else None
        p = EF.price({"s": known[-F.keep(F.SALES):], "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}, None, None, t, (), min_n=1)
        if not p:
            continue
        bl, cn = p["blend"], p["chance_n"]
        cb = cn * bl / (cn * bl + P.CHANCE_BAR)
        out.append({"t": t, "S": p["s_med"], "Q": q, "ff": p["fair_formula"], "blend": bl, "w": p["s_w"], "ns": ns, "nq": nq,
                    "bid_blend": P.bid(EF.K, bl, cb), "bid_ff": P.bid(EF.K, p["fair_formula"], p["chance"], fair=p["fair_formula"])})
    use(False)
    return out

new, old = run(False), run(True)
json.dump({"sales": sales, "quotes": quotes, "new": new, "old": old, "level": d["level"]["pts"] + [d["level"]["now"]]}, open(f"{S}/series2.json", "w"))
print("sales", len(sales), "offer reads", len(quotes))
for name, r in (("today's parameters", new[-1]), ("old parameters", old[-1])):
    print(f"{name}: S {r['S']:,.0f} (N {r['ns']:.1f})  Q {r['Q']:,.0f} (N {r['nq']:.0f})  sales weight {r['w']:.2f}  lower {r['ff']:,.0f}  blend {r['blend']:,.0f}"
          f"  bid on lower {r['bid_ff']:,.0f}  bid on blend {r['bid_blend']:,.0f}")

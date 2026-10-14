"""Current rule's highest price paid (as a fraction of fair) for a stat scroll (units_trigger, as if 3 held) and an NX
piece, at several fairs and trading mesos M. Read-only: imports buy_rule from the repo."""
import json, sys
sys.path.insert(0, "/Users/sallyliu/MapleMarket")
import buy_rule as B

feed = json.load(open("/Users/sallyliu/MapleMarket/central/feed_web/items.json"))["meta"]["mesos_filter"]
fallback = json.load(open("/Users/sallyliu/MapleMarket/research/optimize/mesos_filter_params.json"))
FAIRS = [2_000, 5_000, 10_000, 20_000, 50_000, 100_000, 250_000, 500_000, 1_000_000]
MS = [500_000, 1_000_000, 2_000_000]


def max_price(mf, stackable, fair, M):
    """Highest integer price the rule buys (1 unit offered), by bisection (the rule is monotone in price)."""
    ok = lambda p: B.units_trigger(mf, stackable, 1, fair, p, M) >= 1
    lo, hi = 0, int(mf["cap"] * fair) + 1
    if not ok(1):
        return 0
    lo = 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if ok(mid):
            lo = mid
        else:
            hi = mid
    # check monotone (no qualifying price above lo)
    return lo


def table(mf, label):
    print(f"\n== {label}: h_piece {mf['h_piece']}, H[1..9] {mf['H'][1:]}, D {mf['D']}, loc {mf['loc']}, cap {mf['cap']}")
    rows = []
    for M in MS:
        mu, nu = B.mu_nu(M, mf)
        print(f"M {M:>9,}: MU {mu:,.1f} mesos/slot-h, NU {nu:.5f} per mesos-h")
        for kind, st in (("scroll(3 held)", True), ("NX piece", False)):
            line = []
            for F in FAIRS:
                p = max_price(mf, st, F, M)
                line.append(p / F if p else 0.0)
                rows.append(dict(params=label, M=M, kind=kind, fair=F, max_price=p, frac=round(p / F, 4) if p else 0.0,
                                 store_price=B.store_price(F, mf["loc"])))
            print(f"   {kind:15s} " + " ".join(f"{x:5.3f}" for x in line))
    return rows


out = table(feed, "live feed (central/feed_web, 2026-10-13 20:55)") + table(fallback, "committed fallback (2026-10-12)")
json.dump(out, open("/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/method/thresholds.json", "w"), indent=1)

# decomposition at the live params: which term binds (slot vs mesos) at the threshold price
mf = feed
print("\n== decomposition (live): at the threshold price p*, the slot charge and the mesos charge per unit")
H, D, h = mf["H"], mf["D"], mf["h_piece"]
for M in MS:
    mu, nu = B.mu_nu(M, mf)
    for F in FAIRS:
        for kind, st in (("scroll", True), ("NX", False)):
            p = max_price(mf, st, F, M)
            if not p:
                print(f"M {M:>9,} F {F:>9,} {kind}: never"); continue
            m = B.margin(mf, F, p)
            if st:
                slot = mu * (H[4] - H[3]); money = nu * p * (D + H[4])
            else:
                slot = mu * (D + h); money = nu * p * (D + h)
            print(f"M {M:>9,} F {F:>9,} {kind:6s}: p* {p:>8,} ({p/F:.3f}), margin {m:>9,.0f} = slot {slot:>7,.0f} + mesos {money:>9,.0f}  "
                  f"(store price {B.store_price(F, mf['loc']):,})")

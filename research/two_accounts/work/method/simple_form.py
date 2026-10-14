"""The current rule rewritten as: buy iff 0.97 x store_price(F) - p >= A + k x p (and p <= 0.75 F)."""
import json, sys
sys.path.insert(0, "/Users/sallyliu/MapleMarket")
import buy_rule as B
mf = json.load(open("/Users/sallyliu/MapleMarket/central/feed_web/items.json"))["meta"]["mesos_filter"]
H, D, h = mf["H"], mf["D"], mf["h_piece"]
for M in (500_000, 1_000_000, 2_000_000):
    mu, nu = B.mu_nu(M, mf)
    nxA, nxk = mu * (D + h), nu * (D + h)
    scA, sck = mu * (H[4] - H[3]), nu * (D + H[4])
    newA, newk = mu * (D + H[1]), nu * (D + H[1])
    print(f"M {M:>9,}: MU {mu:7.1f}/slot-h NU {nu:.5f}/mesos-h ({100*nu:.2f}%/h) | NX A {nxA:6,.0f} k {nxk:.3f} -> large-fair limit {0.97*0.94/(1+nxk):.3f}F"
          f" | scroll(3 held) A {scA:5,.0f} k {sck:.3f} -> {0.97*0.94/(1+sck):.3f}F | a truly new scroll stack (0 held) A {newA:6,.0f} k {newk:.3f}")

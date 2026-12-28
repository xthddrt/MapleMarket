"""What the scripts here share: the pulled data as the Deviation tab's offers, the fair when each was seen, the rules."""
import bisect, collections, os, sys   # (collections: for the scripts that import * from here)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
import buy_rule as BR
from load import load
D = load()
M = D["meta"]; LAST = M["last_ms"]; OURS = set(M["ours"]); UNTR = set(M["untr"]); PERM = set(M["perm"])
T10 = {int(k): v for k, v in M["t10"].items()}
ITEM = {i[0]: dict(zip(("name", "kind", "fair", "sig", "s24", "new_seen"), i[1:])) for i in D["item"]}
LINE = {iid: (L, [p[0] for p in L]) for iid, L in D["F"]}
H = 3600_000
def fair_at(iid, t):
    L, at = LINE.get(iid, ((), ()))
    k = bisect.bisect_right(at, t)
    if k:
        return L[k - 1][1], L[k - 1][2]
    r = ITEM[iid]
    return float(r["fair"]), r["sig"]
def offers(t0, t1):
    """The Deviation tab's offers first seen in [t0, t1): dicts."""
    seen = {}
    for scan, t, m, seller, ch, rm, iid, name, price, b, q, exp, pos in D["L"]:
        if not t0 <= t < t1 or seller in OURS or iid not in ITEM or iid in UNTR:
            continue
        r = ITEM[iid]
        if not r["sig"] or r["sig"] <= 0 or not r["fair"]:
            continue
        each, units = (price, 1) if r["kind"] == "R" else (price / (b or 1), (q or 1) * (b or 1))
        o = seen.get((seller, iid, each))
        if o is None:
            seen[(seller, iid, each)] = dict(scan=scan, t=t, pc=m, seller=seller, ch=ch, rm=rm, iid=iid, each=each, units=units, exp=exp)
        elif o["scan"] == scan:
            o["units"] += units
    out = []
    for o in seen.values():
        iid = o["iid"]
        if not (iid in T10 and T10[iid] < o["t"]) or (o["exp"] and iid in PERM):
            continue
        o["F"], o["sig"] = fair_at(iid, o["t"])
        o["kind"] = ITEM[iid]["kind"]
        o["cut"] = BR.new_nx_share(ITEM[iid]["new_seen"], o["t"]) if o["kind"] in "NR" else 1.0
        out.append(o)
    return out
def share(lo, mid, g, f, hi=BR.S_CEILING):
    return lo + (hi - lo) / (1 + (mid / f) ** g)
LIVE_S, LIVE_N = BR.S_CURVE[True], BR.S_CURVE[False]
PIECE_MIN = 40_000
def piece_buy(o):   # the live rule for a piece (NX, stars)
    f = o["F"] * o["cut"]
    return o["F"] >= PIECE_MIN and o["each"] <= share(*LIVE_N, f) * f
RULES = {   # stackables: name -> (floor, min fair)
    "live (floor 0.20)": (0.20, 0),
    "A: live, fair 10k+ only": (0.20, 10_000),
    "B: floor 0.50": (0.50, 0),
    "B + fair 10k+ only": (0.50, 10_000),
}
def stack_buy(o, lo, minf):
    return o["F"] >= minf and o["each"] <= share(lo, LIVE_S[1], LIVE_S[2], o["F"]) * o["F"]
BANDS = [(0, 1000), (1000, 2500), (2500, 5000), (5000, 10000), (10000, 20000), (20000, 50000), (50000, 1e12)]
def band(f):
    return next(k for k, (a, b) in enumerate(BANDS) if a <= f < b)
BL = ["<1k", "1-2.5k", "2.5-5k", "5-10k", "10-20k", "20-50k", "50k+"]
def list_price(f):
    return BR.store_price(f * BR.LIST_AT, 1.0)

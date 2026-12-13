"""Shared pieces of the options replay: the day files of prep.py, the periods, and the deal-life arithmetic.
A new shop opens at an unknown moment O inside what our visits bound; a deal in it is gone at once with chance p0,
else lives an exponential time with mean L. P(read unsold at a read v >= O) = (1 - p0) * exp(-(v - O) / L)."""
import sys, json, math, bisect, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import D, BIG, ts, cst
OUT = D + "agents/options/"
SPLIT = ts("2026-12-13T09:00:00Z")            # 03:00 CST 12-13: 17 -> 26 scrapers
# row fields of day_<name>.json
CH, ROOM, OWNER, SHOP, S1, LO, NCL, PREV, TV, FR, LAST, SESS, CLS, DEALS, OFFS = range(15)
PERIODS = [("12-08 day, 15-17 scrapers", "crawls_1209", None, None), ("12-12 13:22 to 12-13 03:00, 17 scrapers", "crawls_25h", None, SPLIT),
           ("12-13 03:00 to 13:23, 26 scrapers", "crawls_25h", SPLIT, None)]
ok = lambda x: not (x[2] == "skipped" or "thin" in x[2] or "fewer" in x[2] or "NX item" in x[2])   # a deal row [src, ep, outcome, kind, cls] that counts
first = lambda x: x[4] in ("set-up seen", "new since the last visit")                              # found at the shop's first read
_cache = {}
def load(name):
    if name not in _cache:
        _cache.clear(); d = json.load(open(OUT + f"day_{name}.json"))
        d["vis"] = {tuple(map(int, k.split(","))): v for k, v in d.pop("visits").items()}
        _cache[name] = d
    return _cache[name]
def gap(r):
    """Seconds between the lower bound of the opening and the first read (None when there is no bound)."""
    if r[FR] is None: return None
    lo = r[LO] if r[CLS] == "S" else r[PREV]
    return max(r[FR] - lo, 1.0) if lo is not None else None
def c_uni(g, L):
    """Chance a deal is alive at the read, opening uniform in a gap of g seconds, life L seconds (p0 not applied)."""
    return (L / g) * (1 - math.exp(-g / L))
_X = [(i + 0.5) / 40 for i in range(40)]
def c_late(g, L, k):
    """The same with the opening drawn late in the gap: position x = U^(1/k) (k = 1 is uniform)."""
    if k == 1: return c_uni(g, L)
    return sum(k * x ** (k - 1) * math.exp(-g * (1 - x) / L) for x in _X) / 40
def solve(f, target, lo=5.0, hi=36000.0):
    """L (seconds) with f(L) = target, f rising in L; None when out of reach."""
    if f(hi) < target or f(lo) > target: return None
    for _ in range(50):
        m = math.sqrt(lo * hi)
        if f(m) < target: lo = m
        else: hi = m
    return math.sqrt(lo * hi)

# Shared helpers for the pace scripts: the deals with the flags used everywhere, ranges, the earlier model.
import sys, json, math, random, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
OUT = D + "agents/pace/"
NOW = ts("2026-12-13T19:25:00Z")
C0, C1 = ts("2026-12-08T18:00:00Z"), ts("2026-12-09T18:00:00Z")
PATCH0, PATCH1 = ts("2026-12-09T15:00:00Z"), ts("2026-12-09T19:30:00Z")     # 12-09 09:00-13:30 CST: the game was down (no reads)
RAMP0, RAMP1 = ts("2026-12-13T06:30:00Z"), ts("2026-12-13T09:30:00Z")       # 12-13 00:30-03:30 CST: 17 -> 25 scrapers
def crash(d): return d["kind"] == "stars" and C0 <= d["t"] <= C1
def notmiss(d):
    o = d["outcome"]; return o == "skipped" or (d["src"] == "noorder" and "sold before" not in o)
def load():
    """Deals since 12-05 12:00 CST that count: crash stars, skipped orders and thin-history / untradable no-orders left out.
    Adds unsold (read unsold = an order went out), bought, big, day, hour."""
    out = []
    for d in json.load(open(D + "deals.json")):
        if d["t"] is None or d["t"] < ts("2026-12-05T18:00:00Z") or crash(d) or notmiss(d): continue
        d["unsold"] = d["src"] == "order"; d["got"] = d["outcome"] == "bought"; d["big"] = d["ep"] >= BIG
        d["day"] = cst(d["t"], "%m-%d"); d["hour"] = int(cst(d["t"], "%H")); d["h"] = int(d["t"] // 3600)
        out.append(d)
    return out
def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"),) * 3
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den; w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(c - w, 0), min(c + w, 1)
def boot_share(rows, flag, B=2000, seed=7):
    """Share of the mesos (ep) with the flag, and a 95% range by resampling the deals."""
    if not rows: return (float("nan"),) * 3
    rnd = random.Random(seed); tot = sum(d["ep"] for d in rows); p = sum(d["ep"] for d in rows if d[flag]) / tot; xs = []
    v = [(d["ep"], d["ep"] if d[flag] else 0.0) for d in rows]; n = len(v)
    for _ in range(B):
        a = b = 0.0
        for _ in range(n):
            e, f = v[rnd.randrange(n)]; a += e; b += f
        xs.append(b / a)
    xs.sort(); return p, xs[int(.025 * B)], xs[int(.975 * B)]
def pct(t): return f"{100*t[0]:3.0f}% ({100*t[1]:.0f}-{100*t[2]:.0f})"
def model(n, a=19.5): return n / a * (1 - math.exp(-a / n)) if n > 0 else 0.0

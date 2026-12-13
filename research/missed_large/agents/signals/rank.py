# Best ranking of set-up shops from what is known at the first closed sighting. Fitted on one day and scored on the
# other, both ways (a rule that only works on the day it was chosen on does not count). Capture = the share of the
# large-deal shops / of the large missed mesos / of the any-deal shops / of all missed deal mesos that sits in the
# best-ranked 1 / 5 / 10 / 25 / 50% of the day's set-up shops.
# Model: plain logistic regression on binned signals with a ridge penalty (numpy, Newton steps); no tuning on the scored day.
import sys, json, collections, math, re
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
R = json.load(open(D + "agents/signals/feat.json")); S = [r for r in R if r["setup"]]; del R
D1, D2 = "crawls_1209", "crawls_25h"; DAYS = {D1: [r for r in S if r["win"] == D1], D2: [r for r in S if r["win"] == D2]}
def cut(v, edges, labels, none="none"):
    if v is None: return none
    for e, l in zip(edges, labels):
        if v < e: return l
    return labels[-1]
hour = lambda r: int(cst(r["t0"], "%H"))
F = {  # signal -> bin (all known at the first closed sighting)
    "sessions": lambda r: cut(r["sessions"], [1, 3, 10, 50], ["0", "1-2", "3-9", "10-49", "50+"]),
    "days_active": lambda r: cut(r["days_active"], [1, 2, 6, 15], ["0", "1", "2-5", "6-14", "15+"]),
    "gap": lambda r: cut(r["gap_h"], [1 / 6, 1, 24, 168], ["<10m", "10-60m", "1-24h", "1-7d", "7d+"]),
    "sess_24h": lambda r: cut(r["sess_24h"], [1, 2, 5], ["0", "1", "2-4", "5+"]),
    "n_rooms": lambda r: cut(r["n_rooms"], [2, 4, 10], ["1", "2-3", "4-9", "10+"]),
    "same_room": lambda r: "none" if r["same_room_last"] is None else "same" if r["same_room_last"] else "other",
    "inst_today": lambda r: cut(r["inst_today"], [1, 2, 5], ["0", "1", "2-4", "5+"]),
    "prev_close": lambda r: cut(r["prev_close_min"], [5, 30, 180], ["<5m", "5-30m", "30m-3h", "3h+"]),
    "pdeals": lambda r: cut(r["pdeals"], [1, 2, 5], ["0", "1", "2-4", "5+"]),
    "pdeals_3d": lambda r: cut(r["pdeals_3d"], [1, 2, 5], ["0", "1", "2-4", "5+"]),
    "deal_rate": lambda r: "0" if not r["pdeals"] else cut(r["pdeals"] / max(r["sessions"], 1), [0.05, 0.2, 0.5], ["<.05", ".05-.2", ".2-.5", ".5+"]),
    "pbig": lambda r: cut(r["pbig"], [1], ["0", "1+"]),
    "st_top": lambda r: cut(r["st_top"], [3e5, 1e6, 3e6, 1e7], ["<300k", "300k-1M", "1-3M", "3-10M", "10M+"]),
    "st_items": lambda r: cut(r["st_items"], [4, 10, 16], ["1-3", "4-9", "10-15", "16+"]),
    "title_len": lambda r: cut(len(r["title"]), [4, 11, 21, 31], ["1-3", "4-10", "11-20", "21-30", "31+"]),
    "title_digit": lambda r: str(bool(re.search(r"\d", r["title"]))),
    "title_case": lambda r: "none" if not re.search(r"[A-Za-z]", r["title"]) else "caps" if r["title"] == r["title"].upper() else "lower" if r["title"] == r["title"].lower() else "mixed",
    "room": lambda r: str(r["room"]),
    "chan": lambda r: "1" if r["channel"] == 1 else "2-5" if r["channel"] <= 5 else "6-10" if r["channel"] <= 10 else "11-20" if r["channel"] <= 20 else "21-40",
    "hour": lambda r: str(hour(r) // 3),
    "room_shops": lambda r: cut(r["room_shops"], [10, 20, 25], ["0-9", "10-19", "20-24", "25+"]),
    "room_unread": lambda r: cut(r["room_unread"], [2, 3, 5], ["1", "2", "3-4", "5+"]),
}
GROUPS = {"seller history": ["sessions", "days_active", "gap", "sess_24h", "n_rooms", "same_room", "inst_today", "prev_close"],
          "deals before": ["pdeals", "pdeals_3d", "deal_rate", "pbig"], "earlier stock": ["st_top", "st_items"],
          "title": ["title_len", "title_digit", "title_case"], "place and hour": ["room", "chan", "hour"], "room state": ["room_shops", "room_unread"]}
ALL = [f for g in GROUPS.values() for f in g]
B = {f: [F[f](r) for r in S] for f in F}                       # bins once
IDX = {id(r): i for i, r in enumerate(S)}
def design(rows, feats):
    cols = [(f, l) for f in feats for l in sorted(set(B[f]))]; pos = {c: j + 1 for j, c in enumerate(cols)}
    X = np.zeros((len(rows), len(cols) + 1)); X[:, 0] = 1
    for i, r in enumerate(rows):
        k = IDX[id(r)]
        for f in feats: X[i, pos[(f, B[f][k])]] = 1
    return X, cols
def fit(X, y, lam):
    w = np.zeros(X.shape[1]); w[0] = math.log(y.mean() / (1 - y.mean())); P = np.eye(X.shape[1]) * lam; P[0, 0] = 0
    for _ in range(40):
        p = 1 / (1 + np.exp(-(X @ w))); g = X.T @ (p - y) + P @ w; H = (X * (p * (1 - p))[:, None]).T @ X + P
        step = np.linalg.solve(H, g); w -= step
        if np.abs(step).max() < 1e-7: break
    return w
rng = np.random.default_rng(1)
TOPS = (0.01, 0.05, 0.10, 0.25, 0.50)
def capture(rows, score):
    """-> per top slice: (large shops in it, large missed mesos in it, any-deal shops in it, all missed deal mesos in it)"""
    o = np.lexsort((rng.random(len(rows)), -np.asarray(score))); out = []
    big = np.array([r["big"] for r in rows], float)[o]; bm = np.array([r["big_missed"] for r in rows], float)[o]
    dl = np.array([r["deal"] for r in rows], float)[o]; em = np.array([r["ep_missed"] for r in rows], float)[o]
    for p in TOPS:
        k = int(math.ceil(p * len(rows))); out.append((big[:k].sum(), bm[:k].sum(), dl[:k].sum(), em[:k].sum()))
    return out
TOT = {w: (sum(r["big"] for r in q), sum(r["big_missed"] for r in q), sum(r["deal"] for r in q), sum(r["ep_missed"] for r in q)) for w, q in DAYS.items()}
ALLT = tuple(TOT[D1][i] + TOT[D2][i] for i in range(4))
def show(name, caps):
    """caps = {day scored: capture list}; prints each day and the two held-out days together."""
    def line(tag, c, t):
        return f"   {tag:26s} " + " | ".join(f"{100*p:>3g}%: {int(x[0]):2d}/{int(t[0])} {100*x[0]/t[0]:3.0f}% {100*x[1]/t[1]:3.0f}% . {100*x[2]/t[2]:3.0f}% {100*x[3]/t[3]:3.0f}%" for p, x in zip(TOPS, c))
    print(f"\n{name}\n   {'':26s} top slice: large shops n/all, share | share of large missed mesos . share of any-deal shops | share of all missed deal mesos")
    for w, c in caps.items(): print(line("scored on " + w, c, TOT[w]))
    if len(caps) == 2:
        c = [tuple(caps[D1][i][j] + caps[D2][i][j] for j in range(4)) for i in range(len(TOPS))]; print(line("BOTH held-out days", c, ALLT)); return c
def model(name, label, feats, lam, quiet=False):
    caps = {}; ws = {}
    for tr, te in ((D1, D2), (D2, D1)):
        Xtr, cols = design(DAYS[tr], feats); ytr = np.array([r[label] for r in DAYS[tr]], float); w = fit(Xtr, ytr, lam)
        Xte, _ = design(DAYS[te], feats); caps[te] = capture(DAYS[te], Xte @ w); ws[tr] = (w, cols)
    c = None if quiet else show(f"{name} [fitted on the other day; label {label}, ridge {lam}]", caps)
    return caps, ws, c
print(f"set-up shops: day 1 {len(DAYS[D1])}, day 2 {len(DAYS[D2])}; totals (large shops, large missed mesos, any-deal shops, all missed deal mesos): {TOT}")
print("\n######## 1. rankings with nothing fitted (one signal) ########")
def rule(name, key):
    show(name, {w: capture(q, [key(r) for r in q]) for w, q in DAYS.items()})
rule("random order", lambda r: 0)
rule("fewest earlier sessions first (the lead's)", lambda r: -r["sessions"])
rule("fewest days read before first", lambda r: -r["days_active"])
rule("longest since the seller's last shop first (never seen = top)", lambda r: r["gap_h"] if r["gap_h"] is not None else 1e9)
rule("longest since the last shop, never-seen sellers last", lambda r: r["gap_h"] if r["gap_h"] is not None else -1)
rule("most deals before first, then fewest sessions", lambda r: r["pdeals"] * 1000 - r["sessions"])
rule("most deals in the last 3 days first, then deals per session", lambda r: r["pdeals_3d"] * 1000 + (r["pdeals"] / max(r["sessions"], 1)))
print("\n######## 2. fitted on one day, scored on the other ########")
res = {}
for lam in (3, 10, 30): res[("big", lam)] = model("all signals -> LARGE deal", "big", ALL, lam)
model("seller history only -> LARGE deal", "big", GROUPS["seller history"], 10)
model("seller history + place and hour -> LARGE deal", "big", GROUPS["seller history"] + GROUPS["place and hour"], 10)
model("all signals -> deal of 100k+", "mid", ALL, 10)
res["deal"] = model("all signals -> ANY deal", "deal", ALL, 3)
model("seller history + deals before -> ANY deal", "deal", GROUPS["seller history"] + GROUPS["deals before"], 3)
model("deals before only -> ANY deal", "deal", GROUPS["deals before"], 3)
print("\n######## 3. the same models scored on the day they were fitted on (optimistic: shows how much is over-fitting) ########")
for label, lam in (("big", 10), ("deal", 3)):
    caps = {}
    for w in (D1, D2):
        X, _ = design(DAYS[w], ALL); wt = fit(X, np.array([r[label] for r in DAYS[w]], float), lam); caps[w] = capture(DAYS[w], X @ wt)
    show(f"all signals -> {label}, IN-SAMPLE", caps)
print("\n######## 4. which signal group carries the held-out ranking (top 10% / 25% of both held-out days) ########")
for label, lam in (("big", 10), ("deal", 3)):
    print(f"  label {label}:")
    for g, fs in GROUPS.items():
        caps, _, _ = model(g, label, fs, lam, quiet=True)
        c = [tuple(caps[D1][i][j] + caps[D2][i][j] for j in range(4)) for i in range(len(TOPS))]; j = 0 if label == "big" else 2
        print(f"     {g:16s} only: top 1% {int(c[0][j]):3d}, 5% {int(c[1][j]):3d}, 10% {int(c[2][j]):3d}, 25% {int(c[3][j]):3d}, 50% {int(c[4][j]):3d} of {int(ALLT[j])} shops (random: {ALLT[j]*.01:.1f}, {ALLT[j]*.05:.1f}, {ALLT[j]*.1:.1f}, {ALLT[j]*.25:.1f}, {ALLT[j]*.5:.1f})")
print("\n######## 5. the weights the two days agree on (all signals; log-odds, a positive number = more deals) ########")
for key, label in ((("big", 10), "LARGE"), ("deal", "ANY")):
    ws = res[key][1]; a = dict(zip(ws[D1][1], ws[D1][0][1:])); b = dict(zip(ws[D2][1], ws[D2][0][1:]))
    both = sorted(((a[c] + b[c]) / 2, c, a[c], b[c]) for c in a if a[c] * b[c] > 0 and min(abs(a[c]), abs(b[c])) > 0.15)
    print(f"  {label}: " + "; ".join(f"{c[0]}={c[1]} {x:+.2f}/{y:+.2f}" for m, c, x, y in both[::-1]))

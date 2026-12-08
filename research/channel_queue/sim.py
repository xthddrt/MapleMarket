"""Replay of channel rules on the window since 5 PM 12-07 (Q/data.json, Q/passes.json): 15 scrapers, each channel's
real pass time, every shop that appeared in the window with its real sightings. What the visits did not show is drawn
inside what they bound: a shop's start of set-up between the visit without it and the first with it, its opening
between the last visit not open and the first read, a deal's sale L minutes (exponential) after the opening, held to
what happened (sold before our read, or not). A rule sees only what its own passes show. Same draws for every rule.
    python sim.py [L minutes, default 2.0] [draws, default 20]"""
import json, collections, random, math, heapq, sys, statistics as st
Q = "/tmp/claude-1000/s/478660907750/scratchpad/q"
L = float(sys.argv[1]) * 60 if len(sys.argv) > 1 else 120.0
DRAWS = int(sys.argv[2]) if len(sys.argv) > 2 else 20
D = json.load(open(f"{Q}/data.json")); T0, T1 = D["T0"], D["t_end"]
P = json.load(open(f"{Q}/passes.json"))
COST = {c: st.median([p["cost"] for p in P if p["ch"] == c and "cost" in p]) for c in {p["ch"] for p in P}}
CHANNELS = sorted(COST)
CH_S, ROOM_S, FRESH_S, N_SCR, START = 9.0, 6.2, 600, 15, T0 - 2700
rooms = collections.defaultdict(list)
for v in D["visits"]:
    rooms[(v[2], v[3])].append(v)
shops = {}                                   # (channel, room, shop) -> its real sightings
for (ch, room), vs in rooms.items():
    prev = None
    for v in vs:
        if v[6] is None:
            continue
        unread = set(v[7])
        for x in v[6]:
            k = (ch, room, x)
            if k not in shops:
                shops[k] = dict(t0=prev, t1=v[0], tu=None, tr=None, last=v[0], deals=[]) if prev else None
            s = shops[k]
            if s:
                s["last"] = v[0]
                if s["tr"] is None:
                    if x in unread: s["tu"] = v[0]
                    else: s["tr"] = v[0]
        prev = v[0]
for d in D["deals"]:
    k = (d["ch"], d["room"], d["shop"])
    s = shops.get(k)
    if not s or s["tr"] is None or abs(s["tr"] - d["visit_t"]) > 1:      # (a shop standing since before the lead-in, or re-read)
        t1 = d["t_first"] or d["visit_t"]
        s = shops[k] = dict(t0=(d["prev_t"] if not d["seen_before"] else t1 - 258) or t1 - 258, t1=t1,
                            tu=d["prev_t"] if d["seen_before"] else None, tr=d["visit_t"], last=d["visit_t"], deals=[])
    s["deals"].append(d)
shops = {k: s for k, s in shops.items() if s and s["t1"] >= START - 1800}
ROOMS = collections.defaultdict(list)
for k in shops:
    ROOMS[k[0]].append(k[1])
ROOMS = {c: sorted(set(r)) for c, r in ROOMS.items()}


def world(seed):                              # one draw of what the visits did not show
    rnd = random.Random(seed)
    out = collections.defaultdict(list)       # (channel, room) -> [[A, O, gone, key, [(X, deal)]]]
    for k, s in shops.items():
        for _ in range(400):
            A = rnd.uniform(s["t0"], s["t1"])
            if s["tr"] is None:
                O, gone = math.inf, s["last"] + rnd.uniform(0, 258)
                break
            O, gone = rnd.uniform(s["tu"] if s["tu"] else A, s["tr"]), math.inf
            w = 1.0
            for d in s["deals"]:
                e = math.exp(-(s["tr"] - O) / L)
                w *= e if d["cls"] == "ordered" else 1 - e
            if rnd.random() < w / (0.3 ** len(s["deals"])) or not s["deals"]:   # (rejection; 0.3 keeps it quick, the cap is rarely hit)
                break
        deals = []
        for d in s["deals"]:
            if d["cls"] == "ordered":
                X = s["tr"] + rnd.expovariate(1 / L)
            else:                             # sold between the opening and our read
                span = s["tr"] - O
                X = O - L * math.log(1 - rnd.random() * (1 - math.exp(-span / L)))
            deals.append((X, d))
        out[(k[0], k[1])].append([A, O, gone, k, deals])
    return out


def run(W, rule, n_scr=N_SCR, skip_s=0, clear=False):
    """skip_s: a full pass leaves out a room a short pass (the patrol) entered under skip_s seconds before (clear: only
    when that visit left no shop being set up there); the pass is shorter by that room's time."""
    pend = {k: sorted(v, key=lambda s: s[0]) for k, v in W.items()}
    last = {c: START - 258 * i / len(CHANNELS) for i, c in enumerate(CHANNELS)}
    busy = {c: 0.0 for c in CHANNELS}
    know = {c: {} for c in CHANNELS}          # shops seen being set up: key -> [first seen, last looked]
    got, gaps, n_full, n_short = {}, [], 0, 0
    looked = {}                               # (channel, room) -> (a short pass's visit, shops still being set up then)
    saved = [0, 0]                            # rooms a full pass left out, rooms it entered
    alive, seen_setup = [0.0, 0, 0.0, 0.0, 0, 0], set()
    hist = {c: collections.deque() for c in CHANNELS}      # when each shop was first seen being set up
    know["hist"] = hist
    free = [(START + 17 * i, i) for i in range(n_scr)]
    heapq.heapify(free)
    while free:
        t, s = heapq.heappop(free)
        if t > T1:
            continue
        c, only = rule(t, [x for x in CHANNELS if busy[x] <= t], last, know, s)
        if only is None:
            rs, dur = ROOMS[c], COST[c]
            step = (dur - CH_S) / max(len(rs), 1)
            if skip_s:                        # (judged at the pass's start: the server decides at the claim)
                keep_r = [r for r in rs if not (t - looked.get((c, r), (-1e18, 0))[0] < skip_s and not (clear and looked[(c, r)][1]))]
                if t >= T0: saved[0] += len(rs) - len(keep_r); saved[1] += len(keep_r)
                rs, dur = keep_r, dur - step * (len(rs) - len(keep_r))
            if t >= T0: gaps.append(t - last[c]); n_full += 1
            last[c] = t
        else:
            rs, step = sorted(only), ROOM_S
            dur = CH_S + ROOM_S * len(rs)
            n_short += t >= T0
        busy[c] = t + dur
        for i, r in enumerate(rs):
            v = t + CH_S + (i + 0.5) * step
            keep = []
            for sh in pend.get((c, r), ()):
                A, O, gone, k, deals = sh
                if A > v:
                    keep.append(sh)
                elif O <= v:                  # open: read now
                    know[c].pop(k, None)
                    if O >= T0:               # as if every opened shop held a deal: its chance to be alive at this read
                        alive[0] += math.exp(-(v - O) / L); alive[1] += 1
                        alive[2 + (k in seen_setup)] += math.exp(-(v - O) / L); alive[4 + (k in seen_setup)] += 1
                    for X, d in deals:
                        got[id(d)] = (d, X > v)
                elif v >= gone:
                    know[c].pop(k, None)
                else:                         # being set up
                    if k not in know[c]:
                        hist[c].append(v); seen_setup.add(k)
                    know[c].setdefault(k, [v, v, False])[1] = v
                    keep.append(sh)
            pend[(c, r)] = keep
            if only is not None:
                looked[(c, r)] = (v, sum(1 for sh in keep if sh[0] <= v))
        heapq.heappush(free, (t + dur, s))
    res = [(d, ok) for d, ok in got.values() if d["t"] >= T0]
    unread = sum(1 for v in pend.values() for A, O, gone, k, deals in v if T0 <= O < T1 - 600)
    alive[1] += unread
    alive.append(saved)
    return res, gaps, n_full, n_short, alive


fresh = lambda know, c, t: sum(1 for f, _, _ in know[c].values() if t - f < FRESH_S)
def stalest(t, free, last, know, s=0):
    return max(free, key=lambda c: t - last[c]), None
def weighted(w):                              # staleness x (1 + w x shops seen being set up there)
    return lambda t, free, last, know, s: (max(free, key=lambda c: (t - last[c]) * (1 + w * fresh(know, c, t))), None)
def busy_w(g):                                # staleness x (the channel's new set-up shops in the last 30 min, to the power g)
    def rule(t, free, last, know, s):
        h = know["hist"]
        for c in free:
            while h[c] and t - h[c][0] > 1800: h[c].popleft()
        mean = sum(len(h[c]) for c in CHANNELS) / len(CHANNELS) + 5
        return max(free, key=lambda c: (t - last[c]) * ((len(h[c]) + 5) / mean) ** g), None
    return rule
def jump(n, mins):                            # the owner's: n+ shops being set up -> a full pass again after `mins`
    def rule(t, free, last, know, s):
        due = [c for c in free if t - last[c] >= mins * 60 and fresh(know, c, t) >= n]
        return (max(due, key=lambda c: t - last[c]) if due else max(free, key=lambda c: t - last[c])), None
    return rule
def relook(n, mins, cap=8):                   # a short pass: only the rooms with a shop seen being set up, last looked at `mins` ago;
    def rule(t, free, last, know, s):         # never while a channel has waited `cap` min for its full pass
        stale = max(free, key=lambda c: t - last[c])
        if t - last[stale] < cap * 60:
            best = None
            for c in free:
                due = [k for k, (f, l, _) in know[c].items() if t - f < FRESH_S and t - l >= mins * 60]
                rs = {k[1] for k in due}
                if len(due) >= n and (best is None or len(due) / (CH_S + ROOM_S * len(rs)) > best[0]):
                    best = (len(due) / (CH_S + ROOM_S * len(rs)), c, rs)
            if best:
                return best[1], best[2]
        return stale, None
    return rule

def patrol(n, lo=90, hi=180, again=False):    # as built (central_server.patrol_pick): n scrapers only re-look; a channel with a shop first
    def rule(t, free, last, know, s):         # seen lo..hi s ago, every room of it with a shop seen being set up in the last hi s, each shop once
        if s < n:
            best = None
            for c in free:
                near = [k for k, (f, l, done) in know[c].items() if t - f <= hi and (not done or again and t - l >= lo / 2)]
                if any(t - know[c][k][1 if again else 0] >= lo for k in near):   # (again: every lo s until hi, not once)
                    rs = {k[1] for k in near}
                    score = len(near) / (CH_S + ROOM_S * len(rs))
                    if best is None or score > best[0]:
                        best = (score, c, rs, near)
            if best:
                for k in best[3]:
                    know[best[1]][k][2] = True
                return best[1], best[2]
        return max(free, key=lambda c: t - last[c]), None
    return rule

RULES = [("stalest first (live)", stalest)]
RULES += [(f"{n} scrapers, stalest first", stalest) for n in (17, 19, 22, 30)]
RULES += [(f"jump: {n}+ set-up shops -> again at {m} min", jump(n, m)) for n, m in ((5, 2.5), (8, 2))]
RULES += [(f"patrol as built, {n} of 15 scrapers", patrol(n)) for n in (1, 2, 3)]
RULES += [(f"patrol {n}, again every {lo} s to {hi} s", patrol(n, lo, hi, True)) for n, lo, hi in ((1, 90, 600), (2, 90, 600), (3, 90, 600), (4, 90, 600), (3, 90, 360), (3, 60, 600), (4, 60, 600), (5, 60, 600))]
RULES += [(f"re-look: {n}+ due, {m} min after, cap {c}", relook(n, m, c)) for n, m, c in ((3, 1.5, 6), (3, 1, 6), (2, 1.5, 6), (3, 1.5, 5))]
if __name__ == "__main__":
    if len(sys.argv) > 3:                     # only the rules whose name holds one of these words
        RULES = [r for r in RULES if any(w in r[0] for w in sys.argv[3].split(","))]
    worlds = [world(i) for i in range(DRAWS)]
    real = D["deals"]
    print(f"L {L / 60:.1f} min, {DRAWS} draws; real: caught {sum(d['cls'] == 'ordered' for d in real) / len(real):.0%} of {len(real)} deals, "
          f"{sum(d['profit'] for d in real if d['cls'] == 'ordered') / sum(d['profit'] for d in real):.0%} of the profit")
    print(f"{'rule':<44}{'profit seen':>12}{'deals seen':>11}{'1st half':>9}{'2nd half':>9} |{'every opened shop':>18}{'seen set up':>12}{'not seen':>9} |{'round med':>10}{'90%':>6}{'max':>6}{'short/full':>11}")
    half = T0 + (T1 - T0) / 2
    for name, rule in RULES:
        acc = collections.Counter(); gp = []; nf = ns = 0; al = [0.0] * 6
        for W in worlds:
            res, gaps, a, b, alive = run(W, rule, int(name.split()[0]) if name[0].isdigit() else N_SCR)
            gp += gaps; nf += a; ns += b
            al = [x + y for x, y in zip(al, alive[:6])]
            for d, ok in res:
                p = d["profit"]
                acc["n"] += 1; acc["ok"] += ok; acc["p"] += p; acc["pok"] += p * ok
                h = "1" if d["t"] < half else "2"; acc["p" + h] += p; acc["pok" + h] += p * ok
        gp.sort()
        print(f"{name:<44}{acc['pok'] / acc['p']:>12.1%}{acc['ok'] / acc['n']:>11.1%}{acc['pok1'] / acc['p1']:>9.0%}{acc['pok2'] / acc['p2']:>9.0%} |"
              f"{al[0] / al[1]:>18.1%}{al[3] / max(al[5], 1):>12.0%}{al[2] / max(al[4], 1):>9.0%} {al[5] / al[1]:>4.0%} |"
              f"{gp[len(gp) // 2] / 60:>10.1f}{gp[int(len(gp) * .9)] / 60:>6.1f}{gp[-1] / 60:>6.1f}{ns / max(nf, 1):>11.2f}", flush=True)

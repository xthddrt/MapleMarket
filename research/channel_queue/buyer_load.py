"""Owner, 2026-12-07 night: "if i have my buyer account visit all shops that are 1.5 min to 2.5min from when we saw it
being set up, how busy will it be?" One walker on the window's real first sightings (Q/data.json): when free it takes
the channel with the most due shops per second of the trip (as central_server.buyer_patrol_pick), every room of it
with a due shop; a stop = channel change + a room each.   python buyer_load.py"""
import json, collections
Q = "/tmp/claude-1000/s/478660907750/scratchpad/q"
D = json.load(open(f"{Q}/data.json")); T0, T1 = D["T0"], D["t_end"]
seen, prev, S = set(), set(), []             # S: (first seen being set up, channel, room)
for v in D["visits"]:
    new = [x for x in v[6] or [] if (v[2], v[3], x) not in seen]
    seen.update((v[2], v[3], x) for x in new)
    if (v[2], v[3]) in prev and v[0] >= T0:
        unread = set(v[7])
        S += [(v[0], v[2], v[3])] * min(sum(x in unread for x in new), v[8])   # (not open, and no more than the visit marked being set up)
    prev.add((v[2], v[3]))
S.sort()
mins = (T1 - T0) / 60
print(f"shops first seen being set up: {len(S):,} in {mins / 60:.1f} h = {len(S) / mins:.1f} a minute over 40 channels")


def walk(lo, hi, ch_s, room_s, need=1, walkers=1):
    done = [False] * len(S)
    free, here = [T0] * walkers, [None] * walkers
    busy = stops = looked = rooms_n = 0
    a = 0                                     # first sighting still young enough
    while True:
        w = min(range(walkers), key=lambda i: free[i]); t = free[w]
        if t >= T1:
            break
        while a < len(S) and t - S[a][0] > hi:
            a += 1
        due = collections.defaultdict(list)
        i = a
        while i < len(S) and S[i][0] <= t - lo:
            if not done[i]:
                due[S[i][1]].append(i)
            i += 1
        due = {c: v for c, v in due.items() if len(v) >= need}
        if not due:
            free[w] = t + 2                   # idle: look again in 2 s
            continue
        cost = lambda c: (c != here[w]) * ch_s + room_s * len({S[i][2] for i in due[c]})
        c = max(due, key=lambda c: len(due[c]) / cost(c))
        k = cost(c)
        for i in due[c]:
            done[i] = True
        busy += k; stops += 1; looked += len(due[c]); rooms_n += len({S[i][2] for i in due[c]})
        here[w] = c; free[w] = t + k
    return busy / (T1 - T0) / walkers, stops / mins, looked / len(S), rooms_n / max(stops, 1)


print(f"\n{'walker':<58}{'busy':>6}{'channel stops a min':>21}{'rooms a stop':>14}{'shops reached in time':>23}")
for name, args in (("1 buyer, 1.5-2.5 min, 8 s a channel + 6.5 s a room", (90, 150, 8, 6.5)),
                   ("1 buyer, same, only channels with 3+ due", (90, 150, 8, 6.5, 3)),
                   ("1 buyer at a person's pace (12 s + 10 s)", (90, 150, 12, 10)),
                   ("1 buyer, wider: 1.5-4 min", (90, 240, 8, 6.5)),
                   ("2 buyers, 1.5-2.5 min", (90, 150, 8, 6.5, 1, 2)),
                   ("3 buyers, 1.5-2.5 min", (90, 150, 8, 6.5, 1, 3)),
                   ("4 buyers, 1.5-2.5 min", (90, 150, 8, 6.5, 1, 4)),
                   ("6 buyers, 1.5-2.5 min", (90, 150, 8, 6.5, 1, 6))):
    b, st, lk, rm = walk(*args)
    print(f"{name:<58}{b:>6.0%}{st:>21.1f}{rm:>14.1f}{lk:>23.0%}")

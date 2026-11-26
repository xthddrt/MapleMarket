"""Door spots: how often each channel-room (rooms 1-7) has a free spot at the door, over every look in the recordings.
A door spot: on the door's floor, one of the 2 store places nearest the door on either side (70 and 190 px from it:
within NEAR px), free for a store WIDTH px wide (room_space)."""
import json, sys, time, collections
sys.path.insert(0, sys.argv[2])
import room_space as R
S = sys.argv[1]
NEAR = 200
RAW = json.load(open(S + "/fm_maps_raw.json"))
DOOR = {}
for room in range(1, 21):
    x, y = next((p[2], p[3]) for p in RAW[str(room)]["portals"] if p[0] == "out00")
    fy = min((f[0] for f in R.rooms()[room]["floors"]), key=lambda v: abs(v - y))
    DOOR[room] = (x, fy)
F = json.load(open(S + "/traffic_factors.json"))["ch"]
def door_spots(room, stores):
    """[(px from the door, x)] of the free door spots, nearest first."""
    dx, fy = DOOR[room]
    out = []
    for y, a, b in R.free(room, stores):
        if y != fy or b - a < R.WIDTH: continue
        lo, hi = max(a, dx - NEAR), min(b, dx + NEAR)
        if hi - lo >= 0 and (b - a) >= R.WIDTH:
            x = min(max(dx, lo), hi) if not lo <= dx <= hi else dx
            x = lo if abs(lo - dx) < abs(hi - dx) else hi
            out.append((abs(x - dx), x))
    return sorted(out)
if __name__ == "__main__":
    print("the door and its floor:", {r: DOOR[r] for r in (1, 2, 5, 7)})
    hist = collections.defaultdict(lambda: [0, 0, 0])        # (ch, room) -> looks, with a door spot, with the nearest place (under 100 px)
    hours = collections.defaultdict(lambda: [0, 0]); latest = {}
    for line in open(S + "/looks2.jsonl"):
        l = json.loads(line)
        if l["room"] > 7: continue
        st = [(s[1], s[2]) for s in l["shops"] if s[5] <= 3]
        d = door_spots(l["room"], st)
        e = hist[(l["ch"], l["room"])]
        e[0] += 1; e[1] += bool(d); e[2] += bool(d and d[0][0] < 100)
        h = hours[time.localtime(l["t"]).tm_hour]; h[0] += 1; h[1] += bool(d)
    tot = sum(e[0] for e in hist.values()); yes = sum(e[1] for e in hist.values())
    print(f"looks at rooms 1-7: {tot}; with a free door spot: {yes} ({100 * yes / tot:.1f}%); with the nearest place free: {100 * sum(e[2] for e in hist.values()) / tot:.1f}%")
    for name, pick in (("by room", lambda k: k[1]), ("by channel group", lambda k: "ch 1-5" if k[0] <= 5 else "ch 6-10" if k[0] <= 10 else "ch 11-20" if k[0] <= 20 else "ch 21-30" if k[0] <= 30 else "ch 31-40")):
        g = collections.defaultdict(lambda: [0, 0])
        for k, e in hist.items(): g[pick(k)][0] += e[0]; g[pick(k)][1] += e[1]
        print(f"   {name}: " + " | ".join(f"{k}: {100 * v[1] / v[0]:.1f}%" for k, v in sorted(g.items(), key=lambda kv: str(kv[0]).zfill(9))))
    print("   by hour of day (local): " + " ".join(f"{h}:{100 * v[1] / v[0]:.0f}" for h, v in sorted(hours.items())))
    rows = sorted(((e[1] / e[0], k, e) for k, e in hist.items() if e[0] >= 20), reverse=True)
    print("channel-rooms by how often a door spot was free (20+ looks): share | looks | the channel's traffic")
    for share, (ch, room), e in rows[:25]:
        print(f"   ch {ch:2d} room {room}: {100 * share:4.0f}% of {e[0]} looks | traffic {F[str(ch)]:.2f}")
    best = [r for r in rows if r[1][0] <= 5]
    print("in channels 1-5 only:"); [print(f"   ch {k[0]:2d} room {k[1]}: {100 * s:4.0f}% of {e[0]} looks | traffic {F[str(k[0])]:.2f}") for s, k, e in best[:12]]
    json.dump([[k[0], k[1], e[0], e[1], e[2]] for k, e in hist.items()], open(S + "/door_history.json", "w"))

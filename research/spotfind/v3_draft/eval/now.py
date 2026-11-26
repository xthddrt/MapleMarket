import json, sys, time, collections
sys.path.insert(0, sys.argv[2])
import room_space as R
S = sys.argv[1]
TOP = {975, -416, -445}
NAME = {975: "top", 1185: "middle", 1425: "rock", 1515: "bottom", -445: "top step", -416: "third", -206: "second", -146: "tree step", -86: "step", -26: "cave ledge", 34: "ground"}
now = time.time()
latest = {}
for l in open(S + "/looks_now.jsonl"):
    l = json.loads(l)
    k = (l["ch"], l["room"])
    if k not in latest or l["t"] > latest[k]["t"]: latest[k] = l
srv = {(r["channel"], r["room"]): r for r in json.load(open(S + "/server_rooms.json")).get("rooms") or []}
rows = []
for (ch, room), l in latest.items():
    age = (now - l["t"]) / 60
    if age > 240: continue
    st = [(s[1], s[2]) for s in l["shops"] if s[5] <= 3]
    sp = R.spots(room, st)
    low = [s for s in sp if s[1] not in TOP]
    rows.append((ch, room, age, len(st), len(sp), len(low), low, srv.get((ch, room))))
print(f"rooms looked at in the last 4 h: {len(rows)} of 800 (40 channels x 20 rooms); the server's table has {len(srv)} rooms, {sum(1 for r in srv.values() if r['age_min'] <= 240)} counted in the last 4 h")
d = collections.Counter(min(r[5], 5) for r in rows)
print("new model, spots off the top floor: " + ", ".join(f"{k}{'+' if k == 5 else ''}: {d[k]} rooms" for k in range(6)))
both = [r for r in rows if r[7] is not None and r[7]["age_min"] <= 240]
t = collections.Counter((min(r[7]["free"], 5), min(r[5], 5)) for r in both)
print(f"rooms with both a look and a server count ({len(both)}): rows = the server's count (current rule), columns = new")
for a in range(6): print(f"   {a}{'+' if a == 5 else ' '} {[t[(a, b)] for b in range(6)]}")
pick_new = sorted((r for r in rows if 2 <= r[5] <= 3), key=lambda r: r[2])
pick_cur = sorted(((r["age_min"], k) for k, r in srv.items() if 2 <= r["free"] <= 4 and r["age_min"] <= 240 and k[1] <= 11))
print(f"current pick (the server's table: 2-4 free, rooms 1-11, under 4 h): {len(pick_cur)} rooms: " + ", ".join(f"ch {k[0]} r {k[1]}" for _, k in pick_cur))
print(f"new model, 2-3 spots off the top floor: {len(pick_new)} rooms ({sum(1 for r in pick_new if r[1] <= 11)} in rooms 1-11, {sum(1 for r in pick_new if 7 <= r[1] <= 11)} in rooms 7-11)")
for ch, room, age, n, allf, low, sp, sv in pick_new:
    print(f"   ch {ch:2d} room {room:2d}: {age:3.0f} min ago, {n:2d} stores, {low} spots (+{allf - low} on the top floor): "
          + ", ".join(f"{NAME[y]} x {x} ({w} px)" for x, y, w in sp) + (f" | server table: {sv['free']} free, {sv['age_min']:.0f} min ago" if sv else " | server table: none"))
json.dump([[r[0], r[1], round(r[2]), r[3], r[4], r[5], r[7]["free"] if r[7] else None] for r in rows], open(S + "/now_rows.json", "w"))

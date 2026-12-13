"""Each Entrance floor's direction by the least walk (room_mover.route_order; owner, 2026-12-13, OWNER_DECISIONS 202:
"each floor is not fixed in terms of the direction it takes"; "lets build the optimal pathing"): the floors top down
as ROUTE has them, each floor's rooms left to right or right to left, whichever walks least along the floors from where
we stand. A drop lands straight below; a climb at the up portals, at the left end; the last floor's end is free.
Offline: no game, no server."""
import itertools
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def route(rooms_text):
    out = []
    for part in rooms_text.split(","):
        a, _, b = part.partition("-")
        a, b = int(a), int(b or a)
        out += list(range(a, b + 1)) if a <= b else list(range(a, b - 1, -1))
    return out


FULL = route(rm.ROUTE)
X = {r: rm.ENTRANCE_PORTALS[r][0] for r in FULL}
FLOOR = {r: rm.FLOORS.index(rm.entrance_floor(r)) for r in FULL}


def walked(order, start=rm.SPAWN):
    """Map px walked along the floors in this order (the climb's own walk left out: the same for every order)."""
    top = FLOOR[order[0]]
    x = rm.UP_PORTALS[rm.FLOORS[top - 1]] if rm.FLOORS.index(start[0]) < top else start[1]
    total = 0
    for r in order:
        total += abs(x - X[r])
        x = X[r]
    return total


def in_route(rooms):
    return [r for r in FULL if r in rooms]


check("every room: ROUTE's own order (the snake already walks least)", rm.route_order(FULL), FULL)
check("rooms 17-20 left out: the climb lands at the left, so 13 to 16, then 12 to 7, then 1 to 6",
      rm.route_order(in_route(set(FULL) - {17, 18, 19, 20})),
      [13, 14, 15, 16, 12, 11, 10, 9, 8, 7, 1, 2, 3, 4, 5, 6])
check("only the ground floor, from the spawn (x 627): left end first (524 is nearer than 1344)",
      rm.route_order([6, 5, 4, 3, 2, 1]), [1, 2, 3, 4, 5, 6])
check("top floor 17 only: the drop at 706 is by room 13, so 13 to 16",
      rm.route_order([17, 16, 15, 14, 13]), [17, 13, 14, 15, 16])
check("top floor ends at 20 (1173): 16 to 13 as ROUTE", rm.route_order([17, 18, 20, 16, 15, 14, 13]),
      [17, 18, 20, 16, 15, 14, 13])
check("a sweep from this PC's logs (995 px less)", rm.route_order([17, 20, 16, 7, 8, 10, 11, 12, 3, 2, 1]),
      [17, 20, 16, 12, 11, 10, 8, 7, 1, 2, 3])
check("one room a floor: ROUTE's order (a tie keeps it)", rm.route_order([18, 15, 9, 4]), [18, 15, 9, 4])
check("standing on the top floor at 1173, rooms 13-15 only: the drop lands by 15, so 15 to 13",
      rm.route_order([15, 14, 13], start=(rm.FLOORS[3], 1173)), [15, 14, 13])
check("...at 706: 13 to 15", rm.route_order([15, 14, 13], start=(rm.FLOORS[3], 706)), [13, 14, 15])
check("no rooms: none", rm.route_order([]), [])

# Never more walking than ROUTE's order, the least of every way through (floors top down, each floor's rooms in any
# order), and the same rooms each time: 400 random sweeps
rng = random.Random(202)
worse, not_best, not_same = [], [], []
for _ in range(400):
    rooms = in_route(set(rng.sample(FULL, rng.randint(1, 20))))
    got = rm.route_order(rooms)
    if sorted(got) != sorted(rooms) or [FLOOR[r] for r in got] != sorted((FLOOR[r] for r in rooms), reverse=True):
        not_same.append(rooms)
        continue
    if walked(got) > walked(rooms):
        worse.append(rooms)
    floors = sorted({FLOOR[r] for r in rooms}, reverse=True)
    per = [[r for r in rooms if FLOOR[r] == f] for f in floors]
    if sum(map(len, per)) <= 9:   # (every order within each floor: small sweeps only)
        least = min(walked([r for f in p for r in f]) for p in itertools.product(*(itertools.permutations(f) for f in per)))
        if walked(got) != least:
            not_best.append(rooms)
check("400 random sweeps: the same rooms, floors top down", not_same, [])
check("...never more walking than ROUTE's order", worse, [])
check("...the least walking of every order within the floors (sweeps of up to 9 rooms)", not_best, [])

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

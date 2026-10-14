"""spot_model: the v2 store-spot model (research/spotfind) as the live store search uses it (owner, 2026-10-13: "use the
v2 model in the live store search"). Made-up rooms on the learned model file; nothing in the game. Prints each case and
ends with "FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import spot_model as S
import store

checks = []
checks.append(("the learned spacing: 120 px under ~150 px apart in height, none beyond",
               (S.exclusion(0), S.exclusion(90), S.exclusion(200)), (120.0, 120.0, 0.0)))
checks.append(("rooms 7-11 middle floor: the narrow slot at its right end is a place (sign x 1151-1154)",
               [x for x in range(1140, 1170) if S.allowed(11, 207, x)], [1151, 1152, 1153, 1154]))
checks.append(("...x 1161 (our 5 'nothing' tries) is inside the down arrow's zone: not a place", S.allowed(11, 207, 1161), False))
checks.append(("rooms 7-11 rock: the entrance portal (x 600-700) is a no-store zone",
               any(S.allowed(9, 455, x) for x in range(600, 700)), False))
checks.append(("rooms 7-11 bottom: the up arrow (x 100-210) is a no-store zone",
               any(S.allowed(8, 548, x) for x in range(100, 210)), False))
checks.append(("rooms 1-6 ground: the cave / ladder stretch (x 680-790) is a no-store zone",
               any(S.allowed(3, 490, x) for x in range(680, 790)), False))
ground = lambda signs: [x for x, _, _ in S.free_spots(3, 490, signs) if 800 <= x <= 900]
checks.append(("rooms 1-6 ground under the cave ledge: free when the ledge is empty", bool(ground([(560, 489), (1200, 489)])), True))
checks.append(("...blocked when a store stands on the ledge (sign y ~429)", ground([(840, 429), (560, 489), (1200, 489)]), []))
checks.append(("a store 125 px aside doesn't block (the hand rule's 130 px did)", bool(S.near_stores([[125, 0]])), False))
checks.append(("the check from the spot: a store 118 px aside blocks, 121 px doesn't, 200 px up doesn't",
               (bool(S.near_stores([[118, -5]])), bool(S.near_stores([[121, 3]])), bool(S.near_stores([[30, -200]]))),
               (True, False, False)))
fs = S.free_spots(9, 207, [(1030, 211), (400, 211)])
checks.append(("free places come one per stretch, most often taken first", [r for _, r, _ in fs] == sorted([r for _, r, _ in fs], reverse=True), True))
checks.append(("a refusal inside a zone isn't a bad place for the search (allowed False drops it)",
               [b for b in (1161, 1152) if S.allowed(11, 207, b)], [1152]))
checks.append(("store.py uses it", hasattr(store, "spot_model") and store.NARROW_PX, 16))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

"""Live: the owner's rooms 7-11 routes as the store search uses them (room_mover.go_to_floor, fast_walk_to_x,
back_to_room_entrance; owner, 2026-10-18: "can you upgrade it now. atleast for rooms 7 to 11"), timed, every dot printed.
If our store is up where we stand, it's closed first and we go back to the entrance; then to the spot (its floor, its
minimap x), the permit (store.try_permit_fast), and: "keep" leaves a store the game takes up (as the owner's cycle,
"close the shop go back to the entrance then go back to the shop location and open it again"); otherwise it's closed
again and we go back to the entrance.

    task_args.txt: --script tests\\fast_routes_live.py <room> <floor: middle | bottom | rock> <minimap x> [keep]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import room_mover as rm
import store

room, floor, x = int(sys.argv[1]), sys.argv[2], float(sys.argv[3])
KEEP = "keep" in sys.argv[4:]
T0 = time.time()


def say(what):
    p = rm.room_dot(sr.grab(hwnd))
    print(f"[{time.time() - T0:5.2f}s] {what}: dot {None if p is None else (round(p[0], 1), round(p[1], 1))}", flush=True)


def timed(mod, name):
    """Each call of mod.name printed with its time and result (where the seconds go)."""
    fn = getattr(mod, name)

    def wrap(*a, **k):
        t = time.time()
        r = fn(*a, **k)
        print(f"      {name}{tuple(x for x in a[1:] if not callable(x))}: {time.time() - t:.2f}s -> {r}", flush=True)
        return r
    setattr(mod, name, wrap)


for n in ("fast_walk_to_x", "walk_to_x", "_drop", "_rope_to_middle", "_jump_onto_rock", "to_bottom_level", "take_portal",
          "_settled_dot", "set_minimap"):
    timed(rm, n)
for n in ("try_open_here", "find_inventory", "close_inventory"):
    timed(store, n)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.3)
try:
    rm.show_room_minimap(hwnd)
    say("start")
    if sr.find_anchor(sr.grab(hwnd)) is not None:
        t = time.time()
        closed = store.close_store(hwnd)
        store.close_inventory(hwnd)
        say(f"STORE CLOSED: {closed} ({time.time() - t:.1f}s)")
        if not closed:
            raise SystemExit("our store didn't close: stopped (we can't walk with its window up)")
    t = time.time()
    ok = rm.back_to_room_entrance(hwnd, room, keep_minimap=True)
    say(f"BACK AT THE ENTRANCE: {ok} ({time.time() - t:.1f}s)")
    if not ok:
        raise SystemExit("not at the entrance")
    # (planned as the search does, at the entrance: the store standing at minimap x (a test at another's store: our
    # sign onto its sign, d = 0), its minimap target from our name tag; then centred on it by store.centre_on_spot)
    import room_crawler as rc
    f = sr.grab(hwnd)
    tag, dot0 = store.name_tag(f), rm.room_dot(f)
    signs = [rc.STANDS_FOR.get(q, q) for q in rc.find_shops(f)]
    fl = rm.layout(room)["floors"][floor]
    want = (tag[0] + (x - dot0[0]) * rm.MINIMAP_SCALE + store.SIGN_FROM_TAG[0],
            tag[1] + (fl - dot0[1]) * rm.MINIMAP_SCALE + store.SIGN_FROM_TAG[1])
    near = [q for q in signs if abs(q[1] - want[1]) <= 45 and abs(q[0] - want[0]) <= 60]
    sign = min(near, key=lambda q: abs(q[0] - want[0])) if near else None
    target = x if sign is None else dot0[0] + ((sign[0] - store.SIGN_FROM_TAG[0]) - tag[0]) / rm.MINIMAP_SCALE
    print(f"  the spot: the store at sign {sign} (looked near {tuple(round(v) for v in want)}); minimap target "
          f"{target:.1f}", flush=True)
    t = time.time()
    got = rm.go_to_floor(hwnd, room, floor)
    say(f"ON THE {floor.upper()} FLOOR: {got is not None} ({time.time() - t:.1f}s)")
    got = rm.fast_walk_to_x(hwnd, target)
    say(f"AT THE SPOT by the minimap (x {target:.1f}) in {time.time() - t:.1f}s")
    if sign is not None:
        off = store.centre_on_spot(hwnd, sign[0] - tag[0], 0, dot0)
        say(f"CENTRED: {off} px off, in {time.time() - t:.1f}s")
    t = time.time()
    res, box = store.try_permit_fast(hwnd)
    if res == "named":
        named = store.name_store(hwnd, box, print)
        res = {"open": "TAKEN", "refused": "refused after naming"}.get(named, named)
        if named == "open" and not KEEP:
            store.close_store(hwnd)
    if not (KEEP and res == "TAKEN"):
        store.close_inventory(hwnd)
    say(f"PERMIT: {res} ({time.time() - t:.1f}s)")
    if not (KEEP and res == "TAKEN"):
        t = time.time()
        ok = rm.back_to_room_entrance(hwnd, room, keep_minimap=True)
        say(f"BACK AT THE ENTRANCE: {ok} ({time.time() - t:.1f}s)")
    print("DONE", flush=True)
finally:
    sr.release_keys()

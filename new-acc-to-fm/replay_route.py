"""Walk a route exactly as the owner did, from the owner's recording (owner, 2026-11-27: "the goal is to get to the map
i did. so you have to follow the route exactly. and there are some areas where you need precise jumps and arrow
keys"; first route: captures/level15/seg2c-route-*, Maple Road maps 0 -> 10 -> 20 -> 30 -> 40).

From the recording: on each map, every arrow and jump key the owner held, when (seconds after that map's "set field"
arrived) and for how long; and where the owner was (the client's own move messages, every ~0.5 s). Live: the same keys
at the same times after our own "set field" for that map (packet_shop's feed of the display's packet recording), so
each map starts again from its fixed arrival spot. Each of our move messages on the ground then moves the timing to
when the owner was at that x (at that height), so jumps go where the owner jumped; two in a row off the owner's way and
every key is let go and it stops. The first map has no arrival to time from: it starts when asked, after walking to
where the owner stood (the login's spot varies), the owner's wait before the first key cut to START_S.

The route as kept in git, new-acc-to-fm/data/ref/route.json (export_refs.py: read_route of seg2c-route), unless a
recording is named: a PC without captures/level15 runs it too. The packets: the display's own recording (packet_shop's
"packet_capture_dir", this checkout's captures/packets unless set).

    DISPLAY=:9 MM_NESTED=1 python new-acc-to-fm/replay_route.py [recording] [--packets <folder>]
    python new-acc-to-fm/replay_route.py --show [recording]      (the route as read; nothing pressed)
"""
import argparse
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_shop as ps

KEYS = {"Right": "right", "Left": "left", "Up": "up", "Down": "down", "Shift_L": "shift"}
GROUND = lambda fh: fh not in (None, 0) and fh < 65532   # (0: in the air, where a move message gives the jump's start;
                                                         #  65532-65534: ropes and ladders)
START_S = 0.4        # the first map: the first key this long after the start
ARRIVE_S = 6.0       # a map's "set field" must come this long after the last key on the map before
WALK_PX_S = 154      # walking speed on the ground (the owner's move messages: 77 px each 0.5 s)


ROUTE_SAVED = os.path.join(ROOT, "new-acc-to-fm", "data", "ref", "route.json")   # (export_refs.py: read_route's, in git)


def saved_route():
    """read_route's route as export_refs.py kept it in git, or None."""
    if not os.path.exists(ROUTE_SAVED):
        return None
    return [(m, [tuple(k) for k in keys], [tuple(w) for w in where], start and tuple(start))
            for m, keys, where, start in json.load(open(ROUTE_SAVED))]


def read_route(rec):
    """[(map id, [(t, hold, key)], [(t, x, y) on the ground], (x, y) entered at)] in the owner's order; t in seconds after the map's set field."""
    pk = [json.loads(l) for l in open(os.path.join(rec, "packets-decoded.jsonl"))]
    maps = [(r["time_ns"], ps.map_id(bytes.fromhex(r["body_hex"]))) for r in pk if r.get("name") == "set_field"
            or r["opcode"] == "0x1a5"]
    moves = [(r["time_ns"],) + ps.own_move(bytes.fromhex(r["body_hex"])) for r in pk if r["opcode"] == "0xdb"]
    held, down = [], {}
    for e in map(json.loads, open(os.path.join(rec, "input.jsonl"))):
        if e["kind"] == "key_down" and e["key"] in KEYS and e["key"] not in down:
            down[e["key"]] = e["t"]   # (the rest of its key_downs are the keyboard's repeat)
        elif e["kind"] == "key_up" and e["key"] in down:
            held.append((down.pop(e["key"]), e["t"], e["key"]))
    route = []
    for i, (t, m) in enumerate(maps):
        end = maps[i + 1][0] if i + 1 < len(maps) else float("inf")
        keys = sorted(((a - t) / 1e9, (b - a) / 1e9, KEYS[k]) for a, b, k in held if t <= a < end)
        where = [((mt - t) / 1e9, x, y) for mt, x, y, fh in moves if t <= mt < end and GROUND(fh)]
        start = next(((x, y) for mt, x, y, fh in moves if t <= mt < end), None)   # (where the map was entered)
        route.append((m, keys, where, start))
    while route and not route[0][1]:
        route.pop(0)   # (maps before the walk: the login's)
    return route


def owner_at(where, t):
    """The owner's (x, y) at t, between the two move messages around it."""
    before = [w for w in where if w[0] <= t]
    after = [w for w in where if w[0] > t]
    if not before:
        return where[0][1:] if where else None
    if not after:
        return before[-1][1:]
    (t0, x0, y0), (t1, x1, y1) = before[-1], after[0]
    t0 = max(t0, t1 - 0.55)   # (standing still sends nothing: the move after a gap covers its last ~0.5 s only)
    if t <= t0:
        return x0, y0
    f = (t - t0) / (t1 - t0)
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


def owner_time(where, x, y, around, slack=1.5):
    """When the owner, walking on the ground at our height (y), was at x: between two of the owner's ground move
    messages at that height around x, the one nearest `around` (the owner's time we think it is), within slack s."""
    best = None
    for (t0, x0, y0), (t1, x1, y1) in zip(where, where[1:]):
        if not min(y0, y1) - 6 <= y <= max(y0, y1) + 6 or x0 == x1 or not min(x0, x1) <= x <= max(x0, x1):   # (slopes)
            continue
        t = t0 + (x - x0) / (x1 - x0) * (t1 - t0)
        if abs(t - around) <= slack and (best is None or abs(t - around) < abs(best - around)):
            best = t
    return best


def walk_to(gio, x, near=10):
    """Walk along the ground to x: hold the arrow for the distance at walking speed, read the move message the client
    sends as we stop, again until within near px (the login's spot isn't fixed: -189 then -94 on map 0, 2026-11-27)."""
    for _ in range(8):
        ps.FEED.poll()
        mv = ps.FEED.moved
        if mv is None:
            return None
        dx = x - mv[1]
        if abs(dx) <= near:
            return mv[1:3]
        key = "right" if dx > 0 else "left"
        gio.key_down(key)
        time.sleep(max(0.06, abs(dx) / WALK_PX_S - 0.05))
        gio.key_up(key)
        end = time.time() + 1.5
        while time.time() < end and ps.FEED.moved[0] == mv[0]:
            time.sleep(0.05)
            ps.FEED.poll()
        time.sleep(0.3)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recording", nargs="?", help="a route recording (captures/level15/seg2c-route-*); default: "
                    "data/ref/route.json, else the newest recording")
    ap.add_argument("--packets", default=None, help="the display's packet recording folder (default: packet_shop's)")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    newest = (sorted(glob.glob(os.path.join(ROOT, "captures", "level15", "seg2c-route-*"))) or [None])[-1]
    route = read_route(a.recording) if a.recording else saved_route() or (newest and read_route(newest))
    if not route:
        sys.exit("STOPPED: no route: neither new-acc-to-fm/data/ref/route.json nor captures/level15/seg2c-route-* "
                 "(new-acc-to-fm/export_refs.py, where the recording is, makes it)")
    a.packets = a.packets or ps._setting("packet_capture_dir", os.path.join(ROOT, "captures", "packets"))
    if a.show:
        for m, keys, where, start in route:
            print(f"map {m}: {len(keys)} keys, {len(where)} positions; first {where[:1]}, keys {keys}")
        return
    import game_io as gio
    ps.FEED = ps.Feed(os.path.expanduser(a.packets))
    ps.FEED.poll()
    if not ps.FEED.fresh():
        sys.exit(f"STOPPED: no fresh packet recording in {a.packets}")
    held = set()

    def let_go():
        for k in list(held):
            gio.key_up(k)
            held.discard(k)

    t_start = time.time()
    try:
        for n, (m, keys, where, start) in enumerate(route):
            if n == 0:
                ps.FEED.poll()
                if ps.FEED.map != m:
                    sys.exit(f"STOPPED: on map {ps.FEED.map}, the route starts on {m}")
                if walk_to(gio, start[0]) is None:   # (x: the owner's spawn was in the air; on the ground from there)
                    sys.exit(f"STOPPED: couldn't walk to x {start[0]}, where the owner started (at {ps.FEED.moved})")
                time.sleep(0.5)
                anchor = time.time() + START_S - keys[0][0]
            else:
                end = time.time() + ARRIVE_S
                while not (ps.FEED.map == m and ps.FEED.room_at / 1e9 > t_start):
                    if time.time() > end:
                        sys.exit(f"STOPPED: map {m} didn't come (on {ps.FEED.map})")
                    time.sleep(0.01)
                    ps.FEED.poll()
                anchor = ps.FEED.room_at / 1e9   # (the set field's own time: the owner's keys were timed from it)
            # (the owner's times; live = anchor + owner time, the anchor moved by every ground move message to where
            #  the owner was at that x: a jump goes where the owner jumped, not just when; 2026-11-27 14:1x, by time
            #  alone map 0 was 26 px behind at the first jump and the second hit the ledge's wall)
            events = sorted([(t, "down", k) for t, h, k in keys] + [(t + h, "up", k) for t, h, k in keys])
            moved, seen, misses = 0.0, None, 0
            for at, what, k in events:
                while True:
                    ps.FEED.poll()
                    mv = ps.FEED.moved
                    if mv is not None and mv[0] != seen and ps.FEED.map == m and \
                            mv[0] / 1e9 > anchor + keys[0][0] + 0.5 and GROUND(mv[3]):   # (standing, landing sends
                        seen = mv[0]                                                       #  nothing: from walking on)
                        t_owner = owner_time(where, mv[1], mv[2], mv[0] / 1e9 - anchor)
                        if t_owner is None:
                            misses += 1
                            if misses >= 2:
                                let_go()
                                o = owner_at(where, mv[0] / 1e9 - anchor)
                                sys.exit(f"STOPPED on map {m}: at {mv[1:3]}, off the owner's way (the owner at that "
                                         f"moment: {o and (round(o[0]), round(o[1]))})")
                        else:
                            misses = 0
                            new_anchor = mv[0] / 1e9 - t_owner
                            moved = max(moved, abs(new_anchor - anchor))
                            anchor = new_anchor
                    now = time.time()
                    if now >= anchor + at - 0.002:
                        break
                    time.sleep(min(0.005, anchor + at - now))
                (gio.key_down if what == "down" else gio.key_up)(k)
                (held.add if what == "down" else held.discard)(k)
            print(f"  map {m}: {len(keys)} keys, timing moved by at most {moved * 1000:.0f} ms to the owner's places", flush=True)
    finally:
        let_go()
    end = time.time() + ARRIVE_S
    while time.time() < end:
        ps.FEED.poll()
        if ps.FEED.room_at / 1e9 > t_start and ps.FEED.map not in [r[0] for r in route[:-1]]:
            break
        time.sleep(0.05)
    print(f"ARRIVED on map {ps.FEED.map} in {time.time() - t_start:.1f} s", flush=True)


if __name__ == "__main__":
    main()

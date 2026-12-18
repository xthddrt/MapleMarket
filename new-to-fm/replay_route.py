"""Walk a route exactly as the owner did, from the owner's recording (owner, 2026-11-27: "the goal is to get to the map
i did. so you have to follow the route exactly. and there are some areas where you need precise jumps and arrow
keys"; the route: data/route.json, the owner's Maple Road walk, maps 0 -> 10 -> 20 -> 30 -> 40).

From the recording: on each map, every arrow and jump key the owner held, when (seconds after that map's "set field"
arrived) and for how long; and where the owner was (the client's own move messages, every ~0.5 s). Live: the same keys
at the same times after our own "set field" for that map (packet_shop's feed of the display's packet recording), so
each map starts again from its fixed arrival spot. Each of our move messages on the ground then moves the timing to
when the owner was at that x (at that height), so jumps go where the owner jumped; two in a row off the owner's way and
every key is let go and it stops. The first map has no arrival to time from: it starts when asked, after walking to
where the owner stood (the login's spot varies), the owner's wait before the first key cut to START_S.

    DISPLAY=:9 MM_NESTED=1 python new-to-fm/replay_route.py [--packets captures/packets]
    python new-to-fm/replay_route.py --show      (the route; nothing pressed)
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_shop as ps

GROUND = lambda fh: fh not in (None, 0) and fh < 65532   # (0: in the air, where a move message gives the jump's start;
                                                         #  65532-65534: ropes and ladders)
START_S = 0.4        # the first map: the first key this long after the start
RETRIES = 2          # a map tried again this many times (from where the owner entered it) before the route stops
UP_MIN_S = 0.25      # a portal's Up held at least this long: the owner's 64 ms tap on map 10 went unseen by a game drawing
                     # slower than that (work-1 :5, 2026-12-03 14:44, two games and a runner on 4 cores: "map 20 didn't come")
ARRIVE_S = 6.0       # a map's "set field" must come this long after the last key on the map before
NEAR_WAY_PX = 400   # off the owner's way at the same height by this much at most: walked onto it, the owner's keys from there
WALK_PX_S = 154      # walking speed on the ground (the owner's move messages: 77 px each 0.5 s)


def read_route():
    """[(map id, [(t, hold, key)], [(t, x, y) on the ground], (x, y) entered at)] in the owner's order; t in seconds after
    the map's set field: every arrow and jump key the owner held, and the owner's ground move messages, on each map
    (data/route.json, read from captures/level15/seg2c-route's keys and packets)."""
    return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "route.json")))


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


def resume_time(where, x, y):
    """When the owner, on the ground at our height (y), was at x, at any time on the map (the first): where the owner's
    keys can be taken up again from where we stand. None: not on the owner's way. (Owner, 2026-12-10, HOME-2 :12's
    JuniperFinch 7 s behind on map 30, sent back toward the map's entry it couldn't walk to: "i already have a good script
    for you can you not see where it can be applied again")"""
    ground = [(w0, w1) for w0, w1 in zip(where, where[1:]) if abs(w1[2] - w0[2]) <= 64]   # (not a jump or a climb
    #  between two steps: map 30's 1360 -> (1434, -25) up the rope; joined there, the jump was already "over")
    t = next((w0[0] + (x - w0[1]) / (w1[1] - w0[1]) * (w1[0] - w0[0]) for w0, w1 in ground
              if w0[1] != w1[1] and min(w0[1], w1[1]) <= x <= max(w0[1], w1[1])
              and min(w0[2], w1[2]) - 6 <= y <= max(w0[2], w1[2]) + 6), None)
    if t is None:   # (a step at either end of the owner's ground there: within a walk's stop, walk_to's near)
        ends = [w for w in where if abs(w[2] - y) <= 6 and abs(w[1] - x) <= 15]
        t = min(ends, key=lambda w: abs(w[1] - x))[0] if ends else None
    return t


def nearest_way(where, x, y):
    """The x of the owner's nearest ground step at our height (y), or None: where a walk puts us on the owner's way (HOME-2
    :12 on map 30, 2026-12-10: 120 px past the owner's last ground step before the rope)."""
    xs = [w[1] for w in where if abs(w[2] - y) <= 6]
    return min(xs, key=lambda wx: abs(wx - x)) if xs else None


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
    ap.add_argument("--packets", default=os.path.join(ROOT, "captures", "packets"),
                    help="the display's packet recording (this checkout's sandbox writes it here)")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    route = read_route()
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
    maps = [r[0] for r in route]
    if ps.FEED.map == maps[-1]:   # (already on the route's last map: a run again after its portal came late; nothing to do)
        print(f"  on map {ps.FEED.map}, the route's end: done", flush=True)
        return
    if ps.FEED.map in maps[1:-1]:   # (a route stopped on a later map: on from that map, from where the owner entered it;
        route = route[maps.index(ps.FEED.map):]   # owner, 2026-12-03: "upgrade the launch code", :5 stopped on map 10)
        print(f"  on map {ps.FEED.map}: the route from there", flush=True)

    def let_go():
        for k in list(held):
            gio.key_up(k)
            held.discard(k)

    def play(m, keys, where, anchor, from_t=None):
        """The owner's keys on map m from anchor; None when played, else why it went off the owner's way. from_t: taken up
        at that owner time (where we stand: resume_time): a key held then is pressed at once for the rest of its hold,
        the ones over before it left out."""
        if from_t is not None:
            keys = [(max(t, from_t), t + h - max(t, from_t), k) for t, h, k in keys if t + h > from_t]
            if not keys:
                return None
        # (the owner's times; live = anchor + owner time, the anchor moved by every ground move message to where
        #  the owner was at that x: a jump goes where the owner jumped, not just when; 2026-11-27 14:1x, by time
        #  alone map 0 was 26 px behind at the first jump and the second hit the ledge's wall)
        events = sorted([(t, "down", k) for t, h, k in keys] +
                        [(t + (max(h, UP_MIN_S) if k == "up" else h), "up", k) for t, h, k in keys])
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
                            return (f"at {mv[1:3]}, off the owner's way (the owner at that moment: "
                                    f"{o and (round(o[0]), round(o[1]))})")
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
        return None

    # A map whose next map didn't come, or that went off the owner's way: back to where the owner entered it (its portal's
    # spot) and its keys again, up to RETRIES times a map (owner, 2026-12-03: "if one room to another fails. retrace to
    # original portal position and try again")
    t_start = time.time()
    n, tries, from_entry = 0, 0, True   # (from_entry: map n played from where the owner entered it: the first, a retry)
    try:
        while n < len(route):
            m, keys, where, start = route[n]
            if from_entry:
                ps.FEED.poll()
                if ps.FEED.map != m:
                    sys.exit(f"STOPPED: on map {ps.FEED.map}, the route {'goes again' if tries else 'starts'} on {m}")
                if not keys:   # (the last map: nothing to press)
                    break
                # Where we stand on the owner's way (a retry, or a route started on a later map): the owner's keys from the
                # moment the owner stood there, not back to the map's entry (map 30's is 1300 px back, under ledges: the
                # walk there never came, HOME-2 :12 2026-12-10). Not map 0: the login's spot comes before the owner's way.
                mv = ps.FEED.moved
                from_t = resume_time(where, mv[1], mv[2]) if m != maps[0] and mv is not None and GROUND(mv[3]) else None
                near = nearest_way(where, mv[1], mv[2]) if m != maps[0] and mv is not None and GROUND(mv[3]) else None
                if from_t is None and near is not None and abs(near - mv[1]) <= NEAR_WAY_PX:   # (just off it: a walk onto it)
                    got = walk_to(gio, near)
                    mv = ps.FEED.moved
                    if got is not None and mv is not None:
                        from_t = resume_time(where, mv[1], mv[2])
                if from_t is not None and from_t > keys[0][0] + 0.5:
                    print(f"  map {m}: at {tuple(mv[1:3])}, where the owner was {from_t:.1f} s in: the owner's keys from "
                          f"there", flush=True)
                    anchor = time.time() - from_t
                else:
                    from_t = None
                    if walk_to(gio, start[0]) is None:   # (x: the owner's spawn was in the air; on the ground from there)
                        sys.exit(f"STOPPED: couldn't walk to x {start[0]}, where the owner entered map {m} (at {ps.FEED.moved})")
                    time.sleep(0.5)
                    anchor = time.time() + START_S - keys[0][0]
            else:
                end, again = time.time() + ARRIVE_S, True
                while not (ps.FEED.map == m and ps.FEED.room_at / 1e9 > t_start):
                    if time.time() > end and again:   # (still on the map before, at its portal: Up once more)
                        again, end = False, time.time() + ARRIVE_S
                        print(f"  map {m} didn't come in {ARRIVE_S:.0f} s: Up again at the portal", flush=True)
                        gio.key_down("up")
                        time.sleep(UP_MIN_S)
                        gio.key_up("up")
                    elif time.time() > end:
                        break
                    time.sleep(0.01)
                    ps.FEED.poll()
                if not (ps.FEED.map == m and ps.FEED.room_at / 1e9 > t_start):
                    if ps.FEED.map == route[n - 1][0] and tries < RETRIES:
                        tries += 1
                        print(f"  map {m} didn't come: back to where map {route[n - 1][0]} was entered, its keys again "
                              f"({tries}/{RETRIES})", flush=True)
                        n, from_entry = n - 1, True
                        continue
                    sys.exit(f"STOPPED: map {m} didn't come (on {ps.FEED.map})")
                tries, from_t = 0, None
                anchor = ps.FEED.room_at / 1e9   # (the set field's own time: the owner's keys were timed from it)
            off = play(m, keys, where, anchor, from_t)
            if off:
                if tries < RETRIES:
                    tries += 1
                    print(f"  map {m}: {off}: the owner's keys again, from where it stands on the owner's way (else from "
                          f"where the map was entered) ({tries}/{RETRIES})", flush=True)
                    from_entry = True
                    continue
                sys.exit(f"STOPPED on map {m}: {off}")
            n, from_entry = n + 1, False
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

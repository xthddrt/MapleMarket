"""Live (owner, 2026-10-18: "first can you replicate it"): the owner's recorded routes in a room 7-11 (one layout), from
the room's portal (where we arrive) to a store spot and back, steered by our dot on the room's open minimap
(room_mover.room_dot). Each route is its positions from the owner's recordings (ROUTES), replayed the optimised way
(owner: "when you do it just position character directly there"): a key held until the dot is a release point short of
the target (walking carries ~1 px), a short tap only if it still misses; no shuffling.

    upper        captures/moves_20261018_060217 (room 9, good): Right held to x 78.5; then (Right still held) Shift (jump)
                 + Up: the rope at x 83.5 is grabbed; Up held to the platform (y 57.5); Left to the spot, x 79.5.
                 Back: Left to x 70.5 (right above the portal); Down held + Shift: dropped through the platform onto the
                 portal floor (y 72.5)
    ground_left  captures/moves_20261018_062532 + _063019 (room 8; owner: "i am going to spots where there is an existing
                 shop but you can use this for when there is a real space there"; the second "a bad one ... i kept
                 shuffling to the spot and switched tabs unneccesarily ... can you do a replication after review that is
                 optimized version"): Left held off the portal's raised platform (its edge ~x 59) onto the ground floor
                 (y 78.5) to the spot (Dunatar's, x 34.5; BowMaster1's ~x 44.5 in the first). Back: Right held, Shift at
                 x 58.5 with Up held through the jump (landed on the platform at x 64.5), Right let go short of the
                 portal

At the spot, as the owner did (owner, 2026-10-18: "when i say replicate it i mean also to open iventory with i and
open the shop with clicking permit"): store.try_permit_fast (I, the permit double-clicked, no needless tab clicks); the
name box, if the game offers it, named and Enter (store.SPACE_ONLY's way), then the set-up store closed at once
(nothing listed); a refusal closed. Then back to the portal.
Starts where we arrive in the room (dot ~ (70.5, 72.5)); the minimap is opened if it isn't. Every dot is printed.

    task_args.txt: --script tests\\route_replay_live.py [pause s at the spot, default 2] [route, default upper] [spot x]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import room_mover as rm
import store

PORTAL = (70.5, 72.5)     # where we arrive (the room's portal)
STOP = 0.5                # within this many minimap px of a target x: there
CARRY = 1.0               # a walk let go this far short of a target slides onto it (2026-10-18 replays: 71.5 -> 70.5)
ROUTES = {
    "upper": {"jump_at_x": 78.5, "rope_x": 83.5, "platform_y": 57.5, "spot_x": 79.5},
    "ground_left": {"ground_y": 78.5, "spot_x": 34.5, "jump_at_x": 58.5, "landed_x": 64.5},
    "upper_right": {"jump_at_x": 78.5, "rope_x": 83.5, "platform_y": 57.5, "spot_x": 89.5},
}
SCALE = 16.0              # screen px per minimap px (room 8 recording, portal -> Dunatar's: tag 711 -> 171, the view 19 px, 35 dots)
SIGN_TO_TAG = 42          # a store's owner stands with its name tag this far right of the store's sign point (store's
                          # SIGN_FROM_TAG; the owner's recording at Dunatar's: sign 136, our tag 176, BowMaster1 311 -> 352)
SLIDE_PX = 17             # a walk at full speed let go slides this far (the owner's recording: let go ~188, stopped 171)
CENTRE_TOL = 4            # centred: our name tag within this many screen px of the store owner's (owner, 2026-10-18:
                          # "you tried to open shop when you were several pixels left ... you have to be centered")
PAUSE_S = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
ROUTE = sys.argv[2] if len(sys.argv) > 2 else "upper"
R = dict(ROUTES[ROUTE])
CYCLE = "cycle" in sys.argv[3:]   # (owner, 2026-10-18: "where you close the shop go back to the entrance then go back to
#   the shop location and open it again"): start at the spot with our store up; close it, to the portal, back, open it
for a in sys.argv[3:]:
    if a != "cycle":
        R["spot_x"] = float(a)
T0 = time.time()
held = set()


def dot():
    p = rm.room_dot(sr.grab(hwnd))
    return None if p is None else (round(p[0], 1), round(p[1], 1))


def say(what, p=None):
    p = p if p is not None else dot()
    print(f"[{time.time() - T0:5.2f}s] {what}: dot {p}", flush=True)
    return p


def down(k):
    sr.key_down(k)
    held.add(k)


def up(k):
    sr.key_up(k)
    held.discard(k)


def wait_dot(done, timeout):
    """Poll the dot until done(dot) or timeout; the last dot."""
    end, p = time.time() + timeout, None
    while time.time() < end:
        p = dot()
        if p is not None and done(p):
            break
        time.sleep(0.02)
    return p


def hold_until(key, done, timeout):
    """Hold key until done(dot) or timeout; the last dot."""
    down(key)
    try:
        return wait_dot(done, timeout)
    finally:
        up(key)


def settle_x(target, timeout=3.0):
    """Short taps toward target x until within STOP (the owner: "position character directly there")."""
    end = time.time() + timeout
    while time.time() < end:
        p = dot()
        if p is None:
            time.sleep(0.05)
            continue
        dx = target - p[0]
        if abs(dx) <= STOP:
            return p
        k = "right" if dx > 0 else "left"
        down(k)
        time.sleep(min(0.25, max(0.04, abs(dx) * 0.06)))   # (~10 px a second walking)
        up(k)
        time.sleep(0.12)
    return dot()


def still(timeout=0.8):
    """The dot once it stops moving (the same for 0.1 s: a walk's slide over; 0.15 s fixed wasn't, 34.5 -> 33.5 during
    the permit, 2026-10-18)."""
    end, last, since = time.time() + timeout, None, time.time()
    while time.time() < end:
        p = dot()
        if p != last:
            last, since = p, time.time()
        elif p is not None and time.time() - since >= 0.1:
            break
        time.sleep(0.02)
    return last


def walk_to(target_x, timeout=5.0):
    """Hold Left/Right until CARRY short of target_x, let the slide finish, a tap only if it misses."""
    p = dot()
    if p is not None and abs(p[0] - target_x) > STOP:
        if target_x < p[0]:
            hold_until("left", lambda q: q[0] <= target_x + CARRY, timeout)
        else:
            hold_until("right", lambda q: q[0] >= target_x - CARRY, timeout)
        p = still()
    if p is None or abs(p[0] - target_x) > STOP:
        p = settle_x(target_x, timeout=1.0)
        p = still() or p
    return p


def target_sign(spot_x, floor_y):
    """The store standing at the route's spot (minimap spot_x on the floor at minimap floor_y), as seen now: (its sign
    point, a picture cut around it to follow it while the screen scrolls), or None. Picked by where the spot falls on
    screen from our dot and name tag (SCALE): the sign nearest there on that floor."""
    import store
    import room_crawler as rc
    f = sr.grab(hwnd)
    p, tag = rm.room_dot(f), store.name_tag(f)
    if p is None or tag is None:
        return None
    want_x = tag[0] + (spot_x - p[0]) * SCALE - SIGN_TO_TAG
    want_y = tag[1] + (floor_y - p[1]) * SCALE - 94     # (a sign stands ~94 px above its owner's name tag)
    signs = [(x, y) for x, y in rc.find_shops(f) if abs(y - want_y) <= 45 and abs(x - want_x) <= 50]
    if not signs:
        print(f"    no store's sign near the spot (screen ~({want_x:.0f}, {want_y:.0f}))", flush=True)
        return None
    sx, sy = min(signs, key=lambda s: abs(s[0] - want_x))
    y0, x0 = max(0, sy - 12), max(0, sx - 20)
    print(f"    the spot's store: its sign at ({sx}, {sy}) (looked for ~({want_x:.0f}, {want_y:.0f})); "
          f"centred = our name tag at x {sx + SIGN_TO_TAG}", flush=True)
    return (sx, sy), f[y0:sy + 12, x0:sx + 20].copy(), (sx - x0, sy - y0)


def centre_offset(target):
    """Screen px from our name tag to where it is centred on the target store (+: to the right), as seen now; None
    when the tag or the sign isn't found."""
    import cv2
    import store
    (sx, sy), pic, (ox, oy) = target
    f = sr.grab(hwnd)
    tag = store.name_tag(f)
    y0 = max(0, sy - 80)
    band = f[y0:sy + 80]
    r = cv2.matchTemplate(band, pic, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(r)
    if tag is None or best < 0.7:
        return None
    return at[0] + ox + SIGN_TO_TAG - tag[0]


def centre_on(target, timeout=6.0):
    """Walk until our name tag is on the target store's owner: the key let go SLIDE_PX short, the slide waited out;
    one short tap only if it's still off by more than CENTRE_TOL. The final offset."""
    off = centre_offset(target)
    if off is None:
        return None
    if abs(off) > CENTRE_TOL:
        k = "right" if off > 0 else "left"
        sign = 1 if off > 0 else -1
        down(k)
        end, last = time.time() + timeout, off
        try:
            while time.time() < end:
                o = centre_offset(target)
                if o is not None:
                    last = o
                    if o * sign <= min(SLIDE_PX, abs(off) / 2):
                        break
                time.sleep(0.01)
        finally:
            up(k)
        print(f"    let go {last:+d} px from centred", flush=True)
        still()
        off = centre_offset(target)
        print(f"    stopped {off:+d} px from centred" if off is not None else "    (lost the tag)", flush=True)
    for _ in range(3):                           # (a miss: short taps, as few as it takes)
        if off is None or abs(off) <= CENTRE_TOL:
            break
        k = "right" if off > 0 else "left"
        down(k)
        time.sleep(min(0.15, max(0.03, abs(off) / 400)))
        up(k)
        still()
        off = centre_offset(target)
        print(f"    tap {k}: {off:+d} px from centred" if off is not None else "    (lost the tag)", flush=True)
    return off


def to_spot_upper():
    hold_until("right", lambda q: q[0] >= R["jump_at_x"], 3.0)
    say("at the jump")
    down("right")
    down("up")
    sr.press_key("shift")                      # (the jump, Right and Up held: onto the rope)
    p = wait_dot(lambda q: abs(q[0] - R["rope_x"]) <= 1 and q[1] < PORTAL[1] - 3, 1.0)   # (on the rope)
    up("right")
    say("on the rope", p)
    p = wait_dot(lambda q: q[1] <= R["platform_y"], 3.5)   # (Up held: climb to the platform)
    up("up")
    say("on the platform", p)
    return walk_to(R["spot_x"])


def to_spot_upper_right():
    """The owner's way (captures/moves_20261018_064208, room 8): Right held all the way; the jump onto the rope with Up;
    Up held to the platform, Right still held so it steps off the rope's top to the right; let go CARRY short."""
    down("right")
    try:
        say("at the jump", wait_dot(lambda q: q[0] >= R["jump_at_x"], 3.0))
        down("up")
        sr.press_key("shift")                  # (the jump, Right and Up held: onto the rope)
        say("on the rope", wait_dot(lambda q: abs(q[0] - R["rope_x"]) <= 1 and q[1] < PORTAL[1] - 3, 1.0))
        p = wait_dot(lambda q: q[1] <= R["platform_y"], 3.5)   # (Up held: climb; Right held: off the top to the right)
        up("up")
        say("on the platform", p)
        wait_dot(lambda q: q[1] <= R["platform_y"] + 0.5 and q[0] >= R["spot_x"] - CARRY, 2.5)
    finally:
        up("up") if "up" in held else None
        up("right")
    return walk_to(R["spot_x"])                 # (the slide waited out; a tap only if it missed)


def back_upper():
    p = walk_to(PORTAL[0])
    say("above the portal", p)
    down("down")
    sr.press_key("shift")                       # (Down + jump: drop through the platform)
    wait_dot(lambda q: q[1] >= PORTAL[1] - 0.5, 2.0)
    up("down")
    still()
    return walk_to(PORTAL[0])                    # (the drop can land a pixel off: lined up on the portal)


def to_spot_ground_left():
    target = target_sign(R["spot_x"], R["ground_y"])
    if target is None:
        return walk_to(R["spot_x"])              # (no store seen there: by the minimap)
    # (off the raised platform's edge: the walk drops onto the ground; steered by the screen all the way)
    off = centre_on(target)
    return say(f"centred {off:+d} px" if off is not None else "couldn't centre")


def back_ground_left():
    down("right")
    try:
        say("jump at", wait_dot(lambda q: q[0] >= R["jump_at_x"], 4.0))
        down("up")                               # (Up through the jump, as the owner: onto the raised platform)
        sr.press_key("shift")
        p = wait_dot(lambda q: q[0] >= R["landed_x"] and q[1] <= PORTAL[1] + 0.5, 1.5)
        up("up")                                 # (let go well before the portal: Up there would take it)
        say("landed", p)
        wait_dot(lambda q: q[0] >= PORTAL[0] - CARRY, 1.5)
    finally:
        up("right")
    still()
    return walk_to(PORTAL[0])


hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.3)
try:
    p = say("start", rm.show_room_minimap(hwnd))
    if p is None:
        raise SystemExit("no dot: the room's minimap didn't open")
    p = (round(p[0], 1), round(p[1], 1))
    print(f"route {ROUTE}{' (cycle)' if CYCLE else ''}: {R}", flush=True)
    if CYCLE:   # (at the spot, our store up: closed, then to the portal first)
        if abs(p[0] - R["spot_x"]) > 2:
            raise SystemExit(f"not at the spot (x {R['spot_x']}): start there with our store up")
        t = time.time()
        closed = store.close_store(hwnd)
        store.close_inventory(hwnd)
        say(f"STORE CLOSED: {closed} ({time.time() - t:.1f}s)")
        t = time.time()
        p = back_upper() if ROUTE.startswith("upper") else back_ground_left()
        say(f"AT THE PORTAL in {time.time() - t:.1f}s (target {PORTAL})", p)
    elif abs(p[0] - PORTAL[0]) > 2 or abs(p[1] - PORTAL[1]) > 2:
        raise SystemExit(f"not at the room's portal {PORTAL}: start where we arrive")
    # --- to the spot
    t = time.time()
    p = {"upper": to_spot_upper, "upper_right": to_spot_upper_right, "ground_left": to_spot_ground_left}[ROUTE]()
    say(f"AT THE SPOT in {time.time() - t:.1f}s (target x {R['spot_x']})", p)
    # --- the permit, as the owner does it: I, the permit double-clicked, the name box named + Enter
    t = time.time()
    got, box = store.try_permit_fast(hwnd)   # (the fast permit step: owner 2026-10-18)
    if got == "named":
        named = store.name_store(hwnd, box, print)
        got = {"open": "TAKEN (the game took the spot)", "refused": "refused after naming"}.get(named, named)
        if named == "open" and not CYCLE:
            store.close_store(hwnd)           # (a test: the set-up store closed at once, nothing listed)
    if not (CYCLE and got == "TAKEN (the game took the spot)"):
        store.close_inventory(hwnd)
    say(f"PERMIT: {got} ({time.time() - t:.1f}s)")
    if CYCLE:
        raise SystemExit(0)   # (the store left up on its spot, as the owner did)
    time.sleep(PAUSE_S)
    # --- back to the portal
    t = time.time()
    p = back_upper() if ROUTE.startswith("upper") else back_ground_left()
    say(f"AT THE PORTAL in {time.time() - t:.1f}s (target {PORTAL})", p)
finally:
    for k in list(held):
        sr.key_up(k)
    sr.release_keys()

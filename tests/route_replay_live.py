"""Live (owner, 2026-10-18: "first can you replicate it"): the owner's recorded route in a room 7-11 (one layout), from
the room's portal (where we arrive) to a store spot and back, steered by our dot on the room's open minimap
(room_mover.room_dot). Recorded: captures/moves_20261018_060217 (room 9, the upper platform left of the rope):

    to the spot   Right held to x 78.5; then (Right still held) Shift (jump) + Up: the rope at x 83.5 is grabbed; Up held
                  to the platform (y 57.5); Left to the spot, x 79.5
    to the portal Left held to x 70.5 (right above the portal); Down held + Shift: dropped through the platform onto the
                  portal floor (y 72.5)

At the spot, as the owner did (owner, 2026-10-18: "when i say replicate it i mean also to open iventory with i and
open the shop with clicking permit"): the inventory (I), the store permit double-clicked; the name box, if the game
offers it, named and Enter (the only confirmation the game gives, store.SPACE_ONLY's way), then the set-up store closed
at once (nothing listed); a refusal closed. Then back to the portal.
Starts where we arrive in the room (dot ~ (70.5, 72.5)); the minimap must be open. Every dot reading is printed.

    task_args.txt: --script tests\\route_replay_live.py [pause seconds at the spot, default 2]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import room_mover as rm
import store

PORTAL = (70.5, 72.5)     # where we arrive (the room's portal)
JUMP_AT_X = 78.5          # the running jump onto the rope starts here
ROPE_X = 83.5
PLATFORM_Y = 57.5
SPOT_X = 79.5
STOP = 0.5                # within this many minimap px of a target x: there
PAUSE_S = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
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


def hold_until(key, done, timeout):
    """Hold key until done(dot) or timeout; the last dot."""
    down(key)
    end, p = time.time() + timeout, None
    try:
        while time.time() < end:
            p = dot()
            if p is not None and done(p):
                break
            time.sleep(0.02)
    finally:
        up(key)
    return p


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


hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.3)
try:
    p = say("start")
    if p is None:
        raise SystemExit("no dot: open the room's minimap first")
    if abs(p[0] - PORTAL[0]) > 2 or abs(p[1] - PORTAL[1]) > 2:
        raise SystemExit(f"not at the room's portal {PORTAL}: start where we arrive")
    # --- to the spot
    t = time.time()
    p = hold_until("right", lambda q: q[0] >= JUMP_AT_X, 3.0)
    say("at the jump", p)
    down("right")
    down("up")
    sr.press_key("shift")                      # (the jump, Right and Up held: onto the rope)
    end = time.time() + 1.0
    while time.time() < end:                    # (on the rope: x stops at the rope, y starts falling)
        p = dot()
        if p is not None and abs(p[0] - ROPE_X) <= 1 and p[1] < PORTAL[1] - 3:
            break
        time.sleep(0.02)
    up("right")
    say("on the rope", p)
    end = time.time() + 3.5
    while time.time() < end:                    # (Up held: climb to the platform)
        p = dot()
        if p is not None and p[1] <= PLATFORM_Y:
            break
        time.sleep(0.02)
    up("up")
    say("on the platform", p)
    p = settle_x(SPOT_X)
    say(f"AT THE SPOT in {time.time() - t:.1f}s (target x {SPOT_X}, y {PLATFORM_Y})", p)
    # --- the permit, as the owner does it: I, the permit double-clicked, the name box named + Enter
    t = time.time()
    got, box = store.try_permit_fast(hwnd)   # (the fast permit step: owner 2026-10-18)
    if got == "named":
        named = store.name_store(hwnd, box, print)
        got = {"open": "TAKEN (the game took the spot)", "refused": "refused after naming"}.get(named, named)
        if named == "open":
            store.close_store(hwnd)           # (a test: the set-up store closed at once, nothing listed)
    store.close_inventory(hwnd)
    say(f"PERMIT: {got} ({time.time() - t:.1f}s)")
    time.sleep(PAUSE_S)
    # --- back to the portal
    t = time.time()
    # (the owner let go of Left at x 71.5 and drifted onto 70.5: the same release, a tap only if it misses)
    hold_until("left", lambda q: q[0] <= PORTAL[0] + 1.0, 3.0)
    time.sleep(0.12)
    p = dot()
    if p is None or abs(p[0] - PORTAL[0]) > STOP:
        p = settle_x(PORTAL[0], timeout=1.0)
    say("above the portal", p)
    down("down")
    sr.press_key("shift")                       # (Down + jump: drop through the platform)
    end = time.time() + 2.0
    while time.time() < end:
        p = dot()
        if p is not None and p[1] >= PORTAL[1] - 0.5:
            break
        time.sleep(0.02)
    up("down")
    time.sleep(0.15)
    p = dot()
    if p is None or abs(p[0] - PORTAL[0]) > STOP:   # (the drop can land a pixel off: lined up on the portal)
        p = settle_x(PORTAL[0], timeout=1.0)
    p = say(f"AT THE PORTAL in {time.time() - t:.1f}s (target {PORTAL})", p)
finally:
    for k in list(held):
        sr.key_up(k)
    sr.release_keys()

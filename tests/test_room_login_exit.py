"""Out of a room after a login there (owner, 2026-12-04): no move message of ours since entering, so
room_mover.first_position makes one (a down-jump; in JUMP_ROOMS, on the rock, a step first), then to_door walks to the
exit by the map, then Up. mini-5 :8, that day at 18:21, had logged in on a ledge in room 3: the screen's way
needs our dot on the minimap and couldn't find the minimap, and every pass stopped at "couldn't get to the Entrance".
Offline: the game, keys and recording faked.

    python tests/test_room_login_exit.py      ends with FAILURES: n
"""
import os
import sys
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login  # noqa: E402
import packet_shop as ps  # noqa: E402
import room_mover as rm  # noqa: E402

checks = []
calls = []
state = {"pos": None, "ups": [], "after": None}
saved = (rm.up_into_new_map, rm.map_name_now, rm.set_minimap, ps.map_now, rm.minimap_state, rm.sr.grab,
         rm.server_location, rm.to_door, rm.back_to_room_entrance, rm._down_jump, rm._short_step, ps.position,
         rm.known_location, rm.where_am_i, login.restart_on_drift, rm.FIRST_POS_S, rm.door_route)
rm.sr.grab = lambda hwnd: None
rm.minimap_state = lambda frame, ocr=True: "full" if rm.PINNED else "compact"
rm.map_name_now = lambda hwnd, expect=None, log=print: "entrance"
rm.set_minimap = lambda hwnd, want: True
ps.map_now = lambda since=0.0, wait_s=0.0: ps.FM_MAP
rm.server_location = lambda: None          # (no set field read since the login)
rm.known_location = lambda: None
rm.where_am_i = lambda hwnd, fresh=False, log=print: 3
login.restart_on_drift = lambda log=print, look=True: None
rm.FIRST_POS_S = 0.2
rm.door_route = lambda room, x, y: None if y < -200 else (x, [])   # (high in the air: no way known)


def up(hwnd, log=print, again_s=None, wait=3.0, by_server=False):
    calls.append("up")
    return state["ups"].pop(0) if state["ups"] else True


def moved(name):
    def act():
        calls.append(name)
        state["pos"] = state["after"].get(name) if state["after"] else None
    return act


rm.up_into_new_map = up
rm.to_door = lambda hwnd, room, log=print: calls.append(f"to_door {room}") or (
    True if state["pos"] and rm.door_route(room, state["pos"][0], state["pos"][1]) is not None else None)
rm.back_to_room_entrance = lambda hwnd, room, log=print, keep_minimap=False: calls.append("minimap way") or False
rm._down_jump, rm._short_step = moved("down-jump"), moved("step")
ps.position = lambda wait_s=0.0, since=0.0: state["pos"]


def leave(room=3, **new):
    """leave_room's answer and the moves it made, from state changed by `new`."""
    calls.clear()
    state.update(new)
    return rm.leave_room(None, lambda *a: None, room=room), calls[:]


try:
    # -- room 3 after a login: no position; a down-jump gives one; by the map to the exit; Up
    got = leave(pos=None, ups=[], after={"down-jump": (900, 274, 12)})
    checks.append(("login in room 3: a down-jump, the exit by the map, Up; no minimap", got,
                   (True, ["down-jump", "to_door 3", "up"])))
    # -- the login's only message: its spawn point in the air (18:21, (828, -219), foothold 0): not taken, a down-jump
    got = leave(pos=(828, -219, 0), ups=[], after={"down-jump": (786, 34, 50)})
    checks.append(("the spawn point in the air (foothold 0): a down-jump first, then the map's way", got,
                   (True, ["down-jump", "to_door 3", "up"])))
    # -- the fall's last message in the air and none on landing (18:30, standing still sends nothing): a step for one
    got = leave(pos=(828, -219, 0), after={"down-jump": (791, -88, None), "step": (806, 34, 50)})
    checks.append(("no message on landing: a step, then the map's way from the floor we're on", got,
                   (True, ["down-jump", "step", "to_door 3", "up"])))
    # -- a room's arrival message (foothold 0, ~10 px above the exit's floor): taken as it is, nothing pressed
    got = leave(pos=(793, 24, 0), after=None)
    checks.append(("a room's arrival message: no extra move", got, (True, ["to_door 3", "up"])))
    # -- the bottom floor: the down-jump makes no message; a step does
    got = leave(pos=None, after={"step": (500, 334, 3)})
    checks.append(("on the bottom floor: the down-jump said nothing, a step did", got,
                   (True, ["down-jump", "step", "to_door 3", "up"])))
    # -- rooms 7-12: a step first (a drop off the rock is the long way)
    got = leave(9, pos=None, after={"step": (300, 150, 7), "down-jump": (300, 334, 3)})
    checks.append(("room 9: a step first, not a drop off the rock", got, (True, ["step", "to_door 9", "up"])))
    # -- under room 12's rock after a login (18:34: (-230, 1515) on the bottom floor, below the exit's): no way by the
    #    map, so no step or drop for one either: the rock's own way at once
    by_map, rm.door_route = rm.door_route, lambda room, x, y: None
    got = leave(12, pos=(-230, 1515, 48), after=None)
    rm.door_route = by_map
    checks.append(("on a floor under the rock: nothing pressed for a position, the rock's way",
                   (got[0], [c for c in calls if c in ("step", "down-jump")], "minimap way" in calls), (True, [], True)))
    # -- a crawl's arrival: the position known, nothing pressed before the walk
    got = leave(pos=(612, 334, 3), after=None)
    checks.append(("position known (a crawl's arrival): no extra moves", got, (True, ["to_door 3", "up"])))
    # -- Up took us nowhere: by the map again, then Up, before the minimap's way
    got = leave(pos=(612, 334, 3), ups=[False], after=None)
    checks.append(("Up took us nowhere: the map's way again, then Up; no minimap", got,
                   (True, ["to_door 3", "up", "to_door 3", "up"])))
    # -- no move message ever: the old way, and it ends (False), no loop
    got = leave(pos=None, ups=[False], after={})
    checks.append(("no position ever: the minimap's way tried, then False (no endless tries)",
                   (got[0], "minimap way" in calls, len(calls) < 15), (False, True, True)))
finally:
    (rm.up_into_new_map, rm.map_name_now, rm.set_minimap, ps.map_now, rm.minimap_state, rm.sr.grab,
     rm.server_location, rm.to_door, rm.back_to_room_entrance, rm._down_jump, rm._short_step, ps.position,
     rm.known_location, rm.where_am_i, login.restart_on_drift, rm.FIRST_POS_S, rm.door_route) = saved

conclude(checks)

"""room_mover.enter_room_rush when the rush's fade isn't seen (2026-10-14 02:01, order 327: desk1 was in room 4 by the
order's shop; the careful way looked for its dot on the Entrance minimap, pressed Up in the room and gave the order
up). Now the map's name is read first: the room -> go on; the Entrance or unreadable -> the careful way; another room
-> give up without pressing Up. Offline: the game calls are stubbed.

    python tests/test_rush_entry.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm
import room_crawler
import shop_reader as sr

room_crawler.dismiss_popup = lambda h: False   # (after a missed rush: looks at the game's window)

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def run(where, careful_ok=True, room=4):
    calls = {"careful": 0}
    rm.set_minimap = lambda h, want: True
    floor = rm.entrance_floor(room)
    rm.find_dot = lambda h, tries=4: (60.0, floor)
    rm.rush_through_portal = lambda h, target, arrived, log=print, **k: False   # (the fade not seen)
    rm.where_am_i = lambda h, fresh=False, log=print: where

    def careful(h, key, went_through, log=print):
        calls["careful"] += 1
        return careful_ok
    rm.go_through_portal = careful
    sr.press_key = lambda k: None
    lines = []
    ok = rm.enter_room_rush(None, room, sign=None, log=lines.append)
    return ok, calls["careful"], lines


ok, careful, lines = run(4)
check("in the room already: entered", ok, True)
check("in the room already: no careful way (no Up in the room)", careful, 0)
check("in the room already: logged", any("going on" in l for l in lines), True)
ok, careful, _ = run("entrance")
check("still in the Entrance: the careful way", careful, 1)
check("still in the Entrance: entered by it", ok, True)
ok, careful, _ = run(None, careful_ok=False)
check("map unreadable, careful way fails: not entered", ok, False)
check("map unreadable: the careful way tried", careful, 1)
ok, careful, lines = run(7)
check("another room: not entered", ok, False)
check("another room: no Up pressed there", careful, 0)

# The buy order's jump (owner, 2026-12-07: the buyer jumped in every upstairs room "without consideration if they even
# need to"): only for a sign point on the top row, or none known; JUMPED says which view order_click places by.
import numpy as np  # noqa: E402


def run_jump(room, sign):
    keys = []
    rm.set_minimap = lambda h, want: True
    floor = rm.entrance_floor(room)
    rm.find_dot = lambda h, tries=4: (60.0, floor)
    rm.rush_through_portal = lambda h, target, arrived, log=print, **k: False
    rm.where_am_i = lambda h, fresh=False, log=print: room   # (in the room already: the rush's fade unseen)
    sr.press_key = keys.append
    sr.grab = lambda h: np.zeros((720, 1280, 3), np.uint8)
    ok = rm.enter_room_rush(None, room, sign=sign, log=lambda m: None)
    return ok, keys.count("shift"), rm.JUMPED.get(room)


check("upstairs room, the order's shop on the top row: jump", run_jump(8, (500, 12)), (True, 1, True))
check("upstairs room, the order's shop lower: no jump", run_jump(8, (500, 205)), (True, 0, False))
check("upstairs room, no sign point: jump as before", run_jump(18, None), (True, 1, True))
check("a ground-layout room: no jump", run_jump(4, (500, 12)), (True, 0, False))

# Every room entry rushed (owner, 2026-10-16: "i hate this shuffle in front of portal"): enter_room's portal, the
# Entrance's floor portal (change_floor) and a room's own floor portals (take_portal), the careful way only on a miss.
import importlib  # noqa: E402
import time  # noqa: E402
rm = importlib.reload(rm)
sr.press_key = lambda k: None
time_sleep = time.sleep
time.sleep = lambda s: None


def run_enter(rush_ok, where=None, room=2, keep=True, map_reads=None):
    importlib.reload(rm)
    calls = {"careful": 0, "rush": [], "saved": []}
    rm.set_minimap = lambda h, want: True
    floor = rm.entrance_floor(room)
    rm.find_dot = lambda h, tries=12: (60.0, floor)
    rm.find_room_dot = lambda h, tries=4: (70.5, 72.5)
    rm.record_entrance = lambda r, pos, log=print: calls["saved"].append(r)
    rm.map_name_now = lambda h, expect=None, log=print: room if map_reads is None else map_reads
    rm.sr.grab = lambda h: None
    rm._went_dark = lambda f: False
    rm.where_am_i = lambda h, fresh=False, log=print: where
    rm.rush_through_portal = lambda h, target, arrived, log=print, **k: calls["rush"].append(target) or rush_ok

    def careful(h, key, went_through, log=print):
        calls["careful"] += 1
        return True
    rm.go_through_portal = careful
    lines = []
    return rm.enter_room(None, room, log=lines.append, keep_minimap=keep), calls, lines


ok, calls, _ = run_enter(True)
check("enter_room: rushed in", (ok, len(calls["rush"]), calls["careful"]), (True, 1, 0))
ok, calls, _ = run_enter(False, where="entrance")
check("enter_room: rush missed in the Entrance -> the careful way", (ok, calls["careful"]), (True, 1))
ok, calls, _ = run_enter(False, where=2)
check("enter_room: rush's fade missed but in the room -> on, no Up", (ok, calls["careful"]), (True, 0))
ok, calls, _ = run_enter(False, where=5)
check("enter_room: another room -> not entered, no Up", (ok, calls["careful"]), (False, 0))
import packet_shop  # noqa: E402
packet_shop.FEED = type("F", (), {"fresh": lambda s: False})()
packet_shop.room_list_state = lambda *a, **k: None   # (no server list: the map's name decides)
ok, calls, _ = run_enter(False, where=2, keep=False)
check("enter_room: the name confirms the room -> its arrival spot saved", (ok, calls["saved"]), (True, [2]))
ok, calls, _ = run_enter(False, where=2, keep=False, map_reads="entrance")
check("enter_room: the name reads the Entrance -> no spot saved (2026-11-23 room 9)", (ok, calls["saved"]), (False, []))

importlib.reload(rm)
got = {"careful": 0, "keys": [], "drops": 0}
at = {"floor": rm.GROUND_Y}   # (our dot's floor: each portal or drop that works moves it a floor)
rm.find_dot = lambda h, tries=12: (60.0, at["floor"])
rm._up_here = lambda h, to: False   # (Up where we land: missed, unless a check says so; the real one reads the minimap)


def _moved(key):
    i = rm.FLOORS.index(at["floor"])
    at["floor"] = rm.FLOORS[i + (1 if key.startswith("up") else -1)]
    got["keys"].append(key)
    return True


def rush_from_ground(h, target, arrived, log=print, floor=None, **k):
    return floor == rm.GROUND_Y and _moved(f"up{rm.FLOORS.index(floor)}")


rm.rush_through_portal = rush_from_ground
rm.go_through_portal = lambda h, key, wt, log=print: got.__setitem__("careful", got["careful"] + 1) or _moved(key)
check("change_floor: rushed from the ground floor up, no careful way",
      (rm.change_floor(None, rm.UPPER_Y, lambda m: None), got["careful"]), (True, 0))
at["floor"] = rm.GROUND_Y
rm.rush_through_portal = lambda *a, **k: False
check("change_floor: rush missed -> the careful way", (rm.change_floor(None, rm.UPPER_Y, lambda m: None), got["careful"]),
      (True, 1))
# The four-floor Entrance (2026-11): up a floor at a time by each floor's up portal; down by a drop (Down + Shift), its
# down portal only if the drop missed.
at["floor"], got["keys"] = rm.GROUND_Y, []
rm._drop_floor = lambda h, to: got.__setitem__("drops", got["drops"] + 1) or bool(at.__setitem__("floor", to)) or True
check("change_floor: ground -> 3rd floor, three up portals in a row",
      (rm.change_floor(None, rm.FLOORS[3], lambda m: None), list(got["keys"]), at["floor"]), (True, ["up0", "up1", "up2"], -717))
at["floor"], got["keys"], careful_before = rm.GROUND_Y, [], got["careful"]
saved_up_here = rm._up_here
rm._up_here = lambda h, to: bool(at.__setitem__("floor", to)) or True   # (Up where we landed works)
check("change_floor: after the first up portal, Up again where we land (only the ground floor's portal walked to)",
      (rm.change_floor(None, rm.FLOORS[3], lambda m: None), list(got["keys"]), got["careful"] - careful_before, at["floor"]),
      (True, ["up0"], 1, -717))
rm._up_here = saved_up_here
check("change_floor: 3rd floor -> ground, three drops, no portal",
      (rm.change_floor(None, rm.GROUND_Y, lambda m: None), got["drops"], got["keys"][3:]), (True, 3, []))
at["floor"] = rm.FLOORS[2]
rm._drop_floor = lambda h, to: False
check("change_floor: a drop that missed -> that floor's down portal",
      (rm.change_floor(None, rm.UPPER_Y, lambda m: None), got["keys"][-1], at["floor"]), (True, "down2", rm.UPPER_Y))
# Just after a channel change the dot read floor 1 at 68.5, then the ground: the rush to up1 stopped "off the portal's
# floor" and the careful way pressed Up at floor 1's portal spot on the ground 3 times, then restarted the game (2026-11-27,
# 6 of 9 restarts). Now: planned again from the floor we're really on (up0, up1, up2), the careful way never tried there.
at["floor"], got["keys"], careful_before = rm.FLOORS[1], [], got["careful"]
rm._drop_floor = lambda h, to: False


def rush_falls(h, target, arrived, log=print, floor=None, **k):
    if floor == rm.FLOORS[1] and "fell" not in got:
        got["fell"] = at.__setitem__("floor", rm.GROUND_Y) or True   # (the rush finds us on the ground)
        return False
    return _moved(f"up{rm.FLOORS.index(floor)}")


rm.rush_through_portal = rush_falls
check("change_floor: fell to the ground during the rush -> planned again from the ground, no careful way",
      (rm.change_floor(None, rm.FLOORS[3], lambda m: None), list(got["keys"]), got["careful"] - careful_before, at["floor"]),
      (True, ["up0", "up1", "up2"], 0, rm.FLOORS[3]))
at["floor"], got["keys"] = rm.FLOORS[1], []
rm.rush_through_portal = lambda *a, **k: False   # (the rush misses on the floor we really are on: the careful way as before)
check("change_floor: a missed rush still on the same floor -> the careful way, as before",
      (rm.change_floor(None, rm.FLOORS[2], lambda m: None), got["keys"], got["careful"] - careful_before), (True, ["up1"], 1))

importlib.reload(rm)
dots = iter([(40.0, 78.5), (41.5, 57.5)])
rm.find_room_dot = lambda h, tries=6: next(dots)
rm.rush_through_portal = lambda h, target, arrived, log=print, **k: True
walked = []
rm.walk_to_x = lambda h, x, log=print: walked.append(x)
check("take_portal: rushed up a floor, no careful walk", (rm.take_portal(None, 8, 39.5, "middle", lambda m: None), walked),
      ((41.5, 57.5), []))
time.sleep = time_sleep

# The room's name as OCR reads it on Linux: this font's "1" comes out as "l" (2026-11-09: room 17 read "<l7>", 15 "<l5>")
check("map names: '1' read as 'l' in a room number",
      [rm.parse_map_name(t) for t in ("HiddenStreet:FreeMarket<l7> | Hidden Street:Free Market-17> WORLO",
                                      "Free Market <l5>", "Free Market <l>", "Free Market <ll>", "Free Market <10=")],
      [17, 15, 1, 11, 10])
check("map names: still not a room without the brackets, or past 20",
      [rm.parse_map_name(t) for t in ("Free Market <2006> sale", "FreeMarket2096", "Free Market <25>")], [None, None, None])

# The hand to the order's sign while the order's channel loads (owner, 2026-12-04: "prehover the mouse to where the shop
# should be"): once, and never onto the pinned minimap (the cursor there would hide our dot from the walk's find_dot)
aimed = []
saved_aim = (rm._pre_aim, rm.sr.client_rect, rm.PINNED)
rm._pre_aim = lambda hwnd, sign: (aimed.append(sign), rm.PRE_AIM.__setitem__(0, (0, 0) + tuple(sign)))
rm.sr.client_rect = lambda hwnd: (0, 0, 1366, 768)
try:
    rm.PRE_AIM[0], rm.PINNED = None, True
    rm.pre_aim_early(None, (834, 198))
    rm.pre_aim_early(None, (834, 198))   # (a refused channel's next try: the hand is there already)
    rm.pre_aim_early(None, (1250, 700))   # (under the pinned minimap: left to the room's load)
    rm.pre_aim_early(None, None)
finally:
    rm._pre_aim, rm.sr.client_rect, rm.PINNED = saved_aim
    rm.PRE_AIM[0] = None
check("pre-aim during the channel load: once per sign, never over the pinned minimap", aimed, [(834, 198)])

# The view-still box around the order's sign, kept whole on the screen (order 4535, 2026-12-12: its sign at x -70 made
# the box 0 px wide and every trip crashed in cvtColor; -76 made it 1,360 px wide)
frame = np.zeros((768, 1366, 3), np.uint8)
frame[:, :5] = 200   # the left edge's 5 columns light
check("settle_box: 140 x 80 for signs in view, past the left edge (-70, -76, -400), past the right, above the top",
      [rm.settle_box(frame, s).shape for s in ((248, 487), (-70, 482), (-76, 531), (-400, 480), (1400, 300), (600, -20))],
      [(80, 140)] * 6)
check("... a sign past the left edge: the box along that edge (its light columns in it), as for one just inside",
      [int(rm.settle_box(frame, s)[:, :5].mean()) for s in ((-70, 482), (-76, 531), (30, 482))], [200, 200, 200])
check("... a sign in view: centred on it, as before (columns x-70 to x+70, rows y-50 to y+30)",
      bool((rm.settle_box(frame, (248, 487)) == 0).all()), True)

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

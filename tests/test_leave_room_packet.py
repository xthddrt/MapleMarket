"""room_mover.leave_room: back in the Entrance by the game server's "set field" (packet_shop.map_now) instead of reading
the map's name twice off the screen (owner, 2026-11-15: that delay shortened); the name is read when the server's message
isn't there or names another map. Offline: the screen and the recording are faked.

    python tests/test_leave_room_packet.py      ends with FAILURES: n
"""
import os
import sys
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import room_mover as rm  # noqa: E402

checks = []
calls = []
saved = (rm.up_into_new_map, rm.map_name_now, rm.set_minimap, ps.map_now, rm.minimap_state, rm.sr.grab)
rm.sr.grab = lambda hwnd: None
rm.minimap_state = lambda frame, ocr=True: "full" if rm.PINNED else "compact"   # (showing at once)
rm.up_into_new_map = lambda hwnd, log=print, again_s=None, wait=3.0, by_server=False: calls.append("up") or True
rm.map_name_now = lambda hwnd, expect=None, log=print: calls.append("name read") or "entrance"
rm.set_minimap = lambda hwnd, want: calls.append("minimap " + want) or True
try:
    ps.map_now = lambda since=0.0, wait_s=0.0: ps.FM_MAP
    checks.append(("the server says Entrance: no name read", (rm.leave_room(None, log=lambda *a: None), calls[:]),
                   (True, ["up", "minimap compact"])))
    checks.append(("... and the location is the Entrance", rm.known_location(), "entrance"))
    calls.clear()
    ps.map_now = lambda since=0.0, wait_s=0.0: None
    checks.append(("no server message: the name is read as before", (rm.leave_room(None, log=lambda *a: None), calls[:]),
                   (True, ["up", "name read", "minimap compact"])))
    calls.clear()
    ps.map_now = lambda since=0.0, wait_s=0.0: ps.FM_MAP + 7
    checks.append(("the server names another map: the name is read", calls == [] and
                   (rm.leave_room(None, log=lambda *a: None), calls[:]), (True, ["up", "name read", "minimap compact"])))
    # (keep_minimap, e.g. the buyer's way back: no 1.5 s look for the minimap, which pinned open never shows "compact")
    calls.clear()
    rm.minimap_state = lambda frame, ocr=True: calls.append("minimap looked at") or "full"
    ps.map_now = lambda since=0.0, wait_s=0.0: ps.FM_MAP
    checks.append(("minimap kept open, the server says Entrance: nothing looked at or read",
                   (rm.leave_room(None, log=lambda *a: None, keep_minimap=True), calls[:], rm.known_location()),
                   (True, ["up"], "entrance")))
finally:
    rm.up_into_new_map, rm.map_name_now, rm.set_minimap, ps.map_now, rm.minimap_state, rm.sr.grab = saved

conclude(checks)

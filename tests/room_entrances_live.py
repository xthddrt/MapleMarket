"""Live (scheduled task): enter each room 1-11 once and record where we arrive (its entrance / exit portal)
on the room's minimap (room_mover.record_entrance -> templates/room_dots.json). No other moving."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm
import shop_reader as sr
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
for room in range(1, 12):
    ok = rm.to_entrance(hwnd) and rm.enter_room(hwnd, room)
    print(f"room {room}: {'entrance ' + str(rm.room_dots().get(str(room), {}).get('entrance')) if ok else 'could not go in'}", flush=True)
print("to the Entrance at the end:", rm.to_entrance(hwnd), flush=True)
print("ENTRANCES", rm.room_dots(), flush=True)

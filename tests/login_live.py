"""Live test (task_runner.py --script): from wherever the game is (its login screens, or already in the
game), get into the game with login.ensure_in_game (Login with the saved ID, Windia, a channel, Select a
character), then say where we are (a Free Market room or the Entrance)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login
import room_mover as rm
import shop_reader as sr
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
t = time.time()
ok = login.ensure_in_game(hwnd)
print(f"in the game: {ok} ({time.time() - t:.0f} s)", flush=True)
if ok:
    print("where:", rm.where_am_i(hwnd, fresh=True), flush=True)

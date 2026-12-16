"""close_game: a game whose exit box goes unanswered (the trader runner's turn-off after its logout, HOME-2 2026-12-15:
stuck at "Are you ready to exit?") has its processes ended instead of being left up. Offline, no game input.
Run: python tests/test_close_game_kill.py   ends with FAILURES: n"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402
import maintenance  # noqa: E402

# _close_once: the pointer is moved off the box before each read (resting on OK, the button isn't read: HOME-2 :11)
seen, OPEN = [], [True]
real_close_once = ar._close_once
ar.sr.bring_to_front = lambda hwnd: None
ar._press_close_button = lambda hwnd: None
ar._game_open = lambda hwnd: OPEN[0]
ar.sr.client_rect = lambda hwnd: (100, 50, 1366, 768)
ar.sr.move_mouse = lambda x, y: seen.append(("move", x, y))
ar.sr.grab = lambda hwnd: seen.append("grab")
ar._words = lambda f: [("Are you ready to exit?", 683, 360), ("OK", 652, 411), ("Cancel", 711, 411)]
ar.sr.click = lambda hwnd, x, y, **k: seen.append(("click", x, y)) or OPEN.__setitem__(0, False)
ar._shot = lambda *a: None
ar.POLL_S = 0
closed_once = real_close_once(1, print)

maintenance.close = lambda log: False
ar.gio.find_window = lambda title: 1
ar._close_once = lambda hwnd, log: False   # (its box never answered)
ar._shot = lambda *a: None
ar.sr.grab = lambda hwnd: None
ar.gio.linux = type("L", (), {"note_closing": staticmethod(lambda: None)})
killed, RUNNING = [], [True]
ar.subprocess.run = lambda cmd, **k: killed.append(cmd)
ar._game_running = lambda: [] if killed or not RUNNING[0] else ["123"]


def close(running):
    killed.clear()
    RUNNING[0] = running
    lines = []
    try:
        ar.close_game(lines.append)
        stuck = False
    except ar.Stuck:
        stuck = True
    return stuck, killed[:], any("didn't close by its box" in s for s in lines)


checks = [("exit box: pointer off the box, then read, then OK clicked; closed", (seen, closed_once),
           ([("move", 783, 200), "grab", ("click", 652, 411)], True)),
          ("box unanswered: the game's processes ended, no Stuck", close(True), (False, [["kill", "-9", "123"]], True)),
          ("nothing running to end: still Stuck", close(False), (True, [], False))]
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {bad}")

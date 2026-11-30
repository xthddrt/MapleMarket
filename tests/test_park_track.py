"""A buy trip (shop_reader.RUSH) parks the cursor anywhere on the item list's scrollbar track between its arrows, not
always at its top (owner, 2026-11-30: "you can place it on the scroll bar anywhere between the up and down arrow. only
placing it at the top right is too narrow"); anywhere there counts as parked (no glide back to the top before a wheel
notch); a scraper and our own store keep the top spot. Offline: the cursor faked.

    python tests/test_park_track.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402

pos, moves, wheels = [[0, 0]], [], []
sr.move_mouse = lambda x, y, **k: (pos.__setitem__(0, [x, y]), moves.append((x, y)))
sr.time.sleep = lambda s: None
sr.client_rect = lambda hwnd: (0, 0, 1366, 768)
sr.require_game_in_front = lambda *a: None
sr.gio.cursor_pos = lambda: tuple(pos[0])
sr.gio.wheel_down = lambda n: wheels.append(n)
anchor = (500, 100)
top, bottom = anchor[1] + sr.SCROLL_TRACK[0], anchor[1] + sr.SCROLL_TRACK[1]
tx = anchor[0] + sr.SCROLL_DOWN[0]
checks = []

sr.RUSH, sr.FAST = True, False
pts = []
for _ in range(400):
    sr.park_cursor(None, anchor)
    pts.append(tuple(pos[0]))
ys = [y for _, y in pts]
checks.append(("a buy trip: parked on the track's column (x within 2 px)", all(abs(x - tx) <= 2 for x, _ in pts), True))
checks.append(("... between the arrows, 8 px clear of each",
               (min(ys) >= top + sr.PARK_TRACK_MARGIN, max(ys) <= bottom - sr.PARK_TRACK_MARGIN), (True, True)))
checks.append(("... spread over the track: its upper, middle and lower thirds all used",
               all(any(top + k * (bottom - top) / 3 <= y < top + (k + 1) * (bottom - top) / 3 for y in ys)
                   for k in range(3)), True))
checks.append(("... each such point counts as parked", all(sr.parked_at(anchor, x, y) for x, y in pts), True))

# a wheel notch with the cursor parked low on the track: no glide back to the top first
pos[0] = [tx, bottom - 20]
moves.clear()
sr.scroll_list_down(None, anchor)
checks.append(("a wheel notch parked low on the track: no move, the notch sent", (list(moves), wheels[-1:]), ([], [1])))

# a scraper (no RUSH): the top spot, as before; a point lower on the track isn't its park
sr.RUSH = False
px, py = sr.park_spot(anchor)
pts = []
for _ in range(100):
    sr.park_cursor(None, anchor)
    pts.append(tuple(pos[0]))
checks.append(("a scraper: parked at the track's top spot only (y -1..+2)",
               all(abs(x - px) <= 2 and -1 <= y - py <= 2 for x, y in pts), True))
checks.append(("... a point low on the track isn't parked for it (it parks again before a notch)",
               sr.parked_at(anchor, tx, bottom - 20), False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

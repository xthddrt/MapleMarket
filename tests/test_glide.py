"""Hovers glide, even on a FAST trip (owner, 2026-10-17: "you can't just shift the mouse to the item position for
tooltip. you have to hover over"): shop_reader.glide_to moves with FAST off and puts FAST back; a shop read's hover
and buyer.nx_ready's hover use it. Nothing in the game. Prints each check and ends with "FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402

checks = []
seen = []
real_move = sr.move_mouse
sr.move_mouse = lambda x, y, keep_inside=True: seen.append((x, y, sr.FAST))

sr.FAST = True
sr.glide_to(10, 20)
checks.append(("on a FAST trip: the hover glides (FAST off while it moves)", seen[-1], (10, 20, False)))
checks.append(("... and FAST is put back after", sr.FAST, True))
sr.FAST = False
sr.glide_to(30, 40)
checks.append(("not FAST: glides as before, FAST stays off", (seen[-1], sr.FAST), ((30, 40, False), False)))


def boom(x, y, keep_inside=True):
    raise RuntimeError("the game went away")


sr.move_mouse, sr.FAST = boom, True
try:
    sr.glide_to(1, 1)
except RuntimeError:
    pass
checks.append(("an error while gliding: FAST still put back", sr.FAST, True))
sr.move_mouse, sr.FAST = real_move, False

src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "buyer.py"), encoding="utf-8").read()
nx = src[src.index("def nx_ready("):src.index("def traded(")]
checks.append(("buyer.nx_ready hovers the row with glide_to, its reference taken once (no park between tries)",
               (nx.count("sr.glide_to(left + cx, top + cy)"), nx.count("ref = sr.grab(hwnd)")), (1, 1)))

# a person's glide (owner, 2026-11-27: more random paths, same speed): two bends, any side, always ends on its point
import random  # noqa: E402
import time  # noqa: E402
_pts, _sleep, _io = [], time.sleep, (sr.gio.cursor_pos, sr.gio.set_cursor_pos)
sr.gio.cursor_pos, sr.gio.set_cursor_pos, time.sleep = (lambda: (100, 100)), (lambda x, y: _pts.append((x, y))), (lambda s: None)
sr.HUMAN, _hwnd, sr.GAME_HWND = True, sr.GAME_HWND, None
try:
    _ends = set()
    for _seed in range(50):
        random.seed(_seed)
        sr.move_mouse(700, 400)
        _ends.add(_pts[-1])
finally:
    sr.gio.cursor_pos, sr.gio.set_cursor_pos = _io
    time.sleep, sr.HUMAN, sr.GAME_HWND = _sleep, False, _hwnd
checks.append(("a person's glide: 50 random paths all end on the point", _ends, {(700, 400)}))
_w = [sr.human_s(0.09, 0.18, floor=0.09) for _ in range(20000)]
checks.append(("a person's wait: never under its floor, the average as uniform's (0.135 s, within 4%)",
               (min(_w) >= 0.09, abs(sum(_w) / len(_w) / 0.135 - 1) < 0.04), (True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

"""Opening the Change Channel window: a cursor in the game menu's place goes straight to the next channel's button, not
up to the sky and back (owner, 2026-12-02: "the mouse moves very high then back to the channel itself"). Offline: the
screen, keys and mouse stubbed.

    python tests/test_channel_aim.py      ends with FAILURES: 0
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import shop_reader as sr  # noqa: E402

ANCHOR = (403, 282)   # (where the window opens on 1366x768, captures/2026-11-30/failed/025918_channel_1.png)
saved = (sr.client_rect, sr.gio.cursor_pos, sr.move_mouse, sr.grab, sr.react, sr.key_up, channel._key,
         channel.find_window, channel.menu_open, channel.time.sleep)
failures = 0


def check(what, cond):
    global failures
    print(("ok  " if cond else "FAIL ") + what)
    failures += not cond


def run(cursor, last_anchor):
    """Open the window for CH.27 with the cursor at `cursor`: (anchor, [(before/after Enter, point)], AIMED)."""
    entered, moves = [], []
    channel.menu_open = lambda f: True
    channel.find_window = lambda f: ANCHOR if entered else None   # (the window shows once Enter is pressed)
    channel._key = lambda k: entered.append(1) if k == "enter" else None
    sr.gio.cursor_pos = lambda: cursor
    sr.move_mouse = lambda x, y: moves.append(("after Enter" if entered else "before", (x, y)))
    channel.LAST_ANCHOR[0], channel.AIMED[0] = last_anchor, ((0, 0), (1, 1))   # (a stale aim from a change before)
    return channel.open_window(0, log=lambda m: None, aim=27), moves, channel.AIMED[0]


try:
    sr.client_rect = lambda hwnd: (0, 0, 1366, 768)
    sr.grab = lambda hwnd: None
    sr.react = lambda *a, **k: None
    sr.key_up = lambda k: None
    channel.time.sleep = lambda s: None
    x, y, w, h = channel.button_box(ANCHOR, 27)

    got, moves, aimed = run((930, 660), ANCHOR)   # (the cursor where the menu opens)
    check("cursor in the menu's place: one move, straight to CH.27, before Esc",
          got == ANCHOR and len(moves) == 1 and moves[0][0] == "before"
          and abs(moves[0][1][0] - (x + w // 2)) <= 8 and moves[0][1][1] == y + h // 2)
    check("  and the double-click is aimed there (no second glide)", aimed == (ANCHOR, moves[0][1]))

    got, moves, aimed = run((300, 200), ANCHOR)   # (the cursor out of the menu's way)
    check("cursor out of the way: no move till Enter, then one to CH.27",
          got == ANCHOR and len(moves) == 1 and moves[0][0] == "after Enter" and moves[0][1][1] == y + h // 2
          and aimed == (ANCHOR, moves[0][1]))

    got, moves, aimed = run((930, 660), None)   # (a run's first change: where the window opens isn't known yet)
    check("first change, cursor in the menu's place: off to the sky as before, nothing aimed",
          got == ANCHOR and moves == [("before", channel.CURSOR_REST)] and aimed is None)
finally:
    (sr.client_rect, sr.gio.cursor_pos, sr.move_mouse, sr.grab, sr.react, sr.key_up, channel._key,
     channel.find_window, channel.menu_open, channel.time.sleep) = saved
    channel.LAST_ANCHOR[0], channel.AIMED[0] = None, None
print(f"FAILURES: {failures}")
sys.exit(1 if failures else 0)

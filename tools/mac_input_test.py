"""Does mouse input reach the game on this Mac (or Linux PC)? Moves the mouse to the game window's centre (a glide, like the
scraper's) and nothing else: no click, no key. Then checks the game drew its own cursor there.

    .venv/bin/python tools/mac_input_test.py --yes [--activate]   # game in front (click on it), or --activate brings it there

Without --yes, or with the game not in front, it does nothing. Moving the mouse doesn't move the character.
"""
import os
import tempfile
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(tempfile.gettempdir(), "mac_probe")


def main():
    if "--yes" not in sys.argv[1:]:
        raise SystemExit("This moves the mouse to the game window's centre (nothing else). Run with --yes to do it.")
    import cv2
    import game_io as gio
    import shop_reader as sr
    warning = gio.input_permission_warning()
    if warning:
        raise SystemExit(warning)
    hwnd = sr.find_game_window()
    if not gio.is_foreground(hwnd) and "--activate" in sys.argv[1:]:
        gio.activate(hwnd)    # bring the game to the front, as the scraper does (no click, no key)
    if not gio.is_foreground(hwnd):
        raise SystemExit(f"The game isn't in front ({gio.foreground_title()!r} is): click on the game, then run "
                         "this again within a few seconds. Nothing was sent.")
    left, top, w, h = sr.client_rect(hwnd)
    cx, cy = w // 2, h // 2
    before = gio.cursor_pos()
    sr.move_mouse(left + cx, top + cy)
    after = gio.cursor_pos()
    print(f"mouse: {before} -> {after} (wanted {(left + cx, top + cy)}: "
          f"{'ok' if abs(after[0] - left - cx) <= 1 and abs(after[1] - top - cy) <= 1 else 'NOT where it was sent'})")
    drawn = False
    for _ in range(15):   # the game draws its own cursor a moment after the mouse moves
        time.sleep(0.1)
        frame = sr.grab(hwnd)
        if sr.cursor_drawn_at(frame, *sr.cursor_point(hwnd)):
            drawn = True
            break
    os.makedirs(OUT, exist_ok=True)
    cv2.imwrite(os.path.join(OUT, "input_test.png"), frame)
    print(f"the game drew its cursor there: {'yes (mouse events reach the game)' if drawn else 'NO'}; "
          f"screenshot: {os.path.join(OUT, 'input_test.png')}")
    if not drawn:
        print("  (the cursor template is a hand; over some things the game draws another cursor: look at the screenshot)")


if __name__ == "__main__":
    main()

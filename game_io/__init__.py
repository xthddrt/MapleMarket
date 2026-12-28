"""The game's window, screen and input: game_io/linux.py (python-xlib: X11 or XWayland, the game under Wine; LINUX_PORT.md).

    import game_io as gio
    hwnd = gio.find_window("MapleStory")

    find_window(title)                 the game window's handle (an X window id), or None
    game_is_in_front(hwnd, game_hwnd, title)
                                       (in front?, game_hwnd): game_hwnd is replaced when the game shows a new
                                       window of its own (e.g. while loading a map)
    is_foreground(hwnd)                that exact window is the one in front
    foreground_title()                 what is in front (for the "paused" message)
    seconds_since_input()              seconds since the last keyboard or mouse input (anyone's)
    client_rect(hwnd)                  (left, top, width, height) of the game's client area, in screen pixels
    capture(hwnd, rect)                the client area as a BGR uint8 image at the game's own resolution
                                       (1366x768), rect = client_rect(hwnd)
    activate(hwnd)                     try to bring the window to the front; True once it is
    title_bar_point(hwnd)              a screen point on the window's own title bar (clicking it activates it)
    cursor_pos() / set_cursor_pos(x, y)
    mouse_down() / mouse_up()          left button, where the cursor is
    wheel_down(notches=1)              notches of the mouse wheel towards the user (a player's shop scrolls down a page
                                       each; the inventory, the storage and an NPC's shop a row)
    wheel_up(notches=1)                notches away from the user (a list scrolls up)
    key_down(key) / key_up(key)        key: a name from KEY_NAMES, a letter or a digit
    double_click_seconds()             the game's double-click time
    prepare_process()                  a runner's start: a warning printed if input won't reach the game
    input_permission_warning()         that warning, or None
    list_windows(onscreen_only), window_info(id), close_window(id)
                                       dicts: id, title, owner, pid, x, y, w, h, onscreen
    LOOK                               whose pictures and font shapes are read first: "mac" (Wine draws the game here as on
                                       the Mac: templates/*_mac.png) unless config.local.json says "look": "win"
                                       (tools/linux_probe.py)
"""
from game_io.linux import *   # noqa: F401,F403
from game_io.linux import LOOK   # noqa: F401

MOVE_KEYS = ("left", "right", "up", "down", "shift", "alt", "ctrl")   # the keys a walk or a jump holds
KEY_NAMES = ("left", "right", "up", "down", "shift", "esc", "enter", "alt", "ctrl", "space", "tab", "f8", "f10", "backspace")

# Left presses so far: with none (and no pause) since the screen was last seen clear, room_crawler skips
# its looks for windows that only a click opens (see its SCREEN_CLEAR; owner, 2026-12-12).
MOUSE_PRESSES = [0]
_backend_mouse_down = mouse_down   # noqa: F405


def mouse_down():   # noqa: F811
    MOUSE_PRESSES[0] += 1
    _backend_mouse_down()

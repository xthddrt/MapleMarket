"""The game's window, screen and input, one interface per platform.

    import game_io as gio
    hwnd = gio.find_window("MapleStory")

Windows (desk1, desk2): game_io/win.py, the code that was in shop_reader.py / task_runner.py / room_crawler.py,
moved unchanged (pywin32 + ctypes). macOS: game_io/mac.py (pyobjc: Quartz + AppKit). Linux: game_io/linux.py
(python-xlib: X11 or XWayland, the game under Wine; see LINUX_PORT.md). Chosen by sys.platform.

Every backend provides:
    find_window(title)                 the game window's handle (Windows: hwnd; macOS: CGWindowID; Linux: X window
                                       id), or None
    game_is_in_front(hwnd, game_hwnd, title)
                                       (in front?, game_hwnd): game_hwnd is replaced when the game shows a new
                                       window of its own (e.g. while loading a map)
    is_foreground(hwnd)                that exact window is the one in front
    foreground_title()                 what is in front (for the "paused" message)
    seconds_since_input()              seconds since the last keyboard or mouse input (anyone's)
    client_rect(hwnd)                  (left, top, width, height) of the game's client area, in the screen
                                       coordinates the mouse uses (Windows, Linux: pixels; macOS: points)
    capture(hwnd, rect)                the client area as a BGR uint8 image at the game's own resolution
                                       (1366x768), rect = client_rect(hwnd)
    activate(hwnd)                     try to bring the window to the front; True once it is
    title_bar_point(hwnd)              a screen point on the window's own title bar (clicking it activates it)
    cursor_pos() / set_cursor_pos(x, y)
    mouse_down() / mouse_up()          left button, where the cursor is
    wheel_down(notches=1)              notches of the mouse wheel towards the user (a list scrolls down a page each)
    wheel_up(notches=1)                notches away from the user (a list scrolls up)
    key_down(key) / key_up(key)        key: a name from KEY_NAMES (Windows also still takes a VK code)
    double_click_seconds()             the game's double-click time
    set_dpi_aware()                    before anything reads coordinates (Windows: per-monitor DPI aware)
    prepare_process()                  the scraper task's process settings (Windows: normal priority, no power
                                       throttling, DPI aware)
    input_permission_warning()         a warning to print if input won't reach the game, else None
    PLATFORM                           "win", "mac" or "linux"
macOS and Linux also provide list_windows(onscreen_only) and window_info(id) (dicts: id, title, owner, pid, x, y, w,
h, layer, ...), used by the code they share (account_recover_mac.py, maintenance.py, client_refresh.py).

And, for every platform:
    LOOK                               how the game draws its text and boxes: "win" (Windows) or "mac" (Wine: the
                                       Mac's own pictures, templates/*_mac.png, and font shapes first). Linux: "mac"
                                       unless config.local.json says "look": "win" (tools/linux_probe.py)
    WINE                               the game runs under Wine (the Mac and Linux): the Mac's careful ways with its
                                       boxes, wheel and waits (store.py, channel.py, room_mover.py)
"""
import sys

# Platform-neutral key names the scraper uses (each backend maps them to its own key codes). Single letters
# "a"-"z" and digits "0"-"9" work too.
MOVE_KEYS = ("left", "right", "up", "down", "shift", "alt", "ctrl")   # the keys a walk or a jump holds
KEY_NAMES = ("left", "right", "up", "down", "shift", "esc", "enter", "alt", "ctrl", "space", "tab", "f8", "f10", "backspace")

if sys.platform == "win32":
    from game_io.win import *   # noqa: F401,F403
    from game_io.win import PLATFORM   # noqa: F401
    LOOK = "win"
elif sys.platform == "darwin":
    from game_io.mac import *   # noqa: F401,F403
    from game_io.mac import PLATFORM   # noqa: F401
    LOOK = "mac"
elif sys.platform.startswith("linux"):
    from game_io.linux import *   # noqa: F401,F403
    from game_io.linux import PLATFORM, LOOK   # noqa: F401
else:
    raise ImportError(f"game_io: no screen/input backend for {sys.platform!r} (Windows, macOS and Linux only)")
WINE = PLATFORM != "win"

# Left presses so far, every backend's (room_crawler.SCREEN_CLEAR: CHARACTER INFO and a shop window open only from a click,
# so with no press since the screen was last seen clear of them, no look is needed; owner, 2026-12-12: "what can be
# fundementally cut in terms of runner scraper logic that still results in the same scrape data").
MOUSE_PRESSES = [0]
_backend_mouse_down = mouse_down   # noqa: F405


def mouse_down():   # noqa: F811
    MOUSE_PRESSES[0] += 1
    _backend_mouse_down()

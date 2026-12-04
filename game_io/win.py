"""Windows backend of game_io: the code that was in shop_reader.py (window, screenshots, mouse, keys),
task_runner.py (process settings) and room_crawler.py (the administrator check), moved unchanged."""
import ctypes
import threading
import time

import cv2
import mss
import numpy as np
import win32api
import win32con
import win32gui
import win32process

PLATFORM = "win"
__all__ = ["PLATFORM", "KEYS", "find_window", "game_is_in_front", "is_foreground", "foreground_title",
           "seconds_since_input", "client_rect", "capture", "activate", "title_bar_point", "cursor_pos",
           "set_cursor_pos", "mouse_down", "mouse_up", "wheel_down", "wheel_up", "key_down", "key_up", "double_click_seconds",
           "set_dpi_aware", "prepare_process", "input_permission_warning"]

# Platform-neutral key names -> Windows virtual-key codes (letters and digits: their ASCII capital).
KEYS = {"left": win32con.VK_LEFT, "right": win32con.VK_RIGHT, "up": win32con.VK_UP, "down": win32con.VK_DOWN,
        "shift": win32con.VK_SHIFT, "esc": win32con.VK_ESCAPE, "enter": win32con.VK_RETURN,
        "alt": win32con.VK_MENU, "ctrl": win32con.VK_CONTROL, "space": win32con.VK_SPACE, "tab": win32con.VK_TAB,
        "f8": win32con.VK_F8, "f10": win32con.VK_F10, "backspace": win32con.VK_BACK}
ARROW_KEYS = {win32con.VK_LEFT, win32con.VK_RIGHT, win32con.VK_UP, win32con.VK_DOWN}


def _vk(key):
    """A key name ("left", "m", ...) as its VK code; a VK code (int) is passed through as it is."""
    if isinstance(key, int):
        return key
    if key in KEYS:
        return KEYS[key]
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    raise ValueError(f"unknown key {key!r}")


def find_window(title):
    return win32gui.FindWindow(None, title)


def game_is_in_front(hwnd, game_hwnd, title):
    fg = win32gui.GetForegroundWindow()
    if fg == hwnd:
        # (minimized, it can still be the foreground window: nothing to see or click then; 2026-10-16 trade 2 crashed
        # on a 0-size screenshot after looping "brought to the front")
        return not win32gui.IsIconic(hwnd), game_hwnd
    # While loading a map the game can briefly show another window of its own.
    if fg and win32process.GetWindowThreadProcessId(fg)[1] == win32process.GetWindowThreadProcessId(hwnd)[1]:
        new = win32gui.FindWindow(None, title)
        if new and new != hwnd:
            game_hwnd = new
        return fg == game_hwnd, game_hwnd
    return False, game_hwnd


def is_foreground(hwnd):
    return win32gui.GetForegroundWindow() == hwnd


def foreground_title():
    return win32gui.GetWindowText(win32gui.GetForegroundWindow())


def seconds_since_input():
    """How long since the last keyboard or mouse input on this PC (anyone's)."""
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000   # (both wrap at 2^32 ms)


def client_rect(hwnd):
    left, top = win32gui.ClientToScreen(hwnd, (0, 0))
    _, _, w, h = win32gui.GetClientRect(hwnd)
    return left, top, w, h


_CAPTURE = threading.local()


def capture(hwnd, rect):
    left, top, w, h = rect
    sct = getattr(_CAPTURE, "sct", None)
    if sct is None:
        sct = _CAPTURE.sct = mss.mss()   # (opening one per screenshot cost ~10 ms each time)
    shot = sct.grab({"left": left, "top": top, "width": w, "height": h})
    return cv2.cvtColor(np.array(shot), cv2.COLOR_BGRA2BGR)


def activate(hwnd):
    """Windows often ignores SetForegroundWindow from a background process; attaching to the
    current foreground window's input thread first makes it stick. A minimized window is restored first (it can be
    the foreground window while minimized). True once it's in front and not minimized."""
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.5)
    for _ in range(5):
        if win32gui.GetForegroundWindow() == hwnd and not win32gui.IsIconic(hwnd):
            return True
        ctypes.windll.user32.SwitchToThisWindow(hwnd, True)   # usually enough on its own
        time.sleep(0.3)
        if win32gui.GetForegroundWindow() == hwnd and not win32gui.IsIconic(hwnd):
            return True
        fg_thread = ctypes.windll.user32.GetWindowThreadProcessId(win32gui.GetForegroundWindow(), None)
        me = win32api.GetCurrentThreadId()
        ctypes.windll.user32.AttachThreadInput(me, fg_thread, True)
        try:
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        except win32gui.error:
            pass
        finally:
            ctypes.windll.user32.AttachThreadInput(me, fg_thread, False)
        time.sleep(0.2)
    return False


def title_bar_point(hwnd):
    wl, wt, _, _ = win32gui.GetWindowRect(hwnd)
    _, ct = win32gui.ClientToScreen(hwnd, (0, 0))
    return wl + 300, (wt + ct) // 2   # the window's own title bar


def cursor_pos():
    return win32api.GetCursorPos()


def set_cursor_pos(x, y):
    win32api.SetCursorPos((x, y))


def mouse_down():
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0)


def mouse_up():
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)


def wheel_down(notches=1):
    for _ in range(notches):
        win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, -win32con.WHEEL_DELTA, 0)


def wheel_up(notches=1):
    for _ in range(notches):
        win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, win32con.WHEEL_DELTA, 0)


def key_down(key):
    """Sent with its scan code too, which games reading the keyboard directly need."""
    vk = _vk(key)
    # Arrow keys are "extended" keys: without the flag the game reads them as number-pad keys.
    flags = win32con.KEYEVENTF_EXTENDEDKEY if vk in ARROW_KEYS else 0
    win32api.keybd_event(vk, win32api.MapVirtualKey(vk, 0), flags, 0)


def key_up(key):
    vk = _vk(key)
    flags = win32con.KEYEVENTF_EXTENDEDKEY if vk in ARROW_KEYS else 0
    win32api.keybd_event(vk, win32api.MapVirtualKey(vk, 0), flags | win32con.KEYEVENTF_KEYUP, 0)


def double_click_seconds():
    return ctypes.windll.user32.GetDoubleClickTime() / 1000   # Windows' double-click window


def set_dpi_aware():
    ctypes.windll.shcore.SetProcessDpiAwareness(2)   # so window coordinates are real pixels


def prepare_process():
    # Scheduled tasks start at below-normal priority, and while the game is in front Windows also
    # puts them in power-saving "efficiency mode", which made OCR about 8x slower. Undo both.
    import ctypes.wintypes as wt
    win32process.SetPriorityClass(win32api.GetCurrentProcess(), win32process.NORMAL_PRIORITY_CLASS)

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("Version", wt.DWORD), ("ControlMask", wt.DWORD), ("StateMask", wt.DWORD)]
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.SetProcessInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    # ProcessPowerThrottling (4): take control of EXECUTION_SPEED (1) and turn it off (state 0).
    opt_out = PowerThrottling(1, 1, 0)
    if not k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(opt_out), ctypes.sizeof(opt_out)):
        print("warning: couldn't turn off power throttling; OCR may be slow")
    ctypes.windll.shcore.SetProcessDpiAwareness(2)


def input_permission_warning():
    if not ctypes.windll.shell32.IsUserAnAdmin():
        return ("Warning: not running as administrator. If the game runs as administrator, "
                "Windows will block the mouse clicks.")
    return None

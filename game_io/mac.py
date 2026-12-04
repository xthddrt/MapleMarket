"""macOS backend of game_io (pyobjc: Quartz + AppKit), for the game's Mac client (a Windows build run by a
CrossOver/Wine wrapper app, started from its launcher app).

The game's window: CGWindowListCopyWindowInfo, matched on
  - the window title, kCGWindowName == the title asked for (the same title as on Windows). macOS only shows other
    apps' window titles to a process with Screen Recording permission; without it, only an app named in
    WINDOW_OWNERS is taken (owner only);
  - the owner (application) name: any app (a launcher's windows, an app whose name has "Launcher" in it, never
    count), or only those in WINDOW_OWNERS when config.local.json lists them.
Both can be changed in config.local.json ("mac_window_owners": [...], "mac_window_title": "...") or with the
environment variables MM_MAC_WINDOW_OWNERS (comma-separated) and MM_MAC_WINDOW_TITLE.

Coordinates: everything (window bounds, client rect, mouse) is in global points, origin at the top-left of the
main display. The game window is 1366x796 points: a 28-point macOS title bar over the 1366x768 client area
(measured live 2026-10-10). The title bar's height is measured as the window's height minus 768 when the
window is 1366 points wide; "mac_title_bar_pt" in config.local.json overrides it.

Screenshots: CGWindowListCreateImage of the game's window only (other windows over it don't show), at the
display's best resolution. The game draws at 1x and macOS scales it up nearest-neighbour on a Retina display
(2026-10-10: 99.67% of the 2x2 blocks uniform), so every 2nd pixel ([::2, ::2]) is the game's own pixel.
"mac_capture": "mss" (or MM_MAC_CAPTURE=mss) uses mss instead (what is on screen, for comparison).

Permissions (System Settings > Privacy & Security), granted to the app that starts Python (Terminal, or the
Claude app when Claude runs it), which then has to be restarted:
  - Screen Recording: screenshots and window titles.
  - Accessibility: sending mouse and keyboard events (without it they are silently dropped: input functions
    here raise instead).
  - Input Monitoring: the F8/F10 hotkeys (pynput's keyboard listener).
"""
import json
import os
import threading
import time

import cv2
import numpy as np
import Quartz as Q
from AppKit import NSApplicationActivateIgnoringOtherApps, NSEvent, NSRunningApplication
from Foundation import NSProcessInfo

PLATFORM = "mac"
__all__ = ["PLATFORM", "KEYS", "find_window", "game_is_in_front", "is_foreground", "foreground_title",
           "seconds_since_input", "client_rect", "capture", "activate", "title_bar_point", "cursor_pos",
           "set_cursor_pos", "mouse_down", "mouse_up", "wheel_down", "wheel_up", "key_down", "key_up", "double_click_seconds",
           "set_dpi_aware", "prepare_process", "input_permission_warning",
           "permissions", "list_windows", "window_info", "capture_window", "capture_mss", "backing_scale"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGICAL_W, LOGICAL_H = 1366, 768   # the game's client area


def _config():
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


_CFG = _config()
WINDOW_OWNERS = [s.strip() for s in os.environ["MM_MAC_WINDOW_OWNERS"].split(",")] \
    if os.environ.get("MM_MAC_WINDOW_OWNERS") else _CFG.get("mac_window_owners")   # None: any app
EXCLUDE_OWNER_WORD = "launcher"   # the launcher app's windows can have the game's title too
WINDOW_TITLE = os.environ.get("MM_MAC_WINDOW_TITLE") or _CFG.get("mac_window_title")   # None: the title asked for
TITLE_BAR_PT = _CFG.get("mac_title_bar_pt")   # None: measured (window height - 768)
DEFAULT_TITLE_BAR_PT = 28
CAPTURE_METHOD = os.environ.get("MM_MAC_CAPTURE") or _CFG.get("mac_capture", "window")   # "window" or "mss"
WINE_DOUBLE_CLICK_S = 0.5   # the game's Wine bottle: DoubleClickSpeed 500 ms, DoubleClickWidth/Height 4 px
DOUBLE_CLICK_PX = 4

_warned = set()


def _warn_once(key, msg):
    if key not in _warned:
        _warned.add(key)
        print(f"  warning (macOS): {msg}", flush=True)


# ---------- permissions ----------

def _ax_trusted():
    try:
        import HIServices
        return bool(HIServices.AXIsProcessTrusted())
    except Exception:
        return False


def permissions():
    """{"screen_recording", "accessibility", "post_events", "listen_events"}: what this process may do."""
    return {"screen_recording": bool(Q.CGPreflightScreenCaptureAccess()),
            "accessibility": _ax_trusted(),
            "post_events": bool(Q.CGPreflightPostEventAccess()),
            "listen_events": bool(Q.CGPreflightListenEventAccess())}


INPUT_PERMISSION_MSG = ("macOS won't let this process send mouse or keyboard input: give the app that runs Python "
                        "(Terminal, or Claude) Accessibility permission in System Settings > Privacy & Security > "
                        "Accessibility, then quit and reopen that app")
SCREEN_PERMISSION_MSG = ("macOS won't let this process take screenshots of the game: give the app that runs Python "
                         "(Terminal, or Claude) Screen Recording permission in System Settings > Privacy & Security > "
                         "Screen Recording, then quit and reopen that app")
_input_ok = [False]


def _require_input_permission():
    """Events posted without permission are dropped silently: the scraper would think it clicked."""
    if _input_ok[0]:
        return
    if _ax_trusted() or Q.CGPreflightPostEventAccess():
        _input_ok[0] = True
        return
    raise RuntimeError(INPUT_PERMISSION_MSG)


def input_permission_warning():
    p = permissions()
    problems = []
    if not (p["accessibility"] or p["post_events"]):
        problems.append("Warning: " + INPUT_PERMISSION_MSG + ".")
    if not p["screen_recording"]:
        problems.append("Warning: " + SCREEN_PERMISSION_MSG + ".")
    return " ".join(problems) or None


# ---------- windows ----------

def _simplify(w):
    b = w.get(Q.kCGWindowBounds) or {}
    return {"id": int(w.get(Q.kCGWindowNumber, 0)), "owner": str(w.get(Q.kCGWindowOwnerName) or ""),
            "pid": int(w.get(Q.kCGWindowOwnerPID, 0)), "title": str(w.get(Q.kCGWindowName) or ""),
            "x": float(b.get("X", 0)), "y": float(b.get("Y", 0)),
            "w": float(b.get("Width", 0)), "h": float(b.get("Height", 0)),
            "layer": int(w.get(Q.kCGWindowLayer, 0)), "alpha": float(w.get(Q.kCGWindowAlpha, 1)),
            "onscreen": bool(w.get(Q.kCGWindowIsOnscreen, False))}


def list_windows(onscreen_only=True):
    """Every window, front to back (on-screen ones), as dicts: id, owner, pid, title, x, y, w, h, layer, alpha."""
    opts = (Q.kCGWindowListOptionOnScreenOnly if onscreen_only else Q.kCGWindowListOptionAll) \
        | Q.kCGWindowListExcludeDesktopElements
    return [_simplify(w) for w in (Q.CGWindowListCopyWindowInfo(opts, Q.kCGNullWindowID) or [])]


def window_info(hwnd):
    """That window's dict (see list_windows), or None if it's gone."""
    got = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionIncludingWindow, hwnd) or []
    if got:
        return _simplify(got[0])
    # (2026-10-11: the game's window minimised after a restart wasn't returned by its ID, only in the full list)
    return next((w for w in list_windows(False) if w["id"] == hwnd), None)


def _info(hwnd):
    w = window_info(hwnd)
    if w is None:
        raise RuntimeError(f"The game window ({hwnd}) is gone")
    return w


def _is_game(w, title):
    owner = w["owner"].casefold()
    # any ordinary or floating level: the game floats its window (level 26) while it is active (2026-10-11)
    if not 0 <= w["layer"] < 1000 or EXCLUDE_OWNER_WORD in owner:
        return False
    if WINDOW_OWNERS and owner not in [o.casefold() for o in WINDOW_OWNERS]:
        return False
    want = WINDOW_TITLE or title
    if not want:
        return bool(WINDOW_OWNERS)
    if w["title"]:
        return w["title"] == want
    # macOS hides other apps' window titles without Screen Recording permission: owner only, then (if named).
    _warn_once("no_titles", "window titles aren't visible (no Screen Recording permission): the game's window can "
                            "only be told by its app name (mac_window_owners in config.local.json)")
    return bool(WINDOW_OWNERS) and not Q.CGPreflightScreenCaptureAccess()


def find_window(title):
    for onscreen in (True, False):
        # (not a small window of the game's: its maintenance popup, 344 x 175, has the game's title; maintenance.py)
        found = [w for w in list_windows(onscreen) if _is_game(w, title) and w["w"] > 500 and w["h"] > 300]
        if found:
            return max(found, key=lambda w: w["w"] * w["h"])["id"]
    return None


_SYSTEM_OWNERS = {"Window Server", "Dock", "Control Center", "SystemUIServer", "Spotlight", "TextInputMenuAgent",
                  "Notification Center", "NotificationCenter", "Screenshot", "WindowManager"}


def _front_window():
    """The frontmost real app window, at ANY window level: the game raises its window to a floating level (26)
    while it is active (live, 2026-10-11), above every ordinary layer-0 window, so a layer-0-only check never
    saw it in front. Menu-bar items, the menu bar, the Dock and other system UI are skipped (by owner, and by
    size: anything under 50 points high, e.g. the 36-point menu bar strips)."""
    for w in list_windows(True):
        if (w["alpha"] > 0 and w["w"] >= 50 and w["h"] >= 50 and w["owner"] not in _SYSTEM_OWNERS
                and 0 <= w["layer"] < 1000):
            return w
    return None


def _focused_pid():
    """The process with keyboard focus (Accessibility's focused application; current even in a script without a run
    loop), or None if it can't be told (no Accessibility permission). Keys go to it, whatever window is on top:
    Spotlight, or Finder after a click on the desktop, take keys while the game's window is still the top one."""
    try:
        import HIServices as H
        err, app = H.AXUIElementCopyAttributeValue(H.AXUIElementCreateSystemWide(), "AXFocusedApplication", None)
        if err != 0 or app is None:
            return None
        err, pid = H.AXUIElementGetPid(app, None)
        return pid if err == 0 else None
    except Exception:
        return None


def _has_focus(w):
    """The window's app has keyboard focus (or it can't be told: then the window order alone decides)."""
    pid = _focused_pid()
    return pid is None or pid == w["pid"]


def game_is_in_front(hwnd, game_hwnd, title):
    fg = _front_window()
    if fg is None or not _has_focus(fg):
        return False, game_hwnd
    if fg["id"] == hwnd:
        return True, game_hwnd
    # The game can show another window of its own (e.g. while loading a map).
    me = window_info(hwnd)
    if me is not None and fg["pid"] == me["pid"]:
        new = find_window(title)
        if new and new != hwnd:
            game_hwnd = new
        return fg["id"] == game_hwnd, game_hwnd
    return False, game_hwnd


def is_foreground(hwnd):
    fg = _front_window()
    return fg is not None and fg["id"] == hwnd and _has_focus(fg)


def foreground_title():
    fg = _front_window()
    return f"{fg['owner']}: {fg['title']}" if fg else ""


def _ax_raise(pid):
    """Raise the app's windows with Accessibility (AXFrontmost + AXRaise). The game runs under a Windows
    compatibility layer whose windows are NOT raised when the app is activated (live, 2026-10-11: the app
    became active but its window stayed behind Claude's); Accessibility raises them. Needs AX trust."""
    try:
        import HIServices as H
    except Exception:
        return False
    app = H.AXUIElementCreateApplication(pid)
    H.AXUIElementSetAttributeValue(app, "AXFrontmost", True)
    err, wins = H.AXUIElementCopyAttributeValue(app, "AXWindows", None)
    if err != 0 or not wins:
        return False
    for w in wins:
        H.AXUIElementSetAttributeValue(w, "AXMinimized", False)   # (a minimised window comes back first)
        H.AXUIElementPerformAction(w, "AXRaise")
    return True


def activate(hwnd):
    """Bring the game's app and window to the front: NSRunningApplication activation, then an Accessibility
    raise of its windows (see _ax_raise). True once its window is the frontmost ordinary window."""
    pid = _info(hwnd)["pid"]
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    for _ in range(5):
        if is_foreground(hwnd):
            return True
        if app is not None:
            app.unhide()
            app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        _ax_raise(pid)
        time.sleep(0.3)
        if is_foreground(hwnd):
            return True
        time.sleep(0.2)
    return False


def _title_bar(w):
    if TITLE_BAR_PT is not None:
        return int(TITLE_BAR_PT)
    extra = round(w["h"]) - LOGICAL_H
    if round(w["w"]) == LOGICAL_W and 0 <= extra <= 60:
        return extra
    _warn_once("size", f"the game window is {w['w']:.0f}x{w['h']:.0f} points, not 1366 wide with a 768-high client "
                       f"area: assuming a {DEFAULT_TITLE_BAR_PT}-point title bar (set the game to 1366x768 windowed)")
    return DEFAULT_TITLE_BAR_PT


def client_rect(hwnd):
    w = _info(hwnd)
    tb = _title_bar(w)
    return int(round(w["x"])), int(round(w["y"])) + tb, int(round(w["w"])), int(round(w["h"])) - tb


def title_bar_point(hwnd):
    w = _info(hwnd)
    return int(round(w["x"])) + 300, int(round(w["y"])) + _title_bar(w) // 2


def backing_scale():
    """The main display's pixels per point (2.0 on a Retina display)."""
    from AppKit import NSScreen
    return float(NSScreen.mainScreen().backingScaleFactor())


# ---------- screenshots ----------

def _cgimage_to_bgr(img):
    return _to_bgr(_raw_view(img), _channel_order(img))


def _to_points(arr, w_pt, h_pt, what):
    """An image of w_pt x h_pt points taken at the display's resolution, as one pixel per point. Integer scales
    take every n-th pixel (the game's own pixels: macOS scales the 1x game up nearest-neighbour)."""
    if arr.shape[1] == w_pt and arr.shape[0] == h_pt:
        return arr
    s = arr.shape[1] / w_pt
    if abs(s - round(s)) < 1e-6 and round(s) >= 2 and arr.shape[0] == round(h_pt * s):
        s = int(round(s))
        return np.ascontiguousarray(arr[::s, ::s])
    _warn_once("scale_" + what, f"{what} screenshot is {arr.shape[1]}x{arr.shape[0]} for {w_pt}x{h_pt} points: "
                                "resized (not pixel-exact; exact readings will fail and fall back to OCR)")
    return cv2.resize(arr, (w_pt, h_pt), interpolation=cv2.INTER_AREA)


_SRGB = Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB)


def _cs_name(cs):
    try:
        return str(Q.CGColorSpaceCopyName(cs) or "")
    except Exception:
        return ""


def _to_srgb(img):
    """The screenshot in sRGB, the colour space the game draws in. macOS hands the window's pixels over in the
    display's profile (e.g. "Color LCD", a P3-like profile on MacBooks): greys are unchanged, saturated colours
    shift (live, 2026-10-11: our minimap marker's yellow 255,238,34 came back 252,239,86), which breaks the
    exact colour checks. Drawing the image into an sRGB bitmap converts it back, to within +-1. For exact
    pixels set the display's colour profile to sRGB (System Settings > Displays > Color profile >
    sRGB IEC61966-2.1): then this is a no-op."""
    if _cs_name(Q.CGImageGetColorSpace(img)) == str(Q.kCGColorSpaceSRGB):
        return img
    _warn_once("colour_profile", "the display's colour profile isn't sRGB: screenshots are converted to sRGB "
                                 "(within +-1, not exact). For exact pixels choose System Settings > Displays > "
                                 "Color profile > sRGB IEC61966-2.1")
    w, h = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
    ctx = Q.CGBitmapContextCreate(None, w, h, 8, w * 4, _SRGB,
                                  Q.kCGImageAlphaNoneSkipFirst | Q.kCGBitmapByteOrder32Little)
    Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationNone)
    Q.CGContextDrawImage(ctx, Q.CGRectMake(0, 0, w, h), img)
    return Q.CGBitmapContextCreateImage(ctx)


def _channel_order(img):
    info = Q.CGImageGetBitmapInfo(img)
    alpha = info & Q.kCGBitmapAlphaInfoMask
    little = (info & Q.kCGBitmapByteOrderMask) == Q.kCGBitmapByteOrder32Little
    alpha_first = alpha in (Q.kCGImageAlphaPremultipliedFirst, Q.kCGImageAlphaFirst, Q.kCGImageAlphaNoneSkipFirst)
    if little:
        return [0, 1, 2] if alpha_first else [1, 2, 3]
    return [3, 2, 1] if alpha_first else [2, 1, 0]


def _raw_view(img):
    """The image's 32-bit pixels as an (h, w, 4) view of its own buffer (no copy)."""
    w, h = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
    bpr, bpp = Q.CGImageGetBytesPerRow(img), Q.CGImageGetBitsPerPixel(img)
    if bpp != 32:
        raise RuntimeError(f"unexpected screenshot format: {bpp} bits per pixel")
    data = Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img))
    return np.frombuffer(data, np.uint8).reshape(h, bpr)[:, :w * 4].reshape(h, w, 4)   # (the array keeps data alive)


def _to_bgr(px, order):
    if order == [0, 1, 2]:
        return cv2.cvtColor(np.ascontiguousarray(px), cv2.COLOR_BGRA2BGR)     # 10x faster than the fancy index below
    return np.ascontiguousarray(px[..., order])


def capture_client_fast(hwnd, rect):
    """The client area, one pixel per point, quickly (2026-10-11: sr.grab took 66 ms, most of it copying and
    converting the whole Retina-size window before keeping a quarter of it; now ~15 ms, ~10 ms with the sRGB
    display profile): ask macOS for the client rect only, take every n-th pixel as whole 32-bit words, and
    convert the colours (when the display isn't sRGB, see _to_srgb) on the 1x pixels. Gives exactly the pixels
    capture_window gives (checked on the same screenshots). None when the scale isn't a whole number."""
    left, top, cw, ch = rect
    opts = Q.kCGWindowImageBoundsIgnoreFraming | Q.kCGWindowImageBestResolution
    img = Q.CGWindowListCreateImage(Q.CGRectMake(left, top, cw, ch), Q.kCGWindowListOptionIncludingWindow, hwnd, opts)
    if img is None:
        if not Q.CGPreflightScreenCaptureAccess():
            raise RuntimeError(SCREEN_PERMISSION_MSG)
        raise RuntimeError("Couldn't take a screenshot of the game window")
    px = _raw_view(img)
    s = px.shape[1] / cw
    if abs(s - round(s)) > 1e-6 or px.shape[0] != round(ch * s):
        return None
    s = int(round(s))
    sub = np.ascontiguousarray(px.view(np.uint32)[::s, ::s, 0]).view(np.uint8).reshape(ch, cw, 4)
    cs = Q.CGImageGetColorSpace(img)
    if _cs_name(cs) == str(Q.kCGColorSpaceSRGB):
        return _to_bgr(sub, _channel_order(img))
    buf = sub.tobytes()   # (kept in a variable: alive until the conversion below has drawn it)
    prov = Q.CGDataProviderCreateWithData(None, buf, len(buf), None)
    one = Q.CGImageCreate(cw, ch, 8, 32, cw * 4, cs, Q.CGImageGetBitmapInfo(img), prov, None, False,
                          Q.kCGRenderingIntentDefault)
    conv = _to_srgb(one)
    return _to_bgr(_raw_view(conv), _channel_order(conv))


def capture_window(hwnd, rect, nominal=False):
    """The client area from the game window alone (CGWindowListCreateImage), one pixel per point.
    nominal=True asks macOS for 1x directly (kCGWindowImageNominalResolution; for comparison only)."""
    w = _info(hwnd)
    opts = Q.kCGWindowImageBoundsIgnoreFraming | (Q.kCGWindowImageNominalResolution if nominal
                                                   else Q.kCGWindowImageBestResolution)
    img = Q.CGWindowListCreateImage(Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, hwnd, opts)
    if img is None:
        if not Q.CGPreflightScreenCaptureAccess():
            raise RuntimeError(SCREEN_PERMISSION_MSG)
        raise RuntimeError("Couldn't take a screenshot of the game window")
    win = _to_points(_cgimage_to_bgr(_to_srgb(img)), int(round(w["w"])), int(round(w["h"])), "window")
    left, top, cw, ch = rect
    x0, y0 = left - int(round(w["x"])), top - int(round(w["y"]))
    out = win[y0:y0 + ch, x0:x0 + cw]
    if out.shape[:2] != (ch, cw):
        raise RuntimeError(f"The game window's screenshot is {win.shape[1]}x{win.shape[0]}: no {cw}x{ch} client area in it")
    return np.ascontiguousarray(out)


_CAPTURE = threading.local()


def capture_mss(hwnd, rect):
    """The client area as it is on screen (mss: whatever is in front there), one pixel per point."""
    import mss
    left, top, cw, ch = rect
    sct = getattr(_CAPTURE, "sct", None)
    if sct is None:
        sct = _CAPTURE.sct = mss.mss()
    shot = np.array(sct.grab({"left": left, "top": top, "width": cw, "height": ch}))
    return _to_points(cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR), cw, ch, "mss")


def capture(hwnd, rect):
    if CAPTURE_METHOD == "mss":
        return capture_mss(hwnd, rect)
    fast = capture_client_fast(hwnd, rect)
    return fast if fast is not None else capture_window(hwnd, rect)


# ---------- mouse ----------

_SRC = Q.CGEventSourceCreate(Q.kCGEventSourceStateHIDSystemState)
_mouse = {"down": False, "t": 0.0, "pos": (-1000, -1000), "clicks": 0}


def _post(ev):
    Q.CGEventPost(Q.kCGHIDEventTap, ev)


def _location():
    loc = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return loc.x, loc.y


def cursor_pos():
    x, y = _location()
    return int(round(x)), int(round(y))


def set_cursor_pos(x, y):
    """A real mouse-moved (or dragged, while the button is down) event: the game follows events, not the
    cursor's position."""
    _require_input_permission()
    kind = Q.kCGEventLeftMouseDragged if _mouse["down"] else Q.kCGEventMouseMoved
    _post(Q.CGEventCreateMouseEvent(_SRC, kind, (x, y), Q.kCGMouseButtonLeft))


def double_click_seconds():
    return max(float(NSEvent.doubleClickInterval()), WINE_DOUBLE_CLICK_S)


def _button(kind, clicks):
    ev = Q.CGEventCreateMouseEvent(_SRC, kind, _location(), Q.kCGMouseButtonLeft)
    Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventClickState, clicks)
    _post(ev)


def mouse_down():
    """Left button down where the cursor is. A second press soon after on the same spot carries click count 2
    (macOS leaves counting clicks to whoever posts the events)."""
    _require_input_permission()
    now, (x, y) = time.time(), cursor_pos()
    px, py = _mouse["pos"]
    near = abs(x - px) <= DOUBLE_CLICK_PX and abs(y - py) <= DOUBLE_CLICK_PX
    _mouse["clicks"] = _mouse["clicks"] + 1 if near and now - _mouse["t"] <= double_click_seconds() else 1
    _mouse.update(t=now, pos=(x, y), down=True)
    _button(Q.kCGEventLeftMouseDown, _mouse["clicks"])


def mouse_up():
    _require_input_permission()
    _mouse["down"] = False
    _button(Q.kCGEventLeftMouseUp, max(1, _mouse["clicks"]))


WHEEL_MIN_GAP_S = 1.2   # between two notches: see wheel_down
_last_wheel = [0.0]


def wheel_down(notches=1):
    """One line (notch) of the wheel towards the user: the list scrolls down. Not sooner than WHEEL_MIN_GAP_S after
    the last notch: the game (under Wine) ignored a notch 0.2-0.9 s after the previous one and took every one 1.8 s
    or more after (live, 2026-10-11; the crawl's 12% page-turn retries, each one a wasted 1.25 s wait). notches: that
    many, each after the gap (Linux sends them in a burst: not tried here)."""
    _require_input_permission()
    for _ in range(notches):
        wait = _last_wheel[0] + WHEEL_MIN_GAP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _post(Q.CGEventCreateScrollWheelEvent(_SRC, Q.kCGScrollEventUnitLine, 1, -1))
        _last_wheel[0] = time.monotonic()


def wheel_up(notches=1):
    """Notches away from the user: the list scrolls up (the same gap as wheel_down)."""
    _require_input_permission()
    for _ in range(notches):
        wait = _last_wheel[0] + WHEEL_MIN_GAP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _post(Q.CGEventCreateScrollWheelEvent(_SRC, Q.kCGScrollEventUnitLine, 1, 1))
        _last_wheel[0] = time.monotonic()


# ---------- keyboard ----------

# Platform-neutral key names -> macOS virtual key codes (ANSI layout, Carbon kVK_*).
KEYS = {"left": 123, "right": 124, "down": 125, "up": 126, "esc": 53, "enter": 36, "space": 49, "tab": 48,
        "shift": 56, "alt": 58, "ctrl": 59, "f8": 100, "f10": 109, "backspace": 51}
KEYS.update({c: k for c, k in zip("asdfhgzxcv", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9))})
KEYS.update({"b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "o": 31, "u": 32, "i": 34, "p": 35,
             "l": 37, "j": 38, "k": 40, "n": 45, "m": 46})
KEYS.update({"1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29})
# Modifier keys: (the flag, the left-hand key's device flag), sent as flags-changed events like a real keyboard.
MODIFIERS = {56: (Q.kCGEventFlagMaskShift, 0x02), 58: (Q.kCGEventFlagMaskAlternate, 0x20),
             59: (Q.kCGEventFlagMaskControl, 0x01)}
ARROWS = {123, 124, 125, 126}   # a real keyboard's arrow keys carry the number-pad and Fn flags
_held_mods = set()


def _code(key):
    if isinstance(key, int):
        raise ValueError(f"key {key}: on macOS keys are given by name (e.g. 'left', 'esc', 'm'), not Windows VK codes")
    k = key.lower()
    if k not in KEYS:
        raise ValueError(f"unknown key {key!r}")
    return KEYS[k]


def _flags():
    f = 0
    for code in _held_mods:
        f |= MODIFIERS[code][0] | MODIFIERS[code][1]
    return f


def _key(key, down):
    _require_input_permission()
    code = _code(key)
    ev = Q.CGEventCreateKeyboardEvent(_SRC, code, down)
    if code in MODIFIERS:
        (_held_mods.add if down else _held_mods.discard)(code)
        Q.CGEventSetType(ev, Q.kCGEventFlagsChanged)
        Q.CGEventSetFlags(ev, _flags())
    else:
        extra = (Q.kCGEventFlagMaskNumericPad | Q.kCGEventFlagMaskSecondaryFn) if code in ARROWS else 0
        Q.CGEventSetFlags(ev, _flags() | extra)
    _post(ev)


def key_down(key):
    _key(key, True)


def key_up(key):
    _key(key, False)


# ---------- the rest ----------

def seconds_since_input():
    """How long since the last keyboard or mouse input on this Mac (anyone's)."""
    return float(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateCombinedSessionState,
                                                          Q.kCGAnyInputEventType))


def set_dpi_aware():
    pass   # macOS: coordinates are points everywhere; screenshots are brought to one pixel per point


_ACTIVITY = []


def prepare_process():
    """Keep macOS from napping or throttling this process (App Nap) and the Mac from idle sleep while it runs."""
    import Foundation
    opts = Foundation.NSActivityUserInitiated | Foundation.NSActivityLatencyCritical   # (includes no idle sleep)
    _ACTIVITY.append(NSProcessInfo.processInfo().beginActivityWithOptions_reason_(opts, "Maple Market scraper"))
    warning = input_permission_warning()
    if warning:
        print(warning)

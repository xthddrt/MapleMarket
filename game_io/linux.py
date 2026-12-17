"""Linux backend of game_io (python-xlib: EWMH window properties + XTest input), for the game's Windows client run by
Wine on an X11 desktop: an Xorg session, or XWayland under a Wayland session (Wine draws through X11 either way).
Wine's own "virtual desktop" (winecfg > Graphics > Emulate a virtual desktop) must be off: the game's window is then
not an X window of its own.

The game's window: the X window titled as on Windows ("MapleStory": _NET_WM_NAME, else WM_NAME) among the window
manager's _NET_CLIENT_LIST (no window manager: the root window's mapped children), larger than 500 x 300 (not the
game's maintenance popup), the largest if several. Its handle is the X window id.

In front: the window manager's _NET_ACTIVE_WINDOW (no window manager: the window with the keyboard focus), and not
minimised. Brought back with a _NET_ACTIVE_WINDOW request (as a pager/taskbar sends it, which window managers honour)
and, failing that, a raise and the keyboard focus.

Coordinates: root-window pixels, as on Windows. Client area: Wine's X window IS the game's client area when the window
manager draws the title bar (Wine's default). When Wine draws the Windows frame itself (winecfg > Graphics > "Allow the
window manager to decorate the windows" off) the frame is inside the X window: measured from its size (1366 + 2 border
wide, 768 + title bar + border high). "linux_client_offset": [x, y] in config.local.json sets the client area's offset
inside the X window instead.

Screenshots: XGetImage of the game's own window (~5 ms for 1366 x 768, pixel-exact), not of the screen: under XWayland
a screenshot of the screen is black. Other windows over the game don't show in it on a compositing desktop.

Mouse and keys: XTest (as a real device: the game under Wine can't tell them apart). Wine turns the X key events into
the Windows VK codes the game reads (arrows as extended keys) and makes double-clicks itself from the timing (its
DoubleClickSpeed, 500 ms by default). The wheel: X buttons 4 (up) and 5 (down), one notch each.

Idle (the pause rule): the MIT-SCREEN-SAVER extension (Xorg). XWayland has none: under GNOME, Mutter's IdleMonitor over
D-Bus (gdbus) instead. Neither: idle can't be told and reads as 0 s, so after a pause the game is never taken back on
its own (bring it to the front by hand); a warning says so.
"""
import json
import os
import random
import re
import subprocess
import threading
import time

import numpy as np
from Xlib import X, XK, display, error
from Xlib.ext import xtest
from Xlib.protocol import event

from game_io import xshm

PLATFORM = "linux"
__all__ = ["PLATFORM", "KEYS", "find_window", "game_is_in_front", "is_foreground", "foreground_title",
           "seconds_since_input", "client_rect", "capture", "activate", "title_bar_point", "cursor_pos",
           "set_cursor_pos", "mouse_down", "mouse_up", "wheel_down", "wheel_up", "key_down", "key_up", "double_click_seconds",
           "set_dpi_aware", "prepare_process", "input_permission_warning", "list_windows", "window_info",
           "close_window", "LOOK"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGICAL_W, LOGICAL_H = 1366, 768   # the game's client area
WINE_DOUBLE_CLICK_S = 0.5   # Wine's default DoubleClickSpeed (HKCU\Control Panel\Mouse), 500 ms


def _config():
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


_CFG = _config()
CLIENT_OFFSET = _CFG.get("linux_client_offset")   # None: measured (see client_rect)
# How the game's text and boxes look here (game_io.LOOK): Wine draws them, as on the Mac, so the Mac's pictures and font
# shapes by default; "look": "win" in config.local.json if tools/linux_probe.py finds this PC's Wine draws like Windows.
LOOK = _CFG.get("look", "mac")
if LOOK not in ("mac", "win"):
    raise ValueError(f'config.local.json "look" must be "mac" or "win", not {LOOK!r}')
# The game's Wine prefix (its C: drive: the launcher, the game's data files): "wine_prefix" in config.local.json, else
# $WINEPREFIX, else Wine's default.
WINE_PREFIX = os.path.expanduser(_CFG.get("wine_prefix") or os.environ.get("WINEPREFIX") or "~/.wine")

_warned = set()


def _warn_once(key, msg):
    if key not in _warned:
        _warned.add(key)
        print(f"  warning (Linux): {msg}", flush=True)


# ---------- the X connection ----------

_local = threading.local()


def _d():
    """This thread's X connection (python-xlib's Display isn't thread-safe; the scraper reads from worker threads too).
    Opened on first use, not at import: offline tools import this module on machines without a display."""
    d = getattr(_local, "d", None)
    if d is not None and getattr(d.display, "socket_error", None) is not None:
        # The display went away and came back (2026-11-14 18:51: out of memory, the game's own display :5 died with
        # the game, linux/own_display.sh opened it again within seconds, and every login try after that failed on the
        # old, closed connection for 6 h): a new connection, and nothing kept from the old server.
        print(f"  the X display {os.environ.get('DISPLAY', '')} closed our connection ({d.display.socket_error}): "
              "connecting again", flush=True)
        reconnect()
        d = None
    if d is None:
        try:
            d = _local.d = display.Display()
        except Exception as e:   # noqa: BLE001  (Xlib raises several kinds: no DISPLAY, refused, bad auth)
            raise RuntimeError(f"Can't open the X display ({os.environ.get('DISPLAY')!r}): run this from the desktop "
                               f"session the game is on ({e})") from e
    return d


def reconnect():
    """This thread's X connection dropped (a new one on next use) and what was kept from the old server forgotten
    (held keys, the active window, atoms: a new server numbers them its own way). After the display was restarted
    (account_recover_mac.restart_everything; 2026-11-17 14:22: the first call after it, opening the launcher, failed on
    the old connection, and that restart gave up)."""
    d = getattr(_local, "d", None)
    _local.d = None
    _held.clear()
    _LAST_ACTIVE[0] = 0
    _atoms.clear()
    if d is not None:
        try:
            d.close()
        except Exception:   # noqa: BLE001  (already closed by the server)
            pass


def _root():
    return _d().screen().root


def _win(wid):
    return _d().create_resource_object("window", wid)


_atoms = {}


def _atom(name):
    if name not in _atoms:
        _atoms[name] = _d().intern_atom(name)   # (atoms are the same for every connection to one X server)
    return _atoms[name]


def _prop(win, name):
    """A window property's value, or None (not set, or no such window)."""
    try:
        p = win.get_full_property(_atom(name), X.AnyPropertyType)
    except error.XError:
        return None
    return None if p is None else p.value


# ---------- windows ----------

def _title(win):
    v = _prop(win, "_NET_WM_NAME")
    if v is None:
        v = _prop(win, "WM_NAME")
    if v is None:
        return ""
    return v.decode("utf-8", "replace") if isinstance(v, (bytes, bytearray)) else str(v)


def _pid(wid):
    v = _prop(_win(wid), "_NET_WM_PID")
    pid = int(v[0]) if v is not None and len(v) else None
    return _host_pid(pid) if pid and os.environ.get("MM_SANDBOX") else pid


def _nspid(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            return [int(x) for line in f if line.startswith("NSpid:") for x in line.split()[1:]]
    except (OSError, ValueError):
        return []


_HOST_PID = {}


def _host_pid(pid):
    """A window's _NET_WM_PID from inside linux/sandbox.sh, which numbers its processes its own way, as this side's
    number: the process in this display's sandbox (its pid namespace) whose innermost number it is. As is if none."""
    host = _HOST_PID.get(pid)
    if host and _nspid(host)[-1:] == [pid]:
        return host
    try:
        run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        with open(f"{run}/maple-sandbox-{os.environ.get('DISPLAY', '')[1:2]}/pid") as f:
            ns = os.readlink(f"/proc/{int(f.read())}/ns/pid")
    except (OSError, ValueError):
        return pid
    for d in filter(str.isdigit, os.listdir("/proc")):
        n = _nspid(d)
        try:
            if len(n) > 1 and n[-1] == pid and os.readlink(f"/proc/{d}/ns/pid") == ns:
                _HOST_PID[pid] = int(d)
                return int(d)
        except OSError:
            pass
    return pid


def _clients():
    """The top-level windows, front to back (the window manager's stacking list, bottom to top, reversed)."""
    ids = _prop(_root(), "_NET_CLIENT_LIST_STACKING")
    if ids is None:
        ids = _prop(_root(), "_NET_CLIENT_LIST")
    if ids is not None:
        return [int(i) for i in reversed(ids)]
    try:   # no window manager: the root's mapped children (also bottom to top)
        return [w.id for w in reversed(_root().query_tree().children) if w.get_attributes().map_state == X.IsViewable]
    except error.XError:
        return []


def window_info(hwnd):
    """That X window as a dict, or None if it's gone: id, title, owner (WM_CLASS: under Wine the program's file
    name, e.g. "maplestory.exe"), pid, x, y (its top-left in root pixels), w, h, onscreen (shown, not minimised),
    layer (always 0: the keys mac.list_windows has, for the code shared with the Mac)."""
    w = _win(hwnd)
    try:
        g = w.get_geometry()
        at = _root().translate_coords(w, 0, 0)
        cls = w.get_wm_class()
    except error.XError:
        return None
    return {"id": hwnd, "title": _title(w), "owner": cls[1] if cls else "", "pid": _pid(hwnd), "x": at.x, "y": at.y,
            "w": g.width, "h": g.height, "onscreen": not _minimised(hwnd), "layer": 0}


def list_windows(onscreen_only=True):
    """Every top-level window, front to back, as window_info dicts (onscreen_only: not the minimised ones)."""
    return [i for i in map(window_info, _clients()) if i is not None and (i["onscreen"] or not onscreen_only)]


def find_window(title):
    # (not a small window of the game's: its maintenance popup, 344 x 175, has the game's title too; maintenance.py)
    found = [w for w in list_windows(False) if w["title"] == title and w["w"] > 500 and w["h"] > 300]
    return max(found, key=lambda w: w["w"] * w["h"])["id"] if found else None


def close_window(hwnd):
    """Ask the window to close, as its title bar's close button does: WM_DELETE_WINDOW, sent to the window itself (with
    or without a window manager). Wine gives the program WM_CLOSE; the game then asks "Are you ready to exit?"."""
    w = _win(hwnd)
    note_closing()
    try:
        msg = event.ClientMessage(window=w, client_type=_atom("WM_PROTOCOLS"),
                                  data=(32, [_atom("WM_DELETE_WINDOW"), X.CurrentTime, 0, 0, 0]))
        w.send_event(msg)
        _d().sync()
    except error.XError:
        pass


# MM_NESTED: the game on an X display of its own (a rootful Xwayland window: relax/live_nested.sh in monitor-filter).
# The owner using another app takes the desktop's keyboard focus from that window, and with it the X focus of every
# window inside it (none has it): not someone using the game, so the focus goes back to the window that last had it.
NESTED = bool(os.environ.get("MM_NESTED"))


def sandbox_problem(env=None):
    """None when this process runs the way every scraper on Linux must (owner, 2026-11-17: "each time we launch a
    maplemarket scraper we are always doing it with the sandbox wayland"): through linux/own_display.sh, on a display
    of the game's own (:5-:9, MM_NESTED) with the display's sandbox (MM_SANDBOX: linux/sandbox.sh). Else what's
    missing, said so the owner can start it right."""
    env = os.environ if env is None else env
    missing = []
    if not re.fullmatch(r":([5-9]|1\d)(\.\d+)?", env.get("DISPLAY", "")):
        missing.append(f"DISPLAY is {env.get('DISPLAY', '')!r}, not the game's own display (:5-:19)")
    if not env.get("MM_NESTED"):
        missing.append("MM_NESTED isn't set")
    sandbox = env.get("MM_SANDBOX", "")
    if not (sandbox.endswith("/linux/sandbox.sh") and os.access(sandbox, os.X_OK)):
        missing.append("MM_SANDBOX isn't linux/sandbox.sh" + (" (MM_NO_SANDBOX=1?)" if env.get("MM_NO_SANDBOX") else ""))
    if not missing:
        return None
    return ("not on the sandboxed display: " + "; ".join(missing)
            + ". Start it with linux/own_display.sh (linux/RUN_ON_OWN_DISPLAY.md), e.g. "
              "linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat")
_LAST_ACTIVE = [0]


def _active():
    """The window in front (0: none of X's, e.g. a Wayland app under XWayland)."""
    w = _active_x()
    if not NESTED or w:
        _LAST_ACTIVE[0] = w or _LAST_ACTIVE[0]
        return w
    if _LAST_ACTIVE[0]:
        try:
            _win(_LAST_ACTIVE[0]).set_input_focus(X.RevertToParent, X.CurrentTime)
            _d().sync()
            return _active_x() or _LAST_ACTIVE[0]
        except error.XError:   # (gone)
            _LAST_ACTIVE[0] = 0
    return 0


def _active_x():
    v = _prop(_root(), "_NET_ACTIVE_WINDOW")
    if v is not None:
        return int(v[0]) if len(v) else 0
    # No window manager: the window with the keyboard focus, as the root's child it is in.
    w = _d().get_input_focus().focus
    if not hasattr(w, "query_tree") or w.id == _root().id:   # (None, PointerRoot, or the root: the focus reverted)
        return 0
    try:
        while True:
            parent = w.query_tree().parent
            if parent.id == _root().id:
                return w.id
            w = parent
    except error.XError:
        return 0


def _minimised(hwnd):
    w = _win(hwnd)
    if _atom("_NET_WM_STATE_HIDDEN") in (_prop(w, "_NET_WM_STATE") or ()):
        return True
    try:
        return w.get_attributes().map_state != X.IsViewable
    except error.XError:
        return True


def game_is_in_front(hwnd, game_hwnd, title):
    fg = _active()
    if fg == hwnd:
        return not _minimised(hwnd), game_hwnd
    # While loading a map the game can briefly show another window of its own.
    if fg and _pid(fg) is not None and _pid(fg) == _pid(hwnd):
        new = find_window(title)
        if new and new != hwnd:
            game_hwnd = new
        return fg == game_hwnd, game_hwnd
    return False, game_hwnd


def is_foreground(hwnd):
    return _active() == hwnd


def foreground_title():
    fg = _active()
    return _title(_win(fg)) if fg else ""


def activate(hwnd):
    """A _NET_ACTIVE_WINDOW request with source 2 (a pager or taskbar: window managers honour it, where an
    application's own request can be refused as focus stealing); it also un-minimises. Failing that (no window
    manager), a raise and the keyboard focus. True once it's in front and not minimised."""
    w = _win(hwnd)
    _hold_for_owner()   # (never pulls a window over an app the owner just clicked)
    if NESTED:   # (no window manager there: a window can have the focus under another, which then takes the clicks)
        w.configure(stack_mode=X.Above, onerror=error.CatchError())
        _d().sync()
    for _ in range(5):
        if _active() == hwnd and not _minimised(hwnd):
            return True
        if NESTED:
            # (no window manager there: a _NET_ACTIVE_WINDOW request reached the desktop instead, and the display's whole
            # window kept popping up over the owner's, 2026-11-12 18:30; the raise and the X focus alone do it there)
            ce = error.CatchError()
            w.map(onerror=ce)
            w.configure(stack_mode=X.Above, onerror=ce)
            w.set_input_focus(X.RevertToParent, X.CurrentTime, onerror=ce)
            _d().sync()
            time.sleep(0.2)
            continue
        msg = event.ClientMessage(window=w, client_type=_atom("_NET_ACTIVE_WINDOW"), data=(32, [2, X.CurrentTime, 0, 0, 0]))
        try:
            w.get_geometry()   # (a request with a reply: a gone window raises here; the ones below don't)
            _root().send_event(msg, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            _d().sync()
        except error.XError:
            return False   # (gone)
        time.sleep(0.3)
        if _active() == hwnd and not _minimised(hwnd):
            return True
        ce = error.CatchError()   # (their errors come later, unasked: kept out of the crawler's log)
        w.map(onerror=ce)
        w.configure(stack_mode=X.Above, onerror=ce)
        w.set_input_focus(X.RevertToParent, X.CurrentTime, onerror=ce)
        _d().sync()
        time.sleep(0.2)
    return False


def _client_offset(w, h):
    """Where the game's 1366 x 768 client area starts inside its X window (see the module docstring)."""
    if CLIENT_OFFSET is not None:
        return int(CLIENT_OFFSET[0]), int(CLIENT_OFFSET[1])
    border, extra_h = (w - LOGICAL_W) // 2, h - LOGICAL_H
    if (w, h) != (LOGICAL_W, LOGICAL_H) and (w - LOGICAL_W) % 2 == 0 and 0 <= border <= 20 and border < extra_h <= 80:
        _warn_once("frame", f"the game's X window is {w}x{h}: taken as Wine's own Windows frame around a 1366x768 "
                            f"client area (border {border}, title bar {extra_h - 2 * border}); set "
                            "\"linux_client_offset\" in config.local.json if that's wrong")
        return border, extra_h - border
    return 0, 0


def _place(hwnd):
    """window_info's x, y, w, h alone, or None if it's gone: 2 requests where window_info makes ~7 and reads /proc
    (its title, owner, pid, minimised), which client_rect never uses. client_rect runs twice a screenshot (grab: before
    and after it, to see the window move): ~6% of the runner's CPU went to those other requests (2026-12-12, py-spy on
    linux-B's :7; owner: "make it less cpu draining but the exact same scraper outcome")."""
    w = _win(hwnd)
    try:
        g = w.get_geometry()
        at = _root().translate_coords(w, 0, 0)
    except error.XError:
        return None
    return {"x": at.x, "y": at.y, "w": g.width, "h": g.height}


def client_rect(hwnd):
    info = _place(hwnd)
    if info is None:
        raise RuntimeError(f"The game window ({hwnd}) is gone")
    ox, oy = _client_offset(info["w"], info["h"])
    if (ox, oy) == (0, 0):
        if (info["w"], info["h"]) != (LOGICAL_W, LOGICAL_H):
            _warn_once("size", f"the game's window is {info['w']}x{info['h']}, not 1366x768 (set the game to 1366x768 "
                               "windowed)")
        return info["x"], info["y"], info["w"], info["h"]
    return info["x"] + ox, info["y"] + oy, LOGICAL_W, LOGICAL_H


def title_bar_point(hwnd):
    """A point on the window's own title bar, outside the game: the window manager's (_NET_FRAME_EXTENTS: left,
    right, top, bottom), or Wine's own frame inside the X window."""
    info = window_info(hwnd)
    if info is None:
        raise RuntimeError(f"The game window ({hwnd}) is gone")
    ext = _prop(_win(hwnd), "_NET_FRAME_EXTENTS")
    if ext is not None and len(ext) == 4 and ext[2] > 0:
        return info["x"] + 300, info["y"] - int(ext[2]) // 2
    ox, oy = _client_offset(info["w"], info["h"])
    if oy > 0:
        return info["x"] + 300, info["y"] + oy // 2
    raise RuntimeError("The game window has no title bar to click")


# ---------- screenshots ----------

def capture(hwnd, rect):
    left, top, w, h = rect
    # (X takes no picture of a window's part off the screen: a window sticking out of it, e.g. Chrome's cascaded windows on
    # a display of the game's own (MM_NESTED), gets its on-screen part, black elsewhere)
    root = _root().get_geometry()   # (one request, not two)
    sw, sh = root.width, root.height
    l, t, r, b = max(left, 0), max(top, 0), min(left + w, sw), min(top + h, sh)
    if NESTED and (l, t, r, b) != (left, top, left + w, top + h) and r > l and b > t:
        out = np.zeros((h, w, 3), np.uint8)
        out[t - top:b - top, l - left:r - left] = capture(hwnd, (l, t, r - l, b - t))
        return out
    win = _win(hwnd)
    try:
        at = _root().translate_coords(win, 0, 0)
        # (MIT-SHM first: a few ms where python-xlib's GetImage took 43 ms for the whole game, game_io/xshm.py)
        if _d().display.info.image_byte_order == X.LSBFirst:
            fast = xshm.capture(hwnd, left - at.x, top - at.y, w, h)
            if fast is not None:
                return fast
        img = win.get_image(left - at.x, top - at.y, w, h, X.ZPixmap, 0xFFFFFFFF)
    except error.XError as e:   # (BadMatch: the area isn't all inside the window and on screen, or it's minimised)
        raise RuntimeError(f"Couldn't take a screenshot of the game window ({type(e).__name__}): it must be whole on "
                           "screen and not minimised") from e
    if img.depth not in (24, 32) or len(img.data) != w * h * 4 or _d().display.info.image_byte_order != X.LSBFirst:
        raise RuntimeError(f"Unexpected screenshot format: depth {img.depth}, {len(img.data)} bytes for {w}x{h} "
                           "(needs a 24-bit colour display)")
    return np.frombuffer(img.data, np.uint8).reshape(h, w, 4)[..., :3].copy()   # (B, G, R, x in memory)


# ---------- the owner's pause ----------

CLOSE_GRACE_S = 15   # after we close a window of ours (or start): another app taking the focus is the window manager's
_last_close = [time.monotonic()]   # our own last close (from the start: the click in Claude that started this run)
_spell = {"owner": None}   # this spell of an app with no X window in front: the owner's (True) or the WM's (False)
_held = set()              # (event kind, key or button) we have pressed and not yet let go


def let_go():
    """Every key and button we hold let go (and a key's auto-repeat back on), on an X connection of its own: called from
    a signal handler (task_runner's SIGTERM), the thread's own may be mid-request. A runner stopped mid-walk left its
    arrow held: Brahma walked into the map's edge until the key was let go by hand (2026-12-03; owner: "we should never
    have random held keys")."""
    if not _held:
        return
    d = display.Display()
    try:
        for kind, detail in list(_held):
            xtest.fake_input(d, X.KeyRelease if kind == X.KeyPress else X.ButtonRelease, detail)
            if kind == X.KeyPress:
                d.change_keyboard_control(key=detail, auto_repeat_mode=X.AutoRepeatModeOn)
        d.sync()
        _held.clear()
    finally:
        d.close()


def note_closing():
    """A window of ours is being closed, or its program ended: the window manager hands the focus to whatever is
    behind it, maybe the Claude app (see _owner_took_over)."""
    _last_close[0] = time.monotonic()


def _owner_took_over():
    """The owner has an app with no X window in front (owner, 2026-11-09: "when i click claude i want it to be up in
    front ... script ends immediately or paused"): under Wayland this PC's Claude app (also Settings, Files ...; the
    game, the launcher and Chrome are X windows). Decided once a spell, when it starts: within CLOSE_GRACE_S of our
    own close of a window (or of the start) it's the window manager's doing, not the owner's. Never on a display of the
    game's own (MM_NESTED): every window there is ours, the owner's apps are never in it, and our keys and clicks can't
    reach them; nothing in front there is only a display that was just restarted (reconnect forgets the window in
    front), which activate's raise and X focus fix. (mini-8 :5, 2026-12-04 16:45:55: new-to-fm's stuck restart sat
    "paused: another app (e.g. Claude) is in front" 48 s after the display came back, until its launcher was focused
    by hand; owner: "why does it take so long for a wayland to load each time ... speed it up".)"""
    if NESTED or not os.environ.get("WAYLAND_DISPLAY"):
        return False
    if _active() != 0:
        _spell["owner"] = None
        return False
    if _spell["owner"] is None:
        _spell["owner"] = time.monotonic() - _last_close[0] > CLOSE_GRACE_S
    return _spell["owner"]


def _hold_for_owner():
    """Before any press, move, click, wheel notch or bring-to-front: while the owner has taken over (see above), every
    key and button we hold let go, then wait right here, with no timeout, until a game-side window (the game, the
    launcher, Chrome) is in front again: nothing is pulled in front of the owner's app meanwhile."""
    if not _owner_took_over():
        return
    if _held:
        for kind, detail in list(_held):
            xtest.fake_input(_d(), X.KeyRelease if kind == X.KeyPress else X.ButtonRelease, detail)
        _held.clear()
        _d().sync()
    print("  paused: another app (e.g. Claude) is in front; carrying on once the game (or the launcher, or Chrome) is "
          "clicked again", flush=True)
    t = time.monotonic()
    while _active() == 0:
        time.sleep(0.5)
    print(f"  carrying on (paused {time.monotonic() - t:.0f} s)", flush=True)


# ---------- mouse ----------

# A buyer's seconds with input, one line each, in logs/inputs-YYYYMMDD.txt (UTC days): buyer_report.py's active time
# (owner, 2026-12-02: "any time there is real keyboard or mouse activity ... that includes the buy order itself and any
# post inputs like set up shop"). Buyer and seller accounts only (config "trade_account").
INPUTS = [0, bool(_CFG.get("trade_account")) and not _CFG.get("scrape_only")]


def _note_input():
    s = int(time.time())
    if s == INPUTS[0]:
        return
    INPUTS[0] = s
    try:
        with open(os.path.join(ROOT, "logs", time.strftime("inputs-%Y%m%d.txt", time.gmtime(s))), "a") as f:
            f.write(f"{s}\n")
    except OSError:
        pass


def _fake(kind, detail=0, x=0, y=0):
    if kind in (X.KeyPress, X.ButtonPress, X.MotionNotify):
        _hold_for_owner()
    xtest.fake_input(_d(), kind, detail, x=x, y=y)
    _d().sync()
    if INPUTS[1]:
        _note_input()
    if kind in (X.KeyPress, X.ButtonPress):
        _held.add((kind, detail))
    elif kind in (X.KeyRelease, X.ButtonRelease):
        _held.discard((X.KeyPress if kind == X.KeyRelease else X.ButtonPress, detail))


def cursor_pos():
    p = _root().query_pointer()
    return p.root_x, p.root_y


def set_cursor_pos(x, y):
    # (a button held while the cursor moves drags what it's on: 2026-11-30 21:45 on :8, a real mouse's held button was let
    #  go only at the click, after the glide to CLOSE STORE had dragged our store's window up-left: the click missed it)
    _let_go_stuck()
    _fake(X.MotionNotify, x=int(x), y=int(y))


STUCK_WAIT_S = 600   # how long a click waits for a stuck button to be let go before giving up


def _stuck_button():
    """A mouse button held down on this display that our own clicks didn't press: on the game's own display (MM_NESTED)
    a real click or drag into its window whose release never arrived (2026-11-14 17:14: from then on every click was
    ignored, shops stopped opening and the launcher's "Continue with Google" did nothing, and the client was restarted
    over and over). A real mouse's button: our fake release can't let it go, only a click into the window does. A fake
    press of ours whose release never came (a run stopped mid-click) is let go by our release: mouse_down tries it."""
    try:
        mask = _root().query_pointer().mask
    except error.XError:
        return None
    for n, bit in ((1, X.Button1Mask), (2, X.Button2Mask), (3, X.Button3Mask)):
        if mask & bit and (X.ButtonPress, n) not in _held:
            return n
    return None


def _release_real_buttons():
    """A real mouse's button held on this display (its release went elsewhere): the X server lets go of every button a
    device holds when the device is turned off (dix DisableDevice -> ReleaseButtonsAndKeys, in Xwayland 23.2), so each of
    the display's own pointers, not XTEST (ours), is turned off and on again (owner, 2026-11-25: "the mouse hold thing
    should be checked automatically and not just wait until i click it to release")."""
    try:
        out = subprocess.run(["xinput", "list", "--short"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return
    for line in out.splitlines():
        m = re.search(r"id=(\d+)\s+\[slave\s+pointer", line)
        if m and "XTEST" not in line:
            try:
                subprocess.run(["xinput", "disable", m.group(1)], capture_output=True, timeout=5)
            finally:
                subprocess.run(["xinput", "enable", m.group(1)], capture_output=True, timeout=5)


def mouse_down():
    _let_go_stuck()
    _fake(X.ButtonPress, 1)


def _let_go_stuck():
    """A button held on this display that our own presses didn't make let go (or waited on), before a press or a move:
    a leftover fake press by our release, a real mouse's by turning its pointer off and on."""
    stuck = _stuck_button()
    if stuck:
        # (a fake press left by a process stopped mid-click: 2026-11-15 23:04, the scraper stopped with SIGTERM, then the
        # game's quit box ignored OK for 2 min; XTest's release let it go at once. A real mouse's stays held: below)
        _fake(X.ButtonRelease, stuck)
        stuck = _stuck_button()
    if stuck:
        _release_real_buttons()
        stuck = _stuck_button()
        if not stuck:
            print("  a real mouse's button was held down on the game's display: let go (its pointer off and on)", flush=True)
    if stuck:
        print(f"  mouse button {stuck} is held down on the game's display {os.environ.get('DISPLAY', '')} (a click into its "
              f"window that never let go): every click is ignored until it is released. Click once inside that window "
              f"to let it go; waiting up to {STUCK_WAIT_S // 60} min", flush=True)
        end = time.time() + STUCK_WAIT_S
        while _stuck_button() and time.time() < end:
            time.sleep(1)
        if _stuck_button():
            raise RuntimeError(f"mouse button {stuck} stayed held down on the game's display for {STUCK_WAIT_S // 60} min: "
                               "click once inside its window, then start the scraper again")
        print("  the mouse button was let go: carrying on", flush=True)


def mouse_up():
    _fake(X.ButtonRelease, 1)


WHEEL_MIN_GAP_S = 1.2   # between two notches, as on the Mac (game_io/mac.py wheel_down: the game under Wine ignored a
_last_wheel = [0.0]     # notch 0.2-0.9 s after the last). shortcut: copied from the Mac, not measured on Linux; lower
                        # it if page turns here never need a retry with less


WHEEL_BURST_GAP_S = (0.05, 0.072, 0.115)   # between the notches of one call, at least, typically, at most: the game takes
#   them all (2026-11-24, test order 80: 3 notches 0.23 s in all turned 3 pages; one a call was 1.2 s a page). An even
#   0.05-0.09 until 2026-12-17 (owner: "more variance between each notch just slightly"; OWNER_DECISIONS 286); the most kept
#   well under the 0.2 s from which a notch was ignored


def wheel_gap():
    """One wait between two notches of a burst: mostly near WHEEL_BURST_GAP_S's middle, now and then longer."""
    least, typical, most = WHEEL_BURST_GAP_S
    while True:
        gap = least + (typical - least) * random.lognormvariate(0, 0.6)
        if gap <= most:
            return gap


def _wheel(button, notches=1):
    wait = _last_wheel[0] + WHEEL_MIN_GAP_S - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    for n in range(notches):
        if n:
            time.sleep(wheel_gap())
        _fake(X.ButtonPress, button)
        _fake(X.ButtonRelease, button)
    _last_wheel[0] = time.monotonic()


def wheel_down(notches=1):
    _wheel(5, notches)


def wheel_up(notches=1):
    _wheel(4, notches)


def double_click_seconds():
    return WINE_DOUBLE_CLICK_S


# ---------- keyboard ----------

# Platform-neutral key names -> X keysyms (letters and digits: their own keysym).
KEYS = {"left": XK.XK_Left, "right": XK.XK_Right, "up": XK.XK_Up, "down": XK.XK_Down, "shift": XK.XK_Shift_L,
        "esc": XK.XK_Escape, "enter": XK.XK_Return, "alt": XK.XK_Alt_L, "ctrl": XK.XK_Control_L, "space": XK.XK_space,
        "tab": XK.XK_Tab, "f8": XK.XK_F8, "f10": XK.XK_F10, "backspace": XK.XK_BackSpace,
        "backslash": XK.XK_backslash}   # (Key Bindings: tools/setup_character.py)


def _keycode(key):
    if isinstance(key, int):
        raise ValueError(f"key {key}: on Linux keys are given by name (e.g. 'left', 'esc', 'm'), not Windows VK codes")
    k = key.lower()
    sym = KEYS.get(k) or (XK.string_to_keysym(k) if len(k) == 1 and k.isalnum() else 0)
    code = _d().keysym_to_keycode(sym) if sym else 0
    if not code:
        raise ValueError(f"unknown key {key!r}" if not sym else f"no key for {key!r} on this keyboard layout")
    return code


NO_REPEAT_TOUCH = ("shift", "alt", "ctrl")   # (modifiers don't auto-repeat in X's keymaps: left as they are)


def key_down(key):
    """Held keys don't repeat, as on Windows and the Mac: X auto-repeats a key held through XTest (a Left held 1.5 s
    gave the program 22 WM_KEYDOWN, Xvfb 2026-11-08), so that key's auto-repeat is off until key_up turns it on
    again (the runner's start lets go of every movement key: a run ended mid-walk doesn't leave it off)."""
    code = _keycode(key)
    if key not in NO_REPEAT_TOUCH:
        _d().change_keyboard_control(key=code, auto_repeat_mode=X.AutoRepeatModeOff)
    _fake(X.KeyPress, code)


def key_up(key):
    code = _keycode(key)
    _fake(X.KeyRelease, code)
    if key not in NO_REPEAT_TOUCH:
        _d().change_keyboard_control(key=code, auto_repeat_mode=X.AutoRepeatModeOn)
        _d().sync()


# ---------- the rest ----------

def _mutter_idle_ms():
    try:
        out = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor", "--object-path",
                              "/org/gnome/Mutter/IdleMonitor/Core", "--method",
                              "org.gnome.Mutter.IdleMonitor.GetIdletime"], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"uint64 (\d+)", out.stdout)   # "(uint64 51454,)"
    return int(m.group(1)) if out.returncode == 0 and m else None


def seconds_since_input():
    """How long since the last keyboard or mouse input on this PC (anyone's); 0 if it can't be told (see the module
    docstring)."""
    if _d().has_extension("MIT-SCREEN-SAVER"):
        return _root().screensaver_query_info().idle / 1000
    ms = _mutter_idle_ms()
    if ms is not None:
        return ms / 1000
    _warn_once("idle", "can't tell how long the keyboard and mouse have been idle (no MIT-SCREEN-SAVER extension, no "
                       "GNOME idle monitor): after a pause the game isn't brought back on its own; bring it to the "
                       "front yourself")
    return 0.0


def set_dpi_aware():
    pass   # X11: coordinates and screenshots are pixels already


def input_permission_warning():
    """A warning if input can't reach the game (no X display, or no XTEST), else None."""
    if not os.environ.get("DISPLAY"):
        return "Warning: no X display (DISPLAY isn't set): run this from the desktop session the game is on."
    try:
        if not _d().has_extension("XTEST"):
            return "Warning: the X server has no XTEST extension: mouse and key input can't be sent to the game."
    except RuntimeError as e:
        return f"Warning: {e}"
    return None


def prepare_process():
    warning = input_permission_warning()
    if warning:
        print(warning)
    elif os.environ.get("WAYLAND_DISPLAY"):
        print("Note: a Wayland session: the game (Wine, under XWayland) gets its input through XTest, which the desktop "
              "may ask once to allow (\"remote control\"); typing in a Wayland app may not count as input for the pause "
              "rule's idle time outside GNOME. An Xorg session is the plainer setup.")

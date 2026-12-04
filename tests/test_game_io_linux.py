"""game_io/linux.py's own logic, offline (Linux only): where the 1366 x 768 client area sits in the game's X window,
and, with an X display, every key name having a key on this keyboard. Sends nothing. The backend against a real Wine
window (input included) was checked in Xvfb; see LINUX_PORT.md "What is checked". Prints each case and ends with
"FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not sys.platform.startswith("linux"):
    raise SystemExit("Linux only")
import game_io as gio  # noqa: E402

L = gio.linux
saved = L.CLIENT_OFFSET
L.CLIENT_OFFSET = None   # (the measurement, not this PC's config)
checks = [
    ("the window manager draws the title bar: the X window is the client area", L._client_offset(1366, 768), (0, 0)),
    ("Wine draws the Windows frame (3 px border, 26 px title bar)", L._client_offset(1372, 800), (3, 29)),
    ("a thicker frame (8 px border, 23 px title bar)", L._client_offset(1382, 807), (8, 31)),
    ("another size isn't taken as a frame", L._client_offset(1280, 720), (0, 0)),
    ("an odd width isn't a frame", L._client_offset(1371, 800), (0, 0)),
    ("Linux takes the Mac's ways (Wine)", (gio.PLATFORM, gio.WINE), ("linux", True)),
    ("look: the config's, or the Mac's", gio.LOOK in ("mac", "win"), True),
]
# The owner's pause (2026-11-09): an app with no X window in front (the Claude app) pauses all input and every
# bring-to-front, decided once a spell; within CLOSE_GRACE_S of our own close of a window (or the start) it's the window
# manager handing it the focus, not the owner.
import time  # noqa: E402
saved_env, saved_active = os.environ.get("WAYLAND_DISPLAY"), L._active
os.environ["WAYLAND_DISPLAY"] = "wayland-0"
front = {"id": 0x2600003}
L._active = lambda: front["id"]
L._last_close[0] = time.monotonic() - 60
checks.append(("the game in front: no pause", L._owner_took_over(), False))
front["id"] = 0
checks.append(("Claude clicked while the game runs (even mid-walk): paused", L._owner_took_over(), True))
front["id"] = 0x2600003
L._owner_took_over()
L.note_closing()   # (we close the launcher; the window manager hands the focus to Claude)
front["id"] = 0
checks.append(("Claude in front right after our own close: no pause (the window manager's doing)", L._owner_took_over(),
               False))
L._last_close[0] = time.monotonic() - 60
checks.append(("...decided once for that spell (still no pause later in it)", L._owner_took_over(), False))
front["id"] = 0x2600003
L._owner_took_over()
front["id"] = 0
checks.append(("a new spell (the game was in front, then Claude clicked): paused", L._owner_took_over(), True))
fronts, slept = iter([0, 0, 0x2600003]), []
L._spell["owner"] = None
L._active = lambda: next(fronts, 0x2600003)
saved_sleep, time.sleep = time.sleep, (lambda s: slept.append(s))
L._hold_for_owner()
time.sleep = saved_sleep
checks.append(("paused until a game-side window is in front again (one look still Claude, then the game)", len(slept), 1))
saved_nested, L.NESTED = L.NESTED, True   # (a display of the game's own, just restarted: nothing in front there)
L._spell["owner"], L._active = None, (lambda: 0)
checks.append(("a display of the game's own with nothing in front (just restarted): no pause", L._owner_took_over(),
               False))
L.NESTED = saved_nested
L._active = saved_active
if saved_env is None:
    os.environ.pop("WAYLAND_DISPLAY")
else:
    os.environ["WAYLAND_DISPLAY"] = saved_env
L.CLIENT_OFFSET = [5, 30]
checks.append(("linux_client_offset in config.local.json wins", L._client_offset(1372, 800), (5, 30)))
L.CLIENT_OFFSET = saved
if os.environ.get("DISPLAY"):
    names = list(gio.KEY_NAMES) + list("abcdefghijklmnopqrstuvwxyz0123456789")
    codes = {k: L._keycode(k) for k in names}
    checks.append(("every key name has its own key (keycode)", len(set(codes.values())), len(names)))
    try:
        L._keycode(37)
        refused = False
    except ValueError:
        refused = True
    checks.append(("a Windows VK code is refused", refused, True))
else:
    print("(no DISPLAY: key names not checked)")

fails = 0
for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what}" + ("" if ok else f" | got {got} want {want}"))
print(f"FAILURES: {fails}")

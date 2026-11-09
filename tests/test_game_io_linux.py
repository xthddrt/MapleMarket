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

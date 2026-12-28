"""Read-only probe of the game on this Linux PC (sends no input, doesn't bring the game to the front): the Linux
counterpart of tools/mac_probe.py.

    .venv/bin/python tools/linux_probe.py            # with the game open (1366x768 windowed, under Wine)

Reports: the X session (Xorg or XWayland), where idle time comes from, the input warning and the look in use
("look" in config.local.json: "mac" = the Mac's Wine-drawn pictures and font shapes, "win" = Windows'); the game's
candidate windows and the one game_io picks, its client area; a screenshot (saved in OUT) and how long it takes; every
template's best score on it (a Mac picture with no Windows one left out), with the Windows and the Mac picture side by
side where both exist (the higher one is how this PC's Wine draws it); the minimap, map name, shop signs and boxes as
the scraper reads them; and, if a shop window is open, whether every name and price reads exactly with this look (run
again with MM_READ_AS=win or =mac to compare).
"""
import glob
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(tempfile.gettempdir(), "linux_probe")

import cv2  # noqa: E402

import game_io as gio  # noqa: E402

if gio.PLATFORM != "linux":
    raise SystemExit("this probe is for Linux (tools/mac_probe.py on the Mac)")


def section(title):
    print(f"\n== {title}")


def score(frame, path):
    tpl = cv2.imread(path)
    if tpl is None or tpl.shape[0] > frame.shape[0] or tpl.shape[1] > frame.shape[1]:
        return float("nan")
    return float(cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED).max())


def main():
    os.makedirs(OUT, exist_ok=True)
    section("session")
    print(f"  DISPLAY {os.environ.get('DISPLAY')!r}, session {os.environ.get('XDG_SESSION_TYPE') or '?'}"
          f"{' (XWayland)' if os.environ.get('WAYLAND_DISPLAY') else ''}; XTEST: {gio.linux._d().has_extension('XTEST')}")
    print(f"  idle {gio.seconds_since_input():.1f} s (from "
          f"{'MIT-SCREEN-SAVER' if gio.linux._d().has_extension('MIT-SCREEN-SAVER') else 'GNOME idle monitor, or unknown'})")
    print(f"  input: {gio.input_permission_warning() or 'ok'}")
    print(f"  look: {gio.LOOK!r} (config.local.json \"look\"); reading as {os.environ.get('MM_READ_AS') or gio.LOOK!r}")

    section("windows (with 'maple' or 'nexon' in the title or owner)")
    for w in gio.list_windows(onscreen_only=False):
        if "maple" in (w["title"] + w["owner"]).lower() or "nexon" in (w["title"] + w["owner"]).lower():
            print(f"  id {w['id']:#x}  owner {w['owner']!r:24} title {w['title']!r:26} {w['w']}x{w['h']} at "
                  f"({w['x']},{w['y']}) pid {w['pid']}{'' if w['onscreen'] else '  (not on screen)'}")
    hwnd = gio.find_window("MapleStory")
    if not hwnd:
        raise SystemExit("  no game window found: is the game open (and Wine's virtual desktop off)?")
    info, rect = gio.window_info(hwnd), gio.client_rect(hwnd)
    print(f"  picked {hwnd:#x}: X window {info['w']}x{info['h']} at ({info['x']},{info['y']}); client area "
          f"{rect[2]}x{rect[3]} at ({rect[0]},{rect[1]})"
          + ("" if rect[2:] == (1366, 768) else "   <-- NOT 1366x768: set the game to 1366x768 windowed"))
    try:
        tb = gio.title_bar_point(hwnd)
    except RuntimeError as e:
        tb = str(e)
    print(f"  in front now: {gio.is_foreground(hwnd)} (front: {gio.foreground_title()!r}); title bar point {tb}")

    section("screenshot")
    times = []
    for _ in range(5):
        t = time.perf_counter()
        frame = gio.capture(hwnd, rect)
        times.append(1000 * (time.perf_counter() - t))
    path = os.path.join(OUT, "client.png")
    cv2.imwrite(path, frame)
    print(f"  {frame.shape[1]}x{frame.shape[0]}, {min(times):.1f}-{max(times):.1f} ms; brightest {frame.max()}"
          f"{' (BLACK: nothing captured)' if frame.max() < 16 else ''}; saved {path}")

    section("templates (best TM_CCOEFF_NORMED; ~1.0 = there, exactly); Windows vs Mac picture where both exist")
    for p in sorted(glob.glob(os.path.join(ROOT, "templates", "*.png"))):
        if p.endswith("_mac.png"):
            continue
        mac = p.replace(".png", "_mac.png")
        s = score(frame, p)
        if os.path.exists(mac):
            m = score(frame, mac)
            best = "  <- on screen: " + ("Mac" if m > s else "Windows") + " look" if max(s, m) >= 0.9 else ""
            print(f"  {os.path.basename(p):34} win {s:6.3f}  mac {m:6.3f}{best}")
        else:
            print(f"  {os.path.basename(p):34} {s:6.3f}" + ("   <- on screen" if s >= 0.9 else ""))

    section("as the scraper reads it")
    import channel
    import room_crawler as rc
    import room_mover as rm
    import shop_reader as sr
    print(f"  minimap: {rm.minimap_state(frame)!r}  map name: {rm.read_map_name(frame)!r}  shop signs: "
          f"{len(rc.find_shops(frame))}  game menu: {bool(channel.menu_open(frame))}  channel window: "
          f"{channel.find_window(frame) is not None}  message box: {rc.popup_ok_button(frame) is not None}")
    if sr.find_anchor(frame) is None:
        print("  no shop window open: open one by hand (double-click a sign) and run this again to check that names, "
              "prices and the seller read exactly")
        return
    title, seller, room, items = sr.scan_image(path)[:4]
    exact = {c: sum(bool(it[c]) for it in items) for c in ("name_checked", "price_checked")}
    print(f"  shop {title!r} by {seller!r}: {len(items)} items, read exactly: {exact} (reading as {sr.READ_AS!r})")
    for it in items:
        print(f"      {it['item_name']!r:36} {it['price']!r:>12}  qty {it['quantity']}"
              f"{'' if it['name_checked'] else '  (name not exact)'}{'' if it['price_checked'] else '  (price not exact)'}")


if __name__ == "__main__":
    main()

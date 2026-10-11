"""Read-only probe of the game on this Mac (sends no input, doesn't bring the game to the front).

    .venv/bin/python tools/mac_probe.py            # with the game open (1366x768 windowed)

Reports: permissions (Screen Recording, Accessibility, Input Monitoring); the candidate windows and the one
game_io picks; its bounds, title bar and the display's Retina scale; screenshots taken three ways (the game
window at best resolution, every 2nd pixel = what the scraper uses; the same at nominal 1x; mss of the screen),
how they differ, and whether the exact matching still works on them: every template's best score, the minimap,
the map name, the shop signs, and a shop window read exactly if one is open. Saves the PNGs in OUT.
"""
import glob
import os
import tempfile
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(tempfile.gettempdir(), "mac_probe")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import Quartz as Q  # noqa: E402

import game_io as gio  # noqa: E402

if gio.PLATFORM != "mac":
    raise SystemExit("this probe is for macOS")


def section(title):
    print(f"\n== {title}")


def diff_share(a, b):
    if a.shape != b.shape:
        return f"different sizes {a.shape} vs {b.shape}"
    d = np.abs(a.astype(np.int16) - b).max(axis=2)
    return f"{100 * (d > 0).mean():.2f}% of pixels differ (max {int(d.max())})"


def main():
    os.makedirs(OUT, exist_ok=True)
    section("permissions")
    p = gio.permissions()
    for k, v in p.items():
        print(f"  {k:18} {'yes' if v else 'NO'}")
    w = gio.input_permission_warning()
    if w:
        print("  " + w)
    if not p["listen_events"]:
        print("  (Input Monitoring: needed only for the F8/F10 hotkeys)")

    section("windows (layer 0, or a name with 'maple')")
    for win in gio.list_windows(onscreen_only=False):
        if win["layer"] == 0 and win["w"] >= 50 or "maple" in (win["owner"] + win["title"]).lower():
            print(f"  id {win['id']:>6}  owner {win['owner']!r:32} title {win['title']!r:24} "
                  f"{win['w']:.0f}x{win['h']:.0f} at ({win['x']:.0f},{win['y']:.0f}) layer {win['layer']} "
                  f"{'on screen' if win['onscreen'] else 'off screen'}")
    print(f"  matching on owner in {gio.mac.WINDOW_OWNERS} (never {gio.mac.EXCLUDE_OWNERS}), "
          f"title {gio.mac.WINDOW_TITLE or 'MapleStory'!r}")
    hwnd = gio.find_window("MapleStory")
    if not hwnd:
        raise SystemExit("  no game window found: is the game open? (set mac_window_owners / mac_window_title "
                         "in config.local.json if its names differ from the above)")
    info = gio.window_info(hwnd)
    rect = gio.client_rect(hwnd)
    print(f"  picked id {hwnd}: {info['owner']!r} / {info['title']!r}, window {info['w']:.0f}x{info['h']:.0f} points "
          f"at ({info['x']:.0f},{info['y']:.0f})")
    print(f"  client area {rect[2]}x{rect[3]} at ({rect[0]},{rect[1]}): title bar {rect[1] - round(info['y'])} points"
          + ("" if rect[2:] == (1366, 768) else "   <-- NOT 1366x768: set the game to 1366x768 windowed"))
    from AppKit import NSScreen
    for i, s in enumerate(NSScreen.screens()):
        f = s.frame()
        print(f"  display {i}: {f.size.width:.0f}x{f.size.height:.0f} points, scale {s.backingScaleFactor():.1f}")
    print(f"  in front now: {gio.is_foreground(hwnd)} (front: {gio.foreground_title()!r}); "
          f"idle {gio.seconds_since_input():.0f}s")

    section("screenshots")
    raw = Q.CGWindowListCreateImage(Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, hwnd,
                                    Q.kCGWindowImageBoundsIgnoreFraming | Q.kCGWindowImageBestResolution)
    raw = gio.mac._cgimage_to_bgr(raw)
    cv2.imwrite(os.path.join(OUT, "window_best_raw.png"), raw)
    scale = raw.shape[1] / info["w"]
    print(f"  window at best resolution: {raw.shape[1]}x{raw.shape[0]} (scale {scale:.2f})")
    if scale >= 2 and abs(scale - round(scale)) < 1e-6:
        s = int(round(scale))
        h2, w2 = raw.shape[0] // s * s, raw.shape[1] // s * s
        blocks = raw[:h2, :w2].reshape(h2 // s, s, w2 // s, s, 3)
        uniform = (blocks == blocks[:, :1, :, :1]).all(axis=(1, 3, 4)).mean()
        print(f"  {100 * uniform:.2f}% of the {s}x{s} blocks are one colour (the game drawn at 1x, scaled up "
              "nearest-neighbour: every n-th pixel is exact)")
    t = time.time()
    frames = {"window": gio.capture_window(hwnd, rect)}
    print(f"  whole-window capture (the scraper uses the faster client-area capture, same pixels): {frames['window'].shape[1]}x{frames['window'].shape[0]} "
          f"in {1000 * (time.time() - t):.0f} ms")
    frames["nominal"] = gio.capture_window(hwnd, rect, nominal=True)
    frames["mss"] = gio.capture_mss(hwnd, rect)
    for k, f in frames.items():
        cv2.imwrite(os.path.join(OUT, f"client_{k}.png"), f)
    print(f"  nominal vs window: {diff_share(frames['nominal'], frames['window'])} (also anything that moved between the shots)")
    print(f"  mss vs window: {diff_share(frames['mss'], frames['window'])}"
          + ("" if gio.is_foreground(hwnd) else " (the game isn't in front: mss shows whatever covers it)"))
    print(f"  saved in {OUT}")

    section("exact matching on the window capture (and nominal / mss for comparison)")
    import channel
    import room_crawler as rc
    import room_mover as rm
    import shop_reader as sr
    names = sorted(glob.glob(os.path.join(ROOT, "templates", "*.png")))
    print(f"  {'template':34} {'window':>7} {'nominal':>8} {'mss':>6}   (best TM_CCOEFF_NORMED; ~1.0 = there, exactly)")
    for path in names:
        tpl = cv2.imread(path)
        row = []
        for k in ("window", "nominal", "mss"):
            f = frames[k]
            if tpl is None or tpl.shape[0] > f.shape[0] or tpl.shape[1] > f.shape[1]:
                row.append(float("nan"))
                continue
            row.append(float(cv2.matchTemplate(f, tpl, cv2.TM_CCOEFF_NORMED).max()))
        print(f"  {os.path.basename(path):34} {row[0]:7.3f} {row[1]:8.3f} {row[2]:6.3f}" + ("   <- on screen" if row[0] >= 0.9 else ""))
    for k, f in frames.items():
        print(f"  [{k}] minimap: {rm.minimap_state(f)!r}  map name: {rm.read_map_name(f)!r}  shop signs: "
              f"{len(rc.find_shops(f))}  game menu: {bool(channel.menu_open(f))}  channel window: "
              f"{channel.find_window(f) is not None}  message box: {rc.popup_ok_button(f) is not None}")
    anchor = sr.find_anchor(frames["window"])
    if anchor is None:
        print("  no shop window open: open one by hand (double-click a sign) and run this again to check that "
              "names, prices and the seller read exactly")
    else:
        for k in ("window", "nominal", "mss"):
            title, seller, room, items = sr.scan_image(os.path.join(OUT, f"client_{k}.png"))[:4]
            exact = {c: sum(bool(it[c]) for it in items) for c in ("name_checked", "price_checked")}
            print(f"  [{k}] shop {title!r} by {seller!r}: {len(items)} items, read exactly: {exact}")
            for it in items:
                print(f"      {it['item_name']!r:36} {it['price']!r:>12}  qty {it['quantity']}"
                      f"{'' if it['name_checked'] else '  (name not exact)'}{'' if it['price_checked'] else '  (price not exact)'}")


if __name__ == "__main__":
    main()

"""room_mover.set_minimap with the minimap pinned open (PINNED): no M while the game is still fading in after a channel
change or a portal (each M cycled it full -> collapsed -> compact -> full: 3 presses after every channel change on the
buyer, 2026-11-29 06:21); M only once the fade is over and the panel still isn't seen, or seen in another state. And
once the panel has been seen in the bottom right in its full state (MINIMAP_PLACED), no M ever (owner, 2026-12-27:
"functionally all scrapers after making sure minimap is in the bottom right shouldn't toggle the minimap ever"), until a
new game client. Offline: the frames, the panel's state and the keys are faked; the header check (full or compact) on
three panels cut from mini-5 :11's screen (tests/fixtures/minimap: room 1, room 17, room 7 mid-fade), the brown rooms'
sun emblem among them.

    python tests/test_minimap_pinned.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
now = [0.0]
placed_after = [None]   # MINIMAP_PLACED as the last run left it


def run(frames, placed=False):
    """frames: (state, dark) per look, the last one kept; each look 0.05 s later. M moves a seen state on in the cycle;
    from an unseen one (the collapsed bar isn't recognised at the bottom right) to compact."""
    state = {"i": -1, "m": 0, "after": None}
    cycle = {"compact": "full", "full": None, "collapsed": "compact", None: "compact"}

    def look():
        if state["after"] is not None:
            return state["after"]
        return frames[min(state["i"], len(frames) - 1)]

    def grab(hwnd):
        state["i"] += 1
        now[0] += 0.05
        return look()

    def press(k):
        if k == "m":
            state["m"] += 1
            state["after"] = (cycle[look()[0]], False)

    keep = (sr.grab, sr.press_key, rm.minimap_state, rm._went_dark, rm.keep_minimap_bottom_right, rm.time.time,
            rm.time.sleep, rm.PINNED, rm._set_minimap_careful, rm._panel_in_corner, rm.MINIMAP_PLACED)
    rm.MINIMAP_PLACED = placed
    sr.grab, sr.press_key = grab, press
    rm.minimap_state = lambda f, ocr=True: f[0]
    rm._went_dark = lambda f: f[1]
    rm.keep_minimap_bottom_right = lambda h, log=print, frame=None: True
    rm._panel_in_corner = lambda f: True   # (the panel where keep_minimap_bottom_right leaves it)
    rm.time.time = lambda: now[0]
    rm.time.sleep = lambda s: now.__setitem__(0, now[0] + s)
    rm.PINNED = True
    rm._set_minimap_careful = lambda h, want: False
    try:
        return rm.set_minimap(None, "compact"), state["m"]
    finally:
        placed_after[0] = rm.MINIMAP_PLACED
        (sr.grab, sr.press_key, rm.minimap_state, rm._went_dark, rm.keep_minimap_bottom_right, rm.time.time,
         rm.time.sleep, rm.PINNED, rm._set_minimap_careful, rm._panel_in_corner, rm.MINIMAP_PLACED) = keep


fade = [(None, True)] * 20 + [(None, False)] * 6 + [("full", False)]   # (the watcher's 06:21:30-31 on :8, ~1 s dark)
checks.append(("a channel change's fade, then the panel: no M at all", run(fade), (True, 0)))
checks.append(("full already: no M", run([("full", False)]), (True, 0)))
checks.append(("seen compact (another state): M once to full", run([("compact", False)]), (True, 1)))
checks.append(("the fade over and nothing seen for 1 s (collapsed at the bottom right): M twice, compact, then full",
               run([(None, True)] * 5 + [(None, False)]), (True, 2)))
checks.append(("one look reading compact in a room's fade-in (06:41 on :8), then full: no M",
               run([(None, True)] * 5 + [("compact", True)] + [(None, True)] * 3 + [("full", False)]), (True, 0)))
checks.append(("one compact look as the fade ends, then full: no M", run([(None, True)] * 3 + [("compact", False)]
                                                                         + [("full", False)]), (True, 0)))
checks.append(("a loading screen that never ends: the wait gives up after 5 s, then the M way as before",
               run([(None, True)])[1] > 0, True))

# Once in place: no M, whatever is read (2026-12-27, the brown rooms: their full panel read "compact", M pressed)
run([("full", False)])
checks.append(("full in the bottom right: the panel counts as in place", placed_after[0], True))
checks.append(("in place, every look reading compact (a misread): no M, the panel open", run([("compact", False)],
                                                                                                placed=True), (True, 0)))
checks.append(("in place, a fade, then nothing seen for 1 s (covered): no M, not shown",
               run([(None, True)] * 5 + [(None, False)], placed=True), (False, 0)))
checks.append(("in place, a loading screen that never ends: no M", run([(None, True)], placed=True), (False, 0)))
checks.append(("in place, the collapsed bar seen: no M", run([("collapsed", False)], placed=True), (False, 0)))
rm.MINIMAP_PLACED = True
rm.minimap_new_game()
checks.append(("a new game client: not in place until seen again", rm.MINIMAP_PLACED, False))
checks.append(("... so a fresh game's compact panel gets M once to full", run([("compact", False)]), (True, 1)))

# The header check on the real panels (title bar at (5, 6) in each cut)
import cv2  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "minimap")
panel = {n: cv2.imread(os.path.join(FIX, n + ".png")) for n in ("room1_full", "room17_full", "room7_full_fading")}
for n, f in panel.items():
    checks.append((f"{n}: the full state (header seen)", rm._has_header(f, 5, 6), True))
icons = rm.MINIMAP_HEADER_ICONS
rm.MINIMAP_HEADER_ICONS = icons[:1]   # (the Entrance's emblem only, as before 2026-12-27)
checks.append(("room7_full_fading without the sun emblem: read compact (the M presses' cause)",
               rm._has_header(panel["room7_full_fading"], 5, 6), False))
rm.MINIMAP_HEADER_ICONS = icons
sun = rm.MINIMAP_HEADER_ICONS[1]
checks.append(("the sun emblem isn't the Entrance's (room 1's header doesn't match it)",
               bool(cv2.matchTemplate(cv2.cvtColor(panel["room1_full"][6:76, 5:65], cv2.COLOR_BGR2GRAY), sun,
                                      cv2.TM_CCOEFF_NORMED).max() < 0.5), True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

"""A new character's first login, set up exactly as the owner did on 2026-11-27 (owner: "first part is done. which is
getting the set up to exactly what it needs to be. record it and code it"; segment 2a of
new-acc-to-fm/LEVEL15_RECORDING.md; its screens: data/ref/setup):

  1. at character select, the character (its slot), then "Select a character";
  2. the first-login "Key bindings default" box: Classic Style (as it comes), CONFIRM;
  3. in the game: OK on the Maple Administrator's controls guide; the chat window minimised (-), the quick slots
     hidden (the arrow at the end of the icon row);
  4. MENU > GAME OPTION > Graphic: Graphic Quality "Very Low (Faster Performance)", CONFIRM (C 0x2e5: option 0x2b = 5);
  5. \\ (Key Bindings): Jump from Alt to Shift, Attack from Ctrl to C, the owner's four clicks; CONFIRM (C 0x199: Ctrl and
     Alt cleared, Shift = 5/0x35 jump, C = 5/0x34 attack).

Each click waits until the screen around its point looks like the owner's screen just before the owner's click there
(both cursors left out), or stops. The runner's person-paced clicks and keys (shop_reader).

    DISPLAY=:9 MM_NESTED=1 python new-to-fm/setup_character.py [--slot 1] [--from "Key Bindings"]
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
KIT = os.path.dirname(os.path.abspath(__file__))
SLOTS = {1: (474, 460), 2: (655, 460), 3: (833, 451)}   # the characters at character select
# (what, display point or a key, the owner's press of it, seconds to wait for its screen, optional)
STEPS = [
    ("the character", "slot", "13:50:37.98", 10, False),
    ("Select a character", (958, 257), "13:50:55.26", 10, False),
    ("CONFIRM Classic Style", (743, 520), "13:50:56.76", 10, True),   # (first login only)
    ("OK on the controls guide", (928, 541), "13:51:02.10", 25, True),
    ("chat window -", (831, 747), "13:51:03.92", 10, True),    # (toggles: only from the owner's state, see STRICT)
    ("quick slots hidden", (1076, 746), "13:51:04.95", 5, True),
    ("MENU", (981, 778), "13:51:05.98", 5, False),
    ("GAME OPTION", (972, 668), "13:51:07.06", 5, False),
    ("Graphic tab", (550, 198), "13:51:08.49", 5, False),
    ("Graphic Quality list", (663, 381), "13:51:09.65", 5, False),   # (the dropdown's middle: the recorded 365 is the line
    # above it, on UI Fade; the list never opened and Graphic Quality stayed Very High; owner, 2026-11-28: "you missed
    # the option to performance to low ... clicked the wrong area")
    ("Very Low", (665, 478), "13:51:11.94", 3, False),   # (the item's middle: 471 is its top edge, next to Low)
    ("CONFIRM options", (753, 647), "13:51:12.86", 5, False),
    ("Key Bindings", "backslash", "13:51:14.55", 5, False),
    # (Jump onto Shift: the owner's second try only; the first, Alt (333, 480) onto (276, 449), never took; owner,
    #  2026-11-28: "just remove the logic of the first try and just directly use the second one that gets it")
    ("Alt (Jump)", (315, 477), "13:51:18.53", 5, False),
    ("Shift", (235, 445), "13:51:19.54", 3, False),
    ("Ctrl (Attack)", (216, 471), "13:51:20.19", 3, False),
    ("C", (373, 440), "13:51:21.12", 3, False),
    ("CONFIRM key bindings", (696, 640), "13:51:22.38", 5, False),
]
CHECK_AT = {"the character": (958, 345), "Select a character": (958, 345)}   # (character select by its signs: the
            # characters differ by which is selected, and the top sign sways against moving sky: 0.62 live, below it 0.86)
STRICT = {"chat window -": 0.9, "quick slots hidden": 0.9}   # (toggles, the chat's the client's: a second
            # character found it minimised already, scored 0.76, and the click opened it again, 2026-11-27 13:59)
KEY_WINDOW = ["Alt (Jump)", "Shift", "Ctrl (Attack)", "C", "CONFIRM key bindings"]   # (in the Key
# Bindings window, which opens where it was last left on that client: found by its title bar, TEMPLATES/ui-keybindings.png,
# and every point shifted by where it stands against the owner's; 2026-11-27 19:38 it stood ~(+270, -90) off)
TEMPLATES = os.path.join(KIT, "data", "templates")
PATCH = (110, 70)   # half width, half height of the screen compared around a point
HAND = (-6, -6, 34, 40)   # the game's hand cursor around its point (left, top, right, bottom)
# Dialogs that can stand elsewhere than in the owner's recording: their button is looked for around the owner's point
# (MOVE_PX each way) by the owner's screen patch, and clicked where it is (linux-B :6, 2026-11-29 22:50: the controls guide
# stood 17 px higher, its check passed at 0.84 on the box's body, and the OK click at the owner's (928, 541) fell under
# the button; the guide stayed open and every click after it was lost behind it)
MAY_MOVE = {"CONFIRM Classic Style", "OK on the controls guide"}
MOVE_PX = 40
# Drops in the Key Bindings window: the owner's screen was taken with the cursor, and the action it carries, already over
# the key; the cursor goes there first, then the check (22:53 the same night: the cursor still on Alt with Jump on it,
# 0.59 at Shift, stopped)
DROPS = {"Shift", "C"}
SAME = 0.75
NEED = {"Very Low": 0.8}   # (the open list: 0.84 open (another item lit than the owner's), 0.75 closed; :12, :13 2026-11-28)


def ref_frames():
    """The owner's screen 0.35 s before each press (data/ref/setup: frames of captures/level15/seg2a-setup's screen.mkv,
    only the patches compared kept), and where the owner's cursor was then."""
    d = os.path.join(KIT, "data", "ref", "setup")
    cur = json.load(open(os.path.join(d, "cursors.json")))
    return {i: (cv2.imread(os.path.join(d, f"{i:02d}.png"), cv2.IMREAD_GRAYSCALE), tuple(cur[f"{i:02d}"]))
            for i in range(len(STEPS))}


def score(live, live_origin, live_cursor, ref, ref_cursor, point, shift=(0, 0)):
    """Correlation of the screen around a display point, live vs the owner's, both cursors blanked in both (shift: the
    live screen's window stands this far from the owner's)."""
    (x, y), (w, h) = point, PATCH
    ox, oy = live_origin[0] - shift[0], live_origin[1] - shift[1]
    live_cursor = (live_cursor[0] - shift[0], live_cursor[1] - shift[1])
    x0, y0 = max(x - w, ox), max(y - h, oy)   # (kept inside the game window)
    x1, y1 = min(x + w, ox + live.shape[1]), min(y + h, oy + live.shape[0])
    a = live[y0 - oy:y1 - oy, x0 - ox:x1 - ox].astype(float)
    b = ref[y0:y1, x0:x1].astype(float)
    if a.shape != b.shape or a.size == 0:
        return 0.0
    keep = np.ones(a.shape, bool)
    for cx, cy in (live_cursor, ref_cursor):
        l, t, r, btm = HAND
        keep[max(0, cy + t - y0):max(0, cy + btm - y0), max(0, cx + l - x0):max(0, cx + r - x0)] = False
    return float(np.corrcoef(a[keep], b[keep])[0, 1])


def found_at(live, live_origin, ref, point):
    """((dx, dy), score): where the owner's patch around point (display coordinates) stands in the live screen, within
    MOVE_PX each way; ((0, 0), -1) when it can't be looked for there."""
    (x, y), (w, h), ox, oy = point, PATCH, live_origin[0], live_origin[1]
    patch = ref[y - h:y + h, x - w:x + w]
    x0, y0 = max(x - w - MOVE_PX - ox, 0), max(y - h - MOVE_PX - oy, 0)
    area = live[y0:y + h + MOVE_PX - oy, x0:x + w + MOVE_PX - ox]
    if patch.size == 0 or area.shape[0] < patch.shape[0] or area.shape[1] < patch.shape[1] or patch.std() < 1:
        return (0, 0), -1.0
    _, v, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(area, patch, cv2.TM_CCOEFF_NORMED))
    return (bx + x0 + ox - (x - w), by + y0 + oy - (y - h)), float(v)


def point_of(step, slot):
    target = step[1]
    return SLOTS[slot] if target == "slot" else target if isinstance(target, tuple) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, default=1, choices=sorted(SLOTS))
    ap.add_argument("--from", dest="start", default="the character", help="the step to start at, by its name")
    a = ap.parse_args()
    first = [s[0] for s in STEPS].index(a.start)
    import shop_reader as sr
    sr.HUMAN = True
    hwnd = sr.find_game_window()
    refs = ref_frames()
    t_start, shift = time.time(), None
    for i, step in enumerate(STEPS):
        if i < first:
            continue
        what, target, _, wait_s, optional = step
        p = point_of(step, a.slot)
        g_ref, ref_cur = refs[i]
        end, best = time.time() + wait_s, -1.0
        if what in DROPS and p is not None and shift:   # (the owner's cursor was over the key already)
            sr.glide_to(p[0] + shift[0], p[1] + shift[1])
            time.sleep(0.3)
        while True:
            hwnd = sr.find_game_window()   # (the game's window changes between character select and the game)
            left, top, _, _ = sr.client_rect(hwnd)
            live = cv2.cvtColor(sr.grab(hwnd), cv2.COLOR_BGR2GRAY)
            if what in KEY_WINDOW and shift is None:
                bar = cv2.imread(os.path.join(TEMPLATES, "ui-keybindings.png"), cv2.IMREAD_GRAYSCALE)
                _, lv, _, lp = cv2.minMaxLoc(cv2.matchTemplate(live, bar, cv2.TM_CCOEFF_NORMED))
                _, rv, _, rp = cv2.minMaxLoc(cv2.matchTemplate(g_ref, bar, cv2.TM_CCOEFF_NORMED))
                if lv > 0.8 and rv > 0.8:
                    shift = (lp[0] + left - rp[0], lp[1] + top - rp[1])
                    print(f"  the Key Bindings window stands {shift} from the owner's", flush=True)
            sh = shift if (what in KEY_WINDOW and shift) else (0, 0)
            s = score(live, (left, top), sr.gio.cursor_pos(), g_ref, ref_cur, CHECK_AT.get(what, p or (700, 400)), sh)
            best = max(best, s)
            if what in STRICT:   # (an on/off toggle: click only if the screen is nearer the owner's before than after,
                # the next step's screen; the strict 0.9 left a client's quick slots showing at 0.79, 19:37)
                after = score(live, (left, top), sr.gio.cursor_pos(), refs[i + 1][0], refs[i + 1][1], p)
                s = SAME if s > after + 0.02 else 0.0
                print(f"  {what}: like before {best:.2f}, like after {after:.2f}", flush=True)
                break
            if s >= NEED.get(what, SAME):
                break
            if time.time() > end:
                if optional:
                    print(f"  {what}: not shown ({best:.2f}), skipped", flush=True)
                    break
                sys.exit(f"STOPPED at '{what}': the screen doesn't look like the owner's ({best:.2f}); nothing more pressed")
            time.sleep(0.25)
        if s < NEED.get(what, SAME):
            continue
        if p is None:
            sr.press_key(target)
        else:
            sh = shift if (what in KEY_WINDOW and shift) else (0, 0)
            if what in MAY_MOVE:
                moved, v = found_at(live, (left, top), g_ref, p)
                if moved != (0, 0) and v >= max(s, SAME) + 0.03:
                    print(f"  {what}: {moved} from the owner's spot ({v:.2f} there, {s:.2f} at the owner's)", flush=True)
                    sh = moved
            sr.click(hwnd, p[0] + sh[0] - left, p[1] + sh[1] - top)
        print(f"  {what} ({s:.2f})", flush=True)
    print(f"SET UP in {time.time() - t_start:.1f} s (check C 0x2e5 and C 0x199 in the packets)", flush=True)


if __name__ == "__main__":
    main()

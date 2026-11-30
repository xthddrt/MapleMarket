"""A new character's first login, set up exactly as the owner did on 2026-11-27 (owner: "first part is done. which is
getting the set up to exactly what it needs to be. record it and code it"; segment 2a of
new-acc-to-fm/LEVEL15_RECORDING.md, captures/level15/seg2a-setup-*):

  1. at character select, the character (its slot), then "Select a character";
  2. the first-login "Key bindings default" box: Classic Style (as it comes), CONFIRM;
  3. in the game: OK on the Maple Administrator's controls guide; the chat window minimised (-), the quick slots
     hidden (the arrow at the end of the icon row);
  4. MENU > GAME OPTION > Graphic: Graphic Quality "Very Low (Faster Performance)", CONFIRM (C 0x2e5: option 0x2b = 5);
  5. \\ (Key Bindings): Jump from Alt to Shift, Attack from Ctrl to C, the owner's four clicks; CONFIRM (C 0x199: Ctrl and
     Alt cleared, Shift = 5/0x35 jump, C = 5/0x34 attack).

Each click waits until the screen around its point looks like the owner's screen just before the owner's click there
(both cursors left out), or stops. The runner's person-paced clicks and keys (shop_reader). The owner's screens: as kept
in git, new-acc-to-fm/data/ref/setup (export_refs.py), so a PC without the recording runs it too.

    DISPLAY=:9 MM_NESTED=1 python new-acc-to-fm/setup_character.py [--slot 1] [--from "Key Bindings"]
    python new-acc-to-fm/setup_character.py --selfcheck
"""
import argparse
import datetime
import glob
import json
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
REF_DIR = (sorted(glob.glob(os.path.join(ROOT, "captures", "level15", "seg2a-setup-*"))) or [None])[-1]
REF_SAVED = os.path.join(ROOT, "new-acc-to-fm", "data", "ref", "setup")   # (export_refs.py: the frames below, in git)
REF_ORIGIN = (4, 30)          # the game window on the display in that recording; points below are the display's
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
TEMPLATES = os.path.join(ROOT, "new-acc-to-fm", "data", "templates")
PATCH = (110, 70)   # half width, half height of the screen compared around a point
HAND = (-6, -6, 34, 40)   # the game's hand cursor around its point (left, top, right, bottom)
SAME = 0.75
NEED = {"Very Low": 0.8}   # (the open list: 0.84 open (another item lit than the owner's), 0.75 closed; :12, :13 2026-11-28)


def ref_frames(recording=False):
    """The owner's screen 0.35 s before each press, and where the owner's cursor was then: {step index: (grey frame,
    (x, y))}. From data/ref/setup (export_refs.py) when it has every step of STEPS (by name and the owner's time), else
    (or with recording) from the recording itself."""
    saved = os.path.join(REF_SAVED, "steps.json")
    if not recording and os.path.exists(saved):
        kept = {(e["what"], e["at"]): e for e in json.load(open(saved))}
        if all((st[0], st[2]) in kept for st in STEPS):
            return {i: (cv2.imread(os.path.join(REF_SAVED, kept[(st[0], st[2])]["file"]), cv2.IMREAD_GRAYSCALE),
                        tuple(kept[(st[0], st[2])]["cursor"])) for i, st in enumerate(STEPS)}
    if REF_DIR is None:
        raise SystemExit("STOPPED: no owner's screens: neither new-acc-to-fm/data/ref/setup for these steps nor "
                         "captures/level15/seg2a-setup-* (new-acc-to-fm/export_refs.py, where the recording is, makes them)")
    t0 = json.loads(open(os.path.join(REF_DIR, "markers.jsonl")).readline())["t"] / 1e9
    day = datetime.datetime.fromtimestamp(t0)
    moves = [json.loads(l) for l in open(os.path.join(REF_DIR, "input.jsonl"))]
    want = {}
    for i, (_, _, hms, _, _) in enumerate(STEPS):
        h, m, s = hms.split(":")
        t = day.replace(hour=int(h), minute=int(m), second=0, microsecond=0).timestamp() + float(s) - 0.35
        cur = [(e["x"], e["y"]) for e in moves if e["t"] / 1e9 <= t][-1:] or [(-99, -99)]
        want.setdefault(round((t - t0) * 15), []).append((i, cur[0]))
    cap, out, n = cv2.VideoCapture(os.path.join(REF_DIR, "screen.mkv")), {}, 0
    while len(out) < len(STEPS):
        ok, f = cap.read()
        if not ok:
            raise RuntimeError(f"{REF_DIR}/screen.mkv ended early")
        for i, cur in want.get(n, []):
            out[i] = (cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cur)
        n += 1
    return out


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


def point_of(step, slot):
    target = step[1]
    return SLOTS[slot] if target == "slot" else target if isinstance(target, tuple) else None


def selfcheck():
    """Each step's own recorded screen passes its check; the step's screen before the screen changed doesn't (where
    it changed)."""
    r = ref_frames()
    first = r[0][0]
    for i, step in enumerate(STEPS):
        p = CHECK_AT.get(step[0], point_of(step, 1) or (700, 400))
        g, cur = r[i]
        live = g[REF_ORIGIN[1]:REF_ORIGIN[1] + 768, REF_ORIGIN[0]:REF_ORIGIN[0] + 1366]
        assert score(live, REF_ORIGIN, (-99, -99), g, cur, p) > 0.99, step[0]
        if i >= 3:   # (in the game: character select no longer passes)
            assert score(first[30:798, 4:1370], REF_ORIGIN, (-99, -99), g, cur, p) < SAME, step[0]
    print("selfcheck: ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, default=1, choices=sorted(SLOTS))
    ap.add_argument("--from", dest="start", default="the character", help="the step to start at, by its name")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck()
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
            sr.click(hwnd, p[0] + sh[0] - left, p[1] + sh[1] - top)
        print(f"  {what} ({s:.2f})", flush=True)
    print(f"SET UP in {time.time() - t_start:.1f} s (check C 0x2e5 and C 0x199 in the packets)", flush=True)


if __name__ == "__main__":
    main()

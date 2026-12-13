"""shop_reader.best_match against the plain whole-screen search it replaces (cv2.matchTemplate + minMaxLoc), offline:
for each template it is used for (the shop window's buttons, CHARACTER INFO's title bar), on game screenshots as they are, with the template put in at random places (both pixel parities: a half-
size search sees them differently), and put in partly covered (a medal or pet icon over a title bar). The two must
agree on found / not found and on where. Frames: samples/ (1366 x 768 ones), and every PNG matching MM_FRAMES (a glob of
live screenshots, e.g. a display's captures/*/failed). Prints each template's tally and ends with "FAILURES: n"."""
import glob
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import shop_reader as sr  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = lambda n: cv2.imread(os.path.join(ROOT, "templates", n))   # noqa: E731
CI = T("character_info_title.png")
TEMPLATES = [("shop window buttons", sr.TEMPLATE, sr.ANCHOR_MIN_SCORE), ("CHARACTER INFO title", CI, 0.9)]   # (best_match's
# users; the small templates, a message box's OK and CHARACTER INFO's X, keep the plain search: see shop_reader.best_match)

paths = sorted(glob.glob(os.path.join(ROOT, "samples", "*.png")) + glob.glob(os.path.join(ROOT, "samples", "*.webp")))
if os.environ.get("MM_FRAMES"):
    paths += sorted(glob.glob(os.environ["MM_FRAMES"]))
frames = []
for p in paths:
    im = cv2.imread(p)
    if im is not None and im.shape[:2] == (768, 1366):
        frames.append((os.path.basename(p), im))
print(f"{len(frames)} game screenshots (1366 x 768)")


def plain(frame, tpl):
    _, s, _, loc = cv2.minMaxLoc(cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED))
    return s, loc


def answer(score, loc, at_least):
    return loc if score >= at_least else None


rng = random.Random(20261212)
fails = 0
for name, tpl, at_least in TEMPLATES:
    th, tw = tpl.shape[:2]
    n = agree = found = 0
    t_plain = t_new = 0.0
    lowest_coarse = 1.0
    for fname, frame in frames:
        cases = [("as is", frame)]
        for k in (0, 3):   # put in: at even, then at odd pixels both ways; each also partly covered
            f = frame.copy()
            x = rng.randrange(0, 1366 - tw) // 2 * 2 + (k & 1)
            y = rng.randrange(0, 768 - th) // 2 * 2 + (k >> 1 & 1)
            f[y:y + th, x:x + tw] = tpl
            cases.append((f"in at ({x}, {y})", f))
            g = f.copy()
            cw, ch = max(2, int(tw * rng.uniform(0.08, 0.2))), max(2, int(th * rng.uniform(0.3, 0.8)))
            cx, cy = x + rng.randrange(0, tw - cw), y + rng.randrange(0, th - ch)
            g[cy:cy + ch, cx:cx + cw] = rng.randrange(0, 255)
            cases.append((f"in at ({x}, {y}), partly covered", g))
        for what, f in cases:
            t0 = time.process_time(); s0, l0 = plain(f, tpl); t1 = time.process_time()
            s1, l1 = sr.best_match(f, tpl, at_least); t2 = time.process_time()
            t_plain += t1 - t0; t_new += t2 - t1
            a, b = answer(s0, l0, at_least), answer(s1, l1, at_least)
            n += 1
            found += a is not None
            if a is not None:
                c = cv2.matchTemplate(sr._half(f), sr._half(tpl), cv2.TM_CCOEFF_NORMED)
                lowest_coarse = min(lowest_coarse, float(c[a[1] // 2, a[0] // 2] if a[1] // 2 < c.shape[0] and a[0] // 2 < c.shape[1] else -1))
            if a == b and (a is None or abs(s0 - s1) < 1e-4):
                agree += 1
            else:
                fails += 1
                print(f"FAIL {name}, {fname}, {what}: whole-screen {a} ({s0:.4f}), best_match {b} ({s1:.4f})")
    print(f"{'ok  ' if agree == n else 'FAIL'} {name} ({tw}x{th}, at least {at_least}): {agree}/{n} agree, {found} found; "
          f"half-size score of a found place >= {lowest_coarse:.2f} (looked at from {sr.COARSE_MIN}); CPU "
          f"{1000 * t_plain / max(n, 1):.1f} -> {1000 * t_new / max(n, 1):.1f} ms a search")
print(f"FAILURES: {fails}")

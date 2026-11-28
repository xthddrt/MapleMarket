"""Create a character the way the owner did on 2026-11-27 (owner: "see if you can reproduce it"; segment 1b of
new-acc-to-fm/LEVEL15_RECORDING.md): at character select, Create a character; each stat's ◄ until the ability
points stop rising (the stat is at 4); STR ► 8 times, DEX ► once (12/5/4/4: owner, 2026-11-27 19:5x, "a new account does
12 str and 5 dex instead of 12 dex and 5 str"; it was 5/12/4/4); the name; OK; OK in the "are you sure" box.
The runner's own person-paced glides, presses and typing (shop_reader, store.type_text).

Where it is: each screen is checked against the owner's recording (captures/level15/seg1b-*/screen.mkv) before a click.
The numbers: counted, not read. The screen opens with 0 points (both of the owner's times); a press that changes the
points counter moved a point; all four at 4 frees exactly 9 (25 - 16), and STR +8, DEX +1 spend them, so the counter
ends as it started. Anything else and it stops before OK. The packets then confirm it (C 0x8a/S 0x14 hold the stats).

    DISPLAY=:9 MM_NESTED=1 python new-acc-to-fm/create_character.py <name>   (12 letters or digits at most)
    python new-acc-to-fm/create_character.py --selfcheck                     (the screen checks against the recording itself)
"""
import argparse
import datetime
import glob
import json
import os
import sys
import time

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
REF_DIR = sorted(glob.glob(os.path.join(ROOT, "captures", "level15", "seg1b-*")))[-1]
REF_ORIGIN = (4, 30)   # the game window's place on the display in that recording; every point below is the display's
CREATE, NAME_BOX, OK, SURE_OK = (1036, 315), (926, 328), (894, 580), (665, 433)
ROWS = {"STR": 397, "DEX": 420, "INT": 443, "LUK": 466}
DOWN_X, UP_X = 891, 939                       # the ◄ and ► arrows
POINTS = (975, 440, 1000, 465)                # the ability points left
SIGN = (960, 288, 1062, 345)                  # "Create a character" at character select
LABEL = (958, 390, 1008, 424)                 # "ABILITY POINTS" on the creation screen
SURE = (600, 330, 760, 455)                   # the "are you sure" box
REF_AT = {"select": "13:40:01.5", "creating": "13:40:04.0", "final": "13:40:16.5", "sure": "13:40:24.5",
          "after": "13:40:27.0"}
SAME = 0.7   # correlation for "this screen": a live frame of the sign 0.87 against the (compressed) recording, the other
             # screens 0.51 at most
MOVED = 6    # mean grey change of the points counter after a press that moved a point


def refs():
    t0 = json.loads(open(os.path.join(REF_DIR, "markers.jsonl")).readline())["t"] / 1e9
    day = datetime.datetime.fromtimestamp(t0)
    want = {}
    for k, hms in REF_AT.items():
        h, m, s = hms.split(":")
        t = day.replace(hour=int(h), minute=int(m), second=0, microsecond=0).timestamp() + float(s)
        want[round((t - t0) * 15)] = k
    cap, out, i = cv2.VideoCapture(os.path.join(REF_DIR, "screen.mkv")), {}, 0
    while len(out) < len(want):
        ok, f = cap.read()
        if not ok:
            raise RuntimeError(f"{REF_DIR}/screen.mkv ended before {sorted(set(want.values()) - set(out))}")
        if i in want:
            out[want[i]] = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        i += 1
    return out


def same(gray, origin, ref, box, slack=6):
    """How much the box of a frame (its game window at origin on the display) looks like the box of a recorded frame."""
    x0, y0, x1, y1 = box
    ox, oy = origin
    area = gray[y0 - oy - slack:y1 - oy + slack, x0 - ox - slack:x1 - ox + slack]
    return float(cv2.matchTemplate(area, ref[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED).max())


def selfcheck():
    """Each screen check tells its own recorded screen from the others."""
    r = refs()
    crop = {k: g[REF_ORIGIN[1]:REF_ORIGIN[1] + 768, REF_ORIGIN[0]:REF_ORIGIN[0] + 1366] for k, g in r.items()}
    for k, (ref, box) in {"select": ("select", SIGN), "final": ("final", LABEL), "sure": ("sure", SURE)}.items():
        for other in crop:
            hit = same(crop[other], REF_ORIGIN, r[ref], box) >= SAME
            assert hit == (other == k or (k, other) in {("select", "after"), ("final", "sure")}), (k, other)
    print("selfcheck: ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck()
    if not a.name or len(a.name) > 12 or not a.name.isalnum():
        sys.exit("a name of 12 letters or digits at most")
    import shop_reader as sr   # (here: they open the game's display)
    import store
    sr.HUMAN = True
    hwnd = sr.find_game_window()
    r = refs()

    def look():
        left, top, _, _ = sr.client_rect(hwnd)
        return cv2.cvtColor(sr.grab(hwnd), cv2.COLOR_BGR2GRAY), (left, top)

    def check(what, ref, box, wait_s=5.0):
        end = time.time() + wait_s
        while True:
            g, o = look()
            score = same(g, o, r[ref], box)
            if score >= SAME:
                print(f"  {what} ({score:.2f})", flush=True)
                return
            if time.time() > end:
                sys.exit(f"STOPPED: {what}? it doesn't look like the owner's recording ({score:.2f}); nothing more pressed")
            time.sleep(0.2)

    def at(p):   # a display point of the recording as the game window's own
        return p[0] - REF_ORIGIN[0], p[1] - REF_ORIGIN[1]

    def points():
        g, (ox, oy) = look()
        x0, y0, x1, y1 = POINTS
        return g[y0 - oy:y1 - oy, x0 - ox:x1 - ox].astype(int)

    def arrow(x, row, done, most):
        """Glide to the arrow once, then press it as the owner did (100-200 ms apart) until done(moved, flat) or most
        presses; the points it moved."""
        sr.click(hwnd, *at((x, ROWS[row])))
        presses, moved, flat, before = 1, 0, 0, last[0]
        while True:
            time.sleep(sr.human_s(0.07, 0.14))
            now = points()
            if abs(now - before).mean() > MOVED:
                moved, flat = moved + 1, 0
            else:
                flat += 1
            before = last[0] = now
            if done(moved, flat) or presses >= most:
                print(f"  {row} {'►' if x == UP_X else '◄'}: {presses} presses, {moved} points", flush=True)
                return moved
            sr.press()
            presses += 1

    t_start = time.time()
    check("character select", "select", SIGN)
    sr.click(hwnd, *at(CREATE))
    check("the creation screen", "final", LABEL)   # (the recording's own cursor was over the label at the start)
    time.sleep(sr.human_s(1.0, 2.0))               # (the owner looked at it ~2.6 s)
    start_points = points()                         # 0
    last = [start_points]
    freed = 0
    for _ in range(2):   # (a second round only if two missed presses in a row were taken for the floor)
        for row in ("LUK", "INT", "DEX", "STR"):    # (the owner's order) down to 4: two presses in a row that move nothing
            freed += arrow(DOWN_X, row, lambda moved, flat: flat >= 2, 13)
        if freed >= 9:
            break
    if freed != 9:
        sys.exit(f"STOPPED: {freed} points freed, not 9 (25 - 4 x 4); OK not pressed")
    if arrow(UP_X, "STR", lambda moved, flat: moved >= 8, 12) != 8 or arrow(UP_X, "DEX", lambda moved, flat: moved >= 1, 4) != 1:
        sys.exit("STOPPED: STR +8 and DEX +1 didn't all go in; OK not pressed")
    time.sleep(sr.human_s(0.8, 1.6))
    sr.click(hwnd, *at(NAME_BOX))   # (and the cursor off the panel)
    if abs(points() - start_points).mean() > MOVED:
        sys.exit("STOPPED: the points left don't look like the 0 at the start; OK not pressed")
    print("  12/5/4/4 (counted), 0 points left", flush=True)
    time.sleep(sr.human_s(0.3, 0.8))
    store.type_text(a.name)
    time.sleep(sr.human_s(0.6, 1.2))
    sr.click(hwnd, *at(OK))
    check("the are-you-sure box (the name is free)", "sure", SURE)
    sr.click(hwnd, *at(SURE_OK))
    check("character select again", "select", SIGN, 8.0)
    print(f"CREATED '{a.name}' in {time.time() - t_start:.1f} s (check S 0x14 in the packets)", flush=True)


if __name__ == "__main__":
    main()

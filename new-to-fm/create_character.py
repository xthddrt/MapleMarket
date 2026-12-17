"""Create a character the way the owner did on 2026-11-27 (owner: "see if you can reproduce it"; segment 1b of
new-to-fm/docs/LEVEL15_RECORDING.md): at character select, Create a character; each stat's ◄ until the ability
points stop rising (the stat is at 4); STR ► 8 times, DEX ► once (12/5/4/4: owner, 2026-11-27 19:5x, "a new account does
12 str and 5 dex instead of 12 dex and 5 str"; it was 5/12/4/4); the name; OK; OK in the "are you sure" box.
The runner's own person-paced glides, presses and typing (shop_reader, store.type_text).

Where it is: each screen is checked against the owner's recording (data/ref/create) before a click.
The numbers: counted, not read. The screen opens with 0 points (both of the owner's times); a press that changes the
points counter moved a point; all four at 4 frees exactly 9 (25 - 16), and STR +8, DEX +1 spend them, so the counter
ends as it started. Anything else and it stops before OK. The packets then confirm it (C 0x8a/S 0x14 hold the stats).

    DISPLAY=:9 MM_NESTED=1 python new-to-fm/create_character.py <name>   (12 letters or digits at most)
"""
import argparse
import os
import random
import sys
import time

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
KIT = os.path.dirname(os.path.abspath(__file__))
REF_ORIGIN = (4, 30)   # the game window's place on the display in that recording; every point below is the display's
CREATE, NAME_BOX, OK, SURE_OK = (1036, 315), (926, 328), (894, 580), (665, 433)
ROWS = {"STR": 397, "DEX": 420, "INT": 443, "LUK": 466}
DOWN_X, UP_X = 891, 939                       # the ◄ and ► arrows
POINTS = (975, 440, 1000, 465)                # the ability points left
SIGN = (960, 288, 1062, 345)                  # "Create a character" at character select
LABEL = (958, 390, 1008, 424)                 # "ABILITY POINTS" on the creation screen
SURE = (600, 330, 760, 455)                   # the "are you sure" box
TAKEN, TAKEN_OK = (579, 360, 749, 395), (685, 440)   # "You cannot use this name. Please try another." and its OK
# (data/ref/create/taken.png: :12's screen, 2026-11-28 19:10, MossyCompass taken; taken_in_use.png: Mini-2 :9's, 2026-12-16
# 18:31, EmberThistle taken, the box's other wording "That name is already in use. Please try another!", 0.44 against the
# first one: either one is the name-taken box)
WORDS = ("Moss Fern Willow Maple Pebble Brook Lantern Kettle Teacup Otter Finch Wren Acorn Thistle Clover Bramble "
         "Hazel Juniper Cobble Puddle Biscuit Muffin Pickle Button Thimble Quill Comet Ember Cinder Harbor").split()
REF_AT = {"select": "13:40:01.5", "creating": "13:40:04.0", "final": "13:40:16.5", "sure": "13:40:24.5",
          "after": "13:40:27.0"}
SAME = 0.7   # correlation for "this screen": a live frame of the sign 0.87 against the (compressed) recording, the other
             # screens 0.51 at most
MOVED = 6    # mean grey change of the points counter after a press that moved a point


def refs():
    """The owner's recorded screens (data/ref/create: frames of captures/level15/seg1b's screen.mkv at REF_AT, only the
    boxes compared kept)."""
    return {k: cv2.imread(os.path.join(KIT, "data", "ref", "create", f"{k}.png"), cv2.IMREAD_GRAYSCALE) for k in REF_AT}


def same(gray, origin, ref, box, slack=6):
    """How much the box of a frame (its game window at origin on the display) looks like the box of a recorded frame."""
    x0, y0, x1, y1 = box
    ox, oy = origin
    area = gray[y0 - oy - slack:y1 - oy + slack, x0 - ox - slack:x1 - ox + slack]
    return float(cv2.matchTemplate(area, ref[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED).max())


def ok_name(n):
    """A character's name: 1-12 letters, A-Z or a-z, no digits or anything else (owner, 2026-12-05: "the random name chosen
    can't have any ... numbers": mini-8 :6's Lop928419, typed in by its agent, had them; the made-up ones never did)."""
    return 0 < len(n) <= 12 and n.isascii() and n.isalpha()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", help="NAME, or NAME1,NAME2,... tried in turn (then made-up two-word ones); "
                    "none: a random made-up one (owner, 2026-12-05: \"it always chooses a name for me and its a random one\")")
    a = ap.parse_args()
    names = a.name.split(",") if a.name else []
    if not all(ok_name(n) for n in names):
        sys.exit("a name of 12 letters at most, no digits (or several, comma-separated)")
    import shop_reader as sr   # (here: they open the game's display)
    import store
    sr.HUMAN = True
    hwnd = sr.find_game_window()
    r = refs()
    taken = [cv2.imread(os.path.join(KIT, "data", "ref", "create", f), cv2.IMREAD_GRAYSCALE)
             for f in ("taken.png", "taken_in_use.png")]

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
    freed, floor = 0, False
    # Another round only while the count is short: a round in which no row moves proves every stat at 4 (◄ does nothing
    # there), whatever was counted. Two rounds weren't always enough: mini-5 :8, 2026-12-04 09:33, 9 freed on the screen
    # (4/4/4/4, 9 points) but 6 counted in the first round and 1 in the second (the counter redrawn after the next look),
    # so it stopped with nothing wrong; a third round would have moved nothing and gone on.
    for _ in range(3):
        moved_now = 0
        for row in ("LUK", "INT", "DEX", "STR"):    # (the owner's order) down to 4: two presses in a row that move nothing
            moved_now += arrow(DOWN_X, row, lambda moved, flat: flat >= 2, 13)
        freed += moved_now
        floor = floor or (freed > 0 and moved_now == 0)   # (a whole round that moved nothing: every stat at 4, so 9 free;
        if freed >= 9 or floor:                           #  the count missed one on a loaded PC: 8 counted, 4/4/4/4 and 9
            break                                         #  on the screen, :12 2026-11-28 19:09)
    if freed != 9 and not floor:
        sys.exit(f"STOPPED: {freed} points freed, not 9 (25 - 4 x 4); OK not pressed")
    # STR up to its cap of 12 (+8), DEX one press (+1); then the points counter must show the 0 it started with (below),
    # which is what proves 12/5/4/4. The counts only say when to stop pressing: on a slow PC two counter changes can fall
    # between two looks (linux-B :6, 2026-11-29 22:48: STR 12 on the screen, "12 presses, 7 points" counted, and it
    # stopped before DEX). So STR stops at 8 counted, or at 7 with two presses that moved nothing (STR at its cap), and
    # DEX gets exactly one press: with 2 points left (STR at 11) that leaves 1, and the 0 check stops before OK.
    if arrow(UP_X, "STR", lambda moved, flat: moved >= 8 or (moved >= 7 and flat >= 2), 12) < 7:
        sys.exit("STOPPED: STR +8 didn't go in; OK not pressed")
    arrow(UP_X, "DEX", lambda moved, flat: True, 1)
    time.sleep(sr.human_s(0.8, 1.6))
    sr.click(hwnd, *at(NAME_BOX))   # (and the cursor off the panel)
    if abs(points() - start_points).mean() > MOVED:
        sys.exit("STOPPED: the points left don't look like the 0 at the start; OK not pressed")
    print("  12/5/4/4 (counted), 0 points left", flush=True)
    # A name that's taken: its box's OK, the name box cleared, the next name typed, here (owner, 2026-11-28: "you don't
    # have to go back each time ... just directly try a new name")
    made = [w1 + w2 for w1 in random.sample(WORDS, len(WORDS)) for w2 in random.sample(WORDS, 3) if w1 != w2]
    tries = [n for n in names] + [n for n in made if ok_name(n)][:8]
    for i, name in enumerate(tries):
        if i:
            sr.click(hwnd, *at(TAKEN_OK))
            time.sleep(sr.human_s(0.5, 1.0))
            sr.click(hwnd, *at(NAME_BOX))
            for _ in range(14):   # (all of the old name: 12 letters at most)
                sr.press_key("backspace")
        time.sleep(sr.human_s(0.3, 0.8))
        store.type_text(name)
        time.sleep(sr.human_s(0.6, 1.2))
        sr.click(hwnd, *at(OK))
        end, got = time.time() + 6, None
        while got is None and time.time() < end:
            g, o = look()
            got = "sure" if same(g, o, r["sure"], SURE) >= SAME else "taken" if max(same(g, o, t, TAKEN) for t in taken) >= SAME else None
            time.sleep(0.2)
        if got == "sure":
            print(f"  the are-you-sure box: '{name}' is free", flush=True)
            a.name = name
            break
        if got is None:   # a box of other words (Nexon's wording changes): taken as the name-taken one, its OK pressed,
            # the name cleared, the next one typed (owner, 2026-12-16: "you got stuck at naming area. in this situation just
            # click ok, delete all the old name and type a new name in"; until then a stop for a look, Mini-2 :9 at 18:31)
            print(f"  after OK with '{name}' neither the are-you-sure box nor a name-taken one known: taken as name-taken",
                  flush=True)
        print(f"  '{name}' is taken: the next name", flush=True)
    else:
        sys.exit(f"STOPPED: {len(tries)} names taken; OK not pressed")
    sr.click(hwnd, *at(SURE_OK))
    check("character select again", "select", SIGN, 8.0)
    print(f"CREATED '{a.name}' in {time.time() - t_start:.1f} s (check S 0x14 in the packets)", flush=True)


if __name__ == "__main__":
    main()

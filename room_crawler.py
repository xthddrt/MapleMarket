"""Visit every shop in the current Free Market room and log each one with the shop reader.

Usage (stand in a Free Market room with no shop open; run as administrator):
    python room_crawler.py
"""
import difflib
import json
import os
import random
import re
from datetime import datetime
import time

import cv2
import numpy as np

import login
import shop_reader as sr

# Every shop sign has gold coins in its bottom-left corner: two coins on booths, one on signs
# held by characters. Templates are taken from a live 1366x768 capture. coin_red: the coin on the Holiday Store Permit's
# red booth (5140007, since the 2026-12-09 update), which the others score at most 0.50 (from 117 room shots of 12-09
# to 12-12; owner, 2026-12-12: "there is a red shop now and i don't see you circle the coin ... investigate and fix").
COINS = [cv2.imread(os.path.join(sr.ROOT, "templates", name)) for name in ("coin_double.png", "coin_single.png",
                                                                            "coin_red.png")]
COIN_MIN_MATCH = 0.75
EDGE_CUT = 6          # signs cut off at the top edge: match only the coin's lower part (rows 6+)
EDGE_MIN_MATCH = 0.8
EDGE_MIN_ROWS = 4          # fewest coin rows on screen to still find a sign at the top edge
EDGE_DEEP_MIN_MATCH = 0.95  # real coin rows match ~1.0; anything else on screen stays under ~0.75
SAME_SHOP_PX = 15     # matches closer than this are the same sign
SAME_ROW_PX = 40      # signs within this height of a row's first sign are on the same row
LEAVE_STORE = (42, 58)   # relative to the shop window anchor (the button block)
OK_BUTTON = cv2.imread(os.path.join(sr.ROOT, "templates", "ok_button.png"))   # game message box OK
OK_MIN_MATCH = 0.92      # the real button scores 1.0; the shop window's orange buttons ~0.78
# (The 2026-12-09 game update draws every sign's coins 6 px further right in the sign: each of their parts below sits 6 px
# less right of the coins than before, measured on :6's screenshots 14:45-14:48 against 772 slot icons, 130 balloon ends,
# 284 tails, 214 counters. With the old numbers a yellow booth, whose coins the template misses, was found by its counter
# 7 px off its owner's place and opened twice; a balloon 92 px off the left edge, nothing of it showing, was clicked 8
# times. Owner: "you re click the same shop a few times. look into wahts going on and fix it")
# A sign's visitor-slot icons (blue ring = open, grey slash = closed, red slash = full) sit at a
# fixed spot right of its coins. A sign cut off at the left edge shows only part of its last icon.
SLOT_ICONS = [cv2.imread(os.path.join(sr.ROOT, "templates", f"slot_{s}.png")) for s in ("open", "closed", "full")]
SLOT_COIN_DX = [60, 80, 80]   # how far right of its sign's coins each icon sits
BALLOON_END = cv2.imread(os.path.join(sr.ROOT, "templates", "balloon_right_end.png"))   # right end of a balloon sign
BALLOON_COIN_ROW = 37   # row of BALLOON_END level with the sign's coins
LEFT_EDGE_MIN_MATCH = 0.9
# A booth's counter (yellow, wooden, pink or the Holiday permit's red brick), and where its sign's coins are from the
# counter's top-left (the red one cut where the wooden one sits from its coins: the same booth, 12-12).
BOOTH_COUNTERS = [cv2.imread(os.path.join(sr.ROOT, "templates", f"booth_counter_{c}.png"))
                  for c in ("yellow", "wood", "pink", "red")]
BOOTH_MIN_MATCH = 0.85
COUNTER_TO_SIGN = (14, -66)
SAME_BOOTH_PX = 25
# A sign's right end, for signs cut off at the left edge: the template, where its coins are from the
# template's top-left, and where to click on the part that shows.
BALLOON_END_TO_COIN, BALLOON_END_CLICK = (-80, 46), (-3, 25)
BOOTH_SIDES = [cv2.imread(os.path.join(sr.ROOT, "templates", f"booth_side_{c}.png"))
               for c in ("yellow", "wood", "pink", "red")]
BOOTH_SIDE_TO_COIN, BOOTH_SIDE_CLICK = (-90, 45), (8, 25)
BOOTH_SIDE_MIN_COLS = 14   # fewest of the side template's columns on screen to still find a booth by them
EDGE_SIGN_SEARCH_X = 100   # how far in from the left edge a cut-off sign's end can be
BALLOON_TAIL = cv2.imread(os.path.join(sr.ROOT, "templates", "balloon_tail.png"))   # a balloon's bottom edge + tail
TAIL_TIP = (22, 8)          # the tail's tip in that template
TAIL_CLICK_UP = 8           # double-click this far above the tip: the bottom of the balloon (its message
                            # box) the tail hangs from. Lower, on the tail, first tries missed (JackLiao,
                            # Moonzan, 2026-10-09).
TAIL_FROM_COIN = (26, 16)   # the tail's tip from its balloon's coin point (minus the point's +10 x)
TAIL_MIN_MATCH = 0.8
TAIL_TO_COIN_POINT = 36     # a balloon's tail tip is this far right of its coins' point
# The tail template's balloon pixels only: in each column, down to and including the dark bottom outline.
BALLOON_TAIL_MASK = np.zeros(BALLOON_TAIL.shape[:2], np.uint8)
for _x in range(BALLOON_TAIL.shape[1]):
    BALLOON_TAIL_MASK[:int(np.argmin(BALLOON_TAIL[:, _x].min(axis=1))) + 1, _x] = 255
TAIL_MASKED_MIN_MATCH = 0.95   # real tails under the announcement score 1.0; one pixel off, 0.88
EDGE_FOUND = set()   # points added by the cut-off sign check (cleared per frame)
STANDS_FOR = {}      # a booth's counter / a balloon's tail -> the sign point it belongs to (cleared per frame)
BOARD_FROM_COINS = (44, -15)   # the middle of a sign board, from its coins' top-left (booths and balloons)
BOARD_CLICKS = {}   # sign point -> where to double-click it (filled by find_shops)
TAIL_CLICKS = {}    # a balloon's tail tip (its sign above the screen) -> where to double-click the tail
SLOT_TO_BOARD = 18   # a sign's board (text area) is this far above the top of its slot icons
ROOM_PARK = (300, 746, 470, 763)   # client box where the cursor waits outside a known FM room (over the status bar's name)
# In an FM room the cursor waits anywhere below the room's bottom floor (owner, 2026-11-28: "widen the places it can park
# ... anywhere below that floor line ... more likely near the top so less movement. and near the center ... theres 2
# different fm maps so you can tune to each"): under the names of the stores' owners standing on that floor, above the
# chat bar, left of the minimap (bottom right, x 1110 on). Client px, from screenshots in rooms 16 and 7 (2026-11-28):
# rooms 1-6 and 13-16 stand on y ~575, names to ~595; rooms 7-12 and 17-20 on y ~620, names to ~640; a "-low" view
# (room_crawler._view_key) only raises the floor. The game's ground there: nothing to hover, no sign under the cursor
# (the Up at the exit portal is ignored with the cursor on one: park_for_room_shot) and none in a screenshot of signs.
PARK_LAYOUT_A = {1, 2, 3, 4, 5, 6, 13, 14, 15, 16}   # (research/spotfind/results/fm_maps.json: the other ten, the other map)
PARK_TOP = {"A": 605, "B": 650}   # the zone's top by layout: the floor's owners' names end just above
PARK_BOTTOM, PARK_X = 692, (40, 1080)   # above the chat bar (y ~700); clear of the minimap
PARK_MID_X, PARK_SPREAD = 683, (180, 18)   # x around the window's middle, y down from the top: most within these px
TOP_BAR_H = 25   # the minimap's title bar and the announcement banner cover the top of the screen
MINIMAP_BAR = (265, 23)   # the collapsed minimap's title bar at the top left (width, height): a click there hits it


def masked_match(image, template, mask):
    """cv2.matchTemplate (TM_CCOEFF_NORMED) with a mask. opencv-python 5.0 throws "Unknown C++
    exception" for this masked match when it runs on several threads (every saved room shot of
    2026-10-09, read offline; the live crawl got through): the same match on one thread works."""
    try:
        return cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED, mask=mask)
    except cv2.error:
        threads = cv2.getNumThreads()
        cv2.setNumThreads(1)
        try:
            return cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED, mask=mask)
        finally:
            cv2.setNumThreads(threads)


def find_shops(frame):
    """Where to double-click each shop sign, top to bottom then left to right."""
    hits = []   # top-left of each sign's coins

    def add(scores, y_offset, threshold):
        ys, xs = np.nonzero(scores >= threshold)
        for score, x, y in sorted(zip(scores[ys, xs], xs, ys), reverse=True):
            x, y = int(x), int(y) - y_offset
            if all(abs(x - hx) > SAME_SHOP_PX or abs(y - hy) > SAME_SHOP_PX for hx, hy in hits):
                hits.append((x, y))

    for coin in COINS:
        add(cv2.matchTemplate(frame, coin, cv2.TM_CCOEFF_NORMED), 0, COIN_MIN_MATCH)
    for coin in COINS:
        # Only positions within a few pixels of the top edge, where the coin's top is cut off.
        scores = cv2.matchTemplate(frame[:25], coin[EDGE_CUT:], cv2.TM_CCOEFF_NORMED)[:4]
        add(scores, EDGE_CUT, EDGE_MIN_MATCH)
        # Cut off even further (e.g. a balloon sign with only its bottom few rows on screen): the
        # coin's last few rows, starting exactly at the top edge. Few rows, so only a near-exact match.
        for cut in range(EDGE_CUT + 1, coin.shape[0] - EDGE_MIN_ROWS + 1):
            scores = cv2.matchTemplate(frame[:coin.shape[0]], coin[cut:], cv2.TM_CCOEFF_NORMED)[:1]
            add(scores, cut, EDGE_DEEP_MIN_MATCH)
    # Click the middle of the coins: they're on every sign, even ones cut off at the top edge.
    points = [(x + 10, max(3, y + 7)) for x, y in hits]
    BOARD_CLICKS.clear()
    TAIL_CLICKS.clear()
    EDGE_FOUND.clear()
    STANDS_FOR.clear()
    for (x, y), pt in zip(hits, points):
        # Click the middle of the sign board rather than its coins: on a booth the coins sit at the
        # board's left edge, where a double-click can land on the booth next door. (Signs cut off
        # at the top only show their coins.)
        if y + BOARD_FROM_COINS[1] >= 3:
            BOARD_CLICKS[pt] = (x + BOARD_FROM_COINS[0], y + BOARD_FROM_COINS[1])
    # Signs cut off at the left edge, with their coins off-screen: a slot icon (whole, or cut off at
    # x=0) whose sign's coins would be left of the screen.
    for icon, coin_dx in zip(SLOT_ICONS, SLOT_COIN_DX):
        found = []
        scores = cv2.matchTemplate(frame[:, :coin_dx + icon.shape[1]], icon, cv2.TM_CCOEFF_NORMED)
        for y, x in zip(*np.nonzero(scores >= LEFT_EDGE_MIN_MATCH)):
            if x < coin_dx:
                found.append((int(x), int(y)))
        for cut in range(2, icon.shape[1] - 3):   # columns of the icon that are off-screen
            part = icon[:, cut:]
            scores = cv2.matchTemplate(frame[:, :part.shape[1] + 2], part, cv2.TM_CCOEFF_NORMED)[:, :3]
            found += [(0, int(y)) for y in np.nonzero(scores.max(axis=1) >= LEFT_EDGE_MIN_MATCH)[0]]
        for x, y in found:
            # Its own sign's coins (or another of its slot icons) are left of this icon; a sign to its
            # right at the same height is the next shop (a room 11 booth at the edge was missed so).
            if all(abs(y + 6 - py) > SAME_SHOP_PX or px > max(4, x + 3) for px, py in points):
                pt = (max(4, x + 3), y + 6)
                points.append(pt)
                EDGE_FOUND.add(pt)   # so the edge checks below know this sign is found
                # A slot icon is a button: double-clicking it doesn't open the shop (seen live). The
                # sign's board (its text) is just above the slot row, on booths and balloons alike.
                BOARD_CLICKS[pt] = (pt[0], y - SLOT_TO_BOARD)
    # Speech-balloon signs cut off so far that only their right border shows (no slot icon): the
    # right end of a balloon, cut down to the few columns still on screen.
    for keep in range(4, BALLOON_END.shape[1] + 1):
        part = BALLOON_END[:, -keep:]
        scores = cv2.matchTemplate(frame[:, :keep + 2], part, cv2.TM_CCOEFF_NORMED)[:, :3]
        for y in np.nonzero(scores.max(axis=1) >= LEFT_EDGE_MIN_MATCH)[0]:
            click = (3, int(y) + BALLOON_COIN_ROW + 7)   # level with where its coins would be
            if all(abs(click[1] - py) > SAME_SHOP_PX or px > 120 for px, py in points):
                points.append(click)
    # Signs cut off at the left edge with more than a sliver showing: the right end of a balloon, or
    # the right side of a booth (roof end, board end cap), whose coins would be off-screen. Double-
    # click the part that shows.
    for template, coin_from, click_from, min_match in [(BALLOON_END, BALLOON_END_TO_COIN, BALLOON_END_CLICK, 0.78)] +             [(t, BOOTH_SIDE_TO_COIN, BOOTH_SIDE_CLICK, 0.85) for t in BOOTH_SIDES]:
        area = frame[:, :EDGE_SIGN_SEARCH_X + template.shape[1]]
        scores = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
        for y, x in zip(*np.nonzero(scores >= min_match)):
            coin_x, coin_y = int(x) + coin_from[0], int(y) + coin_from[1]
            if coin_x >= 10:
                continue   # its coins are on screen: found the usual way
            click = (max(3, int(x) + click_from[0]), int(y) + click_from[1])
            # Already found if another edge detection (of this sign) is at the same height; signs
            # further right at that height are other shops.
            if all(abs(click[1] - py) > SAME_BOOTH_PX or px > EDGE_SIGN_SEARCH_X for px, py in points
                   if px < 20 or (px, py) in EDGE_FOUND):
                points.append(click)
                EDGE_FOUND.add(click)
    # Booths cut off so far that less than the whole side template shows: its right-most columns, at
    # the very left edge (two yellow booths in rooms 2 and 3 showed 18-20 of its 22 columns and were
    # missed, 2026-10-09: those columns match ~0.89, the whole template under 0.6).
    for template in BOOTH_SIDES:
        for keep in range(BOOTH_SIDE_MIN_COLS, template.shape[1]):
            scores = cv2.matchTemplate(frame[:, :keep + 2], template[:, -keep:], cv2.TM_CCOEFF_NORMED)[:, :3]
            for y in np.nonzero(scores.max(axis=1) >= BOOTH_MIN_MATCH)[0]:
                click = (3, int(y) + BOOTH_SIDE_CLICK[1])
                if all(abs(click[1] - py) > SAME_BOOTH_PX or px > EDGE_SIGN_SEARCH_X for px, py in points
                       if px < 20 or (px, py) in EDGE_FOUND):
                    points.append(click)
                    EDGE_FOUND.add(click)
    # Balloon signs almost entirely above the screen: only the balloon's bottom edge and its tail
    # show at the top (its coins are off-screen). Match the template's lowest rows at the very top
    # (any amount cut off), and double-click the tail.
    for cut in range(0, BALLOON_TAIL.shape[0] - 3):
        part = BALLOON_TAIL[cut:]
        scores = cv2.matchTemplate(frame[:part.shape[0] + 2], part, cv2.TM_CCOEFF_NORMED)[:1]
        for x in np.nonzero(scores[0] >= TAIL_MIN_MATCH)[0]:
            tip = (int(x) + TAIL_TIP[0], max(3, TAIL_TIP[1] - cut))
            # the same balloon already found by its coins (cut off at the top edge)?
            if all(abs(tip[0] - TAIL_FROM_COIN[0] - px) > 40 or py > 25 for px, py in points) and                     all(abs(tip[0] - px) > 25 or py > 25 for px, py in points):
                points.append(tip)
                STANDS_FOR[tip] = (tip[0] - TAIL_TO_COIN_POINT, 3)   # its balloon's coins, cut off at the top
                TAIL_CLICKS[tip] = (tip[0], max(1, tip[1] - TAIL_CLICK_UP))
    # The same, a few pixels lower, under the scrolling announcement: it darkens what's under it
    # (matching doesn't mind) but its text runs right behind the tail. Match only the balloon's own
    # pixels (masked), so whatever is behind the tail doesn't count. (A room 11 shop was missed so.)
    scores = masked_match(frame[:TOP_BAR_H + BALLOON_TAIL.shape[0]], BALLOON_TAIL, BALLOON_TAIL_MASK)
    scores = np.nan_to_num(scores, nan=0, posinf=0, neginf=0)   # flat patches give NaN under a mask
    for y, x in zip(*np.nonzero(scores >= TAIL_MASKED_MIN_MATCH)):
        tip = (int(x) + TAIL_TIP[0], int(y) + TAIL_TIP[1])
        if all(abs(tip[0] - TAIL_FROM_COIN[0] - px) > 40 or py > 40 for px, py in points) and \
                all(abs(tip[0] - px) > 25 or py > 40 for px, py in points):
            points.append(tip)
            STANDS_FOR[tip] = (tip[0] - TAIL_TO_COIN_POINT, max(3, tip[1] - TAIL_FROM_COIN[1]))
            TAIL_CLICKS[tip] = (tip[0], max(1, tip[1] - TAIL_CLICK_UP))
    # Booths whose sign isn't visible (its roof is above the screen, or the scrolling announcement
    # covers it): every booth has the same counter at its foot, at a fixed spot below its sign's
    # coins. A counter with no sign found above it is a booth to double-click on its counter.
    for counter in BOOTH_COUNTERS:
        scores = cv2.matchTemplate(frame, counter, cv2.TM_CCOEFF_NORMED)
        for y, x in zip(*np.nonzero(scores >= BOOTH_MIN_MATCH)):
            sign = (int(x) + COUNTER_TO_SIGN[0], int(y) + COUNTER_TO_SIGN[1])
            click = (int(x) + counter.shape[1] // 2, int(y) + counter.shape[0] // 2)
            if all(abs(sign[0] - px) > SAME_BOOTH_PX or abs(sign[1] - py) > SAME_BOOTH_PX for px, py in points) and                     all(abs(click[0] - px) > SAME_BOOTH_PX or abs(click[1] - py) > SAME_BOOTH_PX for px, py in points):
                points.append(click)
                STANDS_FOR[click] = (sign[0], max(3, sign[1]))   # its sign's point (as found by its coins)
    return in_visit_order(points)


def in_visit_order(points):
    """Row by row, top to bottom, each row left to right. Signs on the same platform sit a few
    pixels apart in height (booths vs signs held by characters), so group by nearness: a sign within SAME_ROW_PX of
    the row's lowest one so far joins it (2026-11-23, FM1's bottom row: a booth at y 440 and balloons at y 475-493
    were two rows measured from the row's first sign, and the clicks went left to right twice; platforms stand ~200 px
    apart)."""
    rows = []
    for x, y in sorted(points, key=lambda p: p[1]):
        if rows and y - rows[-1][-1][1] <= SAME_ROW_PX:
            rows[-1].append((x, y))
        else:
            rows.append([(x, y)])
    return [p for row in rows for p in sorted(row)]


def in_owner_order(shops, ids, view, off):
    """The shops row by row, top to bottom, each row left to right, by where each shop's character stands (the server's
    place for it; a sign the list doesn't name: its point + the room's view offset), not by the click points, which sit
    at other heights on booths, balloons and cut-off signs (owner, 2026-11-23: "make sure the store open path is by
    character's x.y location not where you exactly click to open shop"). Owners on one platform share its height; a
    row takes owners within SAME_ROW_PX of the row's lowest so far. Unchanged when a place can't be told."""
    def place(p):
        s = view.get(ids.get(p))
        if s is not None and s.get("x") is not None:
            return s["x"], s["y"]
        return None if off is None else (p[0] + off[0], p[1] + off[1])
    at = {p: place(p) for p in shops}
    if any(v is None for v in at.values()):
        return shops
    rows = []
    for p in sorted(shops, key=lambda q: (at[q][1], at[q][0])):
        if rows and at[p][1] - at[rows[-1][-1]][1] <= SAME_ROW_PX:
            rows[-1].append(p)
        else:
            rows.append([p])
    return [p for row in rows for p in sorted(row, key=lambda q: at[q][0])]


def other_spots(point, sign, board_click, first, width):
    """Where else to double-click a sign whose click sent no visit (VISIT_SENT_S), up to 3: on the top row the strip
    of it showing at the top edge, at y 1, around where its sign stands (sign: its point; a tail's stands for it);
    elsewhere its board and its coins. Never where it was clicked, off the window or on the minimap's bar."""
    x, y = point
    if y < TOP_BAR_H + 7:
        sx = sign[0]
        cands = [(x, 1), (sx, 1), (sx + 25, 1), (sx - 25, 1), (sx + 50, 1)]
    elif x < 10:   # (cut off at the left edge: other heights of what shows, at x 1)
        cands = [(1, y - EDGE_BALLOON_UP), (1, y - 30), (1, y - 8), (1, y - EDGE_CLICK_UP)]
    else:
        cands = [c for c in (board_click, (x, y), (x + 20, y - 10)) if c is not None]
    out = []
    for c in cands:
        if 1 <= c[0] <= width - 6 and c[1] >= 1 and not on_minimap_bar(*c) and abs(c[0] - first[0]) + abs(c[1] - first[1]) > 4 \
                and all(abs(c[0] - o[0]) + abs(c[1] - o[1]) > 4 for o in out):
            out.append(c)
    return out[:3]


def popup_ok_button(frame):
    """Where the OK button of a game message box (e.g. "The room is full.") is, or None."""
    scores = cv2.matchTemplate(frame, OK_BUTTON, cv2.TM_CCOEFF_NORMED)
    _, best, _, (x, y) = cv2.minMaxLoc(scores)
    return (x + OK_BUTTON.shape[1] // 2, y + OK_BUTTON.shape[0] // 2) if best >= OK_MIN_MATCH else None


PURCHASE_BOX = re.compile(r"buy|purchase|total\s*price|how\s*many", re.I)   # a box whose OK buys (or goes on to)


def popup_text(frame, ok):
    """The text of the message box whose OK button is at ok (the box spans ~260 x 90 px above-left of its OK)."""
    x, y = ok
    return sr.ocr_text(frame[max(0, y - 75):y - 10, max(0, x - 210):x + 70]).strip()


NEVER_OK = [False]   # set by the buyer when it left a box open: from then on no box's OK is clicked by anyone
NEVER_OK_FLAG = os.path.join(sr.ROOT, "logs", "never_ok.flag")   # (the same across restarts: delete it once the box
                                                                 # is closed by hand)
# The only boxes whose OK may be clicked: information messages known to need nothing else (fail closed: any other
# box that Esc doesn't close stops what is being done; code review 2026-10-11)
INFO_BOX = re.compile(r"room is full|is full|not enough|enough\s*meso|cannot|can.t|unable|closed|try again|busy|"
                      r"not available|no longer|already in a room|could not be found|not be found", re.I)   # ("The player is already in a room.": Esc
                      # doesn't close it, its OK does; owner, 2026-10-13: "you should click ok and then resume")


class BoxLeftOpen(RuntimeError):
    """A message box that Esc didn't close and whose OK must not be clicked: it blocks every click, so whatever was
    being done stops (a shop "full" because a box covered it would be wrong data)."""


def dismiss_popup(hwnd, allow_ok=True):
    """Close a game message box (while one is open it blocks every other click): Esc (up to 3 times), and only if
    that doesn't close it, its OK button, only when its text reads as an information message (INFO_BOX: "The room
    is full", "not enough mesos", ...) and not as a purchase box (its OK buys: "Are you sure you want to buy it?",
    "The total price is ...", "How many ...": code review 2026-10-11, a lost Esc would have bought). Never when
    allow_ok is False (the buyer: inside a buy every box is treated as a purchase box, whatever OCR reads) or after
    the buyer left a box open (NEVER_OK, NEVER_OK_FLAG). Returns True if there was one, False if not; raises
    BoxLeftOpen if one is still open."""
    if popup_ok_button(sr.grab(hwnd)) is None:
        return False
    text = ""
    for _ in range(3):
        sr.press_key("esc")
        for _ in range(6):
            time.sleep(0.1)
            if popup_ok_button(sr.grab(hwnd)) is None:
                return True
        frame = sr.grab(hwnd)
        ok = popup_ok_button(frame)
        if ok is None:
            return True
        text = popup_text(frame, ok)
        never = NEVER_OK[0] or os.path.exists(NEVER_OK_FLAG)
        if allow_ok and not never and INFO_BOX.search(text) and not PURCHASE_BOX.search(text):
            sr.click(hwnd, *ok)   # (an information box: its OK only closes it)
            time.sleep(0.3)
            if popup_ok_button(sr.grab(hwnd)) is None:
                return True
    print(f"      !!! a message box didn't close with Esc (3 tries) and its OK isn't clicked: left open ({text!r})",
          flush=True)
    raise BoxLeftOpen(f"a message box couldn't be closed ({text!r})")


PINNED = bool(sr._local_setting("minimap_pinned", False))   # (room_mover.PINNED) the minimap kept open at the bottom right
PINNED_PANEL = (1180, 595)   # ... its panel, from here to the client's bottom right (1185-1335 x 600-745 in 2026-11-15's
                             # room shots, 1366 x 768)


def click_spot(coins, board_click, width, again=False):
    """Where a sign is double-clicked: the middle of its board when that's in the clear (below the top bar, on screen),
    else its coins; again (it didn't open, or opened a neighbour) the other of the two. A board under the top bar: the
    first try is on the coins, so again is on the board's column just below the bar (owner, 2026-11-17, ch31 FM3: a
    balloon at the top whose coins sit by the next booth opened that booth twice: both tries were on its coins)."""
    usable = board_click is not None and board_click[1] >= TOP_BAR_H and board_click[0] <= width - 6
    if usable:
        return coins if again else board_click
    if again and board_click is not None and board_click[0] <= width - 6:
        return board_click[0], TOP_BAR_H
    return coins


CLEAR_MIN_W = 16   # the least width of a sign's part past a neighbour's drawn over it that is clicked (the click wobbles 4)
SIGN_LEFT = 18   # a sign starts this far left of its point (12 before the 2026-12-09 update)
BOOTH_CLICK_REACH = 119   # a booth takes clicks this far right of its point (:6, 2026-11-26 10:11, room 9: a click 123 px
                          # right of NXX's booth, on Hungry's balloon, opened the booth twice)


def clear_spot(own, other, board_click, width, other_kind=None):
    """Where to double-click the sign at `own` (its point) clear of the sign at `other`, drawn over it at its height, whose
    shop a click on this sign opened: the part of this sign past the other's (a sign spans from SIGN_LEFT px left of its point
    to BALLOON_REACH right of it, a booth's clicks BOOTH_CLICK_REACH; other_kind: packet_shop.sign_kind, None counts as
    a booth), at its board's height. None when they aren't side by side or too little shows. (:6, 2026-11-26 07:24, room
    19: 'How did I fall down?' 42 px right of Taiza's sign; its board and its coins both opened Taiza's shop, its right
    end x 843-884 was never clicked)"""
    (x, y), (ox, oy) = own, other
    reach = BALLOON_REACH if other_kind == "balloon" else BOOTH_CLICK_REACH
    if abs(y - oy) > SAME_COLUMN[1] or not -BALLOON_REACH - SIGN_LEFT <= x - ox <= reach:
        return None
    lo, hi = (ox + reach + 1, x + BALLOON_REACH) if ox < x else (x - SIGN_LEFT, ox - SIGN_LEFT - 1)
    if hi - lo < CLEAR_MIN_W:
        return None
    cx = (lo + hi) // 2
    cy = board_click[1] if board_click is not None and board_click[1] >= TOP_BAR_H else y
    return (cx, cy) if 1 <= cx <= width - 6 and not on_minimap_bar(cx, cy) else None


TIP_Y = 6   # a sign's point this close to the top edge, no board to click: only its balloon's tail tip shows


def tip_x(frame, x):
    """The middle of a balloon tail's tip showing at the top edge near x: its dark outline in the top 3 rows, within
    8 px; x when none is seen (a dark map: then every pixel there is dark and the middle is x anyway)."""
    lo = max(0, x - 8)
    band = frame[0:3, lo:x + 9].astype(int).sum(axis=2)
    cols = np.nonzero((band < 300).any(axis=0))[0]
    return int(round(cols.mean())) + lo if len(cols) else x


def on_minimap_bar(x, y):
    """True if a click at (x, y) would land on the minimap instead of the game: the collapsed minimap's title bar at the
    top left, or, pinned, its open panel at the bottom right (owner, 2026-11-15: ch5 FM1's top-left shop, ChaseBank's
    at (195, 15), was skipped as under the title bar while the minimap was pinned at the bottom right)."""
    if PINNED:
        return x >= PINNED_PANEL[0] and y >= PINNED_PANEL[1]
    return x < MINIMAP_BAR[0] and y < MINIMAP_BAR[1]


FULL_EDGE_MIN_ROWS, FULL_EDGE_MIN_MATCH = 5, 0.95   # the "full" icon cut off at the top edge: rows showing, match
FULL_EDGE_SIGN_Y = 12   # only for a sign point this close to the top edge


def sign_is_full(frame, x, y):
    """True if the sign clicked at (x, y) shows the red "full" slot icon (a shop holds 3 visitors)."""
    full = SLOT_ICONS[2]
    area = frame[max(0, y - 20):y + 25, max(0, x - 25):x + 115]
    if area.shape[0] < full.shape[0] or area.shape[1] < full.shape[1]:
        return False
    if cv2.minMaxLoc(cv2.matchTemplate(area, full, cv2.TM_CCOEFF_NORMED))[1] >= 0.85:
        return True
    if sign_is_full_at_left_edge(frame, x, y):
        return True
    # A sign cut off at the top edge: only the icon's lowest rows show, starting at the very top
    # (a full shop's double-click opens its owner's CHARACTER INFO instead: FM8, 2026-10-09).
    if y > FULL_EDGE_SIGN_Y:
        return False   # (not a sign at the top edge: a full icon there is another shop's)
    top = frame[:full.shape[0] + 2, max(0, x - 25):x + 115]
    for cut in range(1, full.shape[0] - FULL_EDGE_MIN_ROWS + 1):
        scores = cv2.matchTemplate(top[:full.shape[0] - cut + 2], full[cut:], cv2.TM_CCOEFF_NORMED)[:2]
        if scores.max() >= FULL_EDGE_MIN_MATCH:
            return True
    return False


FULL_LEFT_MIN_COLS = 4   # the "full" icon cut off at the left edge: fewest of its columns showing (3 red + 1 white
                         # in ch12 FM1, 2026-10-09)
FULL_LEFT_SIGN_X = 10    # only for a sign point this close to the left edge
FULL_LEFT_MIN_RED = 5    # strongly red pixels the matched part must hold (so a few plain columns can't match)


def sign_is_full_at_left_edge(frame, x, y):
    """A sign cut off at the left edge whose last slot icon, cut off at x=0, is the red "full" one:
    only the icon's right-most columns show, starting at the very left (like the top-edge check in
    sign_is_full). Two full shops at the edge were recorded not_opened because of this (ch12 FM1 at
    (4, 496), ch1 FM10 at (4, 537), 2026-10-09)."""
    if x >= FULL_LEFT_SIGN_X:
        return False
    full = SLOT_ICONS[2]
    top = max(0, y - 20)
    band = frame[top:y + 25, :full.shape[1] + 2]
    if band.shape[0] < full.shape[0]:
        return False
    for cut in range(1, full.shape[1] - FULL_LEFT_MIN_COLS + 1):
        part = full[:, cut:]
        scores = cv2.matchTemplate(band[:, :part.shape[1] + 2], part, cv2.TM_CCOEFF_NORMED)[:, :3]
        _, best, _, (mx, my) = cv2.minMaxLoc(np.nan_to_num(scores))
        if best >= FULL_EDGE_MIN_MATCH:
            seen = band[my:my + part.shape[0], mx:mx + part.shape[1]].astype(int)
            red = (seen[..., 2] >= 200) & (seen[..., 1] <= 130) & (seen[..., 0] <= 130)
            if red.sum() >= FULL_LEFT_MIN_RED:
                return True
    return False


# ---------- which shop opened: its title against the signs' text ----------
# A double-click can open the shop next door, and a window that opens late belongs to the click before.
# Each sign's board text is read when the room is looked at; the title of the shop that opened (read
# exactly by the reader) says which sign it is. Audit of 2026-10-09: 603 of the 615 logged titles
# matched the board read at their spot with this box; the rest were boards not wholly on screen.
SIGN_TEXT_BOX = (-22, -50, 112, -12)   # a sign's board text, from its sign point (x0, y0, x1, y1)
SIGN_TEXT_MIN_CHARS = 4    # fewer letters read on a board say nothing about which shop it is
TITLE_MISMATCH = 0.4       # a title scoring under this against its sign's text isn't that shop's
TITLE_CLEAR_MATCH = 0.8    # ... and is another sign's only if it scores this against that one
TITLE_RUNNER_UP = 0.6      # while no third sign scores this much (two alike boards: can't tell)
TITLE_PREFIX_MIN = 8       # a board text this long may be cut off (the board's end, or the box's)
# Letters the sign font and OCR mix up (a board of "SSSSSSSSSSSS" read as "888888888888", 2026-10-09).
_FOLD = str.maketrans({"0": "o", "1": "i", "l": "i", "|": "i", "!": "i", "5": "s", "8": "s", "$": "s"})


def sign_text(frame, point):
    """The OCR'd text of the sign board above a sign point, or None when the board isn't wholly on
    screen: under the top bar (the minimap's title and the announcement get read instead: "Hidden
    Street : Free Market", "+ WORLD"), or cut off at the left edge."""
    x, y = point
    x0, y0, x1, y1 = x + SIGN_TEXT_BOX[0], y + SIGN_TEXT_BOX[1], x + SIGN_TEXT_BOX[2], y + SIGN_TEXT_BOX[3]
    if y0 < TOP_BAR_H or x0 < 0 or y1 > frame.shape[0]:
        return None
    # As sr.ocr_text, but with the engine for small strips: ~35 ms a board instead of ~400 ms, and as
    # good (on the saved room shots, 2026-10-09: the same verdicts but one, a title of only symbols).
    big = cv2.resize(frame[y0:y1, x0:min(x1, frame.shape[1])], None, fx=sr.OCR_SCALE, fy=sr.OCR_SCALE,
                     interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE)   # margin keeps spaces between words
    res, _ = sr.ocr_small(big)
    return " ".join(r[1] for r in (res or [])).strip()


def _norm(text):
    return re.sub(r"[^a-z0-9|!$]", "", (text or "").lower()).translate(_FOLD)


def title_score(board, title):
    """How well a sign board's text matches a shop title (0..1), or None if either has no letters.
    The board shows the title's start (a long one is cut off), and the reader can miss a title's
    first letters (a picture over the title box's left end): both are allowed for, only for texts
    long enough that a short word can't match a long title by chance ("cheap" is not "CHEAP CHEAP
    CHEAP"), or a board the game marked cut off ("..")."""
    b, t = _norm(board), _norm(title)
    if not b or not t:
        return None
    best = difflib.SequenceMatcher(None, b, t).ratio()
    cut = re.search(r"(\.\.|…)\s*$", board) is not None   # the game's own mark: "Gems.." for "Gems, Equips, ..."
    if (cut or len(b) >= TITLE_PREFIX_MIN) and len(t) > len(b):
        best = max(best, difflib.SequenceMatcher(None, b, t[:len(b)]).ratio())
    if len(t) >= TITLE_PREFIX_MIN and len(b) > len(t):
        best = max(best, max(difflib.SequenceMatcher(None, b[i:i + len(t)], t).ratio()
                             for i in range(len(b) - len(t) + 1)))
    return best


WORD_MATCH = 0.7   # every word on a board this close to a word of the title: the board is that shop's


def word_score(board, title):
    """How well every word (3+ letters) read on a board matches some word of the title (0..1: the worst
    board word's best match), or None. The sign's lettering can come out of OCR as fragments in another
    order ('HILNG BNG' for "equip, etc, BING CHILLING", Knowl, 2026-10-10: 0.77, where the whole-text
    score is 0.36): only used to accept a shop at its own sign, never to move it to another."""
    words = lambda t: [w for w in (re.sub(r"[^a-z0-9]", "", x).translate(_FOLD) for x in (t or "").lower().split())
                       if len(w) >= 3]
    b, t = words(board), words(title)
    if not b or not t:
        return None
    return min(max(difflib.SequenceMatcher(None, w, u).ratio() for u in t) for w in b)


def judge_title(title, own, others):
    """Which sign the shop that opened belongs to, from its title: ("own", None) for the sign clicked
    (also whenever that can't be told: its board unread or too short, or the title matches it well
    enough), ("other", spot) when it clearly doesn't match the clicked sign and clearly matches one
    other sign (and no third), else ("doubt", None). own: the clicked sign's board text (None if
    unread); others: {spot: board text or None} for the room's other signs. Saved room shots of
    2026-10-09: of 1,027 logged scans (573 with a readable board), none moved and 2 in doubt, both
    balloons whose board really showed other text than the shop's title. OCR noise on a board
    must never make a shop look like another one: only a clear match elsewhere moves it."""
    if own is None or len(_norm(own)) < SIGN_TEXT_MIN_CHARS or len(_norm(title)) < SIGN_TEXT_MIN_CHARS:
        return "own", None   # (a title of symbols, "~~~0.0~~~", can't be matched either)
    score = title_score(own, title)
    if score is None or score >= TITLE_MISMATCH or (word_score(own, title) or 0.0) >= WORD_MATCH:
        return "own", None
    ranked = sorted(((title_score(text, title) or 0.0, spot) for spot, text in others.items()
                     if text is not None and len(_norm(text)) >= SIGN_TEXT_MIN_CHARS), reverse=True)
    if ranked and ranked[0][0] >= TITLE_CLEAR_MATCH and (len(ranked) < 2 or ranked[1][0] < TITLE_RUNNER_UP):
        return "other", ranked[0][1]
    return "doubt", None


SAME_SELLER_MIN = 0.8   # seller names this alike (an unverified read of a name) can be the same shop
REMEMBERED_DAYS = 1     # how far back a shop's spot in the room is remembered (remembered_spot)


def remembered_spot(db, scan, channel, room, location, clicked, crawl_id):
    """The click point of the sign where this shop stood on its latest earlier visit to this room, when that
    is another sign found now: the click opened the shop next door. A shop stands at the same spot on every
    visit (the character arrives at the same place), so this tells it even where no board can be read
    (2026-10-10, ch10 FM8: both signs above the screen; the click at LittleTuan's sign opened ZweiLast's
    shop, which had stood at the other sign on both earlier visits, and was saved at LittleTuan's spot).
    Same shop: the same seller (or an alike name, read unverified) and the same title; a seller who
    relisted elsewhere under another title isn't taken for it. None when not known or it's this sign."""
    sa, title = (scan["seller"] or "").lower(), scan["title"]
    for seller, shop_title, sx, sy in db.execute(
            "SELECT seller, shop_title, sign_x, sign_y FROM scans WHERE channel = ? AND room = ? AND sign_x IS NOT NULL "
            "AND crawl_id IS NOT ? AND julianday(scanned_at) > julianday('now') - ? "
            "ORDER BY julianday(scanned_at) DESC, id DESC", (channel, room, crawl_id, REMEMBERED_DAYS)):
        sb = (seller or "").lower()
        if not (sa and sa == sb or difflib.SequenceMatcher(None, sa, sb).ratio() >= SAME_SELLER_MIN):
            continue
        if (title_score(shop_title, title) or 0.0) < TITLE_CLEAR_MATCH:
            return None   # its latest visit had another title: relisted, maybe elsewhere
        here = location.get(clicked, clicked)
        if abs(here[0] - sx) <= SAME_BOOTH_PX and abs(here[1] - sy) <= SAME_BOOTH_PX:
            return None   # this sign's own shop
        return next((q for q, (ix, iy) in location.items()
                     if abs(ix - sx) <= SAME_BOOTH_PX and abs(iy - sy) <= SAME_BOOTH_PX), None)
    return None


def same_shop(a, b):
    """Is scan a the same shop as scan b (both read in this crawl)? The same seller (whatever the
    capitals); or a seller name this alike (a misread name) with a matching title or the same items;
    or the same title and the same item list. (A name alone that's only alike isn't enough: two
    sellers with alike names in one room would skip the second's shop.) Both read from the game server's data: by the
    seller's id alone (2026-11-17 13:16, ch5 FM20: "EastNoLose" and "EastNoLose17", both titled "1", were taken for
    one shop and EastNoLose's reading was dropped)."""
    if a.get("seller_id") is not None and b.get("seller_id") is not None:
        return a["seller_id"] == b["seller_id"]
    sa, sb = (a["seller"] or "").lower(), (b["seller"] or "").lower()
    if sa and sa == sb:
        return True
    items = lambda s: [it["item_name"] for it in s["items"]]
    same_items = bool(a["items"]) and items(a) == items(b)
    same_title = _norm(a["title"]) == _norm(b["title"]) and len(_norm(a["title"])) > 0
    if difflib.SequenceMatcher(None, sa, sb).ratio() >= SAME_SELLER_MIN:
        if same_items or (title_score(a["title"], b["title"]) or 0) >= TITLE_CLEAR_MATCH:
            return True
    return same_title and same_items


# The crawl's quick checks (owner, 2026-11-23: "build all 4 and test it"): on the Linux PC a whole-screen search for the
# shop window takes ~170 ms and one for a game message box ~94 ms, run on every check (py-spy of the live runner: a third
# of each shop's ~1.7 s). The shop window opens in the same place every time (sr.find_anchor), so the crawl looks there,
# and over the whole screen once every QUICK_FULL_EVERY_S, and for a message box only after POPUP_AFTER_S.
QUICK_FULL_EVERY_S = 0.35   # a shop opens ~0.18 s after the double-click: most opens are seen before the first whole look
POPUP_AFTER_S = 0.25        # "The room is full." comes with the server's answer, ~0.2 s after the click
QUICK_POLL_S = 0.02         # between quick checks (each a screenshot, ~30 ms, and a ~1 ms match)
CHAR_INFO_EVERY = 5         # the crawl looks for a Character Info box before every this-many-th click, as well


def wait_for_shop(hwnd, open_, timeout=3.0, quick=False, left_after=None):
    """Wait until a shop window is open (open_=True) or closed (open_=False). While waiting for one
    to open, a game message box (e.g. "The room is full.") means it won't: returns "popup" at once.
    quick (the crawl's own opens and closes, once the window's place is known): the window looked for only where it
    opens (a window gone from there is closed), the whole screen every QUICK_FULL_EVERY_S, a message box after
    POPUP_AFTER_S. left_after (time.time() of the Esc or the LEAVE STORE click, waiting for the close): the client's
    leave since then (C 0x181 action 3, sent as the window closes) is closed too, the screen not needed (owner,
    2026-11-29: packets first, the screen as the fallback; a recording without the client's side: the screen alone)."""
    import packet_shop
    feed = packet_shop.FEED if left_after is not None and not open_ else None
    start = time.time()
    end, full_due = start + timeout, start + QUICK_FULL_EVERY_S
    while time.time() < end:
        try:
            if feed is not None and feed.visits_seen and feed.left_since(int(left_after * 1e9), 0):
                return True
        except OSError:
            feed = None
        frame = sr.grab(hwnd)
        if sr.is_blank(frame):   # the game drew nothing: no telling whether a shop is open
            time.sleep(0.05)
            continue
        local = quick and sr._LAST_ANCHOR[0] is not None and time.time() < full_due
        anchor = sr.find_anchor(frame, local_only=local)
        if not local:
            full_due = time.time() + QUICK_FULL_EVERY_S
        if (anchor is not None) == open_:
            return anchor if open_ else True
        if open_ and (not quick or time.time() - start >= POPUP_AFTER_S) and popup_ok_button(frame) is not None:
            return "popup"
        time.sleep(QUICK_POLL_S if quick else 0.05)
    return None


CHARACTER_INFO = cv2.imread(os.path.join(sr.ROOT, "templates", "character_info_title.png"))
CHARACTER_INFO_X = (300, 8)   # its blue X button, from the title bar's top-left
# The title bar in two pieces a player's round medal / pet icon doesn't cover (it covers "INFO" on some players: the
# whole bar scored 0.72 and the window stayed open, blocking room 11's shops, Mac 2026-10-12 06:14): the blue X at
# the right end, and the word "CHARACTER" at the left, Windows' or the Mac's (the Mac draws its letters a little
# differently: 0.86 with Windows' word, 1.00 with its own). Only the word's first 45 px ("CHARACT"): a medal can
# also cover its "R" (desk1 2026-10-12 08:52: 0.86 / 0.87 on 70 px and the window stayed open; 1.00 on 45 px, and
# nothing else on screen above 0.63).
CHARACTER_INFO_XBOX = CHARACTER_INFO[:, 290:]
CHARACTER_INFO_WORD_W = 45
CHARACTER_INFO_WORDS = [CHARACTER_INFO[:, :CHARACTER_INFO_WORD_W]] + [
    t[:, :CHARACTER_INFO_WORD_W]
    for t in [cv2.imread(os.path.join(sr.ROOT, "templates", "character_info_left_mac.png"))] if t is not None]


def character_info_at(frame):
    """The CHARACTER INFO window's title bar top-left (x, y) if one is open, else None."""
    score, loc = sr.best_match(frame, CHARACTER_INFO, 0.9)   # (the whole screen's best, for less CPU)
    if score >= 0.9:
        return loc
    _, score, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(frame, CHARACTER_INFO_XBOX, cv2.TM_CCOEFF_NORMED))
    x, y = bx - 290, by
    if score < 0.9 or x < 0:
        return None
    strip = frame[y:y + CHARACTER_INFO.shape[0], x:x + CHARACTER_INFO_WORD_W]   # (the word: on that bar, at its left end)
    if strip.shape[:2] != CHARACTER_INFO_WORDS[0].shape[:2]:
        return None
    best = max(float(cv2.matchTemplate(strip, w, cv2.TM_CCOEFF_NORMED).max()) for w in CHARACTER_INFO_WORDS)
    return (x, y) if best >= 0.9 else None


def close_character_info(hwnd):
    """Close a player's CHARACTER INFO window (a double-click that lands on a player standing in front
    of a sign opens it; it stays open across rooms and blocks clicks on the shops behind it): click
    its blue X. True if one was open (and is closed now)."""
    closed = False
    for _ in range(3):
        frame = sr.grab(hwnd)
        at = character_info_at(frame)
        if at is None:
            return closed
        x, y = at
        print("      a CHARACTER INFO window is open: closing it (its X)")
        sr.click(hwnd, x + CHARACTER_INFO_X[0], y + CHARACTER_INFO_X[1], jitter_x=1)
        closed = True
        time.sleep(0.3)
    return closed


SCREEN_CLEAR = [None]   # (mouse presses, pauses) when a room's start last saw no CHARACTER INFO, message box or shop window
# open. CHARACTER INFO (a click on a player) and a shop window (a double-click on a sign) open only from a click, and a
# room start with no press and no pause since needs no look for them: the three looks were ~30% of the runner's CPU,
# every room, and found nothing in 39 rooms of 12-12's logs (2026-12-12, linux-B :7). A message box can come without a
# click: looked for before the room's first click (_crawl_room) (owner, 2026-12-12: "what can be fundementally cut in terms of runner scraper logic that still results in the same scrape data").


def _screen_state():
    """What SCREEN_CLEAR compares: the presses and pauses so far (a new object, equal to nothing, where presses aren't
    counted)."""
    presses = getattr(sr.gio, "MOUSE_PRESSES", None)
    return (presses[0], sr.PAUSES) if presses is not None else object()


AFTER_BUY = False   # set by buyer.buy_row: a buy was tried in the open shop (Esc no longer leaves it)


def _leave_by_middle(hwnd, anchor):
    """A click on LEAVE STORE's exact middle, without Esc first, up to three times: after a stack bought through its
    quantity box (2026-10-11) Esc + a click anywhere on the button failed twice in a row, and this then closed the
    shop."""
    for attempt in range(3):
        frame = sr.grab(hwnd)
        anchor = (None if sr.is_blank(frame) else sr.find_anchor(frame)) or anchor
        t = time.time()
        sr.click(hwnd, anchor[0] + LEAVE_STORE[0], anchor[1] + LEAVE_STORE[1], jitter_x=4, jitter_y=2)   # (near it)
        if wait_for_shop(hwnd, open_=False, left_after=t) is not None:
            if attempt:
                print(f"      closed by LEAVE STORE's middle (try {attempt + 1})")
            return True
    return False


LAST_LEAVE = [None]   # (time.time() of the client's last leave, from the recording: close_by_packet)


def close_by_packet(hwnd, t_opened):
    """Close the shop just read from the server's messages: Esc once the window has surely opened, the client's leave
    (C 0x181 action 3) confirming it. False when no leave came (the caller closes it the screen way, leave_shop)."""
    import packet_shop
    time.sleep(max(0.0, PACKET_CLOSE_SETTLE_S - (time.time() - t_opened)))
    t_esc = time.time()
    sr.press_key("esc")
    left = packet_shop.FEED.left_since(int(t_esc * 1e9), PACKET_LEAVE_WAIT_S) if packet_shop.FEED is not None else []
    if left:
        LAST_LEAVE[0] = left[0] / 1e9   # (the next click is timed from it: PRESS_AFTER_LEAVE)
        return True
    print("      note: no leave from the client after Esc: closing the screen way")
    return False


def close_read_shop(hwnd, via_packets, t_opened):
    """Close a shop the crawl just read: True by Esc and the client's leave (close_by_packet), False the screen way
    (leave_shop), None when it's still open. After a buy in it (AFTER_BUY) never Esc: the buy's boxes took the keyboard
    from the shop window, so Esc opened the game's menu at the lower right and the first click on LEAVE STORE only
    closed that menu (Brahma, ch31 FM1, 2026-12-09 20:02, owner: "when it finished buy the esc was pressed or something
    and a menu in the lower right popped up"; 9 such closes that day, each right after a buy): LEAVE STORE's middle at
    once, as the fast buy's leave does."""
    if via_packets and not AFTER_BUY and close_by_packet(hwnd, t_opened):
        return True
    return False if leave_shop(hwnd, quick=True) else None


def leave_shop(hwnd, quick=False):
    """Close the open shop: press Esc (no mouse movement needed); if the shop is still open after
    about a second, click LEAVE STORE instead. Twice, before giving up. A black screenshot says
    nothing about whether a shop is open, so it never counts as closed. After a buy attempt
    (AFTER_BUY) LEAVE STORE's middle is clicked first (owner, 2026-10-11). quick (the crawl): after Esc, the window
    gone from where it was is closed (wait_for_shop's quick)."""
    global AFTER_BUY
    after_buy, AFTER_BUY = AFTER_BUY, False
    frame = sr.grab(hwnd)
    if sr.is_blank(frame):
        print("      the screen is black; can't tell whether a shop is open")
        return False
    anchor = sr.find_anchor(frame)
    if anchor is None:
        return True
    if after_buy:
        # (not Esc: tried again 2026-11-24, test order 78, owner: "just press esc instead of clicking the leave shop
        #  button": after a buy's boxes the shop window no longer has the keyboard, Esc left it open and the next
        #  click on the button was lost too)
        if _leave_by_middle(hwnd, anchor):
            return True
        print("      the shop is still open after LEAVE STORE's middle (3 tries, after a buy)")
    for attempt in range(2):
        t = time.time()
        sr.press_key("esc")
        if wait_for_shop(hwnd, open_=False, timeout=1.2, quick=quick and not attempt, left_after=t) is not None:
            return True
        frame = sr.grab(hwnd)
        anchor = (None if sr.is_blank(frame) else sr.find_anchor(frame)) or anchor
        # Anywhere on the LEAVE STORE button (it's ~70x14), not always its middle.
        t = time.time()
        sr.click(hwnd, anchor[0] + LEAVE_STORE[0] + random.randint(-18, 18), anchor[1] + LEAVE_STORE[1] + random.randint(-3, 3))
        if wait_for_shop(hwnd, open_=False, left_after=t) is not None:
            return True
        print(f"      the shop is still open after Esc and LEAVE STORE (try {attempt + 1})")
    return not after_buy and _leave_by_middle(hwnd, anchor)


def park_zone():
    """The client box below the current FM room's bottom floor (PARK_TOP), or None outside a known room 1-20."""
    import room_mover
    room = room_mover.known_location()
    if not isinstance(room, int) or not 1 <= room <= 20:
        return None
    return PARK_X[0], PARK_TOP["A" if room in PARK_LAYOUT_A else "B"], PARK_X[1], PARK_BOTTOM


def park_point():
    """Where the cursor parks now (client px): in an FM room anywhere in park_zone, most often just under the floor
    and near the middle; elsewhere in ROOM_PARK."""
    z = park_zone()
    if z is None:
        x0, y0, x1, y1 = ROOM_PARK
        return random.randint(x0, x1), random.randint(y0, y1)
    x0, y0, x1, y1 = z
    return (min(x1, max(x0, round(random.gauss(PARK_MID_X, PARK_SPREAD[0])))),
            min(y1, y0 + round(abs(random.gauss(0, PARK_SPREAD[1])))))


def parked(cx, cy):
    """Whether a cursor at client (cx, cy) is parked already: in the room's park_zone or in ROOM_PARK."""
    return any(x0 <= cx <= x1 and y0 <= cy <= y1 for x0, y0, x1, y1 in filter(None, (park_zone(), ROOM_PARK)))


def park_for_room_shot(hwnd, settle=True):
    """Glide the cursor off every sign: below the room's bottom floor (park_point), or over the status bar's name
    outside a room. settle False: no pause after the glide (the end of a room, before leaving: no screenshot follows;
    owner, 2026-11-23: "see where that delays the process"; the pause cost ~0.13 s a room)."""
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = sr.gio.cursor_pos()
    if parked(cx - left, cy - top):
        return   # (already there: parked when the last room was done; owner, 2026-11-15: one glide, not two)
    x, y = park_point()
    sr.move_mouse(left + x, top + y)
    if settle:
        time.sleep(random.uniform(0.15, 0.25))


# ---------- looking at the room ----------
LOOKS = 3                 # looks per round, combined: an effect or a chat bubble can cover a sign for a moment
BLANK_LOOK_TRIES = 3      # black looks (after grab's own wait for a picture) before a round gives up
RELOOK_WAIT_S = 2.5       # before looking at the room again when a round found too few shops
RELOOK_FRACTION = 0.5     # too few: none, or under this share of the room's last complete crawl's count
STILL_THERE_MIN_SHARE = 0.75   # signs (still to visit) found again where they were, for the view to be the same
LATE_SHOP_WAIT_S = 0.7    # after wait_for_shop gave up: a shop window that opens later still belongs to this click
# With the game server's messages (packet_shop): a shop opens in 0.15-0.6 s; one the server hasn't answered by then won't
# (owner, 2026-11-15: "you take too long after each attempt to open shop and it doesn't open ... that time should be
# reduced": ~4.5 s each); one it has opened gets its window waited for a little longer
SHOP_OPEN_WAIT_FAST_S, LATE_SHOP_WAIT_FAST_S, OPENED_WINDOW_WAIT_S = 0.8, 0.25, 1.0
# ... but not always: the server can answer later (2026-11-23 13:54:29, FM1's first click: oorg's shop opened ~1.5 s after
# the press, was taken as not opened, left open, closed unread before the next click and read again at the end; owner:
# "it wasn't full i saw the shop open"). So with the server's messages, its answer is awaited up to this long after the
# click (the press done) before the click counts as not opened (the window then as above). 1.8 s, 1.0 s past
# SHOP_OPEN_WAIT_FAST_S (owner: "lets give it the extra time as you originally planned. but can you check how long is
# the shortest extra time"): of 2,757 visits on 2026-11-23 (each tied to its click by the seller), the server answered
# later than 0.8 s 2.7%, 1.3 s 0.8%, 1.5 s 0.5%, 1.8 s 0.22%, and past that only 6 at 2.5-3.25 s; 10 clicks sent no
# visit at all (they wait the whole 1.8 s).
SERVER_ANSWER_S = 1.8
# With the client's visits recorded (packet_shop.visit_since; owner, 2026-11-23: "we need to fix all misses ... fix all
# the issues outstanding"): a click that sent no visit within VISIT_SENT_S missed the sign (2026-11-23: top-row signs
# with a 2-3 px strip showing, missed twice each, every try waiting the whole grace): other spots are tried at once
# (other_spots); a click that sent one is answered, up to SERVER_ANSWER_VISITED_S (3,300 of 3,300 visits that day,
# the slowest 3.25 s).
VISIT_SENT_S = 0.3
SERVER_ANSWER_VISITED_S = 3.5
REFUSAL_BOX_WAIT_S = 0.6   # the server refused a visit: its message box, drawn as the answer comes, waited for this long
# Packet-driven visits (owner, 2026-11-23: "packet driven open and close ... of course i want a fall back to non-packet
# version"; "minimize that to zero if possible"): with the client's visits recorded, a shop counts as open when the
# server's header and item list are in (no screenshots while waiting), is read from them with no screenshot
# (packet_shop.scan shot=False), and is closed with Esc, the client's own leave (C 0x181 action 3) confirming it. Any
# step that doesn't come: the screen way, as before. False: the screen way throughout.
PACKET_DRIVEN = True
PREMOVE = True   # (packet-driven) the cursor moved to the next shop while the server answers this one (False: as before)
# The pre-move glide's length: as slow as it can be and still rest on the point before the server's answer (owner,
# 2026-11-23: "slow it down just to the point where all shops never wait"). 5 min on :7, 114 shops: the glide took
# 0.13 s and ended 0.63 s before the item list; from its start to the list at least 0.35 s, 0.41 s for 99% of shops.
# 0.30 s x 0.85-1.15 = 0.26-0.35 s. (The glide runs before the answer is waited for: a longer one would delay the read.)
PREMOVE_GLIDE_S = 0.30
PACKET_CLOSE_SETTLE_S = 0.08   # after the item list is in, before Esc (the client opens the window as it reads them)
PACKET_LEAVE_WAIT_S = 0.4      # the client's leave follows Esc within a frame or two
PACKET_SERVER_CLOSE_WAIT_S = 1.5   # the server's close follows the leave in 0.18-0.91 s (2026-11-23, 39 closes)
# The next click after a close, timed from the client's own leave (owner, 2026-11-23: "minimum wait time between shop
# close confirmation and next shop open click"; "based on packet information so its not an arbitary wait"). The
# server's close isn't what the game waits for (a visit sent before it opened the shop 282 of 282 times that day); the
# game ignores a click for a moment after its window closes (pressed ~0.05 s after the leave: 16 of 47 sent no visit).
# So the first press waits PRESS_AFTER_LEAVE[0] after the leave, learnt as it goes: a click there that sends no visit
# adds PRESS_STEP_UP_S, every PRESS_EASE_EVERY clicks that do take off PRESS_STEP_DOWN_S, within PRESS_AFTER_LEAVE_RANGE.
PRESS_AFTER_LEAVE = [0.20]          # (mutable: learnt over the run; 0.20: a visit at ~0.38 s, under the 0.57 s before)
PRESS_AFTER_LEAVE_RANGE = (0.05, 0.45)
UP_AFTER_LEAVE_S = 0.40   # the room's exit Up after the last shop's leave: the game ignores it before (see the room's end)
PRESS_STEP_UP_S, PRESS_STEP_DOWN_S, PRESS_EASE_EVERY = 0.05, 0.01, 20
SHOP_OPEN_WAIT_S = 2.0    # a shop opens 0.18 s after the double-click (median; p90 0.20 s, slowest 1.41 s of 72, desk2
                          # 2026-10-11): a click that opened nothing waited 3 + 1.5 s before going on


def look_round(hwnd):
    """Look at the room LOOKS times (~0.3 s apart) and combine what's found. Returns {"shops": sign
    points to double-click, in visiting order; "location": each one's sign point (a booth found by its
    counter, or a balloon by its tail, stands for its sign); "board_clicks", "tail_clicks"; "seen_in":
    the frame each shop was first found in (to read its board); "frame": the last look}. None if every
    look came out black: grab() gives up waiting for a picture after sr.BLANK_WAIT_S and returns the
    black frame, which finds no shops, and a room that "has no shops" counts as completely crawled."""
    shops, identities, board_clicks, tail_clicks, seen_in = [], [], {}, {}, {}
    frame, last_look, looks, blanks = None, 0.0, 0, 0
    while looks < LOOKS:
        # At least ~0.3 s apart, so a passing effect has moved; finding the shops in the previous
        # look already takes most of that, so there's little or no extra waiting.
        time.sleep(max(0.0, last_look + random.uniform(0.25, 0.35) - time.time()))
        last_look = time.time()
        shot = sr.grab(hwnd)
        if sr.is_blank(shot):
            blanks += 1
            print(f"  note: a look at the room came out black ({blanks} of at most {BLANK_LOOK_TRIES}); not used")
            if blanks >= BLANK_LOOK_TRIES:
                break
            continue
        looks += 1
        frame = shot
        for x, y in find_shops(frame):
            me = STANDS_FOR.get((x, y), (x, y))
            if all(abs(x - sx) > SAME_SHOP_PX or abs(y - sy) > SAME_SHOP_PX for sx, sy in shops) and \
                    all(abs(me[0] - ix) > SAME_BOOTH_PX or abs(me[1] - iy) > SAME_BOOTH_PX for ix, iy in identities):
                shops.append((x, y))
                identities.append(me)
                seen_in[(x, y)] = frame
                if (x, y) in BOARD_CLICKS:
                    board_clicks[(x, y)] = BOARD_CLICKS[(x, y)]
                if (x, y) in TAIL_CLICKS:
                    tail_clicks[(x, y)] = TAIL_CLICKS[(x, y)]
    if frame is None:
        return None
    # Where each shop stands: its sign's point. The character always arrives at the same spot in a
    # room, so the same shop is at the same place on every visit; that's how a closed shop is told apart.
    return {"shops": in_visit_order(shops), "location": dict(zip(shops, identities)), "board_clicks": board_clicks,
            "tail_clicks": tail_clicks, "seen_in": seen_in, "frame": frame}


# ---------- the room from the game server's messages (packet_shop; owner, 2026-11-15) ----------
# "the skip screen look and click spots right from messages packets": entering a room, the server sends each shop's
# number, title and where its owner stands. A sign's click point is the owner's place minus the room view's offset
# (the character arrives at the same spot, so the view is the same on every visit: two layouts, rooms 1-6/13-15 and
# 7-12/17-18 on 2026-11-15's crawls; 97% of 2,149 signs within 2 px, the rest cut off at the left edge). The offset is
# learned per room from screen looks; a room is then crawled from the messages and one screenshot (the coins checked
# only around each expected point), and looked at on screen as before whenever anything is unsure.
VIEWS_PATH = os.path.join(sr.ROOT, "room_views.json")   # {room: [dx, dy, signs agreeing, when]} (this PC's view)
VIEW_TOL = (3, 30)        # a sign found on screen belongs to an owner within this (x, y) of the offset: x within a pixel or
                          # two; y loosely, booths and balloons stand at other heights over their owners (ch8 FM8,
                          # 2026-11-15: -16 and +10 px from the room's offset; with 12 px two signs weren't matched and
                          # were added again from the server's list, each opened three times). A sign is ~50 px tall:
                          # no two in one column within 30 px
VIEW_MIN_SIGNS = 3        # signs agreeing on an offset, at least, to learn it (and half of those that can agree)
COIN_SEARCH = (3, 30)     # around an expected click point, how far its coins are looked for (y: VIEW_TOL's)
SAME_COLUMN = (6, 40)     # a sign found within this (x, y) of where the server puts a shop is that shop's
SAME_SIGN_RIGHT = 80      # ... and one at its height up to this far right of it (a sign cut off at the left edge is
                          # clicked on what shows: the screen's point for it lies inside the sign, 58 px right of its
                          # coins in ch8 FM17 and FM11; neighbouring signs stand 120 px or more apart)
EDGE_SIGN_RIGHT = 115     # ... for a point at the left edge (x < 20): up to this (77-103 px for 36 such signs read
                          # 2026-11-15; two signs both cut off at the left can't stand at one height)


def _inside(px, qx):
    """Could a sign point at x px belong to the sign whose coins the server puts at x qx (at the same height)?"""
    return -SAME_COLUMN[0] <= px - qx <= (EDGE_SIGN_RIGHT if px < 20 else SAME_SIGN_RIGHT)
PACKET_FRAMES = 3         # screenshots ~0.3 s apart at most, for coins hidden a moment (an effect, a chat bubble)
KNOWN_ASK_S = 5            # the longest a room waits for the server's answer (known_shops)
KNOWN_HOURS = 24          # a shop read within this (same channel, seller and shop number) isn't opened again


def _views():
    try:
        with open(VIEWS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _view_key(room):
    """The room's key in VIEWS_PATH: an upstairs room entered without its jump (no shop on its top row) has the camera
    lower, another view ("<room>-low")."""
    import room_mover
    return f"{room}-low" if room in room_mover.JUMP_ROOMS and not room_mover.JUMPED.get(room, True) else str(room)


def view_offset(room):
    """The room's learned offset (dx, dy): click point = owner's place - offset; None if not learned."""
    v = _views().get(_view_key(room))
    return None if not v else (v[0], v[1])


def _agree(owners, points, off):
    """{point: owner id} for the points with an owner within VIEW_TOL of point + offset, nearest first, one each."""
    out, taken = {}, set()
    pairs = sorted((abs(ox - off[0] - px) + abs(oy - off[1] - py), (px, py), oid) for oid, (ox, oy) in owners.items()
                   for px, py in points if abs(ox - off[0] - px) <= VIEW_TOL[0] and abs(oy - off[1] - py) <= VIEW_TOL[1])
    for _, p, oid in pairs:
        if p not in out and oid not in taken:
            out[p] = oid
            taken.add(oid)
    return out


def learn_view(room, view, points):
    """From a screen look's sign points and the server's list: the offset most signs agree on, saved when
    VIEW_MIN_SIGNS or more (and at least half of the points) agree. Returns (dx, dy) or None."""
    owners = {oid: (s["x"], s["y"]) for oid, s in view.items() if s.get("x") is not None}
    if not owners or not points:
        return None
    O = np.array(list(owners.values()), float)
    P = np.array(points, float)
    cands = (O[:, None, :] - P[None, :, :]).reshape(-1, 2)          # every owner-sign pair's offset
    pred = O[None, :, None, :] - cands[:, None, None, :]           # (cand, owner, 1, 2) - sign points
    near = (np.abs(pred[..., 0] - P[None, None, :, 0]) <= VIEW_TOL[0]) & \
           (np.abs(pred[..., 1] - P[None, None, :, 1]) <= VIEW_TOL[1])
    support = near.any(axis=2).sum(axis=1)
    best = int(np.argmax(support))
    # (a room with a shop or two: its offset is taken when it's another room's, learned from VIEW_MIN_SIGNS or more:
    #  the rooms share two layouts)
    layouts = [v[:2] for v in _views().values() if v[2] >= VIEW_MIN_SIGNS]
    a_layout = any(abs(cands[best][0] - lx) <= VIEW_TOL[0] and abs(cands[best][1] - ly) <= VIEW_TOL[1]
                   for lx, ly in layouts)
    if support[best] < len(points) / 2 or (support[best] < VIEW_MIN_SIGNS and not a_layout):
        return None
    pairs = _agree(owners, [tuple(p) for p in points], tuple(cands[best]))
    dx = int(round(float(np.median([owners[o][0] - p[0] for p, o in pairs.items()]))))
    dy = int(round(float(np.median([owners[o][1] - p[1] for p, o in pairs.items()]))))
    views = _views()
    if views.get(_view_key(room), [None, None])[:2] != [dx, dy]:
        print(f"  room view learned: Free Market {room}'s signs are at the owners' places - ({dx}, {dy}) "
              f"({len(pairs)} signs agree)")
    views[_view_key(room)] = [dx, dy, len(pairs), datetime.now().astimezone().isoformat(timespec="seconds")]
    try:
        tmp = VIEWS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(views, f, indent=1, sort_keys=True)
        os.replace(tmp, VIEWS_PATH)
    except OSError as e:
        print(f"  note: the room view couldn't be saved ({e})")
    return dx, dy


def known_shops(db, channel, view, log=print):
    """{owner id: (sign_x, sign_y, scanned_at)} of the listed shops read before: the same channel, seller and shop number
    within KNOWN_HOURS, a usable reading (owner, 2026-11-15: "we don't open the stores of any stores that we already went
    in ... relist you will visit like usual": a relisted shop has a new number). Read by this PC (its database) or by
    any other (the server's /api/known_shops; owner, 2026-11-15: "they all share the same database and save time not
    rescraping previously scrapped data"); without the server, this PC's own only."""
    out = {}
    for oid, s in view.items():
        row = db.execute("SELECT sign_x, sign_y, scanned_at FROM scans WHERE channel = ? AND seller_id = ? AND shop_id = ? "
                         "AND source = 'server' AND excluded IS NULL AND complete IS NOT 0 AND sign_x IS NOT NULL "
                         # (a reading saved without a spot can't stand for the shop in the offers views: opened again)
                         "AND julianday(scanned_at) > julianday('now') - ? / 24.0 ORDER BY id DESC LIMIT 1",
                         (channel, oid, s["shop_id"], KNOWN_HOURS)).fetchone()
        if row:
            out[oid] = row
    rest = {oid: s for oid, s in view.items() if oid not in out}
    if rest:
        try:
            import sync_client
            if sync_client.configured():
                shops = ",".join(f"{oid}:{s['shop_id']}" for oid, s in rest.items())
                got = sync_client.get(sync_client.load_config(), f"/api/known_shops?channel={channel}"
                                      f"&hours={KNOWN_HOURS:g}&shops={shops}", timeout=KNOWN_ASK_S)
                for oid, (x, y, at, machine) in got.get("known", {}).items():
                    if int(oid) in rest:
                        out[int(oid)] = (x, y, at)
        except (Exception, SystemExit) as e:   # noqa: BLE001  (the server out of reach: this PC's own readings only)
            log(f"  (the other PCs' readings couldn't be asked: {type(e).__name__}: {e}; this PC's own only)")
    return out


def coin_near(frame, point):
    """The click point of the sign whose coins are within COIN_SEARCH of `point` (find_shops' point: coins' top-left
    + (10, 7)), or None."""
    # (a box past the top or left edge: its part on screen; ch13 FM6, 2026-11-15: the box began above the top, the
    #  coins at (243, 15) weren't looked for, and the click went 20 px under the sign twice)
    x0, y0 = max(0, point[0] - 10 - COIN_SEARCH[0]), max(0, point[1] - 7 - COIN_SEARCH[1])
    best = None
    for coin in COINS:
        crop = frame[y0:point[1] - 7 + COIN_SEARCH[1] + coin.shape[0], x0:point[0] - 10 + COIN_SEARCH[0] + coin.shape[1]]
        if crop.shape[0] < coin.shape[0] or crop.shape[1] < coin.shape[1]:
            continue
        _, score, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(crop, coin, cv2.TM_CCOEFF_NORMED))
        if score >= COIN_MIN_MATCH and (best is None or score > best[0]):
            best = (score, (x0 + lx + 10, y0 + ly + 7))
    return None if best is None else best[1]


def in_plain_view(point, shape):
    """A click point whose sign shows whole: not at the screen's edges, the minimap's title bar or the status bar."""
    x, y = point
    h, w = shape[:2]
    return 10 <= x <= w - 60 and TOP_BAR_H + 7 <= y <= h - 50 and not on_minimap_bar(x, y)


EDGE_SIGN_REACH = 109  # a sign reaches this far right of its click point (balloons ~97 px, booths' roofs ~118: ch13 FM13
                       # 'Stuff' at (-106, 484) showed its roof's tip at x 0-13, and was left out at 95)
EDGE_CLICK_UP = 37     # ... where a sign cut off at the left edge is double-clicked, this far above it: a booth's roof tip
                       # (FM13: y 440-454 for 484; ch35 FM2 'cheap slop' at (-90, 482): roof y 440-478), a balloon's
                       # board (from 46 above its click point to 11 below)


BALLOON_REACH = 89     # a balloon sign reaches this far right of its click point; past it only a booth's roof shows
EDGE_WARM_MIN = 8      # ... and is seen: warm pixels (red over blue by 40+: a yellow, pink or wooden roof) at the left
                       # edge by the click (FM13's booth tip 37, FM2's 60; ch? FM4's balloon at -112, not showing: 0,
                       # clicked twice for nothing, 2026-11-15)


EDGE_BALLOON_UP = 17   # a balloon cut off at the left edge is double-clicked this far above its point: its board's middle
                       # (owner, 2026-11-23: "the click on pixel that show on cut off shops shouldn't miss"; at y-37 the
                       # click landed 0-5 px under a balloon's top border, or on it: 36 of 311 such clicks missed past x -60;
                       # the failed ones' boards spanned 41-44 above their point to 6-20 below)


def edge_click(point, shape, frame=None, kind=None):
    """Where to double-click a sign whose click point is off the screen's left edge but whose board reaches into it:
    x 1, its board's height. None when it doesn't reach in, that height is off the playfield, or (frame given) it is
    further out than a balloon reaches and no booth's roof shows there."""
    x, y = point
    if not -EDGE_SIGN_REACH + 3 <= x < 10:
        return None
    # (a balloon, by its store permit, or any sign whose balloon would reach in: its board's middle; past a balloon's
    #  reach only a booth's roof can show, at its tip)
    cy = y - (EDGE_BALLOON_UP if kind == "balloon" or (kind is None and x >= -BALLOON_REACH) else EDGE_CLICK_UP)
    if not TOP_BAR_H + 3 <= cy <= shape[0] - 50 or on_minimap_bar(1, cy):
        return None
    if x < -BALLOON_REACH and kind == "balloon":
        return None   # (nothing of a balloon reaches in from there)
    if x < -BALLOON_REACH and frame is not None:
        a = frame[max(0, cy - 10):cy + 11, 0:4].astype(int)
        if int(((a[..., 2] - a[..., 0]) > 40).sum()) < EDGE_WARM_MIN:
            return None
    return 1, cy


def _agree_inside(owners, points, off, taken):
    """{point: owner id} for sign points that didn't match an owner exactly (a sign cut off at the left edge is clicked
    inside it): the one owner not taken whose sign starts at the point's height, a few px left to SAME_SIGN_RIGHT left
    of it (ch40 FM8, 2026-11-15: RedTomato's sign at (8, 518), its coins at (-50, 528), unmatched; its shop was taken
    for another sign's by an old spot and that sign, the bottom-right one, was never opened)."""
    out = {}
    for px, py in points:
        cands = [oid for oid, (ox, oy) in owners.items() if oid not in taken and oid not in out.values()
                 and _inside(px, ox - off[0]) and abs(py - (oy - off[1])) <= SAME_COLUMN[1]]
        if len(cands) == 1:
            out[(px, py)] = cands[0]
    return out


def server_verdict(ids, view, clicked, got, outcome):
    """Whose sign the shop that opened (its owner: got) is, from the server's list, or None when the list can't tell
    (no list, the seller not on it): ("own", None) this sign's; ("other", point) that found sign's (not read yet);
    ("elsewhere", None) another listed seller's whose sign wasn't matched, while this sign is someone else's: saved
    without a spot. Never a guess from a board's text or an old spot when the server can tell (owner, 2026-11-15: "that
    shouldn't happen ever"; ch40 FM8: an old spot put RedTomato's shop at another sign, whose own shop never opened)."""
    if got is None or view is None:
        return None
    mine = next((q for q, o in ids.items() if o == got), None)
    if mine is not None:
        if mine == clicked:
            return "own", None
        return ("other", mine) if outcome[mine][0] != "logged" else None   # (read already: the duplicate check's)
    if got not in view:
        return None
    return ("own", None) if ids.get(clicked) is None else ("elsewhere", None)


def not_found_on_screen(owners, off, matched, found_at, frame, kinds=None):
    """[(click point, where to double-click, owner id)] for the shops the server lists ({owner: its place}) that no sign
    found on screen (found_at: their points and stand-in points) is: by where the server puts them (a sign hidden in
    every look, or cut off at the left edge with a corner showing; 2026-11-15, ch35 FM2 'cheap slop'). Never where a
    found sign stands: at its height (SAME_COLUMN's y), from a few px left to SAME_SIGN_RIGHT right of it (the
    screen's points for signs cut off at the left edge lie inside them; ch8 FM8, FM11 and FM17: shops added again were
    opened three times)."""
    out = []
    for oid, (ox, oy) in owners.items():
        if oid in matched:
            continue
        q = (ox - off[0], oy - off[1])
        if in_plain_view(q, frame.shape):
            q = coin_near(frame, q) or q
            click = (q[0] - 10 + BOARD_FROM_COINS[0], q[1] - 7 + BOARD_FROM_COINS[1])
        else:
            click = edge_click(q, frame.shape, frame, (kinds or {}).get(oid))
            if click is None:
                continue
        if any(_inside(a, q[0]) and abs(q[1] - b) <= SAME_COLUMN[1] for a, b in found_at):
            continue
        out.append((q, click, oid))
    return out


# The packet path's signs at the top and right edges (owner, 2026-11-23: "Yes, build it"). On 2026-11-19, 754 of 1,966
# rooms were looked at on screen for a sign at the screen's edge: 688 the top row of the upstairs rooms (its balloons
# above the screen, only a tail or the coins' last rows showing; booths by their counter) and 54 at the right edge
# (coins at x 1314-1349 showing, the board cut off).
TOP_STRIP_H = 120   # a top-row sign's parts that show lie in this strip (tails at y 0-34, booth counters at y 50-90)
RIGHT_COINS_X = 12  # a sign point at least this far from the right edge: its coins show, though its board is cut off


def at_top(point, shape):
    """A sign point under the top bar or above the screen, across the screen's width (the top row of the upstairs
    rooms: only parts of its signs show)."""
    return 10 <= point[0] <= shape[1] - RIGHT_COINS_X and point[1] < TOP_BAR_H + 7


def coins_in_view(point, shape):
    """in_plain_view, or a sign at the right edge whose coins still show (it is clicked on its coins: click_spot)."""
    x, y = point
    return 10 <= x <= shape[1] - RIGHT_COINS_X and TOP_BAR_H + 7 <= y <= shape[0] - 50 and not on_minimap_bar(x, y)


def top_signs(frame):
    """The signs find_shops sees in the frame's top strip: [(point to double-click, its sign's point, board click, tail
    click, found by)] (a balloon found by its "tail", or a booth by its "counter", stands for its sign: STANDS_FOR;
    else its "coins")."""
    points = find_shops(frame[:TOP_STRIP_H])
    return [(p, STANDS_FOR.get(p, p), BOARD_CLICKS.get(p), TAIL_CLICKS.get(p),
             "tail" if p in TAIL_CLICKS else "counter" if p in STANDS_FOR else "coins") for p in points]


TOP_FOUND_BY = {"balloon": ("tail", "coins"), "booth": ("counter", "coins"), None: ("tail", "counter", "coins")}


def top_match(signs, point, taken, kind=None):
    """The top_signs entry whose sign stands where the server puts `point` (SAME_COLUMN; a point above the screen
    counts as at y 3, where find_shops puts a cut-off sign), found the way its kind shows (packet_shop.sign_kind: a
    balloon by its tail or coins, a booth by its counter or coins), nearest first; None if none is free."""
    x, y = point[0], max(3, point[1])
    cands = [(abs(s[1][0] - x) + abs(s[1][1] - y), s) for s in signs if s[0] not in taken and s[4] in TOP_FOUND_BY[kind]
             and abs(s[1][0] - x) <= SAME_COLUMN[0] and abs(s[1][1] - y) <= SAME_COLUMN[1]]
    return min(cands)[1] if cands else None


def packet_look(hwnd, room, view, known):
    """The room's shops from the server's list and one screenshot (look_round's dict, plus "ids": {point: owner id}),
    or (None, why) when the screen has to be looked at instead: the room's view not learned, a shop to open without a
    place or at the screen's edge (left, bottom, or a top-row sign whose tail, coins or counter isn't seen), or its
    coins not where expected after PACKET_FRAMES screenshots."""
    import packet_shop
    off = view_offset(room)
    if off is None:
        return None, "this room's view isn't learned yet"
    expect = {}
    for oid, s in view.items():
        if s.get("x") is None:   # (2% of 2026-11-15's messages: a layout not known; it stays so for that owner)
            return None, f"the message for {s['title']!r} has no place in it"
        expect[oid] = (s["x"] - off[0], s["y"] - off[1])
    if len(set(expect.values())) < len(expect):
        return None, "two shops at one point"
    frame, found, edge = None, {}, {}
    top, top_seen = {}, {}   # a top-row shop: its top_signs entry, and the frame it was seen in
    todo = [oid for oid in expect if oid not in known]
    for n in range(PACKET_FRAMES):
        if n:
            time.sleep(random.uniform(0.25, 0.35))
        shot = sr.grab(hwnd)
        if sr.is_blank(shot):
            continue
        frame = shot
        strip = None
        for oid in todo:
            if oid in edge or oid in top:
                continue
            if at_top(expect[oid], frame.shape):
                # (its tail, its coins' last rows or its booth's counter, as the screen look finds them; not seen in
                #  any screenshot: the screen look, below)
                strip = top_signs(frame) if strip is None else strip
                m = top_match(strip, expect[oid], {t[0] for t in top.values()}, packet_shop.sign_kind(view[oid]))
                if m is not None:
                    top[oid], top_seen[oid] = m, frame
                continue
            if not coins_in_view(expect[oid], frame.shape):
                # (cut off at the left edge: clicked on the part that shows, by where the server puts it; a sign off
                #  the left edge with nothing showing can't be clicked, from here or by the screen look: left out)
                e = edge_click(expect[oid], frame.shape, frame, packet_shop.sign_kind(view[oid]))
                if e is None and expect[oid][0] < 10 and TOP_BAR_H + 3 <= expect[oid][1] - EDGE_CLICK_UP <= frame.shape[0] - 50:
                    edge[oid] = None
                    continue
                if e is None:
                    return None, f"{view[oid]['title']!r} is at the screen's edge"
                edge[oid] = e
                continue
            if oid not in found:
                q = coin_near(frame, expect[oid])
                if q is not None:
                    found[oid] = q
        if len(found) + len(edge) + len(top) == len(todo):
            break
    if frame is None:
        return None, "every screenshot came out black"
    unseen_top = [oid for oid in todo if at_top(expect[oid], frame.shape) and oid not in top]
    if unseen_top:
        return None, f"{view[unseen_top[0]]['title']!r} is at the screen's edge (top row, not seen)"
    todo = [oid for oid in todo if oid not in edge and oid not in top]
    if 2 * len(found) < len(todo):
        # (most coins where expected: the view is right, and a sign hidden a moment, by a player in front, an effect
        #  or a chat bubble, is clicked where it stands; the shop that opens is checked by its owner's id)
        missing = [view[o]["title"] for o in todo if o not in found]
        return None, f"{len(missing)} of {len(todo)} signs not where expected ({', '.join(map(repr, missing[:3]))})"
    if len(found) < len(todo):
        print(f"  note: {len(todo) - len(found)} of {len(todo)} signs hidden (coins not seen): clicked where they stand")
    unseen = [oid for oid, e in edge.items() if e is None]
    if unseen:
        print(f"  note: {len(unseen)} shop(s) off the left edge with nothing showing: not clickable from here "
              f"({', '.join(repr(view[o]['title']) for o in unseen)})")
    if top:
        print(f"  note: {len(top)} top-row sign(s) found at the top edge by their tail, coins or counter")
    edge = {oid: e for oid, e in edge.items() if e is not None}
    points = {oid: top[oid][0] if oid in top else found.get(oid, p) for oid, p in expect.items() if oid not in unseen}
    shops = in_visit_order(list(points.values()))
    clicks = {p: (p[0] - 10 + BOARD_FROM_COINS[0], p[1] - 7 + BOARD_FROM_COINS[1]) for p in shops
              if p[1] - 7 + BOARD_FROM_COINS[1] >= 3}
    clicks.update({points[oid]: e for oid, e in edge.items()})
    # (a top-row sign is clicked as the screen look would: its board, else its coins or tail tip, or its booth's counter)
    for oid, (p, _, board, _, _) in top.items():
        clicks.pop(p, None)
        if board is not None:
            clicks[p] = board
    location = {p: p for p in shops}
    location.update({p: sign for p, sign, _, _, _ in top.values()})
    seen_in = {p: frame for p in shops}
    seen_in.update({top[oid][0]: f for oid, f in top_seen.items()})
    return {"shops": shops, "location": location, "board_clicks": clicks,
            "tail_clicks": {p: tail for p, _, _, tail, _ in top.values() if tail is not None}, "seen_in": seen_in,
            "frame": frame, "ids": {p: oid for oid, p in points.items()}}, None


def relook_needed(found, previous):
    """Should the room be looked at again? found: shops this look found; previous: shops_found of the
    room's last complete crawl on this channel (None if there's none). No shops at all, or under half
    of last time: a look while the game drew a black or half-drawn frame, or with the camera still low
    (the upstairs rooms' jump on arrival is pressed blindly while the room fades in), would otherwise
    count as a complete visit that found the shops gone."""
    if found == 0:
        return True
    return previous is not None and found < RELOOK_FRACTION * previous


def previous_found(db, channel, room):
    """shops_found of the room's latest complete crawl on this channel, or None."""
    row = db.execute("SELECT shops_found FROM crawls WHERE channel = ? AND room = ? AND finished_all = 1 "
                     "ORDER BY julianday(started_at) DESC, id DESC LIMIT 1", (channel, room)).fetchone()
    return row[0] if row else None


def share_still_there(points, found, tol=SAME_SHOP_PX):
    """The share of points (1.0 if there are none) with a found point within tol pixels each way."""
    if not points:
        return 1.0
    return sum(any(abs(x - fx) <= tol and abs(y - fy) <= tol for fx, fy in found) for x, y in points) / len(points)


def recheck_after_pause(hwnd, room, remaining):
    """After a pause (someone used the PC: they could have moved the character, changed the map or
    the window), is it still the same room seen the same way? Reads the room's name again and finds the
    shops again: most of the signs still to visit must be where they were. None if so, else why not."""
    import room_mover
    where = room_mover.map_name_now(hwnd, expect=room)
    if where != room:
        return f"the map now reads {where!r}, not room {room}"
    park_for_room_shot(hwnd)
    found = []
    for k in range(2):
        if k:
            time.sleep(0.3)
        shot = sr.grab(hwnd)
        if not sr.is_blank(shot):
            found += find_shops(shot)
    share = share_still_there(remaining, found)
    if share < STILL_THERE_MIN_SHARE:
        return f"only {share:.0%} of the {len(remaining)} signs still to visit are where they were"
    return None


_F10 = []            # F10 pressed since the current crawl started: stop after the current shop
_F10_LISTENER = []   # one keyboard listener per process. One started per room and never stopped piled up
                     # (~100 keyboard hooks an hour on --repeat, each one slowing every key event: audit 2026-10-09).


def listen_for_f10():
    if _F10_LISTENER and not _F10_LISTENER[0].is_alive():
        _F10_LISTENER.clear()   # (its X connection ended with the display, restart_everything: a new one)
    if not _F10_LISTENER:
        from pynput import keyboard
        listener = keyboard.Listener(on_press=lambda k: _F10.append(1) if k == keyboard.Key.f10 else None)
        listener.daemon = True
        listener.start()
        _F10_LISTENER.append(listener)
    _F10.clear()


INTERRUPT = None          # the money account (room_mover): a function, True when a buy order waits: leave the room now
LAST_INTERRUPTED = False  # the last crawl_room was left early for a buy order
LATE_SHOPS = [0]   # shops the server listed only after the last crawl_room's list was read (room_mover crawls the
                   # room once more for them before leaving)
LAST_CRAWL = [None]   # (db, crawl id, owners listed) of the last crawl_room saved as complete: shops_left_behind


def shops_left_behind(room):
    """After leaving `room`: the shops the server listed there that the last complete crawl's list lacked, their
    players come while we walked out (2026-11-26 08:08, :6 channel 38 room 5: 8 listed, 14 more 2 s after entering,
    the crawl over in 1 s and saved as complete). That crawl is no longer complete (it would count them as closed);
    returns how many (0: none, or not known)."""
    last, LAST_CRAWL[0] = LAST_CRAWL[0], None
    import packet_shop
    shops = packet_shop.left_room_shops(room) if last is not None else None
    if not shops:
        return 0
    db, crawl_id, listed = last
    missed = [o for o in shops if o not in listed]
    if missed:
        db.execute("UPDATE crawls SET finished_all = 0 WHERE id = ?", (crawl_id,))
        db.commit()
    return len(missed)
SPACE_CHECK = None        # the pre-shop (room_mover; money_swap.space_check): called with (hwnd, db, room, look) right after
                          # the room is looked at, before any shop: may open our store there (money_swap.ShopTime) or try
                          # its spots and come back to the entrance (SpaceTried); None: nothing


class SpaceTried(Exception):
    """The pre-shop tried the room's free store spots and none took: back at its entrance, the room crawled from a fresh
    look (room_mover)."""
TARGET_NEAR_PX = 40       # a buy order's shop: the sign found within this of the sign point the order was seen at


def _noticed():
    import orders
    return orders.noticed_note()


def skip_ids(view, shops):
    """The room's shop numbers for the skip rule (store.report_room_spots' ids): by the game server's list `view` when
    there is one; without it (packets off) none for a room the screen look found no shop in, the room known empty, and
    None (unknown: every pass) for one with shops. (Owner, 2026-12-09: "lets add skipping when packets are off for
    fully empty rooms": 13:10-13:50 that day, the packets off after the patch, 73-83% of the fleet's room visits were
    to empty rooms.)"""
    if view is not None:
        return [int(s["shop_id"]) for s in view.values()]
    return None if shops else []


def crawl_room(hwnd, db, room=None, targets=None, empty=False):
    """Find every shop in the room and scan it (see _crawl_room). While crawling, all-black
    screenshots are waited out rather than read. targets: buy orders (orders.py): only their shops. empty: the game
    server listed no shop in the room (room_mover.enter_room): only saved, as a complete crawl that found none."""
    LAST_CRAWL[0] = None
    if empty:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        cid = db.execute("INSERT INTO crawls (started_at, finished_at, channel, room, shops_found, shops_logged, "
                         "shops_failed, finished_all, server_shop_count, server_shops, shops_known) "
                         "VALUES (?, ?, ?, ?, 0, 0, 0, 1, 0, '[]', 0)", (now, now, sr.CHANNEL, room)).lastrowid
        db.commit()
        LAST_CRAWL[0] = (db, cid, set())
        try:   # (the server learns the room stands empty: its free spots, and 0 shops for the skip rule)
            import store
            store.report_room_spots(sr.CHANNEL, room, [], stores=[], setup=[], ids=[])
        except Exception:   # noqa: BLE001  (a report that fails never stops a crawl)
            pass
        return
    sr.SKIP_BLANK = True
    sr.SCAN_INTERRUPT = INTERRUPT if targets is None else None   # (a shop is left mid-list for a buy order)
    try:
        return _crawl_room(hwnd, db, room, targets)
    finally:
        sr.SKIP_BLANK = False
        sr.CURRENT_SIGN = None
        sr.SCAN_INTERRUPT = None


def aim_at(x, y, cx, cy, board_click, tail_clicks, frame):
    """The exact point the sign at (x, y) is double-clicked at, its wobble chosen: (x, y, margin, drift)."""
    if (x, y) in tail_clicks:
        # Only the bottom of a balloon and its tail show (its sign above the screen): click
        # the balloon's message box, a few rows at the top edge, without up/down wobble
        # (it could leave the game's window there).
        tx, ty = tail_clicks[(x, y)]
        return tx + random.randint(-6, 6), ty, sr.MOUSE_MARGIN, 1
    if x < 10:
        # A sign cut off at the left edge shows only ~5 pixels: click inside them, no sideways
        # wobble; on its board if known (its slot icons are buttons that don't open the shop).
        # (x 1, the cursor let that near the edge: the sliver is x 0-3, and the usual 3-px margin put the click
        #  at x 3-5, just right of it; owner, 2026-11-15, FM4: "the clicker was just a little too right")
        edge_y = board_click[1] if board_click is not None and board_click[1] >= 3 else y
        return 1, edge_y + random.randint(-2, 2), 1, 0
    if (cx, cy) == (x, y) and y <= TIP_Y:
        # Only the tip of a balloon's tail shows at the top edge (its balloon above the screen): a few pixels,
        # narrowing downwards, so clicked in its middle one row from the edge, without wobble (owner,
        # 2026-11-17, ch39 FM7, a tip at (371, 0-4): "it was reachable you just needed to click near the tip";
        # the usual wobble, kept 3 px off the edge, missed it twice)
        return tip_x(frame, x), 1, 1, 0
    return cx + random.randint(-4, 4), max(3, cy + random.randint(-2, 2)), sr.MOUSE_MARGIN, 2


def order_click(hwnd, room, o):
    """Where a buy order's shop is double-clicked by the server's list of the room and one screenshot, as the crawl
    clicks it (packet_look; aim_at's (x, y, margin, drift)): the one shop with the order's title. A sign at the top or
    left edge is opened by its tail, coins, counter or sliver, not at the place saved with its scan (test order 73,
    2026-11-24: the sign point (394, 3) opened nothing; owner: "how did you get the data from that shop??"). None: not
    told (no server data, the room's view not learned here, no shop or several with that title)."""
    import packet_shop
    view = packet_shop.room_view(room)
    # (the shop by its owner's account number, the room list's own key, when the order has it (from the shop's header
    #  packet, buyer.py): exact, whatever the titles; owner, 2026-12-06: "build it for packet data only", order 1655,
    #  two "stuff" shops in one room. An order from a screen read: by the title, as before)
    sid = o.get("seller_id")
    oids = ([sid] if sid in (view or {}) else []) if sid is not None else [
        oid for oid, v in (view or {}).items() if v["title"] == o.get("title")]
    # (only the order's shop has to be seen where the server puts it: every other shop counted as known; order 124,
    #  2026-11-25: another shop's sign cut off in the top row ('Malaysia Boleh') sent NINANONA's to the slow way)
    look, why = (packet_look(hwnd, room, view, {oid: None for oid in view if oid not in oids}) if len(oids) == 1
                 else (None, "no server list of this room" if not view else None))
    p = next((p for p, oid in look["ids"].items() if oids == [oid]), None) if look else None
    if p is None:
        print(f"  fast buy: the server's list doesn't place {o.get('title')!r}: "
              + (why or (f"its owner's shop isn't in the room's list" if sid is not None else
                         f"{len(oids)} shop(s) with that title")))
        return None
    board = look["board_clicks"].get(p)
    cx, cy = click_spot(p, board, look["frame"].shape[1])
    return aim_at(p[0], p[1], cx, cy, board, look["tail_clicks"], look["frame"])


def retry_worth(outcome):
    """A failed buy worth one more try in the same shop (owner, 2026-10-15): a game message, a box left open, a total
    read wrong, no box, an error. Not: bought, the row sold (greyed: sold out), a skip by the rules ("not bought: ..."),
    buying stopped, not enough mesos (the partner gets it: room_mover's hand-on)."""
    import buyer
    o = outcome or ""
    return not (o == "bought" or o.startswith("not bought") or "sold before the click" in o or "buying stopped" in o
                or buyer.out_of_mesos(o))


REACTED_AT = [0.0]   # (time.time()) a buy trip's reaction to a shop opening, made from the server's answer (shop_answer)


def shop_answer(hwnd, t0, timeout=SHOP_OPEN_WAIT_S):
    """After a double-click on a sign at t0 (time.time()): the shop window's anchor, "popup" (refused: its message box
    up) or None. The server's answer first (owner, 2026-11-26: "everything that can be packeted be done as a primary"):
    no visit sent (the click missed the sign): None at once; refused: its box waited for; opened: the window waited
    for. The screen alone when the recording has no visits. On a buy trip the reaction to the shop opening (sr.react)
    starts at the server's item list, while the window draws, not once it's seen drawn (owner, 2026-12-04: "buy from
    shops packet list": the window came ~0.15-0.2 s after the list); buy_in_shop then doesn't react again
    (REACTED_AT)."""
    import packet_shop
    f = packet_shop.FEED
    if f is None or not f.fresh() or not f.visits_seen:
        return wait_for_shop(hwnd, open_=True, timeout=timeout)
    since = int(t0 * 1e9)
    if not f.visit_since(since, VISIT_SENT_S):
        return None
    if f.opened_since(since, SERVER_ANSWER_VISITED_S):
        if sr.rush():
            sr.react()
            REACTED_AT[0] = time.time()
        return wait_for_shop(hwnd, open_=True, timeout=OPENED_WINDOW_WAIT_S)
    if f.refused_since(since):
        end = time.time() + REFUSAL_BOX_WAIT_S
        while time.time() < end and popup_ok_button(sr.grab(hwnd)) is None:
            time.sleep(0.03)
        return "popup"
    return wait_for_shop(hwnd, open_=True, timeout=QUICK_FULL_EVERY_S)   # (no answer: one last look)


def next_order(todo, feed):
    """The order bought next in this shop (todo: in the list's order): always the one expected to make the most, the
    list's order breaking a tie (owner, 2026-12-04: "we should go for the best deal first always", after order 1125: we
    were alone, took slot 1's Pink Sweater (27,758) first, and a buyer who came in 0.8 s after us took slot 2's Beaded
    Cross Earrings (68,560) about 0.13 s before our buy would have reached the server). Until then the list's order while
    alone, the most first only with someone else in the shop (2026-12-01). feed: kept for the callers."""
    return max(todo, key=lambda o: o.get("expected_profit") or 0)   # (max keeps the first of equals: the list's order)


TOP_UPS = 3   # more_here asked at most this many times in one shop visit


def more_here(o0, trip):
    """In the shop of order o0 with its orders bought: the ones made for that same shop since our claim (owner,
    2026-12-07: "if its in one shop you always complete buying in that one shop"; Illusionists left TwilySpark's shop
    at 00:35:35 with 6 of its 12 listings bought, the other 6's orders made a second after our claim, and walked out and
    back in for them: 4.7 s, every one of them 7.6 s later), claimed now (orders.claim, this shop only) and added to the
    trip (its batch, reported with it). [] at once when the poll knows of none open. What this visit doesn't take (an
    old server's answer for another shop or room, one the buy rule declines, a test order, more than our mesos cover)
    goes to orders.LATER, the next trip's, through the usual checks there."""
    import buyer
    import orders
    import traders
    if not orders.pending():
        return []
    key = lambda o: (o.get("channel"), o.get("room"), str(o.get("seller") or "").lower())   # noqa: E731
    got = orders.claim(shop={"channel": o0["channel"], "room": o0["room"], "seller": o0["seller"]})
    go = [o for o in got if key(o) == key(o0) and o.get("slot") and not buyer.is_test_order(o)
          and buyer.order_units(o)[0] != 0]
    if go and buyer.mesos_from_server() and buyer.mesos_confirmed():
        go = traders.split_whole(go, buyer.LAST_MESOS[0])[0]
    rest = [o for o in got if o not in go]
    if rest:
        orders.LATER.append(rest)
    trip.extend(go)
    return go


SHOP_SINCE = [0.0]   # time.time() before the first click on the sign of the shop being read: the buyer's patrol's
#                      buy on the spot finds the shop's list from it (buyer.spot_buy -> buy_in_shop's t0)


def buy_in_shop(hwnd, anchor, shop_orders, t0, room, by_server=None, more=None, after=None):
    """Buy orders' offers in the shop open now (its sign clicked at t0, time.time() before the click), the fast buy's
    way: each order's slot by the server's list of the shop, the list turned to its page one notch at a time, that row
    bought (unread when the server's list has it and the page turn was seen; else the row's reading decides). by_server:
    packet_shop.order_slot's answers when already asked. more: called when the orders in hand are done, for any made
    for this shop since (more_here; up to TOP_UPS times), bought in this same visit from where the list stands. Returns
    the orders it couldn't get to (another seller's shop, the row not the offer, the window gone): the caller reads the
    room for those. after: buy_order_now's (buyer.spot_buy: the order sent after the fact). An order whose offer the
    server's newest list has sold is ended at once, nothing moved or read for it (owner, 2026-12-15, asked for the fix
    that "skips rows the packets already show sold": "Yes, HOME-2 builds it"; order 5414's shop: 0.97 s on two rows sold
    before our first buy, then Cargo Pants lost by ~0.2 s)."""
    import buyer
    import packet_shop
    left_over, sold = [], []
    # Where each order's offer is, by the server's list of this shop (owner, 2026-11-24: "make the process more
    # packet driven. but have a fall back for the ocr version"): (slot index, items left); False: not in this
    # shop; None: no server data, the row read on the screen as before.
    by_server = by_server or {o["id"]: packet_shop.order_slot(t0, o) for o in shop_orders}
    if REACTED_AT[0] < t0:   # (made already from the server's list while the window drew: shop_answer)
        sr.react()   # (a buy trip: the shop seen open first, not the hand off 6 ms after the double-click: order 523)

    def sold_out(o):   # (the server's newest list of this shop, else the one it opened with; not known: False, as before)
        got = by_server[o["id"]]
        return bool(got) and (packet_shop.order_slot(t0, o, newest=True) or got)[1] <= 0

    def end_sold(o):   # (logged now, its picture after the buying: none of it in the way of the next buy)
        print(f"  fast buy: {o['item_name']} slot {o['slot']} (order {o['id']}) is sold by the server's list: skipped, "
              f"{time.time() - t0:.2f}s after the click", flush=True)
        buyer.order_gone(o, "sold before the click (by the server's list of its shop)")
        sold.append(o)

    todo = sorted(shop_orders, key=lambda o: (by_server[o["id"]] or (o["slot"] - 1,))[0])
    unsold = [o for o in todo if not sold_out(o)]
    first = by_server[next_order(unsold, packet_shop.FEED)["id"]] if unsold else None
    if not unsold or (first and first[0] < sr.VISIBLE_ROWS and first[1] > 0):
        # (the first buy on the list's first page by the server's list, unsold: nothing to read, no page to turn, so the
        #  hand goes straight to its row, not to the scrollbar first; owner, 2026-12-01: "the mouse goes to the scroll
        #  bar even when the item to buy is on the first page ... just directly buy")
        f, mark = sr.grab(hwnd), "shown"
    else:
        sr.park_cursor(hwnd, anchor)   # (off the list: the game draws its cursor into the screenshot)
        # (read only once the game shows the cursor there: test order 71's sign was where its row came up, and the
        #  row under the cursor didn't read as the offer, 2026-11-24)
        f, mark = sr.parked_screen(hwnd, anchor)[0], "parked"
    rows = sr.row_images(f, anchor)
    per_page, page = max(1, len(rows)), 0
    on_page = True   # every wheel notch so far seen to move the list: the page shown is page (the row is k % per_page)
    marks = [(mark, time.time())]   # (where the seconds before the row go: printed with the buy)
    tops = 0
    while True:
        if not todo and more is not None and tops < TOP_UPS:   # (the window gone: the loop below hands them on)
            tops += 1
            todo = list(more())   # (made for this shop since our claim: bought now, never a second visit)
            for x in todo:
                by_server[x["id"]] = packet_shop.order_slot(t0, x, newest=True)
            if todo:
                print(f"  fast buy: {len(todo)} more order(s) for this shop since our claim: bought in this visit "
                      f"({', '.join(str(x['id']) for x in todo)})", flush=True)
        if not todo:
            break
        o = next_order(todo, packet_shop.FEED)
        todo.remove(o)
        got = by_server[o["id"]]
        if got is False and packet_shop.opened_seller(t0) == o["seller"]:
            # (the order's own shop, by the server's list, has no such offer: gone before we got here; nothing to look
            #  for on the screen, owner, 2026-11-26: "if packets fully agree then you should buy")
            print(f"  fast buy: {o['seller']}'s shop has no {o['item_name']} at {o['price']:,} by the server's list: "
                  "gone before we got here")
            buyer.order_gone(o, "sold before we got there (the server's list of its shop has no such offer)")
            buyer.miss_shot(hwnd, o["id"], "gone by the server's list")   # (its shop's window on screen)
            continue
        if got is False:   # (another seller's shop opened: the order's shop looked for in the room)
            print(f"  fast buy: the server's list of this shop has no {o['item_name']} at {o['price']:,}; reading the "
                  "room for it")
            left_over.append(o)
            continue
        if sold_out(o):
            end_sold(o)
            continue
        if got:   # (the server's newest list: our buy before this one sold its slot out and moved the rest up; order 1169)
            got = packet_shop.order_slot(t0, o, newest=True) or got
        k = got[0] if got else o["slot"] - 1
        buyer.clear_box(hwnd)   # (a box left by the last buy blocks this one: Esc, never OK)
        if sr.find_anchor(sr.grab(hwnd)) is None:   # (the shop window closed under us: the careful way, for this and the rest)
            print(f"  fast buy: the shop window is gone; reading the room for {len(todo) + 1} order(s)", flush=True)
            left_over += [o] + todo
            break
        want = k // per_page
        while page != want:   # one wheel notch = one page (back up: the most profitable first); wait for the list to
            step = 1 if want > page else -1   # redraw (two grabs alike)
            before, prev, moved = rows, None, False
            # (one notch at a time, each seen to move the list: the server's list then decides the row unread, so the
            #  page shown must be its page; every notch at once (2026-11-24) left a notch not taken to the row's
            #  reading, and that reading lost order 155, 2026-11-26: owner, "if packets fully agree then you should buy")
            sr.scroll_list_down(hwnd, anchor, 1) if step > 0 else sr.scroll_list_up(hwnd, anchor)
            marks.append(("wheel", time.time()))
            for _ in range(25):
                time.sleep(0.04)
                f = sr.grab(hwnd)
                a = sr.find_anchor(f)
                if a is None:
                    continue
                anchor, new = a, sr.row_images(f, a)
                changed = any(p.shape != q.shape or int((abs(p.astype(int) - q).max(axis=2) > 40).sum()) > 8
                              for p, q in zip(before, new))
                if changed and prev is not None and all(p.shape == q.shape and (p == q).all() for p, q in zip(prev, new)):
                    moved = True
                    break
                prev = new
            rows, page, on_page = sr.row_images(f, anchor), page + step, on_page and moved
            marks.append(("page", time.time()))
        if sold_out(o):   # (sold while the page turned)
            end_sold(o)
            continue
        r = k % per_page
        expect = {"item_name": o["item_name"], "price": o["price"], "bundle_size": o["bundle_size"]}
        # (the server's list has the offer in this slot and its page is shown: bought with no reading of the row;
        #  else the row read on the screen as before)
        listed = bool(got) and on_page
        if listed:   # (the server's newest list of this shop, our last buy's included: still unsold now, else the old way)
            now = packet_shop.order_slot(t0, o, newest=True)
            now = got if now is None else now
            listed = bool(now) and now[0] == k and now[1] > 0
        if r >= len(rows) or not (listed or sr.row_is_sold(rows[r]) or buyer.row_matches(rows[r], expect)):
            print(f"  fast buy: slot {o['slot']} isn't {o['item_name']} at {o['price']:,} here; reading the room for it")
            left_over.append(o)
            continue
        t_row = time.time()
        outcome = buyer.buy_order_now(hwnd, anchor, o, r, got[1] if got else sr.read_quantity(rows[r]), room, after=after,
                                      listed=listed)
        print(f"      BUY {outcome}: {o['item_name']} slot {k + 1}{' (server list)' if got else ''}: "
              f"{o['units']} x {o['price'] / o['bundle_size']:,.0f} "
              f"(order {o['id']}, {time.time() - t0:.1f}s after the click; at the row {t_row - t0:.2f}s"
              f"{''.join(f', {n} {t - t0:.2f}s' for n, t in marks)}; buy steps: "
              f"{buyer.steps_text()})", flush=True)
        if retry_worth(outcome):
            # (owner, 2026-10-15: a failed buy doesn't end the visit: the shop's list read again; any of the item
            # left -> bought (as many as are there); then the other orders here; the shop closed only after all)
            if buyer.clear_box(hwnd):
                f = sr.grab(hwnd)
                a = sr.find_anchor(f)
                rows = sr.row_images(f, a) if a is not None else []
                # (what's left by the server's list sent after the try, packet first; the row on the screen when
                #  none came: our buy refused changes nothing)
                now = packet_shop.order_slot(t_row, o, newest=True) if a is not None else None
                if now is not None:
                    still, q = bool(now) and now[0] == k and now[1] > 0, (now[1] if now else 0)
                else:
                    still = r < len(rows) and not sr.row_is_sold(rows[r])
                    q = sr.read_quantity(rows[r]) if still else None
                if a is not None and still:
                    anchor = a
                    print(f"      the shop read again: {o['item_name']} still offered ({q or '?'} left): buying again",
                          flush=True)
                    outcome = buyer.buy_order_now(hwnd, anchor, o, r, q, room, listed=listed and bool(now), after=after)
                    print(f"      BUY {outcome}: {o['item_name']} slot {o['slot']} (order {o['id']}, the second try)",
                          flush=True)
                    buyer.clear_box(hwnd)
                elif a is None:   # (the shop window closed with the message: the careful way reads the room)
                    print(f"      the shop window closed: {o['item_name']} to the careful way (reading the room)",
                          flush=True)
                    left_over.append(o)
                else:
                    print(f"      the shop read again: {o['item_name']} is sold out or gone", flush=True)
        f = sr.grab(hwnd)
        anchor = sr.find_anchor(f) or anchor
        rows = sr.row_images(f, anchor)
    for o in sold:
        buyer.miss_shot(hwnd, o["id"], "sold by the server's list")
    return left_over


def orders_by_server(hwnd, opened, t0, room):
    """The careful way (crawl_room with targets), packets first as the fast buy: in the shop just opened (its sign
    clicked at t0; opened: its window's anchor, if already waited for), buyer.ORDERS's offers the server's list of it
    has are bought by slot (buy_in_shop), and an order its list says is gone from it is ended so; what that can't tell
    stays in buyer.ORDERS for the screen's page-by-page reading, as before (owner, 2026-11-26: "if packets fully agree
    then you should buy"). Returns the shop's seller by the server's list (None: not known)."""
    import buyer
    import packet_shop
    seller = packet_shop.opened_seller(t0)
    answers = {o["id"]: packet_shop.order_slot(t0, o) for o in buyer.ORDERS}
    here = [o for o in buyer.ORDERS if answers[o["id"]] or (answers[o["id"]] is False and o["seller"] == seller)]
    win = (opened if isinstance(opened, tuple) else wait_for_shop(hwnd, open_=True, timeout=OPENED_WINDOW_WAIT_S)) \
        if here else None
    if win is not None:
        # shortcut: an order left to the screen after a page turn is read from the page shown, not the top; that happens
        #  only when a turn wasn't seen to move the list (then it most likely didn't move)
        rest = buy_in_shop(hwnd, win, here, t0, room, by_server=answers)
        buyer.ORDERS[:] = [o for o in buyer.ORDERS if o not in here or o in rest]
    return seller


def fast_order_visit(hwnd, room, batch, trip=None):
    """Buy orders' offers the fastest way (owner, 2026-10-12: "speed up every single aspect from the moment we have a buy
    notice to the buy"): no look at the room: each order's shop is double-clicked at the sign point it was seen at (every
    PC enters a room at the same spot, so the view is the same: a full look matched it within TARGET_NEAR_PX); in the
    shop nothing is read: the list is turned to the order's slot and that row bought if it's the order's offer
    (buyer.buy_order_now; a row sold since is reported so). Nothing is saved (no scan, no crawl). Returns the orders it
    couldn't get to (the shop didn't open there, or that row isn't the offer): the caller reads the room for those.
    Before it leaves a shop, the orders made for it since the claim are bought too (more_here), added to trip (the
    trip's batch: batch itself unless given)."""
    import buyer
    import packet_shop
    import room_mover
    trip = batch if trip is None else trip
    packet_shop.start(lambda *_: None)   # (the server's list of the shop opened: packet_shop.order_slot)
    left_over, by_shop = [], {}
    for o in batch:
        if ((buyer.is_test_order(o) and not buyer.accepts_test_orders()) or o.get("sign_x") is None
                or o.get("sign_y") is None or not o.get("slot") or on_minimap_bar(o["sign_x"], o["sign_y"])):
            left_over.append(o)
        else:
            by_shop.setdefault((o["sign_x"], o["sign_y"]), []).append(o)
    for (x0, y0), shop_orders in by_shop.items():
        x, y = x0, y0
        close_character_info(hwnd)
        if sr.find_anchor(sr.grab(hwnd)) is not None and not leave_shop(hwnd):
            return left_over + [o for os_ in by_shop.values() for o in os_ if o not in left_over]
        # The order's sign point; a sign at the top or left edge, or one that didn't open there: where the server's
        # list of the room puts it (order_click).
        anchor = None
        for by_list in (False, True):
            if not by_list and (y < TOP_BAR_H + 7 or x < 10):
                continue
            if by_list and room in room_mover.JUMP_ROOMS and not room_mover.JUMPED.get(room, True) and view_offset(room) is None:
                # (in without the jump, the sign point missed, and this PC has no "-low" view of the room: the jump now,
                #  and the shop placed by the server's list in the raised view every order used before)
                sr.press_key("shift")
                time.sleep(room_mover.JUMP_SETTLE_S)
                room_mover.JUMPED[room] = True
            # (the sign point a couple of pixels off, as any click: the game's own mouse log had orders 69 and 70
            #  double-click one shop at the very same pixel, 2026-11-24)
            pt = order_click(hwnd, room, shop_orders[0]) if by_list else (x, y, sr.MOUSE_MARGIN, 2)
            if pt is None:
                break
            aim, room_mover.PRE_AIM[0] = room_mover.PRE_AIM[0], None   # (the cursor sent to this sign as the room loaded)
            t0 = time.time()
            if not by_list and aim is not None and aim[2:] == (x, y):
                sr.click(hwnd, aim[0], aim[1], double=True, margin=pt[2], placed=True)
            else:
                sr.click(hwnd, pt[0], pt[1], double=True, jitter_x=pt[3], jitter_y=0 if by_list else 2, margin=pt[2])
            anchor = shop_answer(hwnd, t0)
            if anchor is not None and anchor != "popup":
                x, y = pt[:2]
                break
            dismiss_popup(hwnd)
            close_character_info(hwnd)
            print(f"  fast buy: no shop opened at ({pt[0]}, {pt[1]}) ({anchor or 'nothing'})"
                  + ("" if by_list else "; where the server's list puts it"))
        if anchor is None or anchor == "popup":
            print(f"  fast buy: no shop opened for {shop_orders[0]['seller']!r}; reading the room for it instead")
            left_over += shop_orders
            continue
        print(f"  fast buy: shop at ({x}, {y}) open in {time.time() - t0:.2f}s")
        left_over += buy_in_shop(hwnd, anchor, shop_orders, t0, room,
                                 more=lambda o0=shop_orders[0]: more_here(o0, trip))
        if (x0, y0) == list(by_shop)[-1]:
            buyer.after_buy_pause()   # (nothing left to buy here: the way out at a person's pace)
        leave_shop(hwnd)
    return left_over


def _crawl_room(hwnd, db, room=None, targets=None):
    """room: the room we're in, if the caller already confirmed it (the mover reads it on entering);
    else it's read from the minimap. targets (the money account serving buy orders): only the shops at the orders'
    sign points or with their titles are opened (the crawl is saved as not complete); without, the crawl stops between
    two shops when INTERRUPT says an order waits."""
    global LAST_INTERRUPTED
    LATE_SHOPS[0] = 0
    LAST_INTERRUPTED = False
    t_look = time.time()
    import packet_shop
    import channel
    import room_mover
    import buyer
    sr.BUY_HOOK = buyer.on_page   # the buy check on each page read (buyer.py; live per config.local.json "buy_live")
    packet_shop.start()   # shops read from the game server's messages when client-server's proxy records them
    if channel.STATE["channel"] != sr.CHANNEL:
        raise RuntimeError(f"Not crawling: the channel label ({sr.CHANNEL}) isn't the channel read from the game "
                           f"({channel.STATE['channel']})")
    sr.bring_to_front(hwnd)   # (returns once the game is in front)
    start_looked = SCREEN_CLEAR[0] != _screen_state()   # (a press or a pause since the screen was last seen clear)
    if start_looked:
        close_character_info(hwnd)   # (left open from before, it would block clicks on shops behind it)
        dismiss_popup(hwnd)   # a message box left over from before would block every click
        if not leave_shop(hwnd):
            raise RuntimeError("A shop window is open and LEAVE STORE didn't close it")
        SCREEN_CLEAR[0] = _screen_state()
    if room is None:
        # Read before looking (the room's last complete crawl says how many shops to expect), the
        # mover's strict way: "Free Market <1-11>" read twice alike.
        room = room_mover.map_name_now(hwnd)
        if not isinstance(room, int):
            raise RuntimeError(f"Couldn't read the Free Market room number (map reads {room!r}); not crawling, "
                               "since every scan would be saved without its room")
    elif room_mover.known_location() != room:
        # Paused since the mover confirmed the room (someone had the PC): read it again.
        where = room_mover.map_name_now(hwnd, expect=room)
        if where != room:
            raise RuntimeError(f"Not crawling: expected room {room}, but the map reads {where!r}")
    room_mover.set_location(room)
    if targets is None and INTERRUPT is not None and INTERRUPT():
        print(f"  {time.strftime('%H:%M:%S')} a buy order is waiting: leaving this room before looking at it"
              + _noticed())
        LAST_INTERRUPTED = True
        return
    pauses = sr.PAUSES   # a pause later on (someone used the PC) means checking the room again before going on
    park_for_room_shot(hwnd)   # the game draws its cursor into screenshots: it hid a sign's coins in FM7
    # The server's list of the room's shops (packet_shop). A buy-order visit (the fast buy couldn't place or open its
    # shop) looks on screen for where to click, the list telling whose each sign is (the order's shop by its title; no
    # shop counts as read before).
    view = packet_shop.room_view(room)
    known = {} if view is None or targets is not None else known_shops(db, sr.CHANNEL, view)
    look, why = packet_look(hwnd, room, view, known) if view is not None and targets is None else (None, None)
    if look is not None:
        # The list is the server's (read once its batches settled: VIEW_SETTLE_S), also when it's well under the room's
        # last complete crawl: the screen shows only shops the server sent (icbc 2026-11-26, 53 such rooms looked at on
        # screen, ~2.2 s each: the look found what the list had in every one, and the list never grew meanwhile; owner,
        # 2026-11-27: packets first). None with other players on the minimap is still looked at on screen.
        if not view and room_mover.other_players(look["frame"]) > 0:
            look, why = None, "the server lists no shops, but the minimap shows other players"
    if look is not None:
        print(f"  the room from the server's list: {len(view)} shops, {len(known)} read before "
              f"({time.time() - t_look:.2f}s)")
    else:
        if why:
            print(f"  looking at the room on screen: {why}")
        look = look_round(hwnd)
        if look is None:
            raise RuntimeError("Every look at the room came out black; not crawling (a room that seems empty "
                               "would count as completely crawled)")
        # (the server's list again after the look: one read too early has grown by now; it stayed in use as it was,
        #  saved as the room's list and deciding which shops were read before: 2026-11-22 10:24, 10 of 22 listed and 13
        #  shops read before opened again; code review)
        grown = packet_shop.room_view(room, wait_s=0) if view is not None else None
        if grown is not None and grown.keys() != view.keys():
            view, known = grown, (known_shops(db, sr.CHANNEL, grown) if targets is None else {})
        previous = previous_found(db, sr.CHANNEL, room)
        # (no shop found and no other player on the minimap: an empty room, no second look; owner, 2026-11-12: "if you see
        # no red dot ... skip that room"; the second look cost ~4 s of an empty room's 5)
        empty = not look["shops"] and room_mover.other_players(look["frame"]) == 0
        if empty:
            print("  note: no other player on the minimap: an empty room, not looked at again")
        # (no second look when every shop the server lists was found: an upstairs room entered without its jump has
        #  fewer in view than its last crawl, but no fewer than the list)
        if not empty and relook_needed(len(look["shops"]), previous) and not (view and len(look["shops"]) >= len(view)):
            print(f"  note: found {len(look['shops'])} shops; the room's last complete crawl found {previous}: "
                  f"looking again in {RELOOK_WAIT_S:.1f}s")
            jumped = room in room_mover.JUMP_ROOMS and room_mover.JUMPED.get(room, True)
            if jumped:
                # The jump on arrival is pressed while the room fades in, unseen: if the game missed it, the
                # camera is still low and the top row of shops out of view. The same jump in place again.
                print("  note: jumping in place again (the jump on arrival may not have been seen)")
                sr.press_key("shift")
            time.sleep(RELOOK_WAIT_S)
            again = look_round(hwnd)
            if again is not None:
                # The look with the most shops (a tie: the later one, the camera surely settled). After a jump,
                # the first look's points are only good if the camera came back to where it was.
                use_again = len(again["shops"]) >= len(look["shops"])
                if not use_again and jumped and share_still_there(look["shops"], again["shops"]) < STILL_THERE_MIN_SHARE:
                    print("  note: the view changed with the jump: using the new look")
                    use_again = True
                look = again if use_again else look
            print(f"  note: looked again: using the look that found {len(look['shops'])} shops"
                  + (" (a room with no shops: two looks agree)" if not look["shops"] else ""))
    shops, location, frame = look["shops"], look["location"], look["frame"]
    board_clicks, tail_clicks, seen_in = look["board_clicks"], look["tail_clicks"], look["seen_in"]
    ids = look.get("ids")   # sign point -> its owner's account number (the server's list)
    if ids is None and view is not None:
        # A screen look: learn the room's view from it, and tell which sign is whose
        off = learn_view(room, view, [location.get(p, p) for p in shops]) or view_offset(room)
        owners = {oid: (v["x"], v["y"]) for oid, v in view.items() if v.get("x") is not None}
        mine = {} if off is None else _agree(owners, [location.get(p, p) for p in shops], off)
        ids = {p: mine[location.get(p, p)] for p in shops if location.get(p, p) in mine}
        if off is not None:   # (signs cut off at the left edge: their points are stand-ins inside them)
            ids.update(_agree_inside(owners, [p for p in shops if p not in ids], off, set(ids.values())))
        # Shops the server lists that the screen look didn't find: by where the server puts them (a sign hidden in
        # every look, or cut off at the left edge with only a corner showing)
        added = []
        for q, click, oid in [] if off is None else not_found_on_screen(owners, off, set(ids.values()),
                                                                         [location.get(p, p) for p in shops] + shops,
                                                                         frame,
                                                                         {o: packet_shop.sign_kind(v) for o, v in view.items()}):
            shops.append(q)
            location[q], seen_in[q], board_clicks[q], ids[q] = q, frame, click, oid
            added.append(view[oid]["title"])
        if added:
            shops[:] = in_visit_order(shops)
            print(f"  added from the server's list ({len(added)} not found on screen): {', '.join(map(repr, added))}")
    ids = ids or {}
    if view is not None:   # (owner, 2026-11-23: the order by where each shop's character stands, not the click point)
        shops[:] = in_owner_order(shops, ids, view, view_offset(room))
    print(f"Found {len(shops)} shops in Free Market {room} ({time.time() - t_look:.1f}s looking at the room)")
    if targets is None:
        # (the room's free store spots to the server's table, store.report_room_spots: from the game server's own list
        #  of the room's shops when there is one, else the signs this look found; owner, 2026-11-25)
        try:
            import store
            signs = store._server_signs(room) if view is not None else None
            placed = view is not None and all(s.get("x") is not None for s in view.values())   # (every owner's place read)
            store.report_room_spots(sr.CHANNEL, room, signs if signs is not None else [location.get(p, p) for p in shops],
                                    stores=[(s["x"], s["y"]) for s in view.values()] if placed else None,
                                    # (the shops being set up, not open yet: one scraper comes back for them, the
                                    #  setup patrol; OWNER_DECISIONS 96)
                                    setup=None if view is None else [[int(o), int(s["shop_id"])] for o, s in view.items()
                                                                     if s.get("users") == 1],
                                    # (every shop number in the room: the skip rule's new shops; OWNER_DECISIONS 97)
                                    ids=skip_ids(view, shops))
        except Exception as e:   # noqa: BLE001  (never the crawl's problem)
            print(f"  (the room's free spots weren't counted: {type(e).__name__}: {e})")
    if SPACE_CHECK is not None and targets is None:   # (the pre-shop: a free store spot in this look goes first;
        SPACE_CHECK(hwnd, db, room, look)              #  OWNER_DECISIONS 43)
    listed = view if view is not None else packet_shop.room_shops()
    if listed is not None:
        # (2026-11-15, 53 rooms: the server's count equalled the signs found in 47; in 5 it had one more: a shop not
        #  found on screen)
        print(f"  the server lists {len(listed)} shops in this room"
              + (f": {len(listed) - len(shops)} not found on screen" if len(listed) > len(shops) else ""))
    # Shops read before (the same channel, seller and shop number): not opened again, counted as read for the room's
    # freshness (owner, 2026-11-15)
    import trade_items   # (a blocked seller's shop read before isn't kept as read: its turn below skips it as blocked)
    skip = {p: ids[p] for p in shops if ids.get(p) in known and ids[p] not in trade_items.BLOCKED_SELLER_IDS}
    # Keep the room as the crawler saw it, with the shops it found circled in visiting order.
    marked = frame.copy()
    for i, (x, y) in enumerate(shops, 1):
        cv2.circle(marked, (x, y), 12, (0, 0, 255), 2)
        cv2.putText(marked, str(i), (x + 8, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    if sr.SAVE_SHOP_IMAGES:   # (off since 2026-11-24: the server keeps no screenshots; sr.SAVE_SHOP_IMAGES)
        room_path = sr.capture_path("room", room)
        cv2.imwrite(room_path, marked)
        cv2.imwrite(room_path.replace("_room.png", "_room_raw.png"), frame)   # unmarked, to re-check detection later

    listen_for_f10()
    print("Press F10 to stop after the current shop.")

    done, failed, full = 0, [], []
    outcome = {p: ("not_tried", None) for p in shops}   # each shop found: what happened (and its scan)
    # Record the crawl itself, so it's known how complete each look at the room was: shops found,
    # logged and not opened (a seller missing from a complete crawl has closed their shop).
    crawl_id = db.execute("INSERT INTO crawls (started_at, channel, room, shops_found) VALUES (?, ?, ?, ?)",
                          (datetime.now().astimezone().isoformat(timespec="seconds"), sr.CHANNEL, room,
                           len(shops))).lastrowid
    # Each spot's row is written now and updated as its outcome is decided, so a run that's killed
    # still shows what each spot came to (it was all written at the end before).
    if listed is not None:   # (every shop the server listed here, full ones too: packet_shop)
        db.execute("UPDATE crawls SET server_shop_count = ?, server_shops = ? WHERE id = ?",
                   (len(listed), json.dumps([{"owner_id": k, "title": v["title"], "shop_id": v["shop_id"]}
                                             for k, v in listed.items()]), crawl_id))
    # (a shop read before: its row at the spot it was read at, outcome 'known', so the offers views keep that reading
    #  as its listing now, as for any shop a complete crawl didn't open)
    spot = {p: (known[skip[p]][0], known[skip[p]][1]) if p in skip and known[skip[p]][0] is not None
            else location.get(p, p) for p in shops}
    rowid = {p: db.execute("INSERT INTO crawl_shops (crawl_id, x, y, outcome, scan_id) VALUES (?, ?, ?, ?, NULL)",
                           (crawl_id, *spot[p], "known" if p in skip else "not_tried")).lastrowid for p in shops}
    db.execute("UPDATE crawls SET shops_known = ? WHERE id = ?", (len(skip), crawl_id))
    db.commit()
    for i, p in enumerate(shops, 1):
        if p in skip:
            outcome[p] = ("known", None)
            v = view[skip[p]]
            print(f"  [{i}/{len(shops)}] skipped, read before: {v['title']!r} (channel {sr.CHANNEL}, seller "
                  f"{skip[p]}, shop {v['shop_id']}; read {known[skip[p]][2][11:19]})")

    def aim(x, y, cx, cy, board_click):
        return aim_at(x, y, cx, cy, board_click, tail_clicks, frame)

    def set_outcome(p, what, scan_id=None):
        outcome[p] = (what, scan_id)
        db.execute("UPDATE crawl_shops SET outcome = ?, scan_id = ? WHERE rowid = ?", (what, scan_id, rowid[p]))
        db.commit()

    boards = {}   # sign point -> its board's text as read in the look it was found in (None: not in view)

    def board(p):
        if p not in boards:   # read when first needed (~35 ms each)
            me = location.get(p, p)
            boards[p] = sign_text(seen_in[p], me) if me == p else None   # (a counter or a tail stands for an unseen sign)
        return boards[p]

    def save(scan, spot, why_no_spot=None):
        """Save a scan at a spot (its sign point), or with no spot; returns the scan's id."""
        nonlocal done
        scan["sign"] = None if spot is None else location.get(spot, spot)   # where the shop stands
        scan["crawl_id"] = crawl_id
        events = sr.save_scan(db, scan)
        scan_id = db.execute("SELECT MAX(id) FROM scans WHERE crawl_id = ?", (crawl_id,)).fetchone()[0]
        scan["scan_id"] = scan_id
        scanned.append(scan)
        print(f"      {time.strftime('%H:%M:%S')} {scan['seller']} - {scan['title']!r}: {len(scan['items'])} items"
              + ("" if scan["title_checked"] else " (title read by OCR)")
              + (" (server data)" if scan.get("source") == "server" else "")
              + (f" (saved without a spot: {why_no_spot})" if spot is None else "")
              + "".join("\n      " + sr.sales.describe(ev) for ev in events))
        done += 1
        return scan_id

    finished_all = False
    scanned = []   # the shops read in this crawl (their scans)
    wanted = None
    if targets:
        # The orders' shops: the sign found nearest the point each order's shop was seen at (the room is entered at the
        # same spot, so the view is the same), or one whose board reads the order's title.
        wanted = set()
        for o in targets:
            near = [p for p in shops if o.get("sign_x") is not None and
                    abs(location.get(p, p)[0] - o["sign_x"]) <= TARGET_NEAR_PX and abs(location.get(p, p)[1] - o["sign_y"]) <= TARGET_NEAR_PX]
            near.sort(key=lambda p: abs(location.get(p, p)[0] - o["sign_x"]) + abs(location.get(p, p)[1] - o["sign_y"]))
            # (the server's list first: the one sign whose owner's shop has the order's title; else the screen's
            #  nearest sign and boards reading the title; owner, 2026-11-27: packets first)
            served = ([p for p in shops if ids.get(p) == o["seller_id"]] if o.get("seller_id") is not None else   # (by
                      [p for p in shops if o.get("title") and (view or {}).get(ids.get(p), {}).get("title") == o["title"]])
            #  its owner's account number from the packets when the order has it: exact; else by the title)
            if len(served) == 1:
                wanted.update(served)
                continue
            titled = [p for p in shops if o.get("title") and (title_score(board(p), o["title"]) or 0.0) >= TITLE_CLEAR_MATCH]
            wanted.update(near[:1] + titled)
        print(f"  buy orders: {len(targets)} for {len({o['seller'] for o in targets})} shop(s); "
              f"{len(wanted)} sign(s) here match them")
    try:
        queue = [(i, p, False) for i, p in enumerate(shops, 1)
                 if (wanted is None or p in wanted) and p not in skip]   # (number, click point, is a retry)
        missed = 0   # signs whose double-click opened nothing (first tries and retries)
        misclicked = {}   # signs whose click opened another shop (tried once more, on the other spot)
        opened_instead = {}   # ... and whose shop it was (its owner's account): the retry clicks clear of its sign
        doubted = {}   # signs whose click opened a shop matching neither their board nor another: that scan
        char_info_retry = {}   # signs whose click opened a player's CHARACTER INFO (tried once more at once)
        clicks, char_check_due = 0, True   # (the quick checks: the room's clicks so far; a Character Info look due)
        left_by_packet = False   # (the last shop's close confirmed by the client's leave: no window can be open)
        preplaced = None   # ((number, is a retry), aim()) of the next shop: the cursor moved there while the last opened
        eased = [0]        # (clicks after a close that took since PRESS_AFTER_LEAVE last eased)
        while queue:
            i, (x, y), retry = queue.pop(0)
            if _F10:
                print("Stopped by F10")
                break
            if targets is None and INTERRUPT is not None and INTERRUPT():
                print(f"  {time.strftime('%H:%M:%S')} a buy order is waiting: leaving this room now (this crawl isn't "
                      "complete; the room is done again after)" + _noticed())
                LAST_INTERRUPTED = True
                break
            if outcome[(x, y)][0] == "logged":
                print(f"  [{i}/{len(shops)}] shop at ({x}, {y}): already read (another sign's click opened it)")
                continue
            if sr.PAUSES != pauses:
                pauses = sr.PAUSES
                remaining = list(dict.fromkeys(p for _, p, _ in [(i, (x, y), retry)] + queue if outcome[p][0] != "logged"))
                why = recheck_after_pause(hwnd, room, remaining)
                if why is not None:
                    print(f"  note: the run was paused during this crawl, and {why}; stopping (the crawl isn't complete)")
                    break
                print("  note: the run was paused during this crawl; the room and its signs are as before")
                room_mover.set_location(room)
            # (the sign's state, which parse_shop calls "users": 1 = being set up, 2 = open (client-server
            #  docs/reference/fields/s-shops.md), as the server last told it, before the "full" icon: the game shows a shop
            #  being set up with the red full icon too (:6, 2026-11-26: 315 of 318 shops given up as "still full" were
            #  being set up; the server refused 4 visits as full all day). A shop being set up ignores clicks: no visit,
            #  no box (2026-11-23 15:29, 'MEEPO' at the left edge, four heights on its board, twice): tried at the end,
            #  then left for the next visit)
            oid = ids.get((x, y))
            if oid in trade_items.BLOCKED_SELLER_IDS:
                print(f"  [{i}/{len(shops)}] shop at ({x}, {y}) is a blocked seller's (account {oid}): not opened")
                set_outcome((x, y), "blocked")
                continue
            st = ((packet_shop.room_shops() or {}).get(oid) if view is not None and oid is not None else None) \
                or (view or {}).get(oid) or {}
            if st.get("users") == 1:
                if not retry:
                    print(f"  [{i}/{len(shops)}] shop at ({x}, {y}) is being set up (the server's list): not open yet; "
                          "will try at the end")
                    queue.append((i, (x, y), True))
                    continue
                print(f"  [{i}/{len(shops)}] shop at ({x}, {y}) is still being set up (the server's list); not clicked")
                set_outcome((x, y), "being_set_up")
                continue
            if not retry and (sign_is_full(frame, x, y) or sign_is_full(frame, *location.get((x, y), (x, y)))):
                print(f"  [{i}/{len(shops)}] shop at ({x}, {y}) shows it's full; will try at the end")
                full.append(i)
                queue.append((i, (x, y), True))
                continue
            if retry and i in full:
                # A full shop's one more try at the end: only if its sign no longer shows it's full on a fresh look.
                # Clicked anyway, a full shop cost ~4 s (the click, the wait for a window that never opens, the box
                # closed), and 559 of 632 such tries on 2026-11-14/15 were still full (owner, 2026-11-15: "too long of a
                # wait between finish scraping all room and then exiting")
                now = sr.grab(hwnd)
                if not sr.is_blank(now) and (sign_is_full(now, x, y) or sign_is_full(now, *location.get((x, y), (x, y)))):
                    print(f"  [{i}/{len(shops)}] shop at ({x}, {y}) still shows it's full; skipping")
                    failed.append((x, y))
                    set_outcome((x, y), "full")
                    continue
            login.check_connected()   # (the game cut off: log back in now, not after each shop "didn't open")
            # (Character Info, which blocks clicks on the shops behind it, comes only from a click on a player: looked
            #  for before the room's first click, after a click that opened no shop and every CHAR_INFO_EVERY-th click,
            #  not before each, ~0.17 s; the quick checks above wait_for_shop)
            # (with the client's visits recorded, a click on a player sends no visit and that path closes Character
            #  Info itself: no look every CHAR_INFO_EVERY-th click, ~0.17 s right after the server's close; owner,
            #  2026-11-23: "open the next shop as soon as possible once close confirmation gets there")
            tracked = packet_shop.FEED is not None and packet_shop.FEED.fresh() and packet_shop.FEED.visits_seen
            # (before the room's first click with no press or pause since the room's start saw the screen clear
            #  (SCREEN_CLEAR): no CHARACTER INFO or shop window can be open; only a message box, from something other
            #  than a click, if the start didn't look)
            unclicked = clicks == 0 and SCREEN_CLEAR[0] == _screen_state()
            if unclicked:
                char_check_due = False
                if not start_looked:
                    dismiss_popup(hwnd)
            if char_check_due or (not tracked and not unclicked and clicks % CHAR_INFO_EVERY == 0):
                close_character_info(hwnd)
                char_check_due = False
            # A shop window still open (one that didn't close) would be read as this shop: close it first. (Where it
            # opens; the whole screen before the room's first click.)
            if not left_by_packet and not unclicked \
                    and sr.find_anchor(sr.grab(hwnd), local_only=clicks > 0) is not None and not leave_shop(hwnd):
                print("  a shop window is still open and won't close; stopping")
                break
            print(f"  [{i}/{len(shops)}] {time.strftime('%H:%M:%S')} opening shop at ({x}, {y})"
                  + ((" (retry: it was full)" if i in full else " (retry: it didn't open)") if retry else ""))
            # A little variation in where on the sign it clicks, like a person would.
            # The middle of the sign board when it's safely clickable (on screen, below the top bar
            # where the minimap title and the announcement banner sit); else its coins. A retry
            # (it didn't open, or opened a neighbour) uses the other spot.
            board_click = board_clicks.get((x, y))
            cx, cy = click_spot((x, y), board_click, frame.shape[1], again=bool(retry or misclicked.get(i)))
            # (a click that opened a listed neighbour's shop: the retry on this sign's part its sign doesn't cover)
            over = next((q for q, o in ids.items() if o == opened_instead.get(i) and q != (x, y)), None) \
                if misclicked.get(i) else None
            clear = None if over is None else clear_spot(location.get((x, y), (x, y)), location.get(over, over),
                                                         board_click, frame.shape[1],
                                                         packet_shop.sign_kind((view or {}).get(ids[over]) or {}))
            if clear is not None:
                print(f"      note: its board and coins lie under sign {shops.index(over) + 1}'s: clicking its part "
                      f"clear of it, at {clear}")
                cx, cy = clear
            if on_minimap_bar(cx, cy):
                if board_click is not None and not on_minimap_bar(*board_click) and board_click[1] >= 3:
                    cx, cy = board_click
                else:
                    print(f"  [{i}/{len(shops)}] shop at ({x}, {y}) is under the minimap's title bar; can't click it")
                    failed.append((x, y))
                    set_outcome((x, y), "under_minimap")
                    continue
            t_before_click = time.time()   # (the server's answer can come before the click call returns: packet_shop)
            # (pre-moved there while the last shop opened: that very point, else aimed now; glided only if not there)
            # (the part clear of the neighbour aimed at as it is, not by the tail or edge a top-row or cut-off sign has)
            pt = (cx + random.randint(-4, 4), max(3, cy + random.randint(-2, 2)), sr.MOUSE_MARGIN, 2) if clear \
                else preplaced[1] if preplaced and preplaced[0] == (i, retry) else aim(x, y, cx, cy, board_click)
            preplaced = None
            after_close = left_by_packet and LAST_LEAVE[0] is not None
            if after_close:
                time.sleep(max(0.0, LAST_LEAVE[0] + PRESS_AFTER_LEAVE[0] - time.time()))
            sr.click(hwnd, pt[0], pt[1], double=True, jitter_x=pt[3], jitter_y=0, margin=pt[2], placed=True)
            t_click = time.time()
            t_first = t_before_click   # (this sign's first click: any visit since then is this sign's)
            SHOP_SINCE[0] = t_first
            fast = packet_shop.FEED is not None and packet_shop.FEED.fresh()
            visits_known = fast and packet_shop.FEED.visits_seen
            opened, visited = None, None
            took = packet_shop.FEED.visit_since(int(t_before_click * 1e9), VISIT_SENT_S) if visits_known else None
            if visits_known and after_close:
                if took:
                    eased[0] += 1
                    if eased[0] >= PRESS_EASE_EVERY:
                        eased[0] = 0
                        PRESS_AFTER_LEAVE[0] = max(PRESS_AFTER_LEAVE_RANGE[0], PRESS_AFTER_LEAVE[0] - PRESS_STEP_DOWN_S)
                else:
                    eased[0] = 0
                    PRESS_AFTER_LEAVE[0] = min(PRESS_AFTER_LEAVE_RANGE[1], PRESS_AFTER_LEAVE[0] + PRESS_STEP_UP_S)
                    print(f"      note: pressed too soon after the last close: the press now waits "
                          f"{PRESS_AFTER_LEAVE[0]:.2f} s after a close")
            if visits_known and not took:
                # The click sent no visit: it missed the sign. A full shop's box comes at once (the game's own); else
                # its other spots, each checked the same way.
                shot = sr.grab(hwnd)
                if not sr.is_blank(shot) and popup_ok_button(shot) is not None:
                    opened = "popup"
                else:
                    close_character_info(hwnd)   # (a click on its owner opens that)
                    first = (cx, cy) if (x, y) not in tail_clicks else tail_clicks[(x, y)]
                    for ax, ay in other_spots((x, y), location.get((x, y), (x, y)), board_click, first, frame.shape[1]):
                        print(f"      note: the click sent no visit to the game (missed the sign): clicking ({ax}, {ay})")
                        t_before_click = time.time()
                        sr.click(hwnd, ax, ay, double=True, jitter_x=0, jitter_y=0, margin=1)
                        t_click = time.time()
                        if packet_shop.FEED.visit_since(int(t_before_click * 1e9), VISIT_SENT_S):
                            break
            if visits_known and opened is None:
                visited = bool(packet_shop.FEED.visit_since(int(t_first * 1e9), 0))
            via_packets, t_opened = False, 0.0   # (t_opened: set only by the packet-driven open; Mini-1 2026-12-10: a first
            #                                     shop opened another way met close_read_shop with it unset, room skipped)
            if opened is None and visited and PACKET_DRIVEN and PREMOVE:
                # (the visit went out: while the server answers, the cursor goes to the next shop's point; owner,
                #  2026-11-23: "pre-move the mouse to the next shop's box ... when you click esc ... immediately open
                #  the next shop")
                # (not to a shop the server lists as being set up: its turn skips it, and the cursor rested on its red
                #  sign for nothing; owner, 2026-11-23: "you are still hovering over a shop with a red circle")
                nxt = next((q for q in queue if ((view or {}).get(ids.get(q[1])) or {}).get("users") != 1), None)
                ni, (nx, ny), nretry = nxt or (None, (None, None), None)
                if nxt is None:
                    # (the room's last shop: to the park spot over the character's name now, so the end of the room
                    #  finds the cursor parked and settled; owner, 2026-11-23: "pre-hover to the name tag right after
                    #  clicking last shop and that went through")
                    left, top, _, _ = sr.client_rect(hwnd)
                    px, py = park_point()
                    sr.move_mouse(left + px, top + py, duration=PREMOVE_GLIDE_S)
                elif outcome[(nx, ny)][0] != "logged":
                    nb = board_clicks.get((nx, ny))
                    ncx, ncy = click_spot((nx, ny), nb, frame.shape[1], again=bool(nretry or misclicked.get(ni)))
                    if not on_minimap_bar(ncx, ncy):
                        npt = aim(nx, ny, ncx, ncy, nb)
                        left, top, _, _ = sr.client_rect(hwnd)
                        sr.move_mouse(left + npt[0], top + npt[1], margin=npt[2], duration=PREMOVE_GLIDE_S)
                        preplaced = ((ni, nretry), npt)
            if opened is None and visited and PACKET_DRIVEN:
                # (packet-driven: the server's header and item list, no screenshots)
                if packet_shop.FEED.opened_since(int(t_first * 1e9), max(0.0, SERVER_ANSWER_VISITED_S - (time.time() - t_click))):
                    opened, via_packets, t_opened = "server", True, time.time()
            elif opened is None and visited is not False:
                opened = wait_for_shop(hwnd, open_=True, timeout=SHOP_OPEN_WAIT_FAST_S if fast else SHOP_OPEN_WAIT_S,
                                       quick=True)
            clicks += 1
            left_by_packet = False
            answer_s = SERVER_ANSWER_VISITED_S if visited else SERVER_ANSWER_S
            if opened is None and fast and visited is not False and packet_shop.FEED.opened_since(
                    int(t_first * 1e9), max(0.0, answer_s - (time.time() - t_click))):
                opened = wait_for_shop(hwnd, open_=True, timeout=OPENED_WINDOW_WAIT_S)   # (the server opened it)
            # (the server's refusal of the visit, packet first: "full" by its code, not by a box or the sign's icon, and
            #  no wait for a window that won't open; owner, 2026-11-26: "everything that can be packeted be done as a
            #  primary")
            refused = packet_shop.FEED.refused_since(int(t_first * 1e9)) if fast and opened in (None, "popup") else []
            if opened is None or opened == "popup":
                char_check_due = True
            t_waited = time.time() - t_click
            if opened is None and visited is not False and not refused:
                # A shop window that opens after the wait would be read as the next shop: wait a moment
                # more and close any that appears (unread: it's tried again at the end like any other).
                time.sleep(LATE_SHOP_WAIT_FAST_S if fast else LATE_SHOP_WAIT_S)
                late = sr.grab(hwnd)
                anchor = None if sr.is_blank(late) else sr.find_anchor(late)
                if anchor is not None and fast and packet_shop.FEED.opened_since(int(t_first * 1e9), 0):
                    # (the server opened it after the wait, 2026-11-23 14:20:21: Sniffleheim's shop 2.06 s after the
                    #  visit, closed unread and clicked again at the end; owner: "clicked, waited extra long, then
                    #  clicked it again". Its messages are this click's (packet_shop.scan checks): read now)
                    t_waited = time.time() - t_click
                    print(f"      note: the shop opened late ({t_waited:.2f}s, the server's answer after the wait): read")
                    opened = anchor
                elif anchor is not None:
                    print("      note: a shop window opened late; closing it unread")
                    if not leave_shop(hwnd):
                        print("  LEAVE STORE didn't close the shop; stopping")
                        break
            if opened is None and not refused and close_character_info(hwnd) and not char_info_retry.get(i):
                # The double-click hit a player standing in front of the sign: that opened their
                # CHARACTER INFO instead. It's closed now: try this shop again straight away.
                char_info_retry[i] = True
                queue.insert(0, (i, (x, y), retry))
                continue
            if opened is None or opened == "popup":
                path = sr.capture_path("failed", what=f"open_shop{i}_fm{room}")
                shot = sr.grab(hwnd)
                if opened != "popup" and not refused:
                    cv2.imwrite(path, shot)
                end = time.time() + REFUSAL_BOX_WAIT_S if refused else 0
                while time.time() < end and popup_ok_button(shot) is None:   # (its box comes with the answer: closed)
                    time.sleep(0.03)
                    shot = sr.grab(hwnd)
                popup = dismiss_popup(hwnd)
                is_full = (packet_shop.FULL in refused) if refused else (popup or sign_is_full(shot, x, y))
                if is_full:
                    # Full ("The room is full." message, or the sign's red slot icon): a shop holds 3
                    # visitors at a time, so try again at the end.
                    set_outcome((x, y), "full")
                    if not retry:
                        print(f"      full (game message closed); will try again at the end")
                        full.append(i)
                        queue.append((i, (x, y), True))
                    else:
                        print(f"      still full; skipping")
                        failed.append((x, y))
                    continue
                if refused:
                    # (the server answered, not full: the room and the connection are fine; tried once more at the end)
                    print(f"      the server refused the visit (code {refused[-1]}, not full)"
                          + ("; will try again at the end" if not retry else "; skipping"))
                    set_outcome((x, y), "not_opened")
                    if not retry:
                        queue.append((i, (x, y), True))
                    else:
                        failed.append((x, y))
                    continue
                print(f"      didn't open; screenshot saved to {path}")
                if not login.in_game(shot):
                    # (no status bar: the game is on its login screen or a box, not in the room; the rest of the
                    # room would only fail the same way)
                    raise login.Disconnected("the game isn't in the room any more (lost its connection to the server?)")
                set_outcome((x, y), "not_opened")
                missed += 1
                if done == 0 and missed >= 3:
                    print("The first 3 shops all failed to open; stopping so it doesn't click through the whole room")
                    break
                if not retry:
                    # Not full (that shows its red icon or the game's box, above): the click opened nothing (on a
                    # top-row sign with only a strip showing, the game got no visit at all, 2026-11-23); one more try
                    # at the end. (owner, 2026-11-23: "you have incorrectly labeled it as a full shop")
                    print("      will try again at the end")
                    queue.append((i, (x, y), True))
                    continue
                failed.append((x, y))
                continue
            print(f"      {time.strftime('%H:%M:%S')} opened ({t_waited:.2f}s), scanning")
            sr.CURRENT_SIGN = location.get((x, y), (x, y))   # (where the shop stands: for a buy order)
            hook = sr.BUY_HOOK
            seller_here = orders_by_server(hwnd, opened, t_first, room) if targets and buyer.ORDERS else None
            if seller_here is not None and not any(o["seller"] == seller_here for o in buyer.ORDERS + buyer.TEST_ORDERS):
                sr.BUY_HOOK = None   # (nothing left to buy here: the shop read from the server's data, not page by page)
            try:
                # The game server's own data for this shop (packet_shop), else the screen as before.
                if via_packets:
                    scan = packet_shop.scan(hwnd, room, t_first, shot=False)
                    if scan is None:   # (not read from the server's data: the window, on screen, as before)
                        via_packets = False
                        wait_for_shop(hwnd, open_=True, timeout=OPENED_WINDOW_WAIT_S)
                        scan = sr.scan_live(hwnd, room, db)
                else:
                    scan = packet_shop.scan(hwnd, room, t_first) or sr.scan_live(hwnd, room, db)
            except sr.ScanInterrupted:
                print(f"  {time.strftime('%H:%M:%S')} a buy order is waiting{_noticed()}: leaving this shop mid-list and the room now (not saved; the room is "
                      "done again after)")
                leave_shop(hwnd)
                LAST_INTERRUPTED = True
                break
            except RuntimeError as e:   # e.g. the shop window vanished
                print(f"      couldn't read the shop: {e}")
                scan = None
            finally:
                sr.BUY_HOOK = hook
            if scan is None or not scan["seller"]:
                # Nothing read (e.g. the game drew a black screen): never save a shop without its seller.
                print("      the shop didn't read (no seller); not saved")
                if not leave_shop(hwnd):
                    print("  LEAVE STORE didn't close the shop; stopping")
                    break
                set_outcome((x, y), "not_read")
                if not retry:
                    print("      will try again at the end")
                    queue.append((i, (x, y), True))
                else:
                    failed.append((x, y))
                continue
            if scan.get("seller_id") is not None and ids.get((x, y)) not in (None, scan.get("seller_id")):
                opened_instead[i] = scan.get("seller_id")
            dup = next((s for s in scanned if same_shop(scan, s)), None)
            if dup is not None and ids.get((x, y)) is not None and ids.get((x, y)) == scan.get("seller_id"):
                # The server says this sign IS that shop (read already from another point): nothing more to read here
                print(f"      {scan['seller']}'s shop, read already: this sign is the same shop (the server's list)")
                if not leave_shop(hwnd):
                    print("  LEAVE STORE didn't close the shop; stopping")
                    break
                set_outcome((x, y), "logged", dup.get("scan_id"))
                continue
            if dup is not None:
                # This shop was already scanned in this crawl: the double-click landed on a
                # neighbouring sign. Don't save it again; try this sign once more on its coins.
                # (Alike, not only the same name: a seller name not read exactly can differ a letter.)
                print(f"      {scan['seller']}'s shop opened again (read as {dup['seller']}'s already; "
                      "the click landed on a neighbouring sign)")
                if not leave_shop(hwnd):
                    print("  LEAVE STORE didn't close the shop; stopping")
                    break
                if not misclicked.get(i):
                    misclicked[i] = True
                    queue.insert(0, (i, (x, y), retry))
                else:
                    failed.append((x, y))
                    set_outcome((x, y), "opens_another_shop")
                continue
            # Which sign is this shop's? Its title (read exactly) against the boards' text: a click
            # that opened the shop next door must not save it at this sign's spot, where it would
            # stand for this sign's shop (which the offers views then retire) while this one is never read.
            title = scan["title"]
            # The server's list says whose sign each is: the shop that opened is told by its owner, not its title
            got = scan.get("seller_id")
            told = server_verdict(ids, view, (x, y), got, outcome)
            by_id = told[1] if told is not None and told[0] == "other" else None
            if told is not None:
                (verdict, other), by_spot = told, True
            else:
                verdict, other = judge_title(title, board((x, y)), {})
                by_spot = False
            if verdict == "own" and not by_spot and len(_norm(board((x, y)))) < SIGN_TEXT_MIN_CHARS:
                # This sign's board can't be read (above the screen, cut off): where did this shop stand
                # on its last visit? Another sign found now, not read yet: the click opened that one.
                prev = remembered_spot(db, scan, sr.CHANNEL, room, location, (x, y), crawl_id)
                if prev is not None and outcome[prev][0] != "logged":
                    verdict, other, by_spot = "other", prev, True
            if verdict != "own" and not by_spot:
                verdict, other = judge_title(title, board((x, y)), {q: board(q) for q in shops if q != (x, y)})
                if verdict == "other" and outcome[other][0] == "logged":
                    verdict, other = "doubt", None   # (that sign's shop was read already: it can't be both)
            if verdict == "elsewhere":
                print(f"      note: {scan['seller']}'s shop isn't this sign's by the server's list (this sign is another "
                      "seller's): saved without a spot; this sign tried once more")
                save(scan, None, "another seller's shop than the clicked sign's (the server's list)")
                if not leave_shop(hwnd):
                    print("  LEAVE STORE didn't close the shop; stopping")
                    break
                if not misclicked.get(i):
                    misclicked[i] = True
                    queue.insert(0, (i, (x, y), retry))
                else:
                    failed.append((x, y))
                    set_outcome((x, y), "opens_another_shop")
                continue
            if verdict == "other" and got is not None and ids.get(other) not in (None, got):
                # (the server's list says that sign is another seller's: the title or an old spot misled; this sign's)
                print(f"      note: sign {shops.index(other) + 1} is another seller's by the server's list: "
                      f"{scan['seller']}'s shop is this sign's")
                verdict, other, by_spot = "own", None, False
            if verdict == "doubt":
                if not leave_shop(hwnd):
                    print("  LEAVE STORE didn't close the shop; stopping")
                    break
                # The sign may have changed since the room was looked at (a shop closed and another
                # opened in its place): read it again now, with the cursor out of the way.
                park_for_room_shot(hwnd)
                fresh = sr.grab(hwnd)
                now = None if sr.is_blank(fresh) or location.get((x, y), (x, y)) != (x, y) else sign_text(fresh, (x, y))
                if now is not None and (title_score(now, title) or 0.0) >= TITLE_MISMATCH:
                    print(f"      note: the sign reads {now!r} now ({board((x, y))!r} when the room was looked at)")
                    boards[(x, y)] = now
                    verdict = "own"
                elif not doubted.get(i):
                    print(f"      note: the title {title!r} matches neither this sign ({board((x, y))!r}) nor another; "
                          "not saved yet: trying this sign once more, on its other spot")
                    doubted[i] = scan
                    misclicked[i] = True   # (the retry clicks the other spot)
                    queue.insert(0, (i, (x, y), retry))
                    continue
                else:
                    # Opened from this sign twice and still not matching its board: most likely the board
                    # was misread. Saved, but not at the spot (where it would retire whoever stood there
                    # before); the spot is marked so the views keep its last reading.
                    scan_id = save(scan, None, f"the title doesn't match this sign's {board((x, y))!r}")
                    set_outcome((x, y), "sign_mismatch", scan_id)
                    continue
            if verdict == "other":
                j = shops.index(other) + 1
                if by_id is not None:
                    print(f"      note: this is sign {j}'s shop by the server's list ({scan['seller']}): the click opened "
                          "that shop; saved at its spot")
                elif by_spot:
                    print(f"      note: {scan['seller']}'s shop stood at sign {j}'s spot on its last visit and this "
                          "sign's board can't be read: the click opened that shop; saved at its spot")
                else:
                    print(f"      note: the title {title!r} isn't this sign's ({board((x, y))!r}) but sign {j}'s "
                          f"({board(other)!r}): the click opened that shop; saved at its spot")
                set_outcome(other, "logged", save(scan, other))
                if other in failed:   # (it had been given up on: full twice, or didn't open)
                    failed.remove(other)
            else:
                set_outcome((x, y), "logged", save(scan, (x, y)))
            closed = close_read_shop(hwnd, via_packets, t_opened)
            if closed is None:
                print("  LEAVE STORE didn't close the shop; stopping")
                break
            left_by_packet = closed
            if verdict == "other":
                # This sign's own shop is still to be read: once more, on its other spot.
                if not misclicked.get(i):
                    misclicked[i] = True
                    queue.insert(0, (i, (x, y), retry))
                else:
                    failed.append((x, y))
                    set_outcome((x, y), "opens_another_shop")
        else:
            # every shop found was tried (none skipped by stopping early); a buy-order visit opens only its shops: never
            # complete (a complete crawl says who has closed their shop)
            finished_all = targets is None
            # Nor one whose list of the room was read before the server had sent it all: a lagging channel sends the
            # room's players in batches seconds apart (2026-11-22 12:13, channel 3 room 19: 13 of 21 shops listed when
            # the list was read, the rest 3-4 s later; saved as complete, the 8 never opened counted as closed until
            # the next visit). The list now has owners the one used lacked (or they opened since): not complete.
            late = packet_shop.room_shops(room) if finished_all and listed is not None else None
            missed = [o for o in late or {} if o not in listed]
            LATE_SHOPS[0] = len(missed)
            if missed:
                finished_all = False
                print(f"  note: the server lists {len(missed)} shops now that its list lacked when the room was "
                      f"entered: not counted as a complete crawl")
        # A shop opened in doubt (its title matched no board) and not read since: keep it, without a spot.
        for scan in doubted.values():
            if not any(same_shop(scan, s) for s in scanned):
                save(scan, None, "opened from another sign whose board it doesn't match")
    finally:
        # (shops_known: those still not opened; one opened by a neighbour's click counts as logged only)
        db.execute("UPDATE crawls SET finished_at = ?, shops_logged = ?, shops_failed = ?, finished_all = ?, "
                   "shops_known = ? WHERE id = ?",
                   (datetime.now().astimezone().isoformat(timespec="seconds"), done, len(failed), int(finished_all),
                    sum(1 for what, _ in outcome.values() if what == "known"), crawl_id))
        db.executemany("UPDATE crawl_shops SET outcome = ?, scan_id = ? WHERE rowid = ?",
                       [(what, scan_id, rowid[p]) for p, (what, scan_id) in outcome.items()])
        db.commit()
        if finished_all and listed is not None:
            LAST_CRAWL[0] = (db, crawl_id, set(listed))
    # The cursor off the signs before the room is left: left on the last sign double-clicked (packet_shop no longer
    # moves it, owner 2026-11-15), the Up at the exit portal didn't take the first time and leaving took 6.2 s instead
    # of 2.1 s (every room of the 16:40-16:52 runs; 2.2 s all day while the cursor was parked after each shop)
    # (with the pause: without it, 15:19-15:30 on 2026-11-23, Up at the exit portal missed the first time and leaving
    #  took 3.4-3.7 s a room instead of 1.8 s; the game needs the cursor settled off the sign)
    park_for_room_shot(hwnd)
    # (the Up that leaves the room is ignored for a moment after the last shop's window closes, as a click is: parked
    #  early at the last shop, Up came ~0.05 s after the Esc and every room's first Up missed, 3 s each (2026-11-23
    #  21:18-21:25). Not the server's close: through :7's VPN it came 0.8-1.0 s after the leave, and an Up 0.42-0.64 s
    #  after it went through; at PRESS_AFTER_LEAVE (0.20 s) every first Up missed (21:31-21:35, the retry 0.3 s later
    #  took it: 0.63-0.68 s). UP_AFTER_LEAVE_S, then room_mover presses again every 0.15 s until the fade starts)
    if LAST_LEAVE[0] and time.time() - LAST_LEAVE[0] < 2:
        time.sleep(max(0.0, LAST_LEAVE[0] + UP_AFTER_LEAVE_S - time.time()))
    print(f"Done: {done} of {len(shops)} shops logged" + (f", {len(skip)} read before (skipped)" if skip else "")
          + f", {sum(1 for p in failed if outcome[p][0] != 'full')} didn't open"
          + f", {sum(1 for p in failed if outcome[p][0] == 'full')} full"
          + (f" ({len(full)} were full at first and retried at the end)" if full else ""))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--learn-tooltips", action="store_true",
                    help="also hover every item to collect tooltip-font samples (slower)")
    ap.add_argument("--fresh", action="store_true",
                    help="read everything from scratch, without reusing the previous scan (for checking)")
    args = ap.parse_args(argv)
    import channel
    hwnd = sr.find_game_window()
    sr.bring_to_front(hwnd)
    sr.CHANNEL = channel.current_channel(hwnd)   # read from the game: every scan records it
    if sr.CHANNEL is None:
        print("Couldn't read the channel from the game; stopping")
        return
    print(f"Channel {sr.CHANNEL}")
    sr.LEARN_TOOLTIPS = args.learn_tooltips
    sr.REUSE_PREVIOUS = not args.fresh
    if args.fresh:
        print("Fresh mode: not reusing anything from previous scans")
    if args.learn_tooltips:
        print("Learning mode: hovering every item to collect tooltip samples")
    warning = sr.gio.input_permission_warning()   # (Windows: not running as administrator)
    if warning:
        print(warning)
    crawl_room(hwnd, sr.open_db())
    channel.current_channel(hwnd)   # a last read of the game's window confirms the crawl's channel


if __name__ == "__main__":
    sr.gio.set_dpi_aware()
    main()

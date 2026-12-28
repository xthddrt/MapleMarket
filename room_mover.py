"""Moving between Free Market rooms.

The Free Market Entrance (map 080002000) has a portal to each of the 20 rooms, on four floors: rooms 1-6 on the ground
floor, 7-12 on the 1st, 13-16 on the 2nd, 17-20 on the 3rd; each floor's up portal at its left end, its down portal at
its right end. Portal positions come from the game's own map data. The character's position is read from the minimap
(toggled with M; PINNED: always open): the "MINI MAP" panel draws the map at 1/16 scale with our character as the
yellow dot. Each portal is entered from the dot position where it has worked best (templates/portal_dots*.json; the
learning is paused: LEARN_PORTALS). Walking is holding Left/Right; Up at a portal goes through it.
Entering a room puts the character on that room's exit portal, and crawling doesn't move it, so
Up again leads back to the Entrance.
"""
import itertools
import json
import concurrent.futures
import math
import os
import random
import re
import sqlite3
import sys
import time

import cv2
import numpy as np

import shop_reader as sr

# Free Market Entrance, from Map0_000.wz 080002000.img (portal x, floor y), the 2026-11 layout
ENTRANCE_PORTALS = {1: (524, 3), 2: (674, 3), 3: (827, 3), 4: (1028, 3), 5: (1189, 3), 6: (1344, 3),
                    7: (525, -237), 8: (671, -237), 9: (827, -236), 10: (1029, -237), 11: (1193, -237), 12: (1346, -237),
                    13: (707, -477), 14: (854, -477), 15: (1019, -477), 16: (1174, -477),
                    17: (706, -717), 18: (853, -717), 19: (1021, -717), 20: (1173, -717)}
FLOORS = (3, -237, -477, -717)                   # ground, 1st, 2nd, 3rd floor (their y)
UP_PORTALS = {3: 415, -237: 416, -477: 596}      # a floor's up portal (its left end): Up leads to the next floor up
DOWN_PORTALS = {-237: 1475, -477: 1294, -717: 1295}   # a floor's down portal (its right end): to the next floor down
# The Entrance's exit (out00, a script portal, 'market00', on the ground floor): Up on it leaves the Free Market for the map
# we came from, and a restarted game logs back in out there (2026-11-24: a rush to up0 misread our dot and ran on to it). A
# ground-floor rush to the left stops holding the arrow before we could reach EXIT_CLEAR from it, whatever the dot reads.
EXIT_PORTAL_X = 157
EXIT_CLEAR = 6.0       # minimap pixels right of the exit's spot (its zone is ~1-2 px wide; the nearest door, room 1's, 23 px)
RUSH_SPEED_MARGIN = 1.2   # the cap assumes this much faster than WALK_SPEED
# Outside the Free Market: the way back in from the map the exit led to (Henesys roads; owner, 2026-11-24): the arrow to
# hold while pressing Up on the map's market portal
MARKET_WAY_BACK = {10001040: "right"}   # (map data: 'market00' at x 838; the next portal right, h_west, at 1338)
MARKET_PORTAL = {10001040: 838}   # ... the market portal's x: walked to by our own position (walk_to_map_x) when the
                                  # recording has our moves (from x 1711 "right and Up" climbed the ladder at 1770,
                                  # 2026-11-25)
WAY_BACK_S = 1.8       # the arrow held at most this long: ~290 map px at WALK_SPEED, short of h_west from anywhere left of
                       # the market portal's 838 + 200
WAY_BACK_UP_S = 0.15   # Up pressed every this long while walking
# A room off Henesys roads, outside an NPC trip (a sign-in inside the Weapon Store; owner, 2026-12-04): out through its door
# first, then MARKET_WAY_BACK. map: (its door's x, the map the door leads to).
# The Weapon Store's door 'out00' at x 244 (npc_trip's), the shopkeeper to its left, a little floor to its right.
MARKET_DOORS = {10001041: (244, 10001040)}
DOOR_WALK_S = (5.0, 1.5)   # no position known: Right held this long with Up pressed (~750 px: the store's width), then Left
# The route through the rooms (owner, 2026-11-09): up the up portals to the 3rd floor, 17-20, a drop (Down + Shift) to the
# 2nd, 16-13, a drop, 7-12, a drop, 6-1. (Each upper floor lies over the next one down: map data, 547-1343 over 367-1523.)
ROUTE = "17-20,16-13,7-12,6-1"
GROUND_Y, UPPER_Y = FLOORS[0], FLOORS[1]
# Each floor's direction is not fixed (owner, 2026-12-13, OWNER_DECISIONS 202): the same floors top down, each floor's
# rooms left to right or right to left, whichever choice walks least along the floors (route_order). A drop lands
# straight below where we stand; a climb lands at the up portals, at the left end; where the last floor ends costs
# nothing (the next channel change puts us at SPAWN). ROUTE's own direction wins a tie.
SPAWN = (GROUND_Y, 627)   # a channel change: x 627, falling to the ground (96%; to_wait_spot)


def route_order(rooms, start=SPAWN):
    """A sweep's rooms (ROUTE's order) in the order that walks least from start (floor y, map x): the floors top down
    as ROUTE has them, each floor's rooms left to right or right to left."""
    by_floor = {}
    for r in rooms:
        by_floor.setdefault(entrance_floor(r), []).append(r)
    floors = sorted(by_floor, key=FLOORS.index, reverse=True)
    if not floors:
        return list(rooms)
    xs = {r: ENTRANCE_PORTALS[r][0] for r in rooms}
    top = FLOORS.index(floors[0])
    x0 = UP_PORTALS[FLOORS[top - 1]] if FLOORS.index(start[0]) < top else start[1]   # (climbed, or dropped from above)
    asc = [sorted(by_floor[f], key=xs.get) for f in floors]
    route_dir = [by_floor[f] == a for f, a in zip(floors, asc)]   # (ROUTE's direction: rooms came in its order)
    best = None
    for dirs in itertools.product((True, False), repeat=len(floors)):
        x, walked, order = x0, 0, []
        for a, up in zip(asc, dirs):
            seq = a if up else a[::-1]
            walked += abs(x - xs[seq[0]]) + abs(xs[seq[-1]] - xs[seq[0]])
            x = xs[seq[-1]]
            order += seq
        key = (walked, list(dirs) != route_dir)
        if best is None or key < best[0]:
            best = (key, order)
    return best[1]
UP_PORTAL, DOWN_PORTAL = UP_PORTALS[GROUND_Y], DOWN_PORTALS[UPPER_Y]   # (the ground <-> 1st floor pair: store.py)
MINIMAP_CENTER = (478, 1076)  # the entrance's miniMap centerX / centerY
MINIMAP_SCALE = 16            # miniMap mag 4: one minimap pixel = 16 map pixels
EXIT_DOT = (EXIT_PORTAL_X + MINIMAP_CENTER[0]) / MINIMAP_SCALE   # the exit on the minimap: 39.7
MINIMAP_SIZE = (133, 81)      # the entrance's miniMap width / height (2126 x 1300) at that scale
DOT_ABOVE_FLOOR = 110         # map pixels: the minimap draws a dot ~7 px above its floor's line (measured 2026-11-09: our
                              # dot read y -107 on the ground floor, y 3); with floors 240 apart it must be allowed for
COLLAPSED_BUTTONS = cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_collapsed_buttons.png"))
COLLAPSED_BUTTONS_MIN_X = 150   # after a map's name ("Hidden Street : Free Market <1>" is ~200 px)
MINIMAP_TITLEBAR = cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_titlebar.png"), cv2.IMREAD_GRAYSCALE)
# The title bar's left part too, before the panel's -/+ buttons: on a room with a narrow minimap (FM4, FM1) the buttons sit
# inside the whole template's width and it scored 0.64-0.66; this part 0.999. macOS and Linux only (not checked on Windows,
# which may need it too).
MINIMAP_TITLEBARS = [MINIMAP_TITLEBAR] + ([np.ascontiguousarray(MINIMAP_TITLEBAR[:, :70])] if sr.gio.WINE else [])
MINIMAP_HEADER_ICON = cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_header_icon.png"), cv2.IMREAD_GRAYSCALE)
# The second one: the brown rock rooms' emblem (a sun: rooms 7-12 and 17-20). Without it their full state was told by the
# header's band only (_has_header), which the rocks behind the see-through header leave at a spread of 37-43 (limit 45) and
# every fade darkens: read "compact", M pressed (2026-12-27). It matches at 0.93-1.00, faded frames too; 0.19 on the
# Entrance's emblem.
MINIMAP_HEADER_ICONS = [MINIMAP_HEADER_ICON,
                        cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_header_icon_sun.png"), cv2.IMREAD_GRAYSCALE)]
MINIMAP_BOTTOM_EDGE = cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_bottom_edge.png"), cv2.IMREAD_GRAYSCALE)
BOTTOM_EDGE_BELOW = {"compact": 93, "full": 137}   # bottom edge template's y minus the title bar's y
LAST_PANEL_X = 4   # where the panel's title bar was last seen (the game's default spot)
LAST_PANEL = None  # (x, y) of the title bar's last match: looked for around it first
NEAR_PX = 48       # ... this far around it (the panel moves only between its states and map sizes: a miss there, the whole
                   # search area; the whole screen on every look took half the runner's CPU while walking)
PICTURE_OFFSET = (17, 25)     # the map picture's top-left, from the title bar template's top-left (compact panel)
WALK_SPEED = 160     # map pixels per second while an arrow key is held (measured)
TAP_S = 0.1          # how long to tap an arrow key per minimap pixel (16 map pixels) left to go
TAP_MAX_S = 0.4      # a tap grows (1.4x each time the dot didn't move) to this at most: unbounded, 30 taps that never moved
                     # reached hours (2026-11-19: a message box held the keys)
PORTAL_DOTS = os.path.join(sr.ROOT, "templates", "portal_dots.json")   # dot positions where each portal let us in
if sr.gio.WINE:   # each platform its own file (_mac, _linux), with its PCs' counts merged
    PORTAL_DOTS = os.path.join(sr.ROOT, "templates", f"portal_dots_{sr.gio.PLATFORM}.json")   # (started as a copy of
                                                                                             #  the shared one)
# Learning which spot lets us in, paused (owner, 2026-11-30): the best spots had settled, and a miss can't tell a bad spot
# from a lagging or cut connection, so more counts would more likely move a good spot than improve it. The spots are still
# read (portal_dots); nothing is written. MM_LEARN_PORTALS=1 turns it back on, e.g. after a game update moves the portals.
LEARN_PORTALS = os.environ.get("MM_LEARN_PORTALS") == "1"
STUCK_CHANNELS = 3   # failed channel changes in a row (not refusals): the client restarted (login.restart_or_stop)
JUMP_SETTLE_S = 0.9   # after the jump on arrival, the camera's rise: the room isn't looked at before this
LATE_PASSES = 3   # at most this many more passes through a room for shops the server listed late (batches 0.5 s
                  # apart, up to 4 seen; each pass reads the list again when it starts)
JUMPED = {}   # room -> whether its last entry jumped (an upstairs room without a shop on its top row isn't jumped in)
JUMP_ROOMS = set(range(7, 13)) | set(range(17, 21))   # the rock layout's rooms (map data, 2026-11): jump (Shift) on
                                                     # arrival to see the top row of shops; 1-6, 13-16: the ground layout
TOP_ROW_SIGN_Y = 100   # a sign point higher on screen than this is an upstairs room's top row (its signs at y 0-19 with
#                        the jump, the next row from 180): a buy order there jumps, one lower doesn't
FADE_DARK = 25   # mean screen brightness (0-255) while the game fades between maps


# PINNED (config.local.json "minimap_pinned": true; owner, 2026-11-12): the minimap stays open in its full state (the map's
# name in its header, the map under it) in the screen's bottom right, and the name and our dot are read from that panel.
# M is pressed only until it has been seen there once (MINIMAP_PLACED). Its place is found on every look: the game keeps
# it on screen, so it depends on the state and map size.
PINNED = bool(sr._local_setting("minimap_pinned", False))
# The full state's map, from where the compact state's is (its header above), measured 2026-11-12: the Entrance's, and a
# room's (from arrivals at the recorded entrances, tools/record_portals.py).
FULL_PICTURE_SHIFT = (3, 43)
FULL_ROOM_SHIFT = (0, 39)


def minimap_panel(frame):
    """Top-left of the open minimap panel's "MINI MAP" title bar, or None (collapsed or hidden).
    The panel is see-through; its title bar isn't, so that's what's matched. The server's
    scrolling announcement can pass over the title bar: then the panel's bottom edge gives its
    height, and its left edge is where the title bar was last seen (the panel doesn't move by itself)."""
    global LAST_PANEL_X, LAST_PANEL
    if LAST_PANEL is not None:
        x0, y0 = max(LAST_PANEL[0] - NEAR_PX, 0), max(LAST_PANEL[1] - NEAR_PX, 0)
        near = frame[y0:LAST_PANEL[1] + NEAR_PX + MINIMAP_TITLEBAR.shape[0], x0:LAST_PANEL[0] + NEAR_PX + MINIMAP_TITLEBAR.shape[1]]
        if near.shape[0] >= MINIMAP_TITLEBAR.shape[0] and near.shape[1] >= MINIMAP_TITLEBAR.shape[1]:
            near = cv2.cvtColor(near, cv2.COLOR_BGR2GRAY)
            score, (x, y) = max(cv2.minMaxLoc(cv2.matchTemplate(near, tpl, cv2.TM_CCOEFF_NORMED))[1::2]
                                for tpl in MINIMAP_TITLEBARS)
            if score >= 0.9:
                LAST_PANEL_X, LAST_PANEL = x0 + x, (x0 + x, y0 + y)
                return LAST_PANEL
    area = cv2.cvtColor(frame if PINNED else frame[0:300, 0:400], cv2.COLOR_BGR2GRAY)   # (unpinned: the top-left corner)
    score, (x, y) = max(cv2.minMaxLoc(cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED))[1::2] for tpl in MINIMAP_TITLEBARS)
    if score >= 0.9:
        LAST_PANEL_X, LAST_PANEL = x, (x, y)
        return x, y
    _, score, _, (_, edge_y) = cv2.minMaxLoc(cv2.matchTemplate(area, MINIMAP_BOTTOM_EDGE, cv2.TM_CCOEFF_NORMED))
    if score < 0.9:
        return None
    for panel_y in (edge_y - BOTTOM_EDGE_BELOW["full"], edge_y - BOTTOM_EDGE_BELOW["compact"]):
        if panel_y >= 0 and (panel_y == edge_y - BOTTOM_EDGE_BELOW["compact"] or _has_header(frame, LAST_PANEL_X, panel_y)):
            return LAST_PANEL_X, panel_y
    return None


def _has_header(frame, px, py):
    """The full state's header with the map's emblem, under the title bar at (px, py). The emblem pictures: the
    Entrance's and the brown rooms' sun (MINIMAP_HEADER_ICONS). Another map's emblem: the header's band beside it, an
    even light blue (B, G, R about 205, 189, 159) on every map, where the compact state shows the map picture (dark and
    uneven, about 96, 100, 97); a fade darkens the band, not the emblem's match."""
    header = cv2.cvtColor(frame[py:py + 70, px:px + 60], cv2.COLOR_BGR2GRAY)
    if header.shape[0] >= MINIMAP_HEADER_ICON.shape[0] and header.shape[1] >= MINIMAP_HEADER_ICON.shape[1] and \
            any(cv2.matchTemplate(header, icon, cv2.TM_CCOEFF_NORMED).max() >= 0.8 for icon in MINIMAP_HEADER_ICONS):
        return True
    band = frame[py + 18:py + 58, px + 44:px + 150].reshape(-1, 3).astype(np.float32)
    return band.shape[0] == 40 * 106 and band[:, 0].mean() > 170 and band.std(axis=0).max() < 45


def minimap_picture(frame):
    """(x0, y0, x1, y1) of the map picture in the compact minimap panel (PINNED: in the full one too),
    or None if the panel isn't open in that state. The picture sits at a fixed offset below the title bar. (It's
    see-through, so it's told apart from the full state by what that one adds instead: a header
    with the map's emblem.)"""
    panel = minimap_panel(frame)
    if panel is None:
        return None
    px, py = panel
    if _has_header(frame, px, py):
        if not PINNED:
            return None   # the full state
        px, py = px + FULL_PICTURE_SHIFT[0], py + FULL_PICTURE_SHIFT[1]   # (pinned: the full state's map)
    x0, y0 = px + PICTURE_OFFSET[0], py + PICTURE_OFFSET[1]
    w, h = MINIMAP_SIZE
    return x0, y0, x0 + w - 1, y0 + h - 1


def minimap_state(frame, ocr=True):
    """"compact" (map only), "full" (map under a header with the map's name), "collapsed"
    (title bar with the map's name only) or None. ocr=False: the picture checks only (milliseconds), without
    the OCR of the title strip (0.5-1.3 s) that settles a collapsed bar the button picture didn't match."""
    panel = minimap_panel(frame)
    if panel is not None:
        return "full" if _has_header(frame, *panel) else "compact"
    # Collapsed: the title bar's buttons (" -  +  WORLD") show with no panel under them (a picture
    # match, ~1 ms; reading the bar's text with OCR took ~0.5 s and it's checked often).
    # (The open panel's title bar has the same buttons, but right after "MINI MAP"; the collapsed bar
    # has them after the map's long name.)
    _, score, _, (bx, _) = cv2.minMaxLoc(cv2.matchTemplate(frame[0:24, 0:340], COLLAPSED_BUTTONS, cv2.TM_CCOEFF_NORMED))
    if score >= 0.95 and bx >= COLLAPSED_BUTTONS_MIN_X:
        return "collapsed"
    if not ocr:
        return None
    # (The map's own title words: a shop sign behind the strip can say "Market" too.)
    return "collapsed" if re.search(r"Hidden\s*Street|Free\s*Market", sr.ocr_text(frame[0:28, 0:330])) else None


QUICK_PRESS_WAIT_S = 0.35   # after an M press, how long the quick way looks for the wanted state (it shows in 0.03 s)
PINNED_SHOW_S = 1.0         # (PINNED) after a fade ends, up to this long for the panel to show before any M
PINNED_WAIT_MAX_S = 5.0     # ... and at most this long in all (a loading screen that doesn't end)
# (PINNED) The panel seen in the bottom right in its full state once: from then on M is never pressed, whatever a look
# reads (owner, 2026-12-27). Before that (a fresh game: the panel top left, maybe collapsed) M may set it up; a new game
# client (login.restart_client) starts over.
MINIMAP_PLACED = False


def minimap_new_game():
    """A new game client: its panel isn't known to be in place yet (MINIMAP_PLACED)."""
    global MINIMAP_PLACED
    MINIMAP_PLACED = False


def keep_minimap_bottom_right(hwnd):
    """(PINNED) The open minimap panel dragged by its title bar to the screen's bottom right, wherever it is seen
    elsewhere (owner, 2026-11-13; a fresh game puts it top left).
    The drag aims past the corner: the game keeps the panel on screen, so it lands flush in the corner. True if it's
    there (or not open: nothing to move)."""
    frame = sr.grab(hwnd)
    panel = minimap_panel(frame)
    h, w = frame.shape[:2]
    if panel is None or (panel[0] >= w // 2 and panel[1] >= h // 2):
        return True
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + panel[0] + 30, top + panel[1] + 8)   # (on "MINI MAP", the bar's left part: not its buttons)
    sr.require_game_in_front()
    sr.gio.mouse_down()
    time.sleep(0.1)
    sr.move_mouse(left + w - 1, top + h - 1)
    time.sleep(0.1)
    sr.gio.mouse_up()
    time.sleep(0.2)
    moved = minimap_panel(sr.grab(hwnd))
    ok = moved is not None and moved[0] >= w // 2 and moved[1] >= h // 2
    print(f"  the minimap {'moved' if ok else 'did not move'} to the bottom right (title bar at {panel} -> {moved})")
    return ok


def _panel_in_corner(frame):
    """The minimap panel seen in the screen's bottom right quarter (where keep_minimap_bottom_right leaves it)."""
    panel = minimap_panel(frame)
    h, w = frame.shape[:2]
    return panel is not None and panel[0] >= w // 2 and panel[1] >= h // 2


def set_minimap(hwnd, want):
    """Press M until the minimap is in the wanted state. M cycles compact -> full -> collapsed -> compact, each
    press showing within 0.03 s. The quick way first: after each press only the picture checks (OCR takes 0.5-1.3 s a
    look); if that doesn't get there, the careful way (_set_minimap_careful).
    PINNED: the full state in the bottom right, and once it's been seen there (MINIMAP_PLACED) no M ever: True while the
    panel is open, whichever state a look reads."""
    global MINIMAP_PLACED
    if PINNED:
        want = "full"
        # M only once the panel could show: right after a channel change or a portal the game is still fading in, the
        # panel unseen, and each M would toggle it (owner, 2026-11-29: no toggling)
        start = quiet = time.time()
        seen = f = None
        twice = False
        while time.time() - start < PINNED_WAIT_MAX_S:
            f = sr.grab(hwnd)
            state = minimap_state(f, ocr=False)
            if state is not None and state == seen:
                twice = True
                break   # (the same on two looks: a room's fade-in can read "compact" for one)
            seen = state
            if _went_dark(f):
                quiet = time.time()
            elif state is None and time.time() - quiet >= PINNED_SHOW_S:
                break
            time.sleep(0.05)
        # (already in place in the wanted state: the loop's last look is enough, no more screenshots)
        if twice and seen == want and _panel_in_corner(f):
            MINIMAP_PLACED = True
            return True
        keep_minimap_bottom_right(hwnd)
        f = sr.grab(hwnd)
        state = minimap_state(f, ocr=False)
        if state == want:
            MINIMAP_PLACED = MINIMAP_PLACED or _panel_in_corner(f)
            return True
        if MINIMAP_PLACED:   # (never toggled once in place: a misread or a covered panel isn't fixed by M)
            return state in ("full", "compact")
    for _ in range(4):
        if minimap_state(sr.grab(hwnd), ocr=False) == want:
            time.sleep(0.04)
            if minimap_state(sr.grab(hwnd), ocr=False) == want:   # (twice: not a frame mid-animation)
                return True
        sr.press_key("m")
        end = time.time() + QUICK_PRESS_WAIT_S
        while time.time() < end:
            time.sleep(0.04)
            if minimap_state(sr.grab(hwnd), ocr=False) == want:
                break
    return _set_minimap_careful(hwnd, want)


def _set_minimap_careful(hwnd, want):
    """Press M until the minimap is in the wanted state, judging every frame with OCR as needed."""
    for _ in range(4):
        before = minimap_state(sr.grab(hwnd))
        if before == want:
            return True
        sr.press_key("m")
        # Until the minimap has settled in a new state: the same state seen twice in a row (during
        # its animation a frame can look like another state).
        end, last = time.time() + 1.0, None
        while time.time() < end:
            time.sleep(0.06)
            now = minimap_state(sr.grab(hwnd))
            if now is not None and now != before and now == last:
                break
            last = now
    time.sleep(0.06)
    return minimap_state(sr.grab(hwnd)) == want and minimap_state(sr.grab(hwnd)) == want


def my_dot(frame):
    """(dot x, floor y) of our character on the Entrance's minimap: the yellow dot's centre in minimap
    pixels (to the half pixel; one minimap pixel is 16 map pixels), or None if it isn't showing."""
    pic = minimap_picture(frame)
    if pic is None:
        return None
    x0, y0, x1, y1 = pic
    area = frame[y0:y1 + 1, x0:x1 + 1].astype(int)
    b, g, r = area[..., 0], area[..., 1], area[..., 2]
    yellow = ((r > 200) & (g > 200) & (b < 80)).astype(np.uint8)
    n, _, stats, centers = cv2.connectedComponentsWithStats(yellow)
    if n < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, 4]))   # the dot is the biggest yellow blob
    if stats[k, 4] < 8:
        return None
    my = centers[k][1] * MINIMAP_SCALE - MINIMAP_CENTER[1] + DOT_ABOVE_FLOOR
    return round(centers[k][0] * 2) / 2, min(FLOORS, key=lambda f: abs(my - f))


def entrance_floor(room):
    """The Entrance floor (its y) of this room's portal."""
    return min(FLOORS, key=lambda f: abs(ENTRANCE_PORTALS[room][1] - f))


def find_dot(hwnd, tries=12):
    """my_dot on fresh frames: another dot (a player, an NPC) can be drawn over ours for a moment. Disconnected at once
    when the game went back to its login server (no dot can come). Not seen in any: our own move messages (packet_dot)."""
    import login
    for _ in range(tries):
        login.check_connected()
        pos = my_dot(sr.grab(hwnd))
        if pos is not None:
            return pos
        time.sleep(0.25)
    return packet_dot()


FALL_G = 2000.0        # map px/s^2: a fall's pull (the spawn's fall, below)
LAND_MARGIN_S = 0.1    # ... and this after it, to be standing


def await_landing():
    """A map just loaded: our client's first move is the spawn point, in the air (foothold 0), and the fall sends no
    other; an arrow held then walks in the air and lands past a portal next to the spawn (room 7's, from floor 1's spawn
    at x 525, 2026-11-29). Waits out the fall from that height to the floor below (sqrt(2 h / g), from the message's
    time); nothing when standing or not known."""
    import packet_shop
    if packet_shop.FEED is None or packet_shop.position() is None:
        return
    t, _, y, fh = packet_shop.FEED.moved
    if fh not in (0, None):
        return
    below = min((f for f in FLOORS if f >= y - 10), default=FLOORS[0])
    rest = t / 1e9 + math.sqrt(2 * max(0, below - y) / FALL_G) + LAND_MARGIN_S - time.time()
    if 0 < rest <= 1.0:
        time.sleep(rest)


MOVE_DOT_OFFSET = -0.5   # minimap px: the screen's dot vs (map x + centre) / scale (a channel change's spawn, x 627: 69.06
                         # by the map, read 68.5 on the screen 40 of 40 times; learned portal spots sit 0.1-1.2 below)
MOVE_LAG_MAX_S = 0.6     # a move message covers 510 ms: walked on from it by the clock at most this long


def packet_dot(held=None):
    """my_dot's (dot x, floor) from our client's last move message, when the game server's map is the Entrance: a
    crowd's dots can hide ours (80 players on channel 1, 2026-11-29: a buy trip failed). The floor is the first one at or
    below (a channel change's first move is the spawn point in the air, (627, -197); the fall sends none). held (arrow,
    since time.time()): walked on at WALK_SPEED since the message (or since the arrow went down). None if not known."""
    import packet_shop
    if packet_shop.FEED is None or server_location() != "entrance" or packet_shop.position() is None:
        return None
    t, x, y, _ = packet_shop.FEED.moved
    if held is not None:
        walked = min(MOVE_LAG_MAX_S, max(0.0, time.time() - max(t / 1e9, held[1])))
        x += (1 if held[0] == "right" else -1) * WALK_SPEED * walked
    return (round(((x + MINIMAP_CENTER[0]) / MINIMAP_SCALE + MOVE_DOT_OFFSET) * 2) / 2,
            min((f for f in FLOORS if f >= y - 10), default=FLOORS[0]))


def _portal_data():
    try:
        with open(PORTAL_DOTS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):   # (missing, or cut short by a kill mid-write)
        return {}


def _write_json(path, data):
    """data to path whole (a temp file, then replaced); the old way if the replace isn't allowed (Windows: the file
    open elsewhere)."""
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        try:
            os.remove(tmp)
        except OSError:
            pass


def portal_dots(key):
    """The minimap dot positions to stand on for this portal, best first: where Up has let us in
    (one where it has also failed ranks lower), then where the map data puts the portal."""
    entries = _portal_data().get(str(key), {})
    tried = sorted(((float(d), ok, bad) for d, (ok, bad) in entries.items() if ok > 0),
                   key=lambda e: (-(e[1] - 3 * e[2]), e[0]))
    # (a floor portal's key: "up0".."up2", "down1".."down3": that floor's (FLOORS index) up or down portal)
    x = ENTRANCE_PORTALS[key][0] if isinstance(key, int) else \
        (UP_PORTALS if key.startswith("up") else DOWN_PORTALS)[FLOORS[int(key[-1])]]
    from_map = round((x + MINIMAP_CENTER[0]) / MINIMAP_SCALE * 2) / 2
    best = tried[0][0] if tried else from_map   # (then a step either side of it: a portal whose one learned spot
    #  is the map data's too had nothing else to try when Up failed there)
    return list(dict.fromkeys([d for d, _, _ in tried] + [from_map, best + 1.0, best - 1.0]))


def record_portal(key, dot, entered):
    """Count whether Up worked standing on this dot position (refines portal_dots over time); paused unless
    LEARN_PORTALS."""
    if not LEARN_PORTALS:
        return
    data = _portal_data()
    counts = data.setdefault(str(key), {}).setdefault(f"{dot:.1f}", [0, 0])
    counts[0 if entered else 1] += 1
    _write_json(PORTAL_DOTS, data)


class WalkInterrupted(Exception):
    """A walk in the Entrance given up: WALK_INTERRUPT said a buy order waits."""


WALK_INTERRUPT = None   # a function: True ends the walk. The money account's sweep: orders.pending (owner, 2026-10-12: the
                        # order trip as soon as it comes, not after the walk to the next room; never during the trip itself)


def walk_to_dot(hwnd, target, log=print):
    """Walk along the floor until the dot is within half a minimap pixel of `target`: the long way in one hold
    (stopping a pixel short), the rest in taps that adjust if they overshoot or don't move."""
    import room_crawler
    tap, last = TAP_S, None
    for i in range(30):
        if WALK_INTERRUPT is not None and WALK_INTERRUPT():
            raise WalkInterrupted()
        # a game message box takes every key while it's open (a missed rush can leave "The room could not be found." up,
        # 2026-11-19): closed at the start and whenever we didn't move
        if i == 0 and room_crawler.dismiss_popup(hwnd):
            log("  closed a message box that was holding the keys")
        pos = find_dot(hwnd)
        if pos is None:
            path = sr.capture_path("failed", what="mover_no_dot")
            cv2.imwrite(path, sr.grab(hwnd))
            log(f"  can't see our dot on the minimap; screenshot: {path}")
            return False
        diff = target - pos[0]
        # (half a minimap pixel is 8 map pixels: a portal is far wider. With a quarter, 30 taps overshooting one way
        # and the other weren't enough: room 12, 2026-11-12)
        if abs(diff) <= 0.5:
            return True
        if diff == last and room_crawler.dismiss_popup(hwnd):
            log("  closed a message box that was holding the keys")
            last = None
            continue
        if last is not None and abs(last) <= 2:
            if diff * last < 0:
                tap *= 0.7    # overshot: shorter taps
            elif diff == last:
                tap = min(tap * 1.4, TAP_MAX_S)    # didn't move: longer taps
        key = "right" if diff > 0 else "left"
        cells = abs(diff)
        hold = (cells - 1) * MINIMAP_SCALE / WALK_SPEED if cells > 2 else tap * cells
        if WALK_INTERRUPT is None or hold <= 0.3:
            sr.hold_key(key, hold)
        else:   # (a long hold, seconds: an order that comes meanwhile isn't kept waiting for its end)
            sr.key_down(key)
            try:
                end = time.time() + hold
                while time.time() < end:
                    time.sleep(min(0.1, max(0.0, end - time.time())))
                    if WALK_INTERRUPT():
                        raise WalkInterrupted()
                    if sr.GAME_HWND is not None and not sr._game_is_in_front(sr.GAME_HWND):
                        break   # (another window in front: let go now, not after the hold; sr.key_up releases in the game)
            finally:
                sr.key_up(key)
        last = diff
        time.sleep(0.3)   # let the minimap catch up
    log(f"  couldn't get the dot onto {target}")
    return False


def go_through_portal(hwnd, key, went_through, log=print):
    """Stand on this portal's learned dot position and press Up (went_through() presses it and says
    whether it worked). If it ever doesn't, the next-best position, 3 at most, then the game restarted. A portal the
    client entered that the server never answered (packet_shop.portal_unanswered, after PORTAL_MAP_S): the game takes
    no other till it does, so no more Ups nor misses recorded against the spots; the game restarted at once."""
    import login
    import packet_shop
    stuck = None
    for k, dot in enumerate(portal_dots(key)[:3]):
        if k and isinstance(key, int) and server_location() == key:   # (a late answer to the last Up: never Up again
            log(f"  in room {key} after all (the game server's map)")    #  inside the room, nor a restart for it)
            return True
        stuck = packet_shop.portal_unanswered(PORTAL_MAP_S)
        if stuck:
            break
        if back_into_market(hwnd, log):
            return False   # (a missed rush took the exit: back in the Entrance, this step given up; no restart)
        if not walk_to_dot(hwnd, dot, log):
            continue   # (that spot not reached: the next one, not the room given up)
        entered = went_through()
        stuck = None if entered else packet_shop.portal_unanswered(PORTAL_MAP_S)
        if stuck:
            break   # (this Up was taken: the server's answer is what's missing, not the spot)
        record_portal(key, dot, entered)
        if entered:
            return True
        log(f"  Up at dot {dot} didn't go through portal {key}; trying the next spot")
    if stuck:
        log(f"  the server never answered the client's portal {stuck!r}: the game takes no portal till it does; "
            "restarting the game")
        login.restart_or_stop(f"the server never answered portal {stuck}", log)
        return False
    log(f"  portal {key}: {STUCK_CHANNELS} tries failed: restarting the game")
    login.restart_or_stop(f"couldn't use portal {key} after {STUCK_CHANNELS} tries", log)
    return False


# The minimap's title as OCR reads it: "Hidden Street : Free Market <3>" (the brackets also come out
# as "≤1>" or "<10="), "... Free Market Entrance". Only that, with a room in ROOMS, is a map name: the scrolling
# announcement or a sign under the title can give other digits after "Market" (rooms 2006, 0, 2995000: 2026-10-09).
ROOM_TITLE = re.compile(r"Free\s*Market\s*[<≤«‹(\[{]\s*([\dlIi|!]{1,2})\s*[>≥»›)\]}=]")
ONE_LIKE = str.maketrans("lIi|!", "11111")   # (OCR reads this font's "1" as "l", in the pinned panel's white header as "i")
ENTRANCE_TITLE = re.compile(r"Free\s*Market\s*Entrance")
ROOMS = range(1, 21)
MAP_READ_GAP_S = 0.2   # two readings of the map's name must agree this far apart (not one frame read twice)
MAP_READ_TRIES = 10


def parse_map_name(text):
    """"entrance", a room number (1-20), or None for anything else (unknown)."""
    if ENTRANCE_TITLE.search(text or ""):
        return "entrance"
    m = ROOM_TITLE.search(text or "")
    room = int(m.group(1).translate(ONE_LIKE)) if m else None
    return room if room in ROOMS else None


def read_map_text(frame):
    """(map name or None, the OCR text): OCR of the minimap title's letters (black when it's collapsed, then white
    when open; PINNED: the open panel's header first), which also leaves out the yellow announcement."""
    x0, y0, x1, y1 = sr.MINIMAP_BOX
    panel = minimap_panel(frame) if PINNED else None
    texts = []
    if panel is not None:
        # (pinned: the full state's header text alone, beside its emblem, twice the size, white from 170: read with the
        # whole panel, room 10 came out as "<ib>")
        px, py = panel
        text = frame[py + 18:py + 58, px + 44:min(frame.shape[1], px + 260)]
        clean = cv2.cvtColor(np.where(text.min(axis=2) > 170, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        clean = cv2.copyMakeBorder(cv2.resize(clean, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC),
                                   10, 10, 10, 10, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        texts.append(sr.ocr_text(clean))
        name = parse_map_name(texts[-1])
        if name is not None:
            return name, texts[-1]
        x0, y0, x1, y1 = px, py, px + x1 - x0, py + y1 - y0   # (else the whole panel)
    area = frame[y0:y1, x0:x1]
    for mask in (area.max(axis=2) < 60, area.min(axis=2) > 190):
        texts.append(sr.ocr_text(cv2.cvtColor(np.where(mask, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)))
        name = parse_map_name(texts[-1])
        if name is not None:
            return name, texts[-1]
    return None, " | ".join(texts)


def read_map_name(frame):
    """"entrance", a room number, or None (see read_map_text)."""
    return read_map_text(frame)[0]


def map_name_now(hwnd, expect=None, log=print):
    """"entrance", a room number, or None: the game server's latest map load (server_location), else read from the
    minimap (its title bar when it's collapsed; PINNED: the open panel's header). Counts only when two readings at least
    MAP_READ_GAP_S apart agree, even the map we expect to be on: one misread "room 7" would send the mover the wrong way,
    or press Up somewhere unknown. The scrolling announcement can cover the title: up to
    MAP_READ_TRIES tries. Anything but a clean agreement on what was expected is logged with the OCR
    text and a screenshot (captures/<day>/failed/*_map_*.png)."""
    where = server_location()
    if where is not None:   # (the screen only when the game server's map isn't known: owner, 2026-11-26)
        return where
    readings, frame, name = [], None, None   # (time, name, OCR text)
    for k in range(MAP_READ_TRIES):
        if k:
            # After a reading of a name, the next one no sooner than MAP_READ_GAP_S later (to agree with it).
            last_t, last_name, _ = readings[-1]
            time.sleep(max(0.15, last_t + MAP_READ_GAP_S - time.time()) if last_name is not None else 0.15)
        frame = sr.grab(hwnd)
        name, text = read_map_text(frame)
        now = time.time()
        if name is not None and any(n == name and now - t >= MAP_READ_GAP_S for t, n, _ in readings):
            readings.append((now, name, text))
            break
        readings.append((now, name, text))
        name = None
    others = {n for _, n, _ in readings if n is not None and n != name}
    if name is None and frame is not None and not sr.is_blank(frame):
        # No map name and no game status bar (twice, 0.5 s apart: not a map's fade): the game is on its login screens,
        # its server connection lost. Said at once, for the runner to log back in (owner, 2026-11-15)
        import login
        if not login.in_game(frame):
            time.sleep(0.5)
            again = sr.grab(hwnd)
            if not sr.is_blank(again) and not login.in_game(again):
                raise login.Disconnected("the game isn't in a map (on its login screens: lost its server connection)")
    if name is None or (expect is not None and name != expect) or others:
        path = sr.capture_path("failed", what=f"map_expected_{expect}")
        if frame is not None:
            cv2.imwrite(path, frame)
        log(f"  map name: {name!r}" + (f" (expected {expect!r})" if expect is not None else "")
            + f"; readings {[n for _, n, _ in readings]}, OCR {[t for _, _, t in readings]}; screenshot: {path}")
    return name


LOCATION = (None, 0)   # where we are as last confirmed ("entrance", a room, or None), and sr.PAUSES then


def set_location(where):
    global LOCATION
    LOCATION = (where, sr.PAUSES)


def known_location():
    """Where we are, as last confirmed, if nothing since could have moved us: we only change maps
    through portals (up_into_new_map forgets the location) and channel changes, and a pause means
    someone else had the game."""
    where, pauses = LOCATION
    return where if pauses == sr.PAUSES else None


PORTAL_TRIES_RESTART = 3   # Ups in a row that took us nowhere: the game restarted (owner, 2026-12-04)
UP_FAILS = [0, 0.0]        # (Ups that took us nowhere in a row, the last one's time.time())
UP_FAILS_FORGET_S = 120    # a miss this long ago doesn't count toward the next


def up_into_new_map(hwnd, wait=3.0, log=print, again_s=None, by_server=False):
    """_up_into_new_map, and the game restarted (login.restart_or_stop: GameRestarted once back in) when the client's
    portal is still unanswered by the server (packet_shop.portal_unanswered: the game takes no other portal till it is)
    or after PORTAL_TRIES_RESTART Ups in a row took us nowhere. True if the map changed."""
    if _up_into_new_map(hwnd, wait, again_s, by_server):
        UP_FAILS[0] = 0
        return True
    import login
    import packet_shop
    now = time.time()
    UP_FAILS[:] = [(UP_FAILS[0] if now - UP_FAILS[1] < UP_FAILS_FORGET_S else 0) + 1, now]
    stuck = packet_shop.portal_unanswered(PORTAL_MAP_S)
    if stuck or UP_FAILS[0] >= PORTAL_TRIES_RESTART:
        why = (f"the server never answered portal {stuck!r}" if stuck
               else f"Up took us nowhere {UP_FAILS[0]} times in a row")
        UP_FAILS[0] = 0
        log(f"  {why}: restarting the game")
        login.restart_or_stop(why, log)
    return False


def _up_into_new_map(hwnd, wait, again_s, by_server):
    """Press Up and wait for a new map. A map change fades the screen to black for a moment, which
    walking or other players never do, so watch for that (no need to touch the minimap). True if
    the map changed. again_s: Up pressed again every again_s until the screen starts to darken (a room left the moment
    it was entered: the game ignores a portal's Up just after arriving). by_server: once the new map shows, no 0.4 s for
    its fade-in when the game server's set field for it is in (a room's exit: the caller looks for the minimap as it
    shows; not at the set field alone: the next steps read the screen, dark till then)."""
    import packet_shop
    set_location(None)   # wherever this leads, it's to be confirmed
    # (our moves in the recording: the client's side is read, its "enter portal" too, sent the moment Up takes one)
    reads_client = not again_s and packet_shop.position() is not None
    t_up = time.time()
    sr.press_key("up")
    deadline, darkest, last_up, dark_at = time.time() + wait, 255.0, time.time(), None
    feed = packet_shop.FEED is not None and packet_shop.FEED.fresh()
    while time.time() < deadline:
        if dark_at is not None and feed and time.time() - dark_at < DARK_PACKET_MAX_S \
                and packet_shop.map_now(since=t_up) is None:
            time.sleep(0.03)   # (dark, and the new map can't show before the server sends it: no screenshot till then)
            continue
        f = sr.grab(hwnd)
        level = float(f[30:690:4, ::4].mean())
        darkest = min(darkest, level)
        if darkest < FADE_DARK and dark_at is None:
            dark_at = time.time()
        if reads_client and darkest >= FADE_DARK and time.time() - t_up >= NO_PORTAL_S \
                and packet_shop.portal_since(t_up) is None:
            return False   # (Up took no portal: not on one; not the whole wait for a fade that won't come)
        if again_s and darkest >= FADE_DARK and level > FADE_DARK * 2 and time.time() - last_up >= again_s:
            sr.press_key("up")   # (not once it has started to darken: that Up could take the next map's portal)
            last_up = time.time()
        if darkest < FADE_DARK and level > FADE_DARK * 2:   # went dark, and the new map is showing
            if not (by_server and packet_shop.map_now(since=t_up) is not None):
                time.sleep(0.4)   # let it finish fading in
            return True
        time.sleep(0.03)
    if darkest >= FADE_DARK and packet_shop.portal_since(t_up) is not None \
            and packet_shop.map_now(since=t_up, wait_s=PORTAL_MAP_S) is not None:
        # (the client went through a portal and the server was slow to send the new map, 3.9 s on 2026-11-26: more Ups
        #  would be pressed inside the room): its fade awaited as a rush's (_new_map_after_rush)
        end = time.time() + FADE_START_S
        while time.time() < end and not _went_dark(sr.grab(hwnd)):
            time.sleep(0.02)
        end = time.time() + 3.0
        while time.time() < end and _went_dark(sr.grab(hwnd)):
            time.sleep(0.02)
        time.sleep(0.4)
        return True
    return darkest < FADE_DARK   # went dark and is still loading, or never changed


def change_floor(hwnd, to_floor, log=print):
    """To that Entrance floor, a floor at a time: up by each floor's up portal (its left end), down by a drop, by its
    down portal (its right end) only if that missed. Same map, so the minimap stays open and the dot shows which floor
    we're on. A portal is rushed first (straight at it, Up tapped near it; owner, 2026-10-16), the careful way
    (go_through_portal: onto the learned spot, then Up) only if that missed."""
    pos, came_up, replans = find_dot(hwnd), False, 0
    while pos is not None and pos[1] != to_floor:
        here = FLOORS.index(pos[1])
        step = FLOORS[here + (1 if FLOORS.index(to_floor) > here else -1)]
        key = f"{'up' if FLOORS.index(step) > here else 'down'}{here}"
        log(f"  to floor {FLOORS.index(step)} ({'a drop' if key.startswith('down') else key})")
        if key.startswith("down") and _drop_floor(hwnd, step):
            pos, came_up = find_dot(hwnd), False
            continue
        # (just up an up portal: we stand on this floor's up portal: Up again where we are)
        if not (came_up and _up_here(hwnd, step)) and not _rush_floor(hwnd, key, pos[1], step, log):
            # (fell off the floor the step started from, e.g. the spawn's fall just after a channel change: planned again
            #  from where we are; the careful way would press Up at that floor's portal spot on the wrong floor till the
            #  game is restarted, 2026-11-26)
            now = find_dot(hwnd)
            if now is not None and now[1] != pos[1] and replans < 2:
                log(f"  on floor {FLOORS.index(now[1])} now, not {here}: planning again from there")
                pos, came_up, replans = now, False, replans + 1
                continue
            if not _careful_floor(hwnd, key, step, log):
                return False
        pos, came_up = find_dot(hwnd), key.startswith("up")
    return pos is not None


WAIT_FLOOR = 1   # (FLOORS index) the no-store buyer waits on this floor or the ground, where it lands (to_wait_spot)


def to_wait_spot(hwnd, log=print):
    """Where the buyer with no store waits for orders (traders.no_store; owner, 2026-12-04, -05 and -07): in the
    Entrance, on the ground or floor WAIT_FLOOR just where it is (no walk to a portal, none up from the ground), dropped
    to WAIT_FLOOR from above. It helps only orders in this channel: a channel change puts us at the Entrance's spawn,
    x 627 falling to the ground, or (4%, mostly from an upper floor) x 525 landing on floor 1. Out of a room first (the
    store's room). An order that comes meanwhile ends the walk (WalkInterrupted). True there."""
    global WALK_INTERRUPT
    import orders
    try:
        where = server_location()
        if isinstance(where, int):
            log(f"=== the buyer waits in the Entrance: out of room {where}")
            if not leave_room(hwnd, log):
                return False
            where = server_location()
        if where != "entrance":
            return False
        pos = find_dot(hwnd)
        if pos is None or pos[1] >= FLOORS[WAIT_FLOOR]:   # (y grows downward: that floor or the ground)
            return pos is not None
        log(f"=== the buyer waits on floor {WAIT_FLOOR}, where it lands")
        WALK_INTERRUPT = orders.pending
        if not change_floor(hwnd, FLOORS[WAIT_FLOOR], log):
            return False
        pos = find_dot(hwnd)
        return pos is not None and pos[1] == FLOORS[WAIT_FLOOR]
    except WalkInterrupted:
        log("  a buy order came: the walk to the wait spot given up")
        return False
    finally:
        WALK_INTERRUPT = None


UP_HERE_S = 2.0      # Up where we stand: for this long at most
UP_AGAIN_S = 0.5     # ... pressed again after this long without our dot leaving the floor (an Up the game ignored)


def _up_here(hwnd, to):
    """Up where we stand, and again every UP_AGAIN_S while our dot is still on the floor we started on; True once it's
    on floor `to`. Watched for UP_HERE_S, as the floor can come late with two games on the PC, and pressed again, as the
    game can ignore an Up right after the last portal: either way the walk to the portal's learned spot would be needless
    (owner, 2026-11-12 and 11-15). Only while still on the starting floor: the up portals are stacked, so an Up on the
    next floor would climb one too many (the floors share one map: the dot moves at once)."""
    start = find_dot(hwnd)
    frm = start[1] if start is not None else None
    end, last_up = time.time() + UP_HERE_S, 0.0
    while time.time() < end:
        pos = my_dot(sr.grab(hwnd))
        seen = pos or packet_dot()   # (Up again only by the screen: a move message tells the climb ~0.5-1 s late)
        if seen is not None and seen[1] == to:
            return True
        if time.time() - last_up >= UP_AGAIN_S and (pos is None and last_up == 0.0 or pos is not None and pos[1] == frm):
            sr.press_key("up")
            last_up = time.time()
        time.sleep(0.05)
    pos = find_dot(hwnd)
    return pos is not None and pos[1] == to


def _drop_floor(hwnd, to, timeout=2.0):
    """Down + jump (Shift) through this Entrance floor onto the one below (owner, 2026-11-09). True once our dot is on it."""
    sr.key_down("down")
    try:
        if sr.rush():   # (Down, then Shift: order 523 pressed both in the same millisecond)
            time.sleep(random.uniform(*sr.RUSH_DROP_GAP_S) * sr.press_pace())
        sr.press_key("shift")
        end = time.time() + timeout
        while time.time() < end:
            d = my_dot(sr.grab(hwnd)) or packet_dot()
            if d is not None and d[1] == to:
                break
            time.sleep(0.05)
    finally:
        sr.key_up("down")
    time.sleep(0.3)   # (landed and still)
    pos = find_dot(hwnd)
    return pos is not None and pos[1] == to


def _rush_floor(hwnd, key, frm, to, log):
    if rush_through_portal(hwnd, portal_dots(key)[0], _on_floor(to), log, floor=frm):
        return True
    log("  rush to the floor portal missed; the careful way")
    _close_box_after_rush(hwnd, log)
    return False


def _careful_floor(hwnd, key, to, log):
    return go_through_portal(hwnd, key, lambda: _up_here(hwnd, to), log)


def enter_room(hwnd, room, log=print, keep_minimap=False, leave_if_empty=True):
    """From the Entrance (minimap open), walk to the room's portal and go in. An upstairs room gets its jump at once (the
    camera settles while the room is confirmed), unless the server's list has no top-row shop that needs it
    (top_row_needs_jump). Then the minimap is collapsed (so it can't cover a shop sign; PINNED: it stays open); the room
    is confirmed by the game server's map, else by its name on the minimap. True if
    inside the room; "empty" if the game server lists no shop in it (nothing else done: the minimap as it was; not with
    leave_if_empty False: the pre-shop looks for a free spot). keep_minimap (the store host; owner, 2026-10-11: "never
    toggle it"): the minimap stays open; the map change through this room's portal is the confirmation."""
    t0 = time.time()
    if not set_minimap(hwnd, "compact"):
        log("  couldn't open the minimap")
        return False
    floor = entrance_floor(room)
    pos = find_dot(hwnd)
    if pos is None:
        log("  can't see our dot on the minimap")
        return False
    if pos[1] != floor and not change_floor(hwnd, floor, log):
        log("  couldn't change floor")
        return False
    if not _rush_into_room(hwnd, room, floor, log):
        return False
    t_in = time.time()
    arrived = find_room_dot(hwnd, tries=4)   # where we arrive = the exit portal (for walking back here later)
    # No shop listed by the game server (packet_shop.room_list_state): leave at once, no jump, no minimap, no name read, no
    # look (owner, 2026-11-15)
    import packet_shop
    if packet_shop.FEED is None:
        packet_shop.start(log=lambda *a: None)   # (a run's first room comes before its first crawl)
    state = None if keep_minimap else packet_shop.room_list_state(
        room, packet_shop.TOP_ROW_Y if room in JUMP_ROOMS else None,
        needs=top_row_needs_jump() if room in JUMP_ROOMS else None)
    if state is not None:   # (the server's map is this room)
        record_entrance(room, arrived, log)
    if leave_if_empty and state == "empty":
        set_location(room)
        log(f"  entering: walking to the portal and through {t_in - t0:.1f}s; the server lists no shops here "
            f"({time.time() - t_in:.1f}s): leaving at once")
        return "empty"
    JUMPED[room] = room in JUMP_ROOMS and state not in ("shops", "empty")
    t_jump = None
    if JUMPED[room]:
        # Upstairs rooms are tall and we arrive near the bottom: a jump brings the top row of shops
        # into view (the camera rises and stays). Right away, so it's settled by the time we scan.
        sr.press_key("shift")
        t_jump = time.time()
    elif room in JUMP_ROOMS:
        # (no shop on the top row by the server's list, or none there that needs it, top_row_needs_jump: the rows below are
        #  in view)
        log("  no unread balloon on the top row (the server's list): no jump")
    if keep_minimap:
        set_location(room)
        if state is None:   # (the map change through the portal is the confirmation here)
            record_entrance(room, arrived, log)
        log(f"  entering: walking to the portal and through {t_in - t0:.1f}s (minimap kept open)")
        return True
    if not set_minimap(hwnd, "collapsed"):
        log("  couldn't collapse the minimap")
        return False
    t_collapsed = time.time()
    if state is not None:
        # (the game server's own message says this is the room: no name read; after a jump the camera still gets its time)
        if t_jump is not None:
            time.sleep(max(0.0, t_jump + JUMP_SETTLE_S - time.time()))
        set_location(room)
        log(f"  entering: walking to the portal and through {t_in - t0:.1f}s, the room's list "
            f"{t_collapsed - t_in:.1f}s (the server's map confirms room {room})")
        return True
    where = map_name_now(hwnd, expect=room, log=log)
    if where != room:
        log(f"  expected room {room}, but the map reads {where!r}")
        return False
    record_entrance(room, arrived, log)
    set_location(room)
    log(f"  entering: walking to the portal and through {t_in - t0:.1f}s, collapsing the minimap "
        f"{t_collapsed - t_in:.1f}s, checking the room's name {time.time() - t_collapsed:.1f}s")
    return True


def top_row_needs_jump():
    """For room_list_state: whether the top row's listed shops need the jump: only a balloon there not read before does
    (owner, 2026-11-23). A booth shows from below; a shop read before isn't opened again (room_crawler.known_shops, this
    PC's and the server's). A sign of a permit not known yet counts as a balloon. A shop being set up (the server's
    "users" 1) doesn't need it: it ignores clicks till it's open (owner, 2026-12-07). Each shop asked once per entry."""
    import packet_shop
    import room_crawler
    asked, db = {}, []

    def needs(top):
        new = {o: s for o, s in top.items() if o not in asked and packet_shop.sign_kind(s) != "booth" and s.get("users") != 1}
        if new:
            if not db:
                db.append(sqlite3.connect(sr.DB_PATH))
            known = room_crawler.known_shops(db[0], sr.CHANNEL, new, log=lambda *a: None)
            asked.update({o: o not in known for o in new})
        return any(asked.get(o) for o in top)
    return needs


def _rush_into_room(hwnd, room, floor, log=print):
    """Into the room by its Entrance portal (we're on its floor, the compact minimap open): rushed (rush_through_portal;
    owner, 2026-10-16: every entry as fast as a buy order's, no shuffle in front of the portal), the new map awaited
    as up_into_new_map does. Missed: where_am_i first (the fade can be missed while the portal was taken), then the
    careful way from the Entrance. True if in the room (the location to be set by the caller)."""
    set_location(None)
    t_rush = time.time()
    if rush_through_portal(hwnd, portal_dots(room)[0], _through_portal(t_rush), log, floor=floor, packets=True):
        return _new_map_after_rush(hwnd, room, t_rush, log, settle=0.4)   # (0.4: let it finish fading in)
    _await_late_map(t_rush)
    _close_box_after_rush(hwnd, log)
    here = where_am_i(hwnd, fresh=True, log=log)   # (may collapse the minimap: opened again below)
    if here == room:
        log(f"  the rush's fade wasn't seen, but we're in room {room}: going on")
        if not set_minimap(hwnd, "compact"):
            log("  couldn't open the minimap")
            return False
        return True
    if here not in ("entrance", None):
        log(f"  in room {here}, not room {room}: not pressing Up here")
        return False
    log(f"  rush to the room's portal missed (map: {here}); the careful way")
    return _careful_way(hwnd, room, floor, log)


def _careful_way(hwnd, room, floor, log):
    """Into the room from the Entrance with no rush: the minimap opened (reading the map's name may have collapsed it, and
    our dot is needed), to the room's floor (the rush may have run off the upper one's end, down to the ground: orders
    442-444, 2026-10-15), to its portal, Up. True if a new map came up."""
    if not set_minimap(hwnd, "compact"):
        log("  couldn't open the minimap")
        return False
    now = find_dot(hwnd, tries=4)
    if now is not None and now[1] != floor and not change_floor(hwnd, floor, log):
        log("  couldn't change floor")
        return False
    if not go_through_portal(hwnd, room, lambda: up_into_new_map(hwnd, wait=4.0, log=log), log):
        log("  Up at the portal didn't take us anywhere")
        return False
    return True


# ---- the rush through a portal: straight at it, no shuffling, Up pressed on the way (owner, 2026-10-12, for buy orders;
# every room entry and floor since 2026-10-16) ----
RUSH_UP_WITHIN = 2.5    # minimap pixels before the portal's spot: from here on Up is tapped while walking on (at 1.5 room 19
                        # missed 7 of 16 rushes: the walking dot lags the character, so the Ups came past the portal's
                        # zone; neighbouring portals are ~10 px apart)
RUSH_PASS = 1.5         # this far past the spot without getting through: stop (then the careful way)
# A room's portal (owner, 2026-11-30: 3 Ups at most): right after we arrive on the Entrance (out of a room, a channel
# change) the game ignores Up for ~0.25-0.5 s, so a rush that began on or by a portal spent its taps then and walked off
# it. Live, back into the room just left: 3 taps from at once 3 of 8, 0.2 s then 3 taps 0.15 s apart 8 of 8 (in on the
# 2nd or 3rd). A held Up never took (0 of 11): the game acts on the key going down.
RUSH_UP_AFTER_S = 0.2   # no Up this soon after the rush starts
RUSH_LOOK_S = 0.05      # a rush's looks at most this often: the walking dot moves half a minimap pixel (what my_dot reads)
                        # every 0.05 s (WALK_SPEED / MINIMAP_SCALE: 10 px/s); looks with no wait between them saw the same
                        # dot at 25% of the runner's CPU (2026-12-12)
RUSH_STAND = 1.5        # this close at the start: we're on the portal: no walk, the taps where we stand
RUSH_TAPS = 3           # Ups of a rush at a room's portal
RUSH_STAND_GAP_S = (0.13, 0.19)   # tap start to tap start, standing: a quick person's ~6-7 a second, uneven (owner,
#                                   2026-12-05)
RUSH_UP_GAP_S = (0.06, 0.10)   # between two Ups of a rush: a quick person's taps (~7 a second), not one on every look
                               # (owner, 2026-11-29: "reduce useless inputs"); the portal's ~60 px zone takes ~0.37 s to
                               # walk through: 3-4 Ups in it
ROOM_MINIMAP_COVER = (165, 125)   # a room's compact minimap panel covers x < 165, y < 125: a sign there needs it collapsed
SETTLE_MAX_S = 2.5      # after arriving, up to this long for the view around the order's sign to stop moving
SETTLE_DIFF = 4.0       # mean grey difference between two looks under which the view is still
SETTLE_BOX = (70, 70, 50, 30)   # the looked-at box around the sign: px left, right, above, below


def settle_box(frame, sign):
    """The grey box around the order's sign that the view-still check compares, always whole and on the screen: a sign
    past an edge gets the box along that edge nearest it (cut off at the edge, a sign at x -70 made it 0 px wide and
    cvtColor's error ended all 5 trips into the room: order 4535, 2026-12-12)."""
    left, right, up, down = SETTLE_BOX
    h, w = frame.shape[:2]
    x = min(max(int(sign[0]), left), w - right)
    y = min(max(int(sign[1]), up), h - down)
    return cv2.cvtColor(frame[y - up:y + down, x - left:x + right], cv2.COLOR_BGR2GRAY).astype(np.int16)


def rush_through_portal(hwnd, target, arrived, log=print, floor=None, dot_of=None, on_floor=None, packets=False):
    """Walk straight at a portal's spot holding the arrow key (no stop) and tap Up from RUSH_UP_WITHIN before it: the
    moment we're on it, Up takes us through. arrived(frame) says we went through. True if it did; False with every key
    let go (the caller then goes the careful way: walk_to_dot, then Up).
    floor: the portal's floor: Up only while the dot is on it (on the ground floor, taken for the upper one, the rush to
    room 10's spot pressed Up into room 5's portal: order 470, 2026-10-15). dot_of (a frame -> our dot) and on_floor
    (a dot -> on the portal's floor) for a room's own minimap (take_portal); else the Entrance's (my_dot, floor).
    packets: only for a map portal (a room's): RUSH_TAPS Ups at most, none before RUSH_UP_AFTER_S, and the Entrance's
    dot from our move messages when the screen shows none (packet_dot): the client's "enter portal" ends such a rush at
    once, but a floor's climb shows in them ~0.5-1 s late (the proxy doesn't keep the client's floor-portal message),
    and the Ups till then would climb the next stacked one."""
    def arrives(wait_s):
        end = time.time() + wait_s
        while time.time() < end:
            if arrived(sr.grab(hwnd)):
                return True
            time.sleep(0.03)
        return False
    if dot_of is None:
        await_landing()   # (the Entrance just loaded: the spawn's fall first, by our own move message)
    dot_of = dot_of or my_dot
    ok_floor = on_floor or ((lambda d: d[1] == floor) if floor is not None else None)
    pos = None
    for _ in range(4):
        pos = dot_of(sr.grab(hwnd))
        if pos is not None:
            break
        time.sleep(0.2)
    if pos is None and packets:
        pos = packet_dot()
    if pos is None:
        return False
    if ok_floor is not None and not ok_floor(pos):
        log("  not on the portal's floor: no rush")
        return False
    if packets and abs(target - pos[0]) <= RUSH_STAND:   # (on a room's portal already: no walk, 3 taps after the wait)
        time.sleep(RUSH_UP_AFTER_S)
        for _ in range(RUSH_TAPS):
            t_tap = time.time()
            sr.key_down("up")
            time.sleep(random.uniform(*(sr.RUSH_KEY_S if sr.rush() else (0.03, 0.06))))   # (top speed: not shorter)
            sr.key_up("up")
            gap = random.uniform(*RUSH_STAND_GAP_S)
            while time.time() < t_tap + gap:
                if arrived(sr.grab(hwnd)):
                    return True
                time.sleep(max(0.0, min(RUSH_LOOK_S - 0.01, t_tap + gap - time.time())))
        if arrives(0.6):
            return True
        log(f"  rush missed: on the spot ({pos[0]} for {target}), {RUSH_TAPS} Ups from {RUSH_UP_AFTER_S:g} s")
        return False
    if abs(target - pos[0]) < 0.25:   # (on it already)
        sr.press_key("up")
        return arrives(1.0)
    direction = "right" if target > pos[0] else "left"
    sign = 1 if direction == "right" else -1
    end = time.time() + abs(target - pos[0]) * MINIMAP_SCALE / WALK_SPEED + 2.0
    if dot_of is my_dot and direction == "left" and (floor if floor is not None else pos[1]) == GROUND_Y:
        # (toward the Entrance's exit: by the clock, not the dot, which can read another player's; see EXIT_PORTAL_X)
        end = min(end, time.time() + max(0.0, pos[0] - EXIT_DOT - EXIT_CLEAR) * MINIMAP_SCALE
                  / (WALK_SPEED * RUSH_SPEED_MARGIN))
    ups, why, last, past, next_up, next_look = [], "out of time", None, 0, 0.0, 0.0
    sr.key_down(direction)
    t_hold = time.time()
    try:
        while time.time() < end:
            time.sleep(max(0.0, next_look - time.time()))
            next_look = time.time() + RUSH_LOOK_S
            f = sr.grab(hwnd)
            if arrived(f):
                return True
            d = dot_of(f) or (packet_dot((direction, t_hold)) if packets else None)
            if d is None:
                continue
            last = d
            to_go = (target - d[0]) * sign
            # (passed: two readings in a row; one alone can be another player's dot, drawn over ours at the portal)
            past = past + 1 if to_go < -RUSH_PASS else 0
            if past >= 2:
                why = "passed the spot"
                break
            if past:
                continue
            if ok_floor is not None and not ok_floor(d):
                log("  not on the portal's floor: the rush stopped")
                why = "off the portal's floor"
                break
            if to_go <= RUSH_UP_WITHIN and time.time() >= next_up and (not packets or (
                    len(ups) < RUSH_TAPS and time.time() - t_hold >= RUSH_UP_AFTER_S)):
                ups.append(d[0])
                sr.key_down("up")
                time.sleep(random.uniform(*(sr.RUSH_KEY_S if sr.rush() else (0.03, 0.06))))
                sr.key_up("up")
                next_up = time.time() + random.uniform(*RUSH_UP_GAP_S)   # (top speed: not shorter)
    finally:
        sr.key_up(direction)
        sr.key_up("up")
    if arrives(0.6):   # (Up just pressed: the fade may be starting)
        return True
    log(f"  rush missed: from {pos[0]} toward {target}, {why}; Up pressed {len(ups)} times"
        + (f" at {min(ups)}-{max(ups)}" if ups else "") + f"; last dot {last}")
    return False


LATE_MAP_S = 1.5   # after a missed rush: up to this long for the set field a late Up started (asked too soon, the server's
                   # map still says "entrance" and the careful way walks inside the room: room 5, 2026-11-17)
PORTAL_MAP_S = 15.0  # after the client's "enter portal": up to this long for the server's new map (median 0.17 s; the
                     # longest of 44,512 14.4 s, over a stalling VPN exit; at 9 s, one of 10.6 s ended in a restart,
                     # 2026-11-29)
FADE_START_S = 0.5   # after the client's "enter portal" and the server's new map: up to this long for the fade to start


def _await_late_map(t_rush):
    """After a missed rush, before asking where we are: wait for a set field since t_rush, so server_location sees the
    room a late Up took us into: up to PORTAL_MAP_S once the client said it entered a portal, else LATE_MAP_S. Returns
    at once without a fresh recording (the screen is read then)."""
    import packet_shop
    packet_shop.map_now(since=t_rush, wait_s=PORTAL_MAP_S if packet_shop.portal_since(t_rush) else LATE_MAP_S)


def _close_box_after_rush(hwnd, log):
    """A missed rush's Up presses can leave a game message box open ("The room could not be found.", :6 2026-11-19): it
    takes M and every arrow, so the careful way couldn't move and the game was restarted. Closed before it starts."""
    import room_crawler
    if room_crawler.dismiss_popup(hwnd):
        log("  closed a message box the rush left open")


def _through_portal(t0):
    """arrived() for a rush at a map portal: the client's "enter portal" since t0 (packet_shop.portal_since: sent the
    moment Up takes it, so the rush lets go of its keys at once, not walking on into the new map), or the screen went
    dark (no recording, or a proxy that doesn't read the client's side)."""
    import packet_shop
    return lambda frame: packet_shop.portal_since(t0) is not None or _went_dark(frame)


def _new_map_after_rush(hwnd, room, t0, log, settle):
    """After a rush at room's portal arrived (_through_portal): the server's new map, then the fade over (it may not
    have started yet when the client's message came first), then `settle` s. False when the client's message named
    another room's portal (the rush's Up taken by a neighbour's: we're in that room)."""
    import packet_shop
    portal = packet_shop.portal_since(t0)
    if portal is not None:
        packet_shop.map_now(since=t0, wait_s=PORTAL_MAP_S)
        end = time.time() + FADE_START_S
        while time.time() < end and not _went_dark(sr.grab(hwnd)):
            time.sleep(FADE_LOOK_S)
    end = time.time() + 3.0
    while time.time() < end and _went_dark(sr.grab(hwnd)):
        time.sleep(FADE_LOOK_S)
    time.sleep(settle)
    if portal is not None and portal != f"in{room:02d}":
        log(f"  the rush took portal {portal!r}, not room {room}'s: not going on")
        return False
    return True


FADE_LOOK_S = 0.04   # between looks for a rush's fade starting and ending (a screenshot each: at 0.02 s, 10% of the
                     # runner's CPU, 2026-12-12)
DARK_PACKET_MAX_S = 1.5   # _up_into_new_map: once dark, no look till the server's new map is in, for up to this long


def _went_dark(frame):
    return float(frame[30:690:4, ::4].mean()) < FADE_DARK


def _on_floor(floor):
    def check(frame):
        d = my_dot(frame) or packet_dot()
        return d is not None and d[1] == floor
    return check


PRE_AIM = [None]   # (client x, y, sign x, sign y): where _pre_aim sent the cursor for the order's sign, its wobble
                   # chosen (room_crawler.fast_order_visit double-clicks there, placed)


def _pre_aim(hwnd, sign):
    x, y = sign[0] + random.randint(-2, 2), sign[1] + random.randint(-2, 2)   # (fast_order_visit's click's wobble)
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + x, top + y)
    PRE_AIM[0] = (x, y) + tuple(sign)


def pre_aim_early(hwnd, sign):
    """The hand to the order's sign while the order's channel loads (owner, 2026-12-04): idle time, the walk after it is
    keys only. Not when the sign is where the Entrance's minimap sits: the cursor there would hide our dot from find_dot
    (enter_room_rush aims as the room loads then)."""
    if sign is None or (PRE_AIM[0] or ())[2:] == tuple(sign):
        return
    _, _, w, h = sr.client_rect(hwnd)
    if sign[0] >= w - 260 and sign[1] >= h - 230 if PINNED else \
            sign[0] < ROOM_MINIMAP_COVER[0] and sign[1] < ROOM_MINIMAP_COVER[1]:
        return
    _pre_aim(hwnd, sign)


def enter_room_rush(hwnd, room, sign=None, log=print, stop=None):
    """enter_room for a buy order trip: the floor portal and the room's portal rushed (rush_through_portal, the careful
    way if that misses), and in the room no name check and no minimap toggle unless it covers the order's sign (sign:
    its (x, y)); then the moment the view around that sign is still (an upstairs room's jump moves the camera), it's
    ready for the click. The location isn't set (the room isn't read): a caller that needs it confirmed reads the map
    name. Returns True if a new map came up. stop: asked once more on the room's floor, before its portal; True: not in
    (the trip's orders cancelled on the way, order_trip)."""
    t0 = time.time()
    if not set_minimap(hwnd, "compact"):
        log("  couldn't open the minimap")
        return False
    floor = entrance_floor(room)
    pos = find_dot(hwnd, tries=4)
    if pos is None:
        log("  can't see our dot on the minimap")
        return False
    if pos[1] != floor and not change_floor(hwnd, floor, log):   # (up: portal rushed, then Up where we land; down: drops)
        log("  couldn't change floor")
        return False
    if stop is not None and stop():
        return False
    t_floor = time.time()
    set_location(None)
    t_rush = time.time()
    if not rush_through_portal(hwnd, portal_dots(room)[0], _through_portal(t_rush), log, floor=floor, packets=True):
        # The fade can be missed while the portal was taken after all, so ask the map first and go on if it's the room
        # (without that the careful way pressed Up inside the room and gave the order up: order 327, 2026-10-14)
        _await_late_map(t_rush)
        _close_box_after_rush(hwnd, log)
        here = where_am_i(hwnd, fresh=True, log=log)
        if here == room:
            log(f"  the rush's fade wasn't seen, but we're in room {room}: going on")
        else:
            log(f"  rush to the room's portal missed (map: {here}); the careful way")
            if here not in ("entrance", None):
                log(f"  in room {here}, not room {room}: not pressing Up here")
                return False
            if not _careful_way(hwnd, room, floor, log):
                return False
    else:
        # (the hand on its way to the order's sign while the room loads, unless there since the channel's load)
        if sign is not None and (PRE_AIM[0] or ())[2:] != tuple(sign):
            _pre_aim(hwnd, sign)
        if not _new_map_after_rush(hwnd, room, t_rush, log, settle=0.0):   # (no extra wait: the view is checked below)
            return False
    t_in = time.time()
    # (the jump only for an order's shop on the top row, which shows only with it (owner, 2026-12-07). A lower row's sign
    #  point is mostly from a crawl that didn't jump: the camera as it was then. JUMPED: the view order_click places by)
    JUMPED[room] = room in JUMP_ROOMS and (sign is None or sign[1] < TOP_ROW_SIGN_Y)
    if JUMPED[room]:
        sr.press_key("shift")
    elif room in JUMP_ROOMS:
        log("  the order's shop is below the top row: no jump")
    if sign is not None and not PINNED and sign[0] < ROOM_MINIMAP_COVER[0] and sign[1] < ROOM_MINIMAP_COVER[1]:
        if not set_minimap(hwnd, "collapsed"):   # (pinned bottom right, the panel covers no sign there)
            log("  couldn't collapse the minimap")
            return False
    if sign is not None:   # still: two looks in a row alike around the sign (settle_box: kept on the screen)
        prev, end = settle_box(sr.grab(hwnd), sign), time.time() + SETTLE_MAX_S
        while time.time() < end:
            time.sleep(0.05)
            cur = settle_box(sr.grab(hwnd), sign)
            if cur.shape == prev.shape and float(np.abs(cur - prev).mean()) < SETTLE_DIFF:
                break
            prev = cur
    log(f"  rushed in: floor {t_floor - t0:.1f}s, the room's portal {t_in - t_floor:.1f}s, view still "
        f"{time.time() - t_in:.1f}s")
    return True


def leave_room_rush(hwnd, log=print):
    """leave_room when a buy order waits (owner, 2026-10-12: react as fast as possible): Up on the exit portal (where we
    arrived; crawling doesn't move us) and the Entrance taken as reached the moment the new map shows (a room's exit
    portal leads nowhere else): no wait for the fade's end, no name read. The careful way (leave_room) if Up didn't
    change the map."""
    t0 = time.time()
    set_location(None)
    sr.press_key("up")
    end, dark = time.time() + 3.0, False
    while time.time() < end:
        level = float(sr.grab(hwnd)[30:690:4, ::4].mean())
        if level < FADE_DARK:
            dark = True
        elif dark and level > 2 * FADE_DARK:
            break
        time.sleep(0.02)
    else:
        if not dark:
            log("  Up didn't change the map; leaving the careful way")
            return leave_room(hwnd, log)
    set_location("entrance")
    ok = set_minimap(hwnd, "compact")
    log(f"  left the room for the order in {time.time() - t0:.1f}s")
    return ok


def first_position(log=print, room=None):
    """Our (x, y, foothold) on this room's map by our own move message, from where its way to the exit is known
    (door_route). A login puts us in the room at its spawn point in the air: one message, foothold 0, and none after the
    fall onto a ledge (mini-5 :8, 2026-12-04), so a move is made for a message from where we stand: a down-jump, or a
    short step where it made none (the bottom floor); in JUMP_ROOMS a step first (a drop off the rock is the ladder's way
    back). The landing waited for: the message after the fall, or the last one standing. None: still not known. A room's
    arrival needs none (its message ~10 px above the exit's floor: door_route takes it)."""
    import packet_shop
    import room_space
    known = room in room_space.rooms()

    def usable(q):   # (on a floor; or a room's arrival, foothold 0 just above the exit's floor)
        return q is not None and (q[2] not in (None, 0, packet_shop.NO_FOOTHOLD) or (
            q[2] == 0 and (not known or door_route(room, q[0], q[1]) is not None)))

    p = packet_shop.position()
    if usable(p):   # (under the rock of JUMP_ROOMS too: no way by the map from there, the rock's own after)
        return p
    for act in ((_short_step, _down_jump) if room in JUMP_ROOMS else (_down_jump, _short_step)):
        t = time.time()
        act()
        end, last, air = t + FIRST_POS_S, None, False
        while time.time() < end:
            q = packet_shop.position(since=t, wait_s=0.05)
            if q is None:
                continue
            if not usable(q):
                air, last = True, None   # (in the air: a message from before the fall is stale)
                continue
            last = q
            if air or act is _short_step:   # (landed after the fall; a step's own message)
                break
        if last is not None:
            return last
    log("  no move message of ours from a floor: our place on the map isn't known")
    return None


FIRST_POS_S = 2.0   # a down-jump's fall to the floor below and its message, waited for this long (it takes ~1 s)


def _short_step():
    """A step right, ~15 px: a move message of ours where a down-jump made none (the bottom floor)."""
    sr.key_down("right")
    time.sleep(0.1)
    sr.key_up("right")


def leave_room(hwnd, log=print, keep_minimap=False, again_s=None, room=None):
    """We stand on the room's exit portal (where we arrived; crawling doesn't move us): Up. Back in the Entrance, the
    minimap is opened for walking. The Entrance is told by the game server's "set field" after the Up (owner,
    2026-11-15), without it by the map's name, read while the minimap is still collapsed; with keep_minimap (the minimap
    open throughout) by its own compact minimap's picture before the name."""
    here = server_location()   # (off the exit, e.g. the buyer at its store's spot: onto it by the map first, no Up off it)
    if not isinstance(here, int) and isinstance(room, int):   # (no set field read since the login: the screen's room)
        here = room
    if isinstance(here, int):
        first_position(log, here)   # (none since entering: a login in the room; to_door walks by it)
        door = to_door(hwnd, here, log)
    else:
        door = True
    if door is False:
        log("  the way to the exit by the map missed: the screen's way")
    elif door is None and here in JUMP_ROOMS:   # (under the rock, which the map's way doesn't climb: onto the rock
        back_to_room_entrance(hwnd, here, log, keep_minimap)   # and its portal first, no Up where we stand)
    t_up = time.time()
    if not up_into_new_map(hwnd, log=log, again_s=again_s, by_server=not keep_minimap):
        # The VPN exit moved under the tunnel (its own look now): the game server has dropped us, no Up takes us
        # anywhere, so everything restarted at once on a new exit, not a minute of walks and Ups first (:5 2026-11-29;
        # exit_watch.py). GameRestarted once back in; False: it couldn't; None: no drift, on with the walk back.
        import login
        if login.restart_on_drift(log) is False:
            return False
        # Not on the portal (the game was logged back in, or the character was moved): walk back to the
        # room's entrance, then Up again.
        room = known_location() if isinstance(known_location(), int) else where_am_i(hwnd, fresh=True, log=log)
        # (by the map first, as above: the screen's way needs our dot on the room's minimap, which a login can leave
        #  where it isn't looked for: mini-5 :8, 2026-12-04)
        by_map = isinstance(room, int) and first_position(log, room) is not None and to_door(hwnd, room, log) is True
        if not (by_map and up_into_new_map(hwnd, log=log)) and (
                not isinstance(room, int) or not back_to_room_entrance(hwnd, room, log, keep_minimap)
                or not up_into_new_map(hwnd, log=log)):
            log("  Up in the room didn't take us anywhere")
            return False
    import packet_shop   # (the client's "enter portal" seen: the server's map is coming; 0.3 s missed 2% of them)
    if packet_shop.map_now(since=t_up, wait_s=PORTAL_MAP_S if packet_shop.portal_since(t_up) else 0.3) \
            == packet_shop.FM_MAP:
        set_location("entrance")
        if keep_minimap:   # (no look for the minimap: pinned open it never shows "compact")
            return True
        # (up_into_new_map didn't wait out the fade-in: the minimap looked for as it shows, up to that 0.4 s, before
        # set_minimap would press M on a frame still fading)
        want, end = ("full" if PINNED else "compact"), time.time() + 0.4
        while time.time() < end and minimap_state(sr.grab(hwnd), ocr=False) != want:
            time.sleep(0.03)
        return set_minimap(hwnd, "compact")
    if keep_minimap:
        end = time.time() + 1.5
        while time.time() < end:
            if minimap_state(sr.grab(hwnd), ocr=False) == "compact":
                set_location("entrance")
                return True
            time.sleep(0.1)
        log("  the Entrance's minimap isn't showing: reading the map's name")
    where = map_name_now(hwnd, expect="entrance", log=log)
    if where != "entrance":
        log(f"  expected the Entrance, but the map reads {where!r}")
        return False
    set_location("entrance")
    return set_minimap(hwnd, "compact")


# ---- inside a room: getting back to its entrance (the exit portal, where we arrive) ----
# The owner's method (2026-10-09), for when the character isn't where it arrived (the game disconnected and was logged
# back in, or it was moved): drop to the bottom level (Down + jump, repeated), then
#   rooms 1-6, 13-16: walk to the entrance (it's on the bottom level);
#   rooms 7-12, 17-20 (JUMP_ROOMS): walk to the ladder at the foot of the central rock, climb it (Up), then walk right to
#   the entrance on top of the rock.
# Positions are the character's dot on the room's minimap (minimap pixels): the entrance is recorded as we arrive in a
# room (record_entrance); JUMP_ROOMS share one layout, ladder included.
ROOM_DOTS = os.path.join(sr.ROOT, "templates", "room_dots.json")
if sr.gio.WINE:
    # Each platform its own file: the Mac saw rooms' entrances elsewhere on the minimap (room 1 at 111.5, not 102.5,
    # 2026-10-11), and one shared file would flip between the PCs.
    ROOM_DOTS = os.path.join(sr.ROOT, "templates", f"room_dots_{sr.gio.PLATFORM}.json")
LAYOUT_ENTRANCE = {"downstairs": (102.5, 74.5), "upstairs": (70.5, 72.5)}   # until one is recorded: rooms 1-6, 13-16 /
                                                                           # JUMP_ROOMS
UPSTAIRS_LADDER = (64.5, 78.5)   # the ladder's foot on JUMP_ROOMS' minimap (shown by the owner, 2026-10-09)
ROOM_DOT_AREA = (24, 112, 0, 146)  # rows, columns of a room minimap's picture (the panel's inside; past it,
                                    # a shop sign's coins are yellow too, as in room 1)
AT_ENTRANCE_X, AT_ENTRANCE_Y = 1.0, 2.0   # how close (minimap pixels) counts as standing on it


DOT_COLOURS = np.array([(68, 221, 255), (34, 238, 255)], np.int16)   # our marker's yellow, exactly (BGR)
DOT_TOLERANCE = 6


def room_dot(frame):
    """(x, y) of our character's marker on a room's open minimap (any room size), or None. Told by its exact
    opaque yellows: the minimap is see-through, so yellow things behind it (a shop sign's coins, room 1)
    show tinted; other players' markers are red, the portal blue, the map's arrows tiny specks. None while the
    minimap is collapsed: a shopkeeper's yellow hat under the corner read as our dot (room 2, 2026-10-11)."""
    if minimap_state(frame, ocr=False) == "collapsed":
        return None
    y0, y1, x0, x1 = ROOM_DOT_AREA
    dx = dy = 0
    panel = minimap_panel(frame) if PINNED else None
    if panel is not None:   # (pinned: the area under the full state's header, wherever the panel is; the dot is given
        dx, dy = panel[0] + FULL_ROOM_SHIFT[0], panel[1] + FULL_ROOM_SHIFT[1]   # as on a top-left compact panel)
    a = frame[y0 + dy:y1 + dy, x0 + dx:x1 + dx].astype(np.int16)
    ours = np.zeros(a.shape[:2], np.uint8)
    for c in DOT_COLOURS:
        ours |= (np.abs(a - c).max(axis=2) <= DOT_TOLERANCE).astype(np.uint8)
    n, _, stats, centers = cv2.connectedComponentsWithStats(ours)
    if n < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, 4]))
    if stats[k, 4] < 8:
        return None
    return float(centers[k][0]) + x0, float(centers[k][1]) + y0


def other_players(frame):
    """How many other players' markers (red) are on the room's open minimap, or None if it isn't open (pinned only:
    where the full panel is). Every shop's owner stands in the room (rooms 1-20 on two channels: never fewer red markers
    than shops), so none means no shop there."""
    panel = minimap_panel(frame) if PINNED else None
    if panel is None or not _has_header(frame, *panel):
        return None
    dx, dy = panel[0] + FULL_ROOM_SHIFT[0], panel[1] + FULL_ROOM_SHIFT[1]
    y0, y1, x0, x1 = ROOM_DOT_AREA
    a = frame[y0 + dy:y1 + dy, x0 + dx:x1 + dx].astype(np.int16)
    red = ((a[..., 2] > 200) & (a[..., 1] < 80) & (a[..., 0] < 80)).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(red)
    return sum(1 for k in range(1, n) if stats[k, 4] >= 6)


def find_room_dot(hwnd, tries=6):
    for _ in range(tries):
        pos = room_dot(sr.grab(hwnd))
        if pos is not None:
            return pos
        time.sleep(0.2)
    return None


def show_room_minimap(hwnd):
    """Open the minimap until our dot shows (M toggles it; the room's panel isn't the Entrance's size,
    so it's told by the dot). Our dot, or None."""
    for _ in range(3):
        pos = find_room_dot(hwnd, tries=3)
        if pos is not None or PINNED:
            return pos
        sr.press_key("m")
        time.sleep(0.5)
    return find_room_dot(hwnd)


def room_dots():
    try:
        return json.load(open(ROOM_DOTS, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def record_entrance(room, pos, log=print):
    """Note where we arrived in the room (its entrance): pos read right after coming in (the minimap still open), saved
    only once the room is confirmed (after a missed entry the Entrance's own spot was saved as room 9's, and every way
    back to it failed for 3.5 h, 2026-11-23). A known spot is replaced only by a new one read on two arrivals in a row:
    room 8's was read off the Entrance's minimap once (the server's map late, the fade not begun), every way back failed,
    and each restart logged in inside room 8, where no arrival read it again: 3.5 h stopped (:6, 2026-11-30)."""
    if pos is None:
        return

    def near(spot):
        return spot is not None and abs(spot[0] - pos[0]) <= AT_ENTRANCE_X and abs(spot[1] - pos[1]) <= AT_ENTRANCE_Y

    dots = room_dots()
    spot = dots.setdefault(str(room), {})
    old, seen = spot.get("entrance"), spot.pop("new_entrance", None)
    if near(old):
        if seen is None:
            return
    elif old is None or near(seen):
        if old is not None:
            log(f"  room {room}: arrived at minimap {pos} again, not {old} as before; using the new spot")
        spot["entrance"] = [round(pos[0], 1), round(pos[1], 1)]
    else:
        log(f"  room {room}: arrived at minimap {pos}, not {old} as before; kept till an arrival reads it again")
        spot["new_entrance"] = [round(pos[0], 1), round(pos[1], 1)]
    _write_json(ROOM_DOTS, dots)


def walk_to_x(hwnd, target, log=print):
    """Walk along the level we're on until our dot's x is on target (like walk_to_dot, room minimap)."""
    import room_crawler
    tap, last, still, hops = TAP_S, None, 0, 0
    for _ in range(30):
        pos = find_room_dot(hwnd)
        if pos is None:
            return None
        diff = target - pos[0]
        if abs(diff) <= AT_ENTRANCE_X / 2:
            return pos
        still = still + 1 if diff == last else 0
        if still and room_crawler.dismiss_popup(hwnd):
            log("  closed a message box that was holding the keys")
            last, still = None, 0
            continue
        if still >= 2 and abs(diff) <= 1.0 and _on_a_floor(pos):
            # (within a minimap pixel, standing on a floor: the last taps are too short to show on the half-pixel dot, not a
            #  ladder to jump off; the store's centring lines the spot up on the screen; owner, 2026-11-29)
            return pos
        if still >= 2 and hops < 2:
            # (two walks and the dot didn't move: a ladder or rope, where Left / Right don't move us; jumped off sideways
            #  toward the spot (owner, 2026-11-27). At room 7's rock our moves showed no ladder foothold: the dot decides)
            key = "right" if diff > 0 else "left"
            log(f"  the dot hasn't moved at {pos} (a ladder or rope?): {key.capitalize()} + jump off it")
            sr.key_down(key)
            try:
                time.sleep(0.05)
                sr.press_key("shift")
                time.sleep(0.4)
            finally:
                sr.key_up(key)
            time.sleep(0.5)   # (landed)
            last, still, hops = None, 0, hops + 1
            continue
        # (capped as walk_to_dot's: unbounded, a dot that never moved held one arrow key for hours, :8 2026-11-27)
        if last is not None and abs(last) <= 2:
            tap = tap * 0.7 if diff * last < 0 else min(tap * 1.4, TAP_MAX_S) if abs(diff - last) < 0.25 else tap
        key = "right" if diff > 0 else "left"
        cells = abs(diff)
        sr.hold_key(key, (cells - 1) * MINIMAP_SCALE / WALK_SPEED if cells > 2 else tap * cells)
        last = diff
        time.sleep(0.3)
    return find_room_dot(hwnd)


def _on_a_floor(pos):
    """Our room dot at one of the room's floor heights to the dot's half pixel (a ladder's or rope's foot sits 1-2 px over
    its floor: room 7's rock, :8 2026-11-27). False when the room isn't known."""
    room = known_location()
    if not isinstance(room, int) or pos is None:
        return False
    try:
        return any(abs(y - pos[1]) <= 0.5 for y in layout(room)["floors"].values())
    except Exception:   # noqa: BLE001  (no layout for the room: as before)
        return False


def _down_jump():
    """Down + Shift (jump): a drop through the floor we stand on."""
    sr.key_down("down")
    time.sleep(0.08)
    sr.press_key("shift")
    time.sleep(0.08)
    sr.key_up("down")


def to_bottom_level(hwnd):
    """Down + jump drops through the platform we stand on; repeat until the dot stops going down."""
    pos, still = find_room_dot(hwnd), 0
    for _ in range(10):
        if pos is None:
            return None
        _down_jump()
        time.sleep(1.0)   # falling
        new = find_room_dot(hwnd)
        if new is not None and new[1] <= pos[1] + 0.5:
            still += 1
            if still >= 2:
                return new
        else:
            still = 0
        pos = new
    return pos


NO_PORTAL_S = 0.5   # Up with no "enter portal" from the client this long after: Up took no portal
DOOR_LAND_S = 1.5   # a down-jump on the way to the exit: our move message on the floor below, waited for this long
LANDING_PX = 20     # our position this little above a floor: on it (the client's message from the fall onto it)


def _lands_on(room, x, y):
    """The floor (its map y) a down-jump at map x from floor y lands on: the nearest floor below spanning x, or None."""
    import room_space
    below = [fy for fy, a, b in room_space.rooms()[room]["floors"] if fy > y and a <= x <= b]
    return min(below) if below else None


def door_route(room, x, y):
    """(x to drop at, [floor y after each drop]) from (x, y) to the room's exit floor, by the game's map
    (room_space.rooms: floors and the exit portal out00): [] drops on the exit's floor; as near the exit as our floor
    goes when a drop chain from there lands on it, else from where we stand. None: no such way (below the exit's floor,
    under JUMP_ROOMS' rock: the ladder; or off the map's floors)."""
    import room_space
    dx, dy = room_space.rooms()[room]["door"]
    floors = room_space.rooms()[room]["floors"]
    if not any(fy == y and a <= x <= b for fy, a, b in floors):   # (a message from the fall onto a floor, e.g. a
        below = _lands_on(room, x, y)                              #  room's arrival: 10-13 px above it)
        y = below if below is not None and below - y <= LANDING_PX else y
    seg = next(((a, b) for fy, a, b in floors if fy == y and a <= x <= b), None)
    if seg is None or y > dy:
        return None
    if y == dy:
        return (x, []) if seg[0] <= dx <= seg[1] else None
    for at in (min(max(dx, seg[0] + 10), seg[1] - 10), x):
        ys, cy = [], y
        while cy is not None and cy < dy:
            cy = _lands_on(room, at, cy)
            ys.append(cy)
        if cy == dy:
            return at, ys
    return None


def to_door(hwnd, room, log=print):
    """Onto the room's exit portal by the game's map and our own moves, before any Up and with no drop on the exit's own
    floor (owner, 2026-11-26): door_route, each landing seen in our moves, then walk_to_map_x to the portal. True: on it;
    False: tried, not there; None: not known (no position, a room the map file doesn't have, on a ladder) or no such
    way: the old way then."""
    import packet_shop
    import room_space
    p = packet_shop.position() if room in room_space.rooms() else None
    if p is None or p[2] == packet_shop.NO_FOOTHOLD:
        return None
    x, y, _ = p
    dx = room_space.rooms()[room]["door"][0]
    route = door_route(room, x, y)
    if route is None:
        return None
    at, drops = route
    if not drops and abs(x - dx) <= MAP_X_TOL:   # (on it: where a room is entered, as a crawl leaves it)
        return True
    log(f"  to the exit by the map: from ({x}, {y})" + (f", {len(drops)} drop(s) at x {at}" if drops else "")
        + f", walk to x {dx}")
    if drops and abs(at - x) > MAP_X_TOL and not walk_to_map_x(hwnd, at, log):
        return False
    for want in drops:
        t = time.time()
        _down_jump()
        end = t + DOOR_LAND_S
        while time.time() < end:
            q = packet_shop.position(since=t, wait_s=0.05)
            if q is not None and abs(q[1] - want) <= 2:
                break
        else:
            # (standing still after a landing the client sends nothing: a step for a message from where we are; mini-5
            #  :8, 2026-12-04: the last one was from the fall, and the drop taken as missed)
            t = time.time()
            _short_step()
            q = packet_shop.position(since=t, wait_s=DOOR_LAND_S)
            if q is None or abs(q[1] - want) > 2:
                log(f"  a drop didn't land on floor {want} ({packet_shop.position()})")
                return False
    return walk_to_map_x(hwnd, dx, log)


def at_entrance(pos, entrance):
    return pos is not None and abs(pos[0] - entrance[0]) <= AT_ENTRANCE_X and abs(pos[1] - entrance[1]) <= AT_ENTRANCE_Y


# Every floor of a room, by its portals (owner's recording, 2026-10-13): standing on a portal (a yellow arrow), Up takes
# us to another floor; up arrows at the left end lead up a floor, down arrows at the right end down a floor. Room minimap
# positions (desk2's).
# floors: name -> our dot's y standing on it, lowest first, then STEP_FLOORS; portals: (from floor, dot x, to floor,
# dot x on arrival).
FLOOR_MAP = {
    "upstairs": {   # JUMP_ROOMS; we arrive on the central rock (the ladder at UPSTAIRS_LADDER climbs it from the bottom)
        "floors": {"bottom": 78.5, "rock": 72.5, "middle": 57.5, "top": 44.5},
        "portals": [("bottom", 39.5, "middle", 41.5), ("middle", 40.5, "top", 44.5),
                    ("top", 95.5, "middle", 97.5), ("middle", 97.5, "bottom", 100.5)]},
    "downstairs": {   # rooms 1-6, 13-16; we arrive on the ground
        "floors": {"ground": 74.5, "second": 59.5, "third": 46.5, "step1": 70.5, "step2": 63.5},
        "portals": [("ground", 36.5, "second", 37.5), ("second", 38.5, "third", 40.5),
                    ("third", 93.5, "second", 79.5), ("second", 80.5, "ground", 79.5)]},
}
FLOOR_TOL = 2.5        # a dot this close in height to a floor's is on it (jumping lifts it a few pixels)
STEP_FLOORS = ("step1", "step2")   # downstairs: the raised steps by the tree, right of the ground (signs at ~430 and ~305
                                   # from the entrance), climbed with jumps (the owner's demo, 2026-10-13: from the
                                   # ground at 81.5 a jump with Right lands on step1; from step1 at 88.5 two more reach
                                   # step2, by a small step at y 66.5). Down: walk left off them.
STEP_FOOT, STEP1_EDGE = 81.0, 88.5
PORTAL_NUDGES = (0, 1, -1, 2, -2)   # dot x offsets tried at a portal when Up didn't take us


def layout(room):
    return FLOOR_MAP["upstairs" if room in JUMP_ROOMS else "downstairs"]


def floor_of(room, pos):
    """The floor (FLOOR_MAP name) our dot stands on, or None (in the air, or between floors)."""
    if pos is None:
        return None
    name, y = min(layout(room)["floors"].items(), key=lambda kv: abs(kv[1] - pos[1]))
    return name if abs(y - pos[1]) <= FLOOR_TOL else None


def _settled_dot(hwnd, room):
    """Our dot once we stand on a floor (a jump or a fall over), or the last one seen."""
    pos = None
    for _ in range(8):
        pos = find_room_dot(hwnd)
        if floor_of(room, pos) is not None:
            return pos
        time.sleep(0.25)
    return pos


def _jump_right():
    """A jump with Right held (onto the next step)."""
    sr.key_down("right")
    try:
        time.sleep(0.12)
        sr.press_key("shift")
        time.sleep(0.45)
    finally:
        sr.key_up("right")
    time.sleep(0.3)


def take_portal(hwnd, room, at_x, to_floor, log=print):
    """Walk to the portal at dot x at_x on the floor we're on and press Up until it takes us to to_floor (nudged a pixel
    or two each way if not). Our dot there, or None. Rushed first (straight at it, Up tapped near it; owner,
    2026-10-16); the careful way only if that missed."""
    start = floor_of(room, find_room_dot(hwnd))
    if start is not None and rush_through_portal(
            hwnd, at_x, lambda f: floor_of(room, room_dot(f)) == to_floor, log, dot_of=room_dot,
            on_floor=lambda d: floor_of(room, d) == start):
        pos = _settled_dot(hwnd, room)
        if floor_of(room, pos) == to_floor:
            return pos
    if start is not None:
        log(f"  rush to the portal at {at_x} missed; the careful way")
    for d in PORTAL_NUDGES:
        if walk_to_x(hwnd, at_x + d, log) is None:
            return None
        sr.hold_key("up", 0.1)
        time.sleep(0.6)
        pos = _settled_dot(hwnd, room)
        now = floor_of(room, pos)
        if now == to_floor:
            return pos
        if now != start:   # (somewhere else: fell off, or another portal)
            log(f"  the portal at {at_x}: on the {now} floor at {pos}, not the {to_floor}")
            return None
    log(f"  the portal at {at_x} didn't take us to the {to_floor} floor")
    return None


# JUMP_ROOMS, the owner's routes (from his recordings, 2026-10-18: much faster than the portals): the rock -> the middle
# floor up the rope (a running jump onto it, Up); the middle -> the rock: Down + jump through the middle floor right above
# the entrance; the rock -> the bottom: Down + jump; the bottom -> the rock: from its left a running jump onto it, from its
# ladder or right of it up the ladder. Every walk held until just short (CARRY), the dot polled, no pauses. The other
# moves go by the portals (no recording).
ROPE_X, ROPE_JUMP_X = 83.5, 77.0   # the rope up to the middle floor, and where the running jump onto it starts (at full
#   speed: from 77 the rope is caught near its foot, y 69.5; from ~79 it was passed under, off the rock, 2026-10-18)
ROCK_JUMP_X = 58.5                 # the bottom, left of the rock: the running jump onto it starts here
ROCK_RUNUP_X = 52.5                # ... from a run starting here or further left (at full speed by the jump: 22 of 25
#   from 52.5 landed on the rock; from 56.5, where a login puts us in room 19, the slow jump caught the earlier ladder)
EARLY_LADDER_X = 61.5              # the ladder left of UPSTAIRS_LADDER, which a slow jump catches (room 19, 2026-11-16)
CARRY = 1.9                        # a walk let go this far short of its target slides onto it (at full speed: 30 screen
#   px, measured 2026-10-18, both ways; one minimap px = 16)


def _dot_now(hwnd):
    return room_dot(sr.grab(hwnd))


def _wait_dot(hwnd, done, timeout):
    """Poll our dot until done(dot) or timeout; the last dot seen."""
    end, p = time.time() + timeout, None
    while time.time() < end:
        q = _dot_now(hwnd)
        if q is not None:
            p = q
            if done(q):
                break
        time.sleep(0.02)
    return p


def _still_dot(hwnd, timeout=0.8):
    """Our dot once it stops moving (the same for 0.1 s: a walk's slide or a landing over)."""
    end, last, since = time.time() + timeout, None, time.time()
    while time.time() < end:
        p = _dot_now(hwnd)
        if p != last:
            last, since = p, time.time()
        elif p is not None and time.time() - since >= 0.1:
            break
        time.sleep(0.02)
    return last


def fast_walk_to_x(hwnd, target, log=print, timeout=8.0, tol=AT_ENTRANCE_X / 2):
    """walk_to_x the owner's way: the arrow held until CARRY short of target, the slide waited out; walk_to_x's taps
    only if that missed by more than tol."""
    pos = _dot_now(hwnd) or find_room_dot(hwnd)
    if pos is None:
        return None
    if abs(target - pos[0]) > AT_ENTRANCE_X / 2:
        key = "right" if target > pos[0] else "left"
        carry = CARRY if abs(target - pos[0]) >= 8 else 1.0   # (a short walk isn't at full speed yet: it slides less)
        sr.key_down(key)
        try:
            _wait_dot(hwnd, (lambda q: q[0] >= target - carry) if key == "right" else (lambda q: q[0] <= target + carry),
                      timeout)
        finally:
            sr.key_up(key)
        pos = _still_dot(hwnd)
    if pos is None or abs(target - pos[0]) > tol:
        return walk_to_x(hwnd, target, log)
    return pos


def _drop(hwnd, room, to_floor, timeout=3.0):
    """Down + jump: through the floor we stand on, onto to_floor below. Our dot there, or None. Down held until the dot
    is ON that floor (its height to half a pixel), not near it: from over a ladder's top Down takes the ladder, and let
    go 1-2 px up it (within FLOOR_TOL) Left / Right do nothing (room 7's rock, :8, 2026-11-27); held, the climb ends at
    the ladder's foot, on the floor."""
    fy = layout(room)["floors"][to_floor]
    on = lambda q: q is not None and abs(q[1] - fy) <= 0.5
    sr.key_down("down")
    try:
        sr.press_key("shift")
        _wait_dot(hwnd, on, timeout)
    finally:
        sr.key_up("down")
    pos = _still_dot(hwnd)
    return pos if on(pos) else None


def _drop_to_ground(hwnd, room, drops=3):
    """The ground rooms (1-6, 13-16): Down + Shift through whatever we stand on until on the ground. Our dot there, or
    None."""
    for _ in range(drops):
        pos = _drop(hwnd, room, "ground")
        if pos is not None:
            return pos
        if floor_of(room, _dot_now(hwnd)) == "ground":
            return _dot_now(hwnd)
    return None


def _rope_to_middle(hwnd, room, log=print):
    """The rock -> the middle floor: Right held to ROPE_JUMP_X, the jump with Up onto the rope, Up held to the top."""
    pos = _dot_now(hwnd)
    if pos is None:
        return None
    if pos[0] > ROPE_JUMP_X - 3:   # (too close for the running jump: back a little first)
        fast_walk_to_x(hwnd, ROPE_JUMP_X - 5, log)
    floors = layout(room)["floors"]
    sr.key_down("right")
    held = ["right"]
    try:
        at = _wait_dot(hwnd, lambda q: q[0] >= ROPE_JUMP_X, 3.0)
        sr.key_down("up")
        held.append("up")
        sr.press_key("shift")   # (the jump, Right and Up held: onto the rope)
        on = _wait_dot(hwnd, lambda q: (abs(q[0] - ROPE_X) <= 1 and q[1] < floors["rock"] - 3) or q[0] > ROPE_X + 1.5, 1.0)
        sr.key_up("right")   # (on the rope, or past it: a miss stops here rather than running off the rock)
        held.remove("right")
        log(f"  the rope: jumped at {at}, then {on}")
        if on is None or on[0] > ROPE_X + 1.5:
            return None
        _wait_dot(hwnd, lambda q: q[1] <= floors["middle"] + 0.5, 3.5)   # (Up held: the climb)
    finally:
        for k in held:
            sr.key_up(k)
    pos = _still_dot(hwnd)
    if floor_of(room, pos) != "middle":
        log(f"  the rope: at {pos}, not on the middle floor")
        return None
    return pos


def _ladder_to_rock(hwnd, room, log=print, timeout=3.0):
    """The bottom -> the rock up its ladder (UPSTAIRS_LADDER), from at or right of it: Up held while walking onto the
    ladder's foot (taken the moment we're on it, as a rush takes a portal), held on to the rock's height. Our dot on the
    rock, or None (keys let go). Tried before any walk back to ROCK_RUNUP_X for the running jump (owner, 2026-11-27)."""
    pos = _dot_now(hwnd) or find_room_dot(hwnd)
    if pos is None:
        return None
    lx, rock = UPSTAIRS_LADDER[0], layout(room)["floors"]["rock"]
    log(f"  up the rock's ladder: from {pos}")
    sr.key_down("up")
    try:
        if abs(pos[0] - lx) > 0.5:
            key = "left" if pos[0] > lx else "right"
            sr.key_down(key)
            try:   # (on it: the dot rises; past it by a pixel: missed)
                _wait_dot(hwnd, lambda q: q[1] < pos[1] - 0.5 or (q[0] < lx - 1 if key == "left" else q[0] > lx + 1),
                          timeout)
            finally:
                sr.key_up(key)
        _wait_dot(hwnd, lambda q: abs(q[1] - rock) <= 0.5, timeout)
    finally:
        sr.key_up("up")
    on = _still_dot(hwnd)
    log(f"  up the rock's ladder: {'on the rock' if floor_of(room, on) == 'rock' else 'missed'} at {on}")
    return on if on is not None and abs(on[1] - rock) <= 0.5 else None


def _jump_onto_rock(hwnd, room, log=print):
    """The bottom, left of the rock -> the rock, the owner's way: Right held, at ROCK_JUMP_X the jump, Up pressed once
    past the earlier ladder (EARLY_LADDER_X): the short ladder (UPSTAIRS_LADDER) caught in the air, on the rock at once.
    (Up held before the jump left us at the ladder's foot, 2026-10-18; Up a fixed 0.2 s into it caught the earlier ladder
    in a slower jump, 2026-11-16.) Our dot on the rock, or None (missed)."""
    sr.key_down("right")
    held = ["right"]
    try:
        at = _wait_dot(hwnd, lambda q: q[0] >= ROCK_JUMP_X, 4.0)
        sr.press_key("shift")
        past = _wait_dot(hwnd, lambda q: q[0] >= EARLY_LADDER_X + 1.0, 0.6)
        if past is None or past[0] < EARLY_LADDER_X + 1.0:
            log(f"  the jump onto the rock: jumped at {at}, not past the earlier ladder ({past}): no Up, landing")
            return None   # (the finally lets go of Right; the caller tries again from the run-up)
        sr.key_down("up")
        held.append("up")
        rock = layout(room)["floors"]["rock"]   # (on it: its height exactly; floor_of's 2.5 px say "rock" mid-jump at
        #   y 74.5, and Up let go then doesn't catch the ladder)
        on = _wait_dot(hwnd, lambda q: q[1] <= rock + 0.4, 1.2)
        log(f"  the jump onto the rock: jumped at {at}, then {on}")
        if floor_of(room, on) != "rock" and on is not None and abs(on[0] - UPSTAIRS_LADDER[0]) <= 1.5:
            sr.key_up("right")   # (at the ladder's foot: up it, Right let go)
            held.remove("right")
            on = _wait_dot(hwnd, lambda q: q[1] <= rock + 0.4, 2.0)
            log(f"  ... up the ladder: {on}")
        sr.key_up("up")   # (let go well before the portal: Up there would take it)
        held.remove("up")
    finally:
        for k in held:
            sr.key_up(k)
    pos = _still_dot(hwnd)
    # (the earlier ladder passes the rock's height: floor_of alone took (61.5, 72.5) on it for the rock, 2026-11-16; the
    #  rock starts right of it)
    if floor_of(room, pos) != "rock" or pos[0] <= EARLY_LADDER_X + 1.0:
        log(f"  the jump onto the rock: at {pos}, not on it")
        if pos is not None and abs(pos[0] - EARLY_LADDER_X) <= 1.0 and floor_of(room, pos) != "bottom":
            sr.hold_key("down", 2.0)   # (on the earlier ladder: down it to the bottom, for another try)
            log(f"  ... down the earlier ladder: {_still_dot(hwnd)}")
        return None
    return pos


def _fast_floor_step(hwnd, room, here, pos, target, log=print):
    """One of the owner's moves toward target from floor here (JUMP_ROOMS), if there is one: our dot after it, or None
    (no such move, or it missed: the old way then)."""
    if here == "rock" and target in ("middle", "top"):
        return _rope_to_middle(hwnd, room, log)
    if here == "rock" and target == "bottom":
        return _drop(hwnd, room, "bottom")
    if here == "middle" and target in ("rock", "bottom"):
        entrance = room_dots().get(str(room), {}).get("entrance") or LAYOUT_ENTRANCE["upstairs"]
        if fast_walk_to_x(hwnd, entrance[0], log, tol=1.5) is None:   # (the drop only has to land on the rock)
            return None
        return _drop(hwnd, room, "rock")
    if here == "bottom" and target == "rock":
        if pos[0] >= EARLY_LADDER_X + 1.5:   # (at or right of the rock's ladder: up it; the earlier ladder is left of here)
            on = _ladder_to_rock(hwnd, room, log)
            if on is not None:
                return on
            pos = _still_dot(hwnd) or pos
            if floor_of(room, pos) != "bottom":
                return None
        for _ in range(2):   # (a jump that missed lands on the bottom, or is taken down the earlier ladder: once more)
            if pos[0] > ROCK_RUNUP_X:   # (too close for a full-speed jump, or right of it: back to the run-up spot first)
                log(f"  the jump onto the rock: at {pos}, no run-up from here: back to {ROCK_RUNUP_X} first")
                if fast_walk_to_x(hwnd, ROCK_RUNUP_X, log, tol=1.0) is None:
                    return None
            on = _jump_onto_rock(hwnd, room, log)
            if on is not None:
                return on
            pos = _still_dot(hwnd)
            if floor_of(room, pos) != "bottom":
                return None
    return None


def go_to_floor(hwnd, room, target, log=print):
    """From anywhere in the room (minimap open), onto the floor target: in JUMP_ROOMS by the owner's routes first; else
    up by the up portals, down by the down portals (off the rock: to the bottom first; onto it: the ladder). Our dot
    there, or None."""
    lay = layout(room)
    order = [f for f in lay["floors"] if f not in STEP_FLOORS]   # lowest first (the steps aside)
    for _ in range(10):
        pos = _settled_dot(hwnd, room)
        here = floor_of(room, pos)
        if here == target:
            return pos
        if target in STEP_FLOORS and here in ("ground", "step1", None) and pos is not None and pos[1] > 60:
            # (up the steps: from the ground at their foot, then from step1's edge; a small step between lands nowhere)
            if here == "ground":
                walk_to_x(hwnd, STEP_FOOT, log)
            elif here == "step1":
                walk_to_x(hwnd, STEP1_EDGE, log)
            _jump_right()
            continue
        if here in STEP_FLOORS:   # (off the steps: walk left off them onto the ground)
            walk_to_x(hwnd, STEP_FOOT - 4, log)
            time.sleep(0.4)
            continue
        if here is None:
            log(f"  floors: not on a floor ({pos})")
            return None
        if target in STEP_FLOORS:   # (an upper floor first down to the ground)
            if go_to_floor(hwnd, room, "ground", log) is None:
                return None
            continue
        if room in JUMP_ROOMS and here in ("rock", "middle", "bottom"):   # (the owner's routes first; the old way if one misses)
            if _fast_floor_step(hwnd, room, here, pos, target, log) is not None:
                continue
        if here == "rock":
            pos = to_bottom_level(hwnd)
            continue
        if target == "rock":   # (only from the bottom: the ladder)
            if here != "bottom":
                down = [p for p in lay["portals"] if p[0] == here and order.index(p[2]) < order.index(here)]
                if not down or take_portal(hwnd, room, down[0][1], down[0][2], log) is None:
                    return None
                continue
            walk_to_x(hwnd, UPSTAIRS_LADDER[0], log)
            sr.hold_key("up", 2.0)
            time.sleep(0.3)
            continue
        up = order.index(target) > order.index(here)
        step = [p for p in lay["portals"] if p[0] == here and (order.index(p[2]) > order.index(here)) == up]
        if not step:
            log(f"  floors: no portal from the {here} floor toward the {target}")
            return None
        if take_portal(hwnd, room, step[0][1], step[0][2], log) is None:
            return None
    return None


def back_to_room_entrance(hwnd, room, log=print, keep_minimap=False):
    """From anywhere in the room, back onto its entrance (the exit portal): the quick way first (the owner's routes, or a
    drop to the ground), then the old one. True if standing there. Leaves the minimap collapsed (so the next map's name
    can be read), or open with keep_minimap."""
    entrance = room_dots().get(str(room), {}).get("entrance") or \
        LAYOUT_ENTRANCE["upstairs" if room in JUMP_ROOMS else "downstairs"]
    pos = show_room_minimap(hwnd)
    if pos is None:
        log("  can't see our dot on the room's minimap")
        return False
    if at_entrance(pos, entrance):
        if not keep_minimap:
            set_minimap(hwnd, "collapsed")
        return True
    log(f"  room {room}: at minimap {tuple(round(v, 1) for v in pos)}, entrance {tuple(entrance)}: walking back")
    if room in JUMP_ROOMS and floor_of(room, pos) is not None:   # (the owner's routes: onto the rock, along it)
        if floor_of(room, pos) != "rock":
            pos = go_to_floor(hwnd, room, "rock", log) or _dot_now(hwnd)
        if floor_of(room, pos) == "rock":
            pos = fast_walk_to_x(hwnd, entrance[0], log)
            if at_entrance(pos, entrance):
                log(f"  room {room}: back on the entrance")
                if not keep_minimap:
                    set_minimap(hwnd, "collapsed")
                return True
        log(f"  room {room}: the quick way back missed (at {pos}): the old way")
    if room not in JUMP_ROOMS and pos[1] < entrance[1] - AT_ENTRANCE_Y:
        # (the ground rooms, above the exit's level, e.g. where a login puts us: Down + Shift onto the ground, then
        # straight to the portal; owner, 2026-11-12. The floors' way below takes ~10 s)
        landed = _drop_to_ground(hwnd, room)
        if landed is not None:
            pos = fast_walk_to_x(hwnd, entrance[0], log)
            pos = _still_dot(hwnd) or pos
            if at_entrance(pos, entrance):
                log(f"  room {room}: dropped and walked back to the entrance")
                if not keep_minimap:
                    set_minimap(hwnd, "collapsed")
                return True
        log(f"  room {room}: the drop and walk missed (at {pos}): the old way")
        pos = _dot_now(hwnd) or pos
    if floor_of(room, pos) not in (None, "rock", "bottom", "ground"):
        # (on an upper floor, e.g. our store's spot there: down by the portals first; owner, 2026-10-13)
        pos = go_to_floor(hwnd, room, "bottom" if room in JUMP_ROOMS else "ground", log) or pos
    pos = to_bottom_level(hwnd)
    if room in JUMP_ROOMS:
        pos = walk_to_x(hwnd, UPSTAIRS_LADDER[0], log)
        if pos is None:
            return False
        sr.hold_key("up", 2.0)   # climb the ladder onto the central rock
        time.sleep(0.3)
    pos = walk_to_x(hwnd, entrance[0], log)
    ok = at_entrance(pos, entrance)
    log(f"  room {room}: " + ("back on the entrance" if ok else f"not back: at {pos}, entrance {tuple(entrance)}"))
    if not keep_minimap:
        set_minimap(hwnd, "collapsed")   # (the room's name shows again, and Up reads the next map's)
    return ok


MINIMAP_MINUS = cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_minus_button.png"))   # the minimap's own -
MINIMAP_PLUS = cv2.imread(os.path.join(sr.ROOT, "templates", "minimap_plus_button.png"))     # ... and + (Windows)


def _click_minimap_button(hwnd, template):
    f = sr.grab(hwnd)
    res = cv2.matchTemplate(f[0:30, 0:420], template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    if score < 0.9:
        return False
    sr.click(hwnd, x + template.shape[1] // 2, y + template.shape[0] // 2, jitter_x=0, jitter_y=0)
    return True


def room_by_clicks(hwnd, log=print):
    """"entrance", a room number or None, for a store set up by hand (its room is recorded too: owner, 2026-10-16): the
    game server's own map (server_location), else the map's name read with mouse clicks only, the minimap's own -
    collapsing it and its + opening it again (no M: with a store window up letters go into its title)."""
    where = server_location()
    if where is not None:
        return where
    if PINNED:   # (the name is in the open panel's header: no clicks)
        return map_name_now(hwnd, log=log)
    if MINIMAP_MINUS is None or MINIMAP_PLUS is None:
        return None
    was = minimap_state(sr.grab(hwnd), ocr=False)
    if was != "collapsed":
        if not _click_minimap_button(hwnd, MINIMAP_MINUS):
            log("  the minimap's - button isn't seen")
            return None
        end = time.time() + 1.5
        while time.time() < end and minimap_state(sr.grab(hwnd), ocr=False) != "collapsed":
            time.sleep(0.05)
    left, top, _, _ = sr.client_rect(hwnd)   # (the pointer off the title: resting on it after the click, it covers
    sr.move_mouse(left + 300, top + 200)     #  the letters)
    time.sleep(0.15)
    where = map_name_now(hwnd, log=log)
    if was != "collapsed" and not _click_minimap_button(hwnd, MINIMAP_PLUS):
        log("  the minimap's + button isn't seen: left collapsed")
    return where


def where_am_i(hwnd, fresh=False, log=print):
    """"entrance", a room number, or None (unknown: unreadable, or not a Free Market map). The location confirmed last,
    if nothing since could have changed it; else (or with fresh=True) the game server's map, or without it the map's
    name read with the minimap collapsed."""
    if not fresh and known_location() is not None:
        return known_location()
    where = server_location()
    if where is None:   # (no server data: the map's name off the screen)
        set_minimap(hwnd, "collapsed")
        where = map_name_now(hwnd, log=log)
    set_location(where)
    return where


def server_location():
    """Where the game server's latest "set field" puts us: "entrance", a room number, or None (not known: no fresh
    recording, back at the login server since, or not a Free Market map: the screen is read then). Always trusted over
    the screen (owner, 2026-11-17)."""
    import packet_shop
    if packet_shop.back_at_login() is not False:
        return None
    m = packet_shop.map_now()
    if m is None:
        return None
    if m == packet_shop.FM_MAP:
        return "entrance"
    return m - packet_shop.FM_MAP if 0 < m - packet_shop.FM_MAP < 100 else None


OUT_WALK = 150    # map px per second walking outside the Free Market (the client's own moves: vx 150)
STEP_UP = {10001040: ((1208, "left"),)}   # known steps up on a walk: {map: ((x of the step's foot, the arrow that walks
# up it), ...)}, jumped JUMP_AHEAD px before it, not walked into (owner, 2026-11-28; Henesys, the NPC trip's way back to
# the market)
JUMP_AHEAD = 40   # px before a known step's foot (a 60 px step is reached from up to ~61 px before it)
STALL_S = 0.8     # an arrow held and our x the same this long (moves come each ~0.5 s): a step not known: jump at once
MAP_X_TOL = 15    # walk_to_map_x: this close is there (a portal is ~60 px wide)


def walk_to_map_x(hwnd, target, log=print, tol=MAP_X_TOL):
    """Walk to map x `target` by our own move messages (packet_shop.position): off a ladder or rope first (Down until a
    foothold: on one only Up and Down work; owner, 2026-11-25), then holds timed by the distance, each checked on where
    we are; a hold that didn't move us is done again with jumps (a step up). True when within tol of it; False when
    our position isn't known (a recording without our moves) or it didn't get there."""
    import packet_shop
    last, t_rel = None, 0.0
    for _ in range(14):
        # (after a hold: the client's message as it stops, not a fixed wait; the latest one if none comes)
        p = packet_shop.position(wait_s=1.0 if t_rel else 1.5, since=t_rel) or packet_shop.position()
        if p is None:
            log("  our position isn't in the recording")
            return False
        x, y, fh = p
        if fh == packet_shop.NO_FOOTHOLD:
            log(f"  on a ladder at x {x}: Down until off it")
            sr.hold_key("down", 1.2)
            time.sleep(0.6)
            last = None
            continue
        if abs(target - x) <= tol:
            return True
        key, hold = ("right" if target > x else "left"), max(0.12, abs(target - x) / OUT_WALK - 0.05)
        if last is not None and abs(x - last) < 10:   # (stuck: a step up; jump while walking)
            sr.key_down(key)
            try:
                for _ in range(3):
                    sr.press_key("shift")
                    time.sleep(0.25)
            finally:
                sr.key_up(key)
        else:
            _hold_walking(key, hold, packet_shop.map_now())
        last, t_rel = x, time.time()
    log(f"  couldn't walk to x {target}")
    return False


def _hold_walking(key, hold, map_id):
    """Hold an arrow `hold` s, jumping on the way: JUMP_AHEAD px before a known step up (STEP_UP; where we are: our last
    move message, walked on at OUT_WALK since), or as soon as our x hasn't changed for STALL_S (a step not known)."""
    import packet_shop
    d = 1 if key == "right" else -1
    steps = [x for x, k in STEP_UP.get(map_id, ()) if k == key]
    t0, jumped, x_at = time.time(), 0.0, None   # (x_at: our last x and when it changed)
    sr.key_down(key)
    try:
        while time.time() - t0 < hold:
            packet_shop.position()   # (the feed read)
            mv, now = packet_shop.FEED.moved if packet_shop.FEED is not None else None, time.time()
            if mv is not None:
                if x_at is None or mv[1] != x_at[0]:
                    x_at = (mv[1], now)
                x = mv[1] + d * OUT_WALK * max(0.0, now - mv[0] / 1e9)
                near = [e for e in steps if 0 <= (e - x) * d <= JUMP_AHEAD]
                if (near or now - x_at[1] >= STALL_S) and now - jumped >= STALL_S:
                    sr.press_key("shift")
                    jumped, steps = now, [e for e in steps if e not in near]
            time.sleep(0.03)
    finally:
        sr.key_up(key)


def _walk_pressing_up(way, hold_s, out):
    """The arrow way held for hold_s at most, Up pressed on the way, until out(t0) says we're on a new map (no more Up there:
    it could take the next portal). Returns t0, its start."""
    t0, last_up = time.time(), 0.0
    sr.key_down(way)
    try:
        while time.time() < t0 + hold_s and not out(t0):
            if time.time() - last_up >= WAY_BACK_UP_S:
                sr.press_key("up")
                last_up = time.time()
            time.sleep(0.03)
    finally:
        sr.key_up(way)
        sr.key_up("up")
    return t0


def out_the_door(hwnd, m, log=print):
    """In a room off Henesys roads (MARKET_DOORS): out through its door, walked to by our own position when the recording
    has our moves, else Right held with Up pressed, then Left (DOOR_WALK_S). The map we're on after it: the door's, or
    None (still inside)."""
    import packet_shop
    door_x, _ = MARKET_DOORS[m]
    log(f"  outside the Free Market (map {m}): out through its door (x {door_x}) first")
    set_location(None)
    got = None
    if packet_shop.position(wait_s=3.0) is not None and walk_to_map_x(hwnd, door_x, log):
        t0 = time.time()
        sr.press_key("up")
        got = packet_shop.map_now(since=t0, wait_s=PORTAL_MAP_S)
    for way, hold_s in zip(("right", "left"), DOOR_WALK_S):
        if got is not None:
            break
        t0 = _walk_pressing_up(way, hold_s, lambda t: packet_shop.map_now(since=t) is not None)
        got = packet_shop.map_now(since=t0, wait_s=1.0)
    if got is None:
        log(f"  didn't get out through the door of map {m}")
        return None
    time.sleep(0.5)   # (its fade-in; the client's first move on the new map comes ~1 s after it)
    return got


def back_into_market(hwnd, log=print):
    """Outside the Free Market by the game server's map (the Entrance's exit, EXIT_PORTAL_X): back into the Entrance by
    the market portal: walked to by our own position (MARKET_PORTAL), else MARKET_WAY_BACK's arrow held and Up pressed
    on the way until the server's map changes; from a room off Henesys roads (MARKET_DOORS: the Weapon Store, a login
    after an NPC trip or the owner's own play) out through its door first. True if now in the Entrance; False if not
    outside (or not known), a map without a known way back, or it didn't work."""
    import packet_shop
    m = packet_shop.map_now()
    if m is None or 0 <= m - packet_shop.FM_MAP < 100:
        return False
    if m in MARKET_DOORS:
        m = out_the_door(hwnd, m, log)
        if m is None:
            return False
        if 0 <= m - packet_shop.FM_MAP < 100:
            return m == packet_shop.FM_MAP
    way = MARKET_WAY_BACK.get(m)
    if way is None:
        log(f"  outside the Free Market (map {m}); no way back known")
        return False
    set_location(None)
    # (the client's first move on a map comes ~1 s after it: waited for)
    if m in MARKET_PORTAL and packet_shop.position(wait_s=3.0) is not None:
        log(f"  outside the Free Market (map {m}): to its market portal (x {MARKET_PORTAL[m]}) and Up")
        if walk_to_map_x(hwnd, MARKET_PORTAL[m], log):
            t0 = time.time()
            sr.press_key("up")
            if packet_shop.map_now(since=t0, wait_s=PORTAL_MAP_S) == packet_shop.FM_MAP:
                log("  back in the Free Market Entrance")
                time.sleep(0.4)   # (its fade-in)
                return True
        log("  not back in by our position: the old way")
    log(f"  outside the Free Market (map {m}): {way} and Up onto its market portal")
    t0 = _walk_pressing_up(way, WAY_BACK_S,
                           lambda t: packet_shop.map_now(since=t) is not None or _went_dark(sr.grab(hwnd)))
    m = packet_shop.map_now(since=t0, wait_s=PORTAL_MAP_S)
    if m == packet_shop.FM_MAP:
        log("  back in the Free Market Entrance")
        time.sleep(0.4)   # (its fade-in)
        return True
    log(f"  didn't get back into the Free Market (map {m})")
    return False


SCREEN_CLEAR = [False]   # our store and inventory just closed, checked (a buy order's close): the next look skipped


def clear_leftovers(hwnd, log=print):
    """Close what a stopped run can leave open: while a shop window, a message box or the Change Channel
    window is open, M and Up go to it (2026-10-10: the next run "couldn't see our dot" and stopped)."""
    if SCREEN_CLEAR[0]:   # (~0.25 s of looks saved on the way to the portal; owner, 2026-11-28)
        SCREEN_CLEAR[0] = False
        return
    import channel
    import room_crawler
    if room_crawler.dismiss_popup(hwnd):
        log("  closed a message box left open")
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    if a is not None:
        import store
        if store.is_own_store(f, a):   # (our own store: CLOSE STORE and its confirmation, store.close_store; Esc and LEAVE
            # STORE leave its "close the store?" box up and the runner stuck on it, 2026-12-10)
            log("  our store was open: closing it" + ("" if store.close_store(hwnd) else ": IT DIDN'T CLOSE"))
            if room_crawler.dismiss_popup(hwnd):
                log("  closed a message box left open")
        else:
            log("  a shop window was left open: closing it")
            room_crawler.leave_shop(hwnd)
    f = sr.grab(hwnd)
    if channel.find_window(f) or channel.menu_open(f):
        log("  the channel window or game menu was left open: closing it")
        channel.close_window(hwnd, log)


def to_entrance(hwnd, log=print):
    """Get to the Free Market Entrance: out of a room (leave_room), or back in from outside (back_into_market). True if in
    the Entrance. Somewhere unknown, Up isn't pressed (it could lead anywhere)."""
    clear_leftovers(hwnd, log)
    where = where_am_i(hwnd, log=log)
    if where is None and back_into_market(hwnd, log):   # (the exit taken, or a login out there)
        where = where_am_i(hwnd, fresh=True, log=log)
    if where == "entrance":
        return True
    if where in ROOMS:
        log(f"In room {where}; going out to the Entrance")
        if leave_room(hwnd, log, room=where):
            return True
    log(f"  couldn't get to the Entrance (map reads {where!r})"
        + ("; not pressing Up somewhere unknown" if where not in ROOMS else ""))
    return False


def back_to_entrance(hwnd, log=print):
    """to_entrance, looking again once if it fails: a misread map name looks like being lost (2026-10-09). Failing
    again: login.restart_or_stop."""
    if to_entrance(hwnd, log):
        return True
    time.sleep(3)
    if to_entrance(hwnd, log):
        return True
    import login
    login.restart_or_stop("couldn't get to the Entrance after repeated portal tries", log)
    return False


DB_LOCKED, DB_LOCKED_STOP = [0], 3   # rooms in a row not saved as "database is locked"; this many: the runner ends
ORDER_CHANNEL_TRIES = 15   # a buy order's channel: tried this many times while refused, then given up (owner, 2026-11-26)
ORDER_CHANNEL_WAIT_S = 2.25   # ... this long between two tries (owner, 2026-11-28)
CHANNEL_WAIT_S = 3.0   # between two tries of a change without tries_max (e.g. the store search's)


def change_channel_persistently(hwnd, ch, log=print, confirm=True, stop=None, tries_max=None, after_click=None):
    """Change to channel ch, trying again every few seconds while it's full or busy (owner, 2026-10-11), for up to
    orders.channel_retry_s(), or tries_max tries (a buy order's trip: ORDER_CHANNEL_TRIES; a mismatch of the crawls'
    channel labels doesn't end those, the trip labels no crawl: order 72, 2026-11-24). True if there.
    stop: a callable asked before every try; True gives the change up (a buy order came: it doesn't wait for a full
    channel)."""
    import channel
    import orders
    end, tries = time.time() + orders.channel_retry_s(), 0
    while True:
        if stop is not None and stop():
            log(f"  channel {ch} not tried: a buy order came")
            return False
        # (a buy order's first try: order_trip's back_to_entrance just cleared the screen and put us there; looking again
        #  costs ~0.25 s)
        if not (tries == 0 and tries_max is not None and known_location() == "entrance") and not to_entrance(hwnd, log):
            return False
        if channel.change_channel(hwnd, ch, confirm=confirm, after_click=after_click):
            return True
        if channel.MISMATCHES and tries_max is None:
            return False
        tries += 1
        if tries_max is not None and tries >= tries_max:
            log(f"  channel {ch} refused {tries} times; giving up on it")
            return False
        if tries_max is None and time.time() > end:
            log(f"  channel {ch} still refused after {tries} tries; giving up on it")
            return False
        log(f"  channel {ch} refused (try {tries}); trying again")
        time.sleep(ORDER_CHANNEL_WAIT_S if tries_max is not None else CHANNEL_WAIT_S)


def split_affordable(batch, mesos):
    """(go, cant, rest) for a trip's orders with `mesos` to spend, in turn: each order cut to the whole bundles still
    affordable, never part of a bundle (owner, 2026-10-15; go: the order with its units cut, when cut); none affordable
    -> cant (handed on whole); rest {order id: units left, whole bundles}."""
    go, cant, rest, left = [], [], {}, mesos
    spent = {}   # ({(seller, slot): mesos set aside}: orders for one listing (e.g. the seller repriced it: orders 427 and
    #   428, 2026-10-15) share one budget: only one of them can be bought)
    for o in batch:
        bundle = o.get("bundle_size") or 1
        price = o.get("price") or 0
        bundles = max(1, int(o.get("units") or bundle) // bundle)
        key = (o.get("seller"), o.get("slot"))
        avail = left + spent.get(key, 0)
        k = bundles if price <= 0 else min(bundles, int(avail // price))
        if k <= 0:
            cant.append(o)
            continue
        if k < bundles:
            rest[o["id"]] = (bundles - k) * bundle
            o = dict(o, units=k * bundle)
        go.append(o)
        spent[key] = max(spent.get(key, 0), k * price)
        left = avail - spent[key]
    return go, cant, rest


def hand_rest(done, results, rest, log=print):
    """Partly bought orders (bought k bundles of n): the remaining whole bundles handed to the other account on the same
    order (open again for it, with its units cut: central_server.order_results' units); the other has passed it already
    -> done ("neither can afford the rest")."""
    import money_swap
    import orders
    me = orders._cfg().get("machine")
    if money_swap.three():   # (three accounts: each order to the richest other that hasn't passed it)
        return _hand_on_three(done, lambda o: f"{results.get(o['id'])}; {rest[o['id']]} more",
                              lambda o: f"{results.get(o['id'])}; the other {rest[o['id']]}: no account can afford them",
                              log, units={o["id"]: rest[o["id"]] for o in done})
    partner = money_swap.partner()
    passed = orders.report(done, {o["id"]: f"{results.get(o['id'])}; {rest[o['id']]} more handed to {partner}"
                                  for o in done}, passing=True, to_account=partner, units={o["id"]: rest[o["id"]] for o in done})
    both = [o for o in done if any(m != me for m in passed.get(str(o["id"]), []))]
    for o in done:
        log(f"  order {o['id']} ({o['item_name']}): {results.get(o['id'])}; "
            + (f"the other {rest[o['id']]}: {partner} couldn't afford them either" if o in both
               else f"the other {rest[o['id']]} handed to {partner}"))
    if both:
        orders.report(both, {o["id"]: f"{results.get(o['id'])}; the other {rest[o['id']]}: neither account can afford them"
                             for o in both})


def order_trip(hwnd, batch, log=print, db=None):
    """One trip for a batch of buy orders in one channel and room: there, buy (room_crawler.fast_order_visit; what it
    can't get to, the room read the old way), back out to the Entrance. {order id: what happened} (orders.outcomes).
    An order the server cancels on the way (orders.cancelled: its shop closed within a second of the scraper being in it;
    owner, 2026-12-15) isn't gone for: with none left the trip turns back before the channel, before the room's portal,
    or from the room at once."""
    import channel
    import orders
    import room_crawler
    import buyer
    from datetime import datetime
    db = db or sr.open_db()
    ch, room = batch[0]["channel"], batch[0]["room"]
    since = datetime.now().astimezone().isoformat(timespec="seconds")
    PRE_AIM[0] = None
    sign = (batch[0]["sign_x"], batch[0]["sign_y"]) if batch[0].get("sign_x") is not None else None
    log(f"=== buy order trip, {time.strftime('%H:%M:%S')}: channel {ch} room {room}: "
        + "; ".join(f"{o['item_name']} x{o['units']} at {o['price']:,} ({o['seller']}, slot {o['slot']}, from {o['machine']}, "
                    f"seen {orders.age_s(o):.1f}s ago)" for o in batch))
    results = None
    turned = []   # (turned back in the Entrance, none of the orders left to go for: no room to leave, no Up there)
    off = lambda: all(orders.cancelled(o) for o in batch) and (turned.append(1) or True)   # noqa: E731
    if not back_to_entrance(hwnd, log):
        results = {o["id"]: "failed: the money account couldn't get to the Entrance" for o in batch}
    elif off():
        results = {}
    elif channel.STATE["channel"] != ch and not change_channel_persistently(
            hwnd, ch, log, confirm=False, tries_max=ORDER_CHANNEL_TRIES, after_click=lambda: pre_aim_early(hwnd, sign)):
        results = {o["id"]: f"failed: couldn't get into channel {ch} ({ORDER_CHANNEL_TRIES} tries)" for o in batch}
    else:
        sr.CHANNEL = channel.STATE["channel"]
        if off() or not enter_room_rush(hwnd, room, sign, log, stop=off):
            results = {o["id"]: f"failed: couldn't get into room {room}" for o in batch}
        else:
            # (test orders bought as they are only on a PC whose config allows it; else ordinary orders: buyer.py)
            buyer.TEST_ORDERS[:] = ([o for o in batch if buyer.is_test_order(o)] if buyer.accepts_test_orders() else [])
            wrong = None   # (the room we found ourselves in instead, if the second try went wrong too)
            failed = None   # (the error that ended the visit: the orders it never got to aren't "not seen")
            try:
                go = [o for o in batch if not orders.cancelled(o)]
                left = room_crawler.fast_order_visit(hwnd, room, go, trip=batch) if go else []
                left = [o for o in left if not orders.cancelled(o)]   # (not looked for in the room either)
                for attempt in (1, 2):
                    if not left:
                        break
                    # the old way for these: the room confirmed (the game server's map, else its name read), looked at
                    if not set_minimap(hwnd, "collapsed"):
                        raise RuntimeError("couldn't collapse the minimap")
                    here = map_name_now(hwnd, expect=room, log=log)
                    if here == room:
                        set_location(room)
                        buyer.TEST_ORDERS[:] = [o for o in buyer.TEST_ORDERS if o in left]
                        buyer.ORDERS[:] = [o for o in left if not buyer.is_test_order(o)]
                        room_crawler.crawl_room(hwnd, db, room, targets=left)
                        break
                    # The wrong room (order 470, 2026-10-15): out, and into the order's room once more
                    if attempt == 2 or not isinstance(here, int):
                        wrong = here
                        raise RuntimeError(f"not in room {room}" + (f" (in room {here})" if isinstance(here, int) else ""))
                    log(f"  in room {here}, not room {room}: out, and into room {room} again")
                    room_crawler.leave_shop(hwnd)
                    if not leave_room(hwnd, log) or not enter_room_rush(hwnd, room, sign, log):
                        raise RuntimeError(f"couldn't get from room {here} into room {room}")
                    left = room_crawler.fast_order_visit(hwnd, room, left, trip=batch)
            except room_crawler.login.Disconnected:
                raise   # (the runner's next pass logs back in)
            except Exception as e:
                failed = type(e).__name__   # (the name only: orders.still_open reads words like "sold" in a result)
                log(f"  buy order visit failed: {e}")
                room_crawler.dismiss_popup(hwnd)
                room_crawler.leave_shop(hwnd)
            finally:
                buyer.TEST_ORDERS.clear()
                buyer.ORDERS.clear()
            results = orders.outcomes(batch, since)
            if failed is not None:   # (not "not seen": the offer was never looked at; "failed" opens it again, for this
                #  account too: serve_orders)
                why = (f"failed: went into room {wrong}, not room {room}, twice" if isinstance(wrong, int)
                       else f"failed: the visit ended early ({failed})")
                for o in batch:
                    if (results.get(o["id"]) or "").startswith("not seen"):
                        results[o["id"]] = why
            for o in batch:   # (pictured before we leave: the room, ringed at the order's sign point, where the shop
                #  stood when the scraper read it; owner, 2026-12-16)
                if (results.get(o["id"]) or "").startswith("not seen") and not orders.cancelled(o):
                    buyer.miss_shot(hwnd, o["id"], results[o["id"]], spot=(o.get("sign_x"), o.get("sign_y")))
        buyer.after_buy_pause()   # (the buying is done: the way out at a person's pace)
        # (the minimap left open by the rush: the Entrance told by the game server's map, else off the open minimap)
        if not turned and not leave_room(hwnd, log, keep_minimap=minimap_state(sr.grab(hwnd), ocr=False) != "collapsed"):
            room_crawler.dismiss_popup(hwnd)
            room_crawler.leave_shop(hwnd)
    for o in batch:
        if orders.cancelled(o) and not str(results.get(o["id"]) or "").startswith("bought"):
            results[o["id"]] = orders.cancelled(o)
    return results


def _hand_on_three(batch, said, none_said, log, units=None):
    """Three money accounts: each order handed to money_swap.order_to (the other running account with the most
    mesos that can pay and hasn't passed it; the server opens it again for that account only); nobody left: reported
    as no account can afford it. said(o) / none_said(o): the result texts."""
    import money_swap
    import orders
    st = money_swap._last["state"] or {}
    groups, nobody = {}, []
    for o in batch:
        n = (units or {}).get(o["id"]) or o.get("units") or o.get("bundle_size") or 1
        cost = (o.get("price") or 0) * max(1, n // (o.get("bundle_size") or 1))
        to = money_swap.order_to(st, cost, money_swap.passed_by(o) | {orders._cfg().get("machine")})
        (groups.setdefault(to, []) if to else nobody).append(o)
    for to, os_ in groups.items():
        passed = orders.report(os_, {o["id"]: f"{said(o)}: handed to {to}" for o in os_}, passing=True, to_account=to,
                               units={o["id"]: units[o["id"]] for o in os_} if units else None)
        taken = [o for o in os_ if money_swap.machine_of(st, to) in passed.get(str(o["id"]), [])]   # (it had passed it)
        nobody += taken
        for o in os_:
            log(f"  order {o['id']} ({o['item_name']}): {said(o)}: " + ("no one left to hand it to" if o in taken
                                                                       else f"handed to {to}"))
    if nobody:
        orders.report(nobody, {o["id"]: none_said(o) for o in nobody})


def pass_on(hwnd, cant, log=print):
    """Orders we can't afford are handed to the other money account, shop or buyer (owner, 2026-10-15): open again for it
    only (central_server.order_results' to_account), so its poll counts it at once. One the other has passed already:
    reported not bought."""
    import buyer
    import money_swap
    import orders
    me = orders._cfg().get("machine")
    mesos = buyer.LAST_MESOS[0]
    note = f"{mesos:,} mesos" if mesos is not None else "mesos unknown"
    if money_swap.three():   # (three accounts: each order to the richest other that can pay and hasn't passed it)
        return _hand_on_three(cant, lambda o: f"not bought: {money_swap.account()} can't afford it ({note})",
                              lambda o: f"not bought: no account can afford it ({money_swap.account()} {note})", log)
    passed = orders.report(cant, {o["id"]: f"not bought: {money_swap.account()} can't afford it ({note}): handed to "
                                         f"{money_swap.partner()}" for o in cant}, passing=True,
                           to_account=money_swap.partner())
    both = [o for o in cant if any(m != me for m in passed.get(str(o["id"]), []))]
    for o in cant:
        log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}): can't afford it ({note}): "
            + (f"{money_swap.partner()} couldn't either" if o in both else f"handed to {money_swap.partner()}"))
    if not both:
        return
    orders.report(both, {o["id"]: f"not bought: neither account can afford it ({money_swap.account()} {note})"
                         for o in both})
    # TURNED OFF (owner, 2026-10-15 rule cleanup: who is the shop is decided by the total-mesos policy alone,
    # money_swap.target_shops): "neither can afford -> the account with fewer mesos made the shop" (designate_lower,
    # SWAP_AT_MESOS). Kept here to turn back on:
    # o = both[0]
    # theirs = ((money_swap.state().get("accounts") or {}).get(money_swap.partner()) or {}).get("mesos")
    # low = mesos is not None and mesos <= money_swap.SWAP_AT_MESOS and theirs is not None and theirs <= money_swap.SWAP_AT_MESOS
    # try:
    #     money_swap.designate_lower(mesos, f"neither buyer could afford order {o['id']} ({o['item_name']} at "
    #                                       f"{o['price']:,})", low, log)
    # except money_swap.ShopTime:
    #     back_to_entrance(hwnd, log)
    #     raise


def serve_orders(hwnd, log=print, first=None, stay=False, before_trip=None):
    """The money account (orders.py): every waiting buy order, now: a trip to its channel and room to buy it (order_trip;
    the inputs at shop_reader.RUSH's pace until the purchase, a person's after, never FAST: owner, 2026-11-24; the channel
    not read after the change, to be sooner at the buy: owner, 2026-10-12), the result reported, and back to the channel
    it was scraping, in the Entrance. False if it couldn't get back there.
    first: a batch claimed already.
    stay: no trip back to the channel it came from (the lone buyer between its stores, a pass about to change channel:
    nothing there to go back to, and the next order would wait for that change; owner, 2026-11-25).
    before_trip: called once just before the first trip (the lone buyer closes its store there, so the order is claimed
    and checked before the store's ~2 s close, and one declined or not affordable leaves the store standing; owner,
    2026-11-25); with it, no trip made means no walk either."""
    import channel
    import orders
    from datetime import datetime
    home = channel.STATE["channel"]
    db = sr.open_db()
    import buyer
    queue = [list(first)] if first else []   # (first: a batch claimed already, e.g. by a shop before closing its store)
    tripped = False
    while True:
        if not queue and orders.LATER:   # (claimed in a shop on the last trip, not taken there: room_crawler.more_here)
            queue.append(orders.LATER.pop(0))
        batch = queue.pop(0) if queue else orders.claim()
        if not batch:
            break
        import traders
        import money_swap
        import online   # (the lone buyer's login limit, when one is set (LIMIT_S): no order with under NEED_S of it left)
        if not money_swap.dual():
            if online.available() < online.NEED_S:
                why = online.why()
                if traders.account() is not None:   # (open again for an account that can go: traders.release)
                    traders.release(batch, log, {o["id"]: f"{traders.account()}: {why}" for o in batch})
                    continue
                orders.report(batch, {o["id"]: f"not bought: {why}" for o in batch})
                for o in batch:
                    log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}): not bought: {why}")
                continue
        # The buy rule once more first: an order it leaves isn't worth the trip (reported why)
        declined = {}
        for o in batch:
            if buyer.is_test_order(o) and buyer.accepts_test_orders():
                continue   # (a test order: under buyer.TEST_MAX_MESOS in all, whatever the rule says)
            want, why = buyer.order_units(o)
            if want == 0:
                declined[o["id"]] = why
        if declined:
            orders.report([o for o in batch if o["id"] in declined], declined)
            for o in batch:
                if o["id"] in declined:
                    log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}, from {o['machine']}): {declined[o['id']]}")
            batch = [o for o in batch if o["id"] not in declined]
            if not batch:
                continue
        # (no trip for an order we can't afford (owner, 2026-11-25): handed on, open again or reported so, below. Our
        #  mesos: the game server's own number when its messages are recorded, buyer.mesos_from_server)
        cant, rest = [], {}
        if buyer.mesos_from_server():
            log(f"  our mesos: {buyer.LAST_MESOS[0]:,} (the game server's)")
        if buyer.LAST_MESOS[0] is not None and buyer.mesos_confirmed():
            # (as many whole bundles as our mesos cover, the rest handed on (owner, 2026-10-15); with two or more
            #  buyer/seller accounts live, traders.py, an order we can't afford whole goes whole to another (owner,
            #  2026-12-01))
            tests = [o for o in batch if buyer.is_test_order(o)]
            if traders.multi():
                go, cant = traders.split_whole([o for o in batch if o not in tests], buyer.LAST_MESOS[0])
            else:
                go, cant, rest = split_affordable([o for o in batch if o not in tests], buyer.LAST_MESOS[0])
            batch = go + tests
        sr.RUSH = True   # (to the purchase, the login too; a person's pace after: buyer.after_buy_pause)
        if buyer.top_speed(batch):
            log(f"  top speed: every input x {sr.TOP_PACE}")
        since = datetime.now().astimezone().isoformat(timespec="seconds")   # (this batch's buys, logs/buys.jsonl)
        try:
            if batch:
                orders.watch_cancel(batch)   # (cancelled on the way: order_trip turns back)
            if batch and before_trip is not None and not tripped:
                before_trip()
            tripped = tripped or bool(batch)
            if batch and LOGGED_OUT[0] and LOG_IN[0] is not None:
                # (back into the game only for a trip, straight into the order's channel: an order declined, or one we
                #  can't afford, costs no login)
                LOG_IN[0](batch[0]["channel"])
            results = order_trip(hwnd, batch, log, db) if batch else {}
        except Exception as e:   # (cut short between the claim and the report: disconnected, the game started again, an
            # error. What the trip got is reported, the rest open again at once for every account, this one too, not left
            # claimed for CLAIM_STALE_S (10 min); owner, 2026-12-06)
            log(f"  the trip ended early: {type(e).__name__}: {e}")
            got = orders.outcomes(batch, since)
            bought = [o for o in batch if got[o["id"]].startswith("bought")]
            if bought:
                orders.report(bought, got)
            rest = [o for o in batch if o not in bought]
            if rest:
                orders.report(rest, {o["id"]: f"open again: the trip ended early ({type(e).__name__})" for o in rest},
                              retry=True)
            raise
        retry = [o for o in batch if (results.get(o["id"]) or "").startswith("failed: ")]
        if retry:   # (our own trip cut short before it could look: open again for every account, this one too)
            orders.report(retry, {o["id"]: f"open again: {results[o['id']]}" for o in retry}, retry=True)
            for o in retry:
                log(f"  order {o['id']} ({o['item_name']}): {results[o['id']]}: open again, for us too")
            batch = [o for o in batch if o not in retry]
        if money_swap.dual() or traders.multi():   # (the game said "not enough mesos": that order handed on too)
            short = [o for o in batch if buyer.out_of_mesos((results.get(o["id"]) or "").replace("not bought: ", ""))]
            cant += short
            batch = [o for o in batch if o not in short]
        part = [o for o in batch if o["id"] in rest and (results.get(o["id"]) or "").startswith("bought")]
        whole = [o for o in batch if o not in part]
        again = [o for o in whole if orders.still_open(results.get(o["id"]))] if traders.account() is not None else []
        if again:   # (not got, its offer maybe still up: open again for any account within its hour, orders.still_open)
            traders.release(again, log, {o["id"]: results.get(o["id"]) or "no result" for o in again})
            whole = [o for o in whole if o not in again]
        if whole:
            orders.report(whole, results)
        for o in whole:
            log(f"  order {o['id']}: {results.get(o['id'])}")
        if part and money_swap.dual():
            hand_rest(part, results, rest, log)
        elif part:   # (one account: nobody to hand the rest to)
            orders.report(part, {o["id"]: f"{results.get(o['id'])}; the other {rest[o['id']]}: can't afford them"
                                 for o in part})
            for o in part:
                log(f"  order {o['id']}: {results.get(o['id'])}; the other {rest[o['id']]}: can't afford them")
        if cant and money_swap.dual():
            pass_on(hwnd, cant, log)   # (to the other account, a shop too: it closes for it, money_swap._serve_as_shop)
        elif cant and traders.account() is not None:   # (open again for any account that can afford it, live now or
            traders.release(cant, log)                  #  back later)
        elif cant:
            orders.report(cant, {o["id"]: "not bought: the money account can't afford it" for o in cant})
            for o in cant:
                log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}): can't afford it")
    if LOGGED_OUT[0]:
        return True   # (no trip was made: still out of the game)
    if before_trip is not None and not tripped:
        return True   # (nothing gone for: it stays where it stood, its store still up)
    if not back_to_entrance(hwnd, log):
        return False
    if not stay and home is not None and channel.STATE["channel"] != home:
        log(f"  back to channel {home}")
        if not change_channel_persistently(hwnd, home, log):
            return False
    sr.CHANNEL = channel.STATE["channel"]
    return True


ROOMS_TODO = [None]   # rooms this pass (main) had to do, all its channels together: 0 = no room to do, nothing due;
#                      None: no channel reached (an error, a refusal)
# (No room memory (owner, 2026-12-13, OWNER_DECISIONS 202): a room another PC crawled moments ago is crawled again,
#  unless the skip rule (SKIP) or a setup patrol stop (PATROL) leaves it out.)


def sweep(hwnd, rooms, crawl=None, log=print):
    """Visit the rooms in order: enter, crawl (if given a function), leave. A room that goes wrong is
    skipped: back to the Entrance and on to the next room. Returns the rooms skipped, or None if we
    couldn't get back to the Entrance (then nothing more can be done safely: stop)."""
    sr.release_keys()   # (a key left held in the game, e.g. by a run stopped mid-walk or a release lost to another window)
    if not back_to_entrance(hwnd, log):
        log("  stopping")
        return None
    import channel
    import orders
    import room_crawler
    # The money account (orders.py) serves buy orders the moment they come: between two shops it leaves the room
    # (room_crawler.INTERRUPT), goes and buys, comes back here and does that room again.
    money = crawl is not None and orders.is_money()
    import money_swap
    swap_on = money and money_swap.dual()
    if money:
        orders.start_polling()
        room_crawler.INTERRUPT = orders.pending
    skipped = []
    entry_failures = 0
    back_in = {}   # room -> times gone back in for shops listed as we left (shops_left_behind)
    queue = list(rooms)
    import buyer
    while queue:
        orders.report_closes(log)   # (the room before is behind us: its orders' shops that closed while we were in it)
        room = queue.pop(0)
        if not queue and LAST_ROOM_HOOK[0]:
            LAST_ROOM_HOOK[0]()
        # The VPN exit changed its address under the tunnel: the game server drops us with it. Everything restarted at
        # once (the sandbox too: its zone and region follow the new exit), not after a minute at a room's exit portal
        # (exit_watch.py; owner, 2026-11-29). Before check_connected: a login on the old sandbox won't do. look=False: the
        # watch's last look only, no wait before every room. (login.GameRestarted once back in: the runner's next turn;
        # None: no drift)
        if room_crawler.login.restart_on_drift(log, look=False) is False:
            log("  the restart after the exit change couldn't be done (alerted): stopping this channel")
            return None
        room_crawler.login.check_connected()   # (cut off since the last room: log back in now, not after this one fails)
        stop_now = os.path.join(sr.ROOT, "stop_now.txt")   # (a stop between rooms, keys let go: a runner ended from
        if os.path.exists(stop_now):                       #  outside mid-walk kept Left held, 2026-10-15 08:46)
            os.remove(stop_now)
            sr.release_keys()
            log("stop_now.txt found: stopping between rooms")
            raise SystemExit("stop_now.txt")
        if money and orders.pending():
            if ORDER_ENDS_SWEEP[0]:   # (the buyer's patrol: its runner serves the order the usual way, buyer_patrol.py)
                log(f"  {time.strftime('%H:%M:%S')} a buy order is waiting: the patrol ends here for it"
                    + orders.noticed_note())
                return skipped
            if not serve_orders(hwnd, log):
                log("  couldn't get back to this channel's Entrance after the buy orders; stopping this channel")
                return None
        import client_refresh
        _in_swap = False
        if money:   # (OWNER_DECISIONS 28: no restart while a swap names us)
            try:
                _in_swap = money_swap.my_swap(money_swap._last.get("state") or {}) is not None
            except Exception:   # noqa: BLE001
                _in_swap = False
        if client_refresh.due() and not _in_swap:   # (every 12 h of the game client, owner 2026-10-15)
            client_refresh.refresh(log)   # (login.GameRestarted: the runner's next turn; returns only if it couldn't)
            log("  the 12-hour client restart couldn't be done (alerted): stopping this channel")
            return None
        if swap_on:
            # (the money accounts, money_swap.py: the heartbeat; a swap with us in it, or a new one when the shop policy
            # asks for one; store_policy's timing doesn't apply)
            sw = money_swap.between_rooms(buyer.LAST_MESOS[0] if buyer.mesos_confirmed() else None, log)   # (only a confirmed reading decides shops: swap 36, 2026-10-15)
            if sw is not None:
                log(f"  swap {sw['id']} ({sw['giver']} -> {sw['receiver']}): stopping the scrape for it")
                raise money_swap.SwapTime(sw)
        # TURNED OFF (owner, 2026-10-15 rule cleanup): the single-money-account store triggers (one account alone:
        # mesos at or under buyer.STORE_AT_MESOS, or store_policy's store-vs-buying value). With two accounts the
        # total-mesos policy (money_swap.target_shops) decides; kept here to turn back on:
        # elif money and buyer.mesos_low():
        #     log(f"  mesos {buyer.LAST_MESOS[0]:,} (at or under {buyer.STORE_AT_MESOS:,}): stopping the scrape to open "
        #         f"the store")
        #     raise buyer.StoreTime()
        # if money and not swap_on and buyer.LAST_MESOS[0] is not None and buyer.feed() is not None:
        #     import store_policy
        #     d, rec = store_policy.check_buying(buyer.LAST_MESOS[0], buyer.stock_now(), buyer.feed(), buyer._feed["meta"])
        #     if d == "store":
        #         store_policy.log(rec)
        #         log(f"  store policy: the store would make {rec['v_store_if_opened']:,}/h vs buying {rec['v_buy']:,}/h "
        #             f"with {rec['cash']:,} mesos: stopping the scrape to open the store")
        #         raise buyer.StoreTime()
        if crawl is not None and sr.PAUSES != channel.STATE["pauses"]:
            # Someone had the PC since the channel was last read from the game: read it again before
            # crawling more under its label (this also confirms or flags what was crawled so far).
            log("  the run was paused since the channel was last read; reading it again")
            if channel.current_channel(hwnd, log) is None or channel.MISMATCHES:
                log("  the channel isn't what the data is labelled with (or can't be read); stopping")
                return None
        log(f"Room {room}: {time.strftime('%H:%M:%S')}")
        problem = None
        t_start = time.time()
        global WALK_INTERRUPT
        WALK_INTERRUPT = orders.pending if money else None
        try:
            # (the pre-shop, OWNER_DECISIONS 43, wants a room's free spots: an empty room is looked at as before)
            entered = enter_room(hwnd, room, log,
                                 leave_if_empty=not (swap_on and money_swap.preshop_me()))
        except WalkInterrupted:
            log(f"  {time.strftime('%H:%M:%S')} a buy order is waiting: going for it now (this room after)"
                + orders.noticed_note())
            queue.insert(0, room)
            continue
        finally:
            WALK_INTERRUPT = None
        t_entered = time.time()
        if not entered:
            entry_failures += 1
            problem = f"couldn't get into room {room}"
        elif entered == "empty":
            log(f"  in room {room}: no shops")
            if crawl is not None:
                try:
                    crawl(room, empty=True)   # (saved as a complete crawl that found no shops: the room is fresh)
                except Exception as e:   # noqa: BLE001
                    problem = f"recording empty room {room} failed: {e}"
        elif crawl is not None:
            log(f"  in room {room}")
            # The open minimap panel could hide a shop sign under it: the room isn't crawled then.
            if not PINNED and minimap_state(sr.grab(hwnd)) != "collapsed":
                problem = "the minimap isn't collapsed"
            else:
                # (the pre-shop, OWNER_DECISIONS 43: the room's look checked for a free store spot first)
                room_crawler.SPACE_CHECK = money_swap.space_check if swap_on and money_swap.preshop_me() else None
                try:
                    crawl(room)
                    for _ in range(LATE_PASSES):
                        if not room_crawler.LATE_SHOPS[0] or room_crawler.LAST_INTERRUPTED:
                            break
                        # (the server listed shops only after the room's list was read, its players coming in
                        #  batches: through the room again for them before leaving, the shops just read skipped as
                        #  read before, until a pass ends with none new; owner, 2026-11-23)
                        log(f"  the server listed {room_crawler.LATE_SHOPS[0]} more shops after the room's list was "
                            "read: through the room again for them")
                        crawl(room)
                except (money_swap.ShopTime, money_swap.Stop, room_crawler.login.Disconnected):
                    raise   # (our store opened in this room: the shop from now; the owner's needed; or disconnected)
                except room_crawler.SpaceTried:
                    room_crawler.SPACE_CHECK = None   # (the spots tried, back at the entrance: the room crawled as usual)
                    try:
                        crawl(room)
                    except room_crawler.login.Disconnected:
                        raise   # (the runner's next pass logs back in)
                    except Exception as e:   # noqa: BLE001
                        problem = f"crawling room {room} failed: {e}"
                except Exception as e:   # (a closed game window fails again below and stops the run)
                    problem = f"crawling room {room} failed: {e}"
                finally:
                    room_crawler.SPACE_CHECK = None
        else:
            log(f"  in room {room}")
        if entered:
            entry_failures = 0
        t_crawled = time.time()
        if problem is None and money and room_crawler.LAST_INTERRUPTED:
            # Left for a buy order: done again at the END of this channel's rooms, not right after the trip (owner,
            # 2026-10-12: room 1, begun again after every order, was never finished)
            queue.append(room)
        if problem is None:
            DB_LOCKED[0] = 0
            if (leave_room_rush(hwnd, log) if money and room_crawler.LAST_INTERRUPTED
                    else leave_room(hwnd, log, keep_minimap=entered == "empty" and not PINNED,   # (still open)
                                    # (crawled: Up again after 0.15 s if the game ignored it, not after the 3 s wait)
                                    again_s=0.4 if entered == "empty" else 0.15)):
                log(f"  timing: entering {t_entered - t_start:.1f}s, crawling {t_crawled - t_entered:.1f}s, "
                    f"leaving {time.time() - t_crawled:.1f}s")
                # (shops whose players came while we walked out: back in at once, the ones read skipped; owner,
                #  2026-11-26)
                late = room_crawler.shops_left_behind(room) if crawl is not None else 0
                if late and back_in.get(room, 0) < 2:
                    back_in[room] = back_in.get(room, 0) + 1
                    log(f"  the server listed {late} more shops in room {room} as we left: back in for them")
                    queue.insert(0, room)
                continue
            problem = "couldn't leave the room"
        log(f"  {problem}; skipping room {room}")
        skipped.append(room)
        DB_LOCKED[0] = DB_LOCKED[0] + 1 if "database is locked" in problem else 0
        if DB_LOCKED[0] >= DB_LOCKED_STOP:
            # (its database held by something in this process that never lets go, every room skipped while it looks busy
            #  (:5, 2026-11-28); a new process frees it: its keeper starts one within a minute)
            log(f"STOPPED: {DB_LOCKED[0]} rooms in a row couldn't be saved (database is locked): the runner ends, its "
                "keeper starts it again")
            raise SystemExit(3)
        # (where we are is read from the game again, not taken as remembered: a rush into room 3 misread as missed left it
        #  remembered at the Entrance, and every room failed for 4 hours, 2026-10-18)
        set_location(None)
        if crawl is not None:
            # A message box or a shop window left open blocks walking out: close them first.
            room_crawler.dismiss_popup(hwnd)
            room_crawler.leave_shop(hwnd)
        if not back_to_entrance(hwnd, log):
            log("  couldn't get back to the Entrance; stopping")
            return None
        if entry_failures >= STUCK_CHANNELS:
            # Walking still works but the client ignores every portal: only a full game and launcher restart clears it.
            import login
            log(f"  {entry_failures} rooms in a row couldn't be entered: restarting the game")
            login.restart_or_stop(f"couldn't enter {entry_failures} rooms in a row", log)
            entry_failures = 0
    orders.report_closes(log)   # (the last room's)
    return skipped


def rotated(channels, k):
    """The channel list started k channels in, wrapping: e.g. [13..18, 10..12] rotated by 2 starts at
    15. Each pass of a --repeat run starts one channel later, so a channel that keeps failing (and
    ends a pass early) can't keep the channels after it from ever being crawled."""
    if not channels:
        return channels
    k %= len(channels)
    return channels[k:] + channels[:k]


SERVER_QUIET_S = 60   # the server timed out (or couldn't be reached): for this long a claim is asked once, briefly
# (CLAIM_REASK_S). Without this one channel change waited out every timeout in turn (60 s on mini-4.2; owner, 2026-12-04)
_QUIET = [0.0]   # when the server last timed out or couldn't be reached (0: it answered since)


def _server_failed(e):
    """A request to the server failed: a timeout or no connection marks it quiet (SERVER_QUIET_S); an HTTP error is an
    answer, not a quiet server."""
    import urllib.error
    if isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError):
        _QUIET[0] = time.time()


def server_quiet():
    """Seconds since the server last timed out, while within SERVER_QUIET_S; else None."""
    since = time.time() - _QUIET[0]
    return since if _QUIET[0] and since < SERVER_QUIET_S else None


def _jd(text):
    """An ISO timestamp as epoch seconds (crawls are stored with their UTC offset; one without is this PC's local
    time), or None."""
    from datetime import datetime
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t.timestamp()


CHANNEL_TRIES = 10   # a channel that refuses entry (full or busy) is tried this many times, then the next in the server's
#                      line is asked for (owner, 2026-12-05). While tried it is ours on the server, so another PC asking
#                      gets the next in line; given up, it keeps its place and the next free PC tries it (owner,
#                      2026-11-15: channel 1, full, went 9 h unscraped)
NONE_FREE_WAIT_S = 5   # every channel another PC's: this long before the next ask


def enter_stalest(hwnd, order, failed_in_a_row=0, log=print, first_claim=None, scraped=None):
    """--next oldest, after each channel: change to the channel the server hands us of `order` (the channels we may
    take): the first in its line that no other PC is in (central_server.claim_channel, the channel queue). The game
    must be in the Entrance. first_claim: the claim made in the background during the last room (one that failed is
    asked once more, CLAIM_REASK_S). scraped: the channel just scraped, told to the server until it has answered (it
    goes to the back of the line). The server silent: the line of its last answer walked alone (walk_line), and the
    channel entered claimed in the background (late_claim). Every channel another PC's: None after NONE_FREE_WAIT_S.
    Returns (channel or None, stuck, failed_in_a_row): stuck when STUCK_CHANNELS changes in a row failed other than by
    the server's refusal."""
    import channel
    cands, claim, first = list(order), first_claim, True
    while cands:
        if claim is None:
            claim = claim_channel(cands, scraped=scraped)
        elif claim[0] is None:
            # (the claim made during the last room failed: asked once more now, briefly, before going unclaimed: after a
            #  stall the server answers again within seconds, and a channel taken unclaimed was handed to another PC 8 s
            #  later, 2026-12-02)
            claim = claim_channel(cands, wait=CLAIM_REASK_S, tries=1, scraped=scraped)
        cand, why = claim
        if cand is None and why.startswith("every channel is taken"):
            log(f"  {why}; asking again in {NONE_FREE_WAIT_S} s")
            time.sleep(NONE_FREE_WAIT_S)
            return None, False, failed_in_a_row
        if cand is None:
            cand = walk_line(cands)
            log(f"  (channels NOT claimed on the server: {why}; channel {cand}, the next in its last line; another PC "
                "may take the same one)")
        elif cand not in cands:   # (not one we asked for: asked again)
            claim, first = None, False
            continue
        else:
            scraped = None   # (the server has it)
        log(f"  channel {cand}: up to {CHANNEL_TRIES} tries")
        for attempt in range(CHANNEL_TRIES):
            if (not first or attempt > 0) and not to_entrance(hwnd):
                failed_in_a_row += 1
            elif channel.change_channel(hwnd, cand):
                if claim[0] is None:
                    late_claim(cand, log, scraped)
                return cand, False, 0
            elif channel.MISMATCHES:
                return None, False, failed_in_a_row
            else:   # (a refusal is the server's: full or busy, not a stuck client)
                failed_in_a_row = 0 if channel.LAST_REFUSED else failed_in_a_row + 1
                if channel.LAST_UNANSWERED and failed_in_a_row < STUCK_CHANNELS and _vpn_dead_now(log):
                    return None, True, failed_in_a_row
            if failed_in_a_row >= STUCK_CHANNELS:
                return None, True, failed_in_a_row
        log(f"  couldn't change to channel {cand} ({CHANNEL_TRIES} tries); the next in line")
        cands.remove(cand)
        claim, first = None, False
    return None, False, failed_in_a_row


def _vpn_dead_now(log):
    """After a channel change the game server didn't answer at all: True when this display's VPN exit reaches nothing
    (account_recover_mac.vpn_dead, one look of at most ~10 s; Linux, the game in its sandbox): the client is restarted
    at once, not after STUCK_CHANNELS changes on a dead connection (owner, 2026-12-04). False when it reaches the
    internet, or can't be told (no sandbox, another OS)."""
    try:
        import account_recover_mac
        dead = account_recover_mac.vpn_dead()
    except Exception:   # noqa: BLE001  (not known: the changes go on as before)
        return False
    if dead:
        log("  the VPN exit reaches nothing too: restarting the game now, not after more changes")
    return dead


CLAIM_WAIT_S = 10   # the longest a channel claim's first try waits for the server (claim_channel)
CLAIM_REASK_S = 5   # ... its second try, and the ask at the channel change after the background claim failed (enter_stalest)
LATE_CLAIM_WAIT_S = 30   # a channel entered unclaimed is claimed in the background, waiting this long for the server
LINE = [None]   # the server's last answer: (the channels in its line, the one it handed us last; the PCs scraping)
ORDER_ENDS_SWEEP = [False]   # a buy order waiting ends the sweep (returns) instead of being served from it: the
#                              buyer's patrol (buyer_patrol.py), whose runner serves orders its own way (task_runner)
PATROL = [None]   # ... and, when it made us the setup patrol's scraper for this stop: (the channel, its rooms to visit);
#                   only those rooms are crawled there, and the channel isn't told as scraped (central_server.patrol_pick;
#                   OWNER_DECISIONS 96)
SKIP = [None]     # ... and, for a PC following the skip rule: (the channel, its rooms to leave out of this pass: few
#                   shops and none new; central_server.skip_rooms; OWNER_DECISIONS 97, 98)


def left_out(todo, on):
    """The rooms of `todo` the server left out of this pass of channel `on` (SKIP). When that is every room, all but
    the one the server lists first (the one visited longest ago: central_server.skip_rooms): one room, not a channel
    change for nothing (owner, 2026-12-09)."""
    if SKIP[0] is None or SKIP[0][0] != on:
        return []
    out = [r for r in todo if r in SKIP[0][1]]
    if out and len(out) == len(todo):
        out.remove(next(r for r in SKIP[0][1] if r in out))
    return out


def walk_line(cands):
    """The server silent: the next channel by ourselves, from the line of its last answer: the one that would be first
    on our turn, each other PC having taken one since (the line turned by the number of PCs scraping, or the next
    number up with no factor in common with the line's length: every PC then comes by every channel, so a PC that
    stops leaves none unvisited). Every PC walks the same line, a step apart. No line yet (just started, the server
    silent): `cands` at random. (Simulated, the server away 2 h: repeating one's own last lap, or a fixed share of the
    channels each, left up to 10 channels out the whole time; this way none was.)"""
    line, n = LINE[0] or (random.sample(list(cands), len(cands)), 1)
    step = next(k for k in range(max(n, 1), max(n, 1) + len(line)) if math.gcd(k, len(line)) == 1) % len(line)
    for _ in line:
        line = line[step:] + line[:step]
        if line[-1] in cands:
            LINE[0] = (line, n)
            return line[-1]
    return random.choice(list(cands))


LAST_ROOM_HOOK = [None]   # called as a sweep starts its last room (the next channel's pick, in the background)
LOGGED_OUT = [False]      # the lone buyer waits for buy orders out of the game, on its login page (task_runner,
LOG_IN = [None]           # login.logout): LOG_IN[0](channel) brings it back in, only once an order needs its trip


def _pick_next(channels, skip, scraped):
    """The next channel's claim, for a thread (made as the last room starts: ~0.7 s of server round trip off the
    switch; owner, 2026-11-24): (claimed, why), or None with no channel left to ask for."""
    order = [c for c in channels if c not in skip]
    return claim_channel(order, scraped=scraped) if order else None


_PICKER = concurrent.futures.ThreadPoolExecutor(1)
_LATE = concurrent.futures.ThreadPoolExecutor(1)


def late_claim(ch, log=print, scraped=None):
    """A channel entered unclaimed (the server didn't answer in time) claimed in the background, so the other PCs pass
    it over once the server answers again, and a claim the slow server made for this PC on another channel is moved
    here (one claim per PC). scraped: the channel scraped before it, not told yet. Said in `log` either way: claimed
    after all, or another PC holds it."""
    def run():
        claimed, why = claim_channel([ch], wait=LATE_CLAIM_WAIT_S, tries=1, scraped=scraped, keep_line=False)
        if claimed == ch:
            log(f"  channel {ch}: claimed on the server after all (late)")
        elif claimed is None and why.startswith("every channel is taken"):
            log(f"  channel {ch}: another PC holds it on the server: this pass may overlap theirs")
    try:
        return _LATE.submit(run)
    except RuntimeError:   # (the interpreter shutting down)
        return None


def claim_channel(order, wait=None, tries=2, scraped=None, keep_line=True):
    """(channel, None) claimed on the server for this PC from `order` (the channels it may take: the first in the
    server's line no other PC is in), or (None, why not). scraped: the channel just scraped (to the back of the line).
    The server's line is kept for walk_line (not a late claim's, of one channel). The first try waits `wait` seconds
    (CLAIM_WAIT_S), the second CLAIM_REASK_S at most. Within SERVER_QUIET_S of a timeout, and no `wait` given: one try
    of CLAIM_REASK_S (a given wait, e.g. late_claim's in the background, is kept)."""
    import sync_client
    if wait is None and server_quiet() is not None:
        wait, tries = CLAIM_REASK_S, 1
    wait = CLAIM_WAIT_S if wait is None else wait
    try:
        if not sync_client.configured():
            return None, "this PC doesn't upload"
        cfg = sync_client.load_config()
        # (a server slow to answer isn't waited for long (CLAIM_WAIT_S): an overlap with another PC costs less than
        #  standing still (90 s once; owner, 2026-10-15))
        body = {"machine": cfg.get("machine"), "candidates": list(order), "scraped": scraped,
                # (the setup patrol's scraper: only a PC told to, config.local.json "setup_patrol": true, read at
                #  every claim: on and off without a restart; OWNER_DECISIONS 96)
                "patrol": keep_line and bool(cfg.get("setup_patrol")),
                # (the skip rule: every Wayland scraper (on Linux the runner runs only on the sandbox Wayland:
                #  task_runner) unless its config.local.json says "skip_rooms": false; elsewhere only with "skip_rooms":
                #  true; read at every claim; OWNER_DECISIONS 98)
                "skip": keep_line and bool(cfg.get("skip_rooms", sys.platform.startswith("linux")))}
        if keep_line:
            PATROL[0] = SKIP[0] = None
        try:
            r = sync_client.post(cfg, "/api/channels/claim", body, timeout=wait)
        except Exception as e:   # (a slow server may have made the claim all the same: asked again, briefly, it
            _server_failed(e)    #  answers with it)
            if tries < 2:
                raise
            r = sync_client.post(cfg, "/api/channels/claim", body, timeout=min(wait, CLAIM_REASK_S))
    except SystemExit as e:
        return None, f"config.local.json: {e}"
    except Exception as e:   # (an older server without the endpoint, or no network)
        _server_failed(e)
        return None, f"{type(e).__name__}: {e}"
    _QUIET[0] = 0.0
    if keep_line and r.get("line"):
        LINE[0] = ([int(c) for c in r["line"]], int(r.get("n") or 1))
    if r.get("channel") is None:
        return None, f"every channel is taken by another PC ({r.get('taken')})"
    if keep_line and r.get("rooms"):
        PATROL[0] = (int(r["channel"]), [int(x) for x in r["rooms"]])
    if keep_line and r.get("skip_rooms"):
        SKIP[0] = (int(r["channel"]), [int(x) for x in r["skip_rooms"]])
    return int(r["channel"]), None


def main(argv=None):
    """A pass (see _main). A message box stuck open in the game (room_crawler.BoxLeftOpen: Esc doesn't close it and
    its OK mustn't be clicked) ends the pass with a clear message instead of a traceback: nothing can be done with
    it open."""
    import room_crawler
    ROOMS_TODO[0] = None
    try:
        return _main(argv)
    except room_crawler.BoxLeftOpen as e:
        print(f"!!! {e}: a message box is stuck open in the game; close it by hand. Stopping this pass.", flush=True)
        print("Run summary: stopped: a message box is stuck open in the game (close it by hand)")


HOP_STUCK_WAIT_S = 15   # --rooms none: after STUCK_CHANNELS changes in a row that failed other than by a refusal
HOP_PAUSE_S = 4    # --rooms none: seconds in each channel before the next change (a change every ~10 s with its ~6 s; owner, 2026-11-12)


def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", help='channel(s) to sweep, e.g. "3" or "1,3-5" (changes channel first); '
                                      "default: whichever channel the game is on (read from the game)")
    ap.add_argument("--rooms", default=ROUTE, help='e.g. "1,7-11,6-2" (the default route) or "4,5,7"; "none": change channel only')
    ap.add_argument("--no-crawl", action="store_true", help="only move between rooms (testing the mover)")
    ap.add_argument("--next", choices=("list", "oldest"), default="list",
                    help="list: the --channel channels in order (and --rotate); oldest: after each channel, the "
                         "--channel channel the server hands out: the one taken longest ago that no other PC is in "
                         "(as many channels a pass)")
    ap.add_argument("--rotate", type=int, default=0,
                    help="start this many channels into the --channel list (wrapping); task_runner's passes "
                         "each start one channel later")
    args = ap.parse_args(argv)
    rooms = []
    for part in ([] if args.rooms == "none" else args.rooms.split(",")):
        a, _, b = part.partition("-")
        a, b = int(a), int(b or a)
        rooms += list(range(a, b + 1)) if a <= b else list(range(a, b - 1, -1))
    rooms = list(dict.fromkeys(rooms)) if args.rooms == ROUTE else rooms
    import channel
    # (a mismatch stops the pass it happened in, not, with --repeat, every pass after it too (2026-11-17). The read that
    #  didn't match already marked its crawls wrong and is the channel we're on now, channel._record_read.)
    channel.MISMATCHES.clear()
    earlier = channel.confirm_from_earlier_reads()   # crawls of a run stopped before its last channel read
    if earlier:
        print(f"{earlier} crawls of a stopped run: channel confirmed by the read before them")
    import login
    hwnd = login._game_window()   # (None: no game open: login.ensure_in_game starts it, and waits out a maintenance)
    if hwnd is not None:
        sr.bring_to_front(hwnd)
        time.sleep(0.5)
    # Disconnected (the game is on its login screens): log back in (saved ID; the owner's steps).
    try:
        in_game = login.ensure_in_game(hwnd)
    except login.GameRestarted:   # (the game was started on the way: its new window)
        in_game, hwnd = True, sr.find_game_window()
        sr.bring_to_front(hwnd)
    if not in_game:
        print("Not in the game (and couldn't log back in); stopping this pass")
        print("Run summary: stopped: not in the game")
        return
    hwnd = login._game_window() or hwnd
    channels = []
    for part in (args.channel or "").split(","):
        if part:
            a, _, b = part.partition("-")
            a, b = int(a), int(b or a)
            channels += list(range(a, b + 1)) if a <= b else list(range(a, b - 1, -1))
    channels = rotated(channels, args.rotate)
    crawl = None
    if not args.no_crawl:
        db = sr.open_db()
        crawl = lambda room, **kw: room_crawler.crawl_room(hwnd, db, room, **kw)   # (the room was confirmed on entering)
    problems = []   # what was skipped, for the summary at the end
    run_start = time.strftime("%Y-%m-%dT%H:%M:%S")
    # Whatever was left open (a run stopped mid-shop, a message box) would block walking: close it.
    import room_crawler
    room_crawler.close_character_info(hwnd)
    room_crawler.dismiss_popup(hwnd)
    room_crawler.leave_shop(hwnd)
    queue = list(channels or [None])
    retried = set()   # channels refused once this pass and put back at the end of the queue
    oldest = args.next == "oldest" and bool(channels)
    refused = set()   # (oldest: channels with no room that could be entered, out for the rest of the pass)
    if oldest and args.no_crawl:
        raise SystemExit("--next oldest tells the server each channel it scraped: not with --no-crawl")
    failed_in_a_row = 0   # changes in a row that failed other than by a refusal: STUCK_CHANNELS -> the client restarted
    if oldest:
        queue = ["pick"] * len(channels)   # each: the channel the server hands out at that moment (enter_stalest)
    scraped = None   # (oldest: the channel just scraped, told to the server with the next ask)
    n = 0
    nxt = [None]   # the next channel's pick being made in the background (LAST_ROOM_HOOK)
    while queue:
        ch = queue.pop(0)
        import orders
        if crawl is not None and orders.is_money() and orders.pending():
            # (a buy order between two channels: served now, not after the next channel's pick, change and first
            #  room's entry, ~6 s and minutes when channels are full; no trip back: the pass changes channel anyway)
            serve_orders(hwnd, stay=True)
        if oldest and ch == "pick":
            # (the server's channel every time, even one this PC swept earlier in the pass: owner, 2026-10-17)
            order = [c for c in channels if c not in refused]
            first_claim = None
            if nxt[0] is not None:   # (claimed while the last channel's last room was crawled: _pick_next)
                try:
                    first_claim = nxt[0].result()
                    if first_claim and first_claim[0] is not None and first_claim[0] not in order:
                        first_claim = None
                except Exception as e:   # noqa: BLE001  (asked again here, as before)
                    print(f"  the next channel's claim in the background failed ({type(e).__name__}: {e})")
                nxt[0] = None
            if not order:
                continue   # (every channel had no room to enter this pass)
            n += 1
            print(f"=== {n}/{len(channels)}: the next channel in line that lets us in, {time.strftime('%Y-%m-%d %H:%M:%S')}",
                  flush=True)
            if not to_entrance(hwnd):
                print("Couldn't get to the Entrance; stopping")
                problems.append("stopped (couldn't get to the Entrance)")
                # (stuck: the client restarted, owner 2026-10-14; GameRestarted ends the pass)
                login.restart_or_stop("couldn't get to the Entrance", print)
                break
            ch, stuck, failed_in_a_row = enter_stalest(hwnd, order, failed_in_a_row, first_claim=first_claim,
                                                       scraped=scraped)
            if ch is not None:
                scraped = None   # (no channel entered: told again with the next ask, the server may not have it)
            if channel.MISMATCHES:
                print("A channel read didn't match what the data was labelled with; stopping")
                problems.append("channel mismatch: see the channel_log table")
                break
            if stuck:
                why = (f"couldn't change channel {failed_in_a_row} times in a row" if failed_in_a_row >= STUCK_CHANNELS
                       else "the game server didn't answer a channel change and the VPN exit reaches nothing")
                print(f"{why[0].upper()}{why[1:]}{' (not refusals)' if failed_in_a_row >= STUCK_CHANNELS else ''}: "
                      "restarting the game")
                login.restart_or_stop(why, print)
                failed_in_a_row = 0
                continue
            if ch is None:
                print("No channel let us in this time; asking again")
                problems.append("a round with no channel to change to")
                continue
            failed_in_a_row = 0
            print(f"Channel {ch}: changed", flush=True)
        if not oldest:
            n += 1
        # Channels are only changed in the Entrance (change_channel refuses anywhere else).
        if ch is not None and not oldest:
            print(f"=== {n}/{len(channels) + len(retried)}: channel {ch}{' (again)' if ch in retried else ''}, "
                  f"{time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
            if not to_entrance(hwnd):
                print("Couldn't get to the Entrance; stopping")
                problems.append(f"channel {ch}: stopped (couldn't get to the Entrance)")
                login.restart_or_stop("couldn't get to the Entrance", print)   # (stuck, as above)
                break
            changed = channel.change_channel(hwnd, ch)
            if not changed and not channel.MISMATCHES:   # (the second try at once; owner, 2026-11-12: no delay)
                changed = to_entrance(hwnd) and channel.change_channel(hwnd, ch)
            if channel.MISMATCHES:
                print("A channel read didn't match what the data was labelled with; stopping")
                problems.append("channel mismatch: see the channel_log table")
                break
            failed_in_a_row = 0 if changed or channel.LAST_REFUSED else failed_in_a_row + 1   # (a refusal is the server's)
            if failed_in_a_row >= STUCK_CHANNELS and not rooms:
                # (--rooms none: a pause, not a game restart, which monitor-filter's tests would blame on a block)
                print(f"Couldn't change channel {failed_in_a_row} times in a row: waiting {HOP_STUCK_WAIT_S} s", flush=True)
                time.sleep(HOP_STUCK_WAIT_S)
                failed_in_a_row = 0
            if failed_in_a_row >= STUCK_CHANNELS:
                print(f"Couldn't change channel {failed_in_a_row} times in a row: restarting the game")
                login.restart_or_stop(f"couldn't change channel {failed_in_a_row} times in a row", print)
                failed_in_a_row = 0
            if not changed and ch not in retried and rooms:   # (--rooms none: not retried, the next pass tries it again)
                # Refused twice ("cannot move to the requested channel at this time": full or busy): tried once
                # more at the end of this pass, after the other channels (owner, 2026-10-11: every channel in
                # every pass, none missing).
                retried.add(ch)
                queue.append(ch)
                print(f"Couldn't change to channel {ch} (twice); trying it again at the end of this pass")
                continue
            if not changed:
                # Refused again at the end of the pass: skipped this pass; with --repeat the next pass tries it again.
                print(f"Couldn't change to channel {ch} (twice); skipping it")
                problems.append(f"channel {ch}: skipped (couldn't change to it)")
                continue
        elif ch is None and channel.current_channel(hwnd) is None:
            print("Couldn't read the channel from the game; stopping")
            problems.append("stopped: couldn't read the channel")
            login.restart_or_stop("couldn't read the channel from the game", print)   # (stuck, as above)
            break
        # Every crawl is labelled with the channel the game was read on or changed to (channel.STATE),
        # and confirmed by the next read of the channel (the next change, or the end of the run).
        on = channel.STATE["channel"]
        sr.CHANNEL = on
        if PINNED:   # (on every channel: a fresh game puts the minimap top left; owner: always bottom right)
            keep_minimap_bottom_right(hwnd)
        if not rooms:   # --rooms none: channel changes only (monitor-filter's block tests; owner, 2026-11-12), a short
            # stay in each for the blocks of steady play
            print(f"Channel {on}: channel change only (--rooms none); next in {HOP_PAUSE_S} s", flush=True)
            time.sleep(HOP_PAUSE_S)
            continue
        todo = rooms
        patrol = oldest and crawl is not None and PATROL[0] is not None and PATROL[0][0] == on
        if patrol:
            # (the setup patrol's stop: only the rooms with a shop that was being set up, whenever they were last
            #  crawled; the rest of the channel is the stalest-channel scrapers')
            todo = [r for r in rooms if r in PATROL[0][1]]
            print(f"  the setup patrol: rooms {todo} only (shops that were being set up)")
        elif crawl is not None:
            out = left_out(todo, on) if oldest else []
            if out:
                todo = [r for r in todo if r not in out]
                print(f"  rooms {out} left out of this pass (few shops, none new: the skip rule)")
        if args.rooms == ROUTE:   # (each floor's direction by the least walk: route_order; a --rooms list as given)
            todo = route_order(todo)
        ROOMS_TODO[0] = (ROOMS_TODO[0] or 0) + len(todo)
        print(f"Channel {on}: rooms {todo}" + (" (moving only)" if args.no_crawl else ""))
        if oldest:   # (a patrol stop isn't the channel scraped: it keeps its place in the server's line)
            LAST_ROOM_HOOK[0] = lambda done=scraped if patrol else on: nxt.__setitem__(
                0, _PICKER.submit(_pick_next, channels, set(refused), done))
        skipped = sweep(hwnd, todo, crawl)
        LAST_ROOM_HOOK[0] = None
        if oldest and skipped is not None and not patrol:
            scraped = on   # (a sweep stopped part-way isn't told: the channel keeps its place in the server's line)
        if oldest and skipped is not None and todo and set(todo) <= set(skipped) and not patrol:
            # (no room of it could be entered: out for the rest of the pass. Before the channel queue its rooms stayed
            #  the stalest and it was picked again and again: channel 7, ~190 times in 4 hours, 2026-10-18)
            print(f"Channel {on}: no room could be entered; not picked again this pass")
            refused.add(on)
        if skipped is None:
            print(f"Channel {on}: sweep stopped")
            if channel.MISMATCHES:
                problems.append(f"channel {on}: stopped (a channel read didn't match the data's label)")
                break
            # One stuck channel mustn't end the run (the channels after it would go uncrawled): if we can get back to
            # the Entrance after all, on with the next channel.
            time.sleep(5)
            if not back_to_entrance(hwnd):
                problems.append(f"channel {on}: stopped (couldn't get back to the Entrance)")
                break
            print(f"Channel {on}: back in the Entrance after all; going on with the next channel")
            problems.append(f"channel {on}: sweep stopped part-way (got back to the Entrance after)")
            continue
        print(f"Channel {on}: sweep finished" + (f"; skipped rooms {skipped}" if skipped else ""), flush=True)
        if skipped:
            problems.append(f"channel {on}: skipped rooms {skipped}")
    # One last read of the channel confirms the last channel's crawls.
    if not channel.MISMATCHES and channel.current_channel(hwnd) is None:
        problems.append("couldn't read the channel at the end: the last channel's crawls aren't confirmed")
    print("Run summary: " + ("; ".join(problems) if problems else "every channel and room done"))
    if not args.no_crawl:
        counts = dict(db.execute("SELECT COALESCE(channel_confirmed, -1), COUNT(*) FROM crawls WHERE started_at >= ? "
                                 "GROUP BY 1", (run_start,)).fetchall())
        print(f"Channel labels: {counts.get(1, 0)} crawls confirmed by the game's window, {counts.get(0, 0)} wrong, "
              f"{counts.get(-1, 0)} unconfirmed")

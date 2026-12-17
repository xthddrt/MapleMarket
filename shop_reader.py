"""Read an open MapleStory player shop and log every item to SQLite.

Usage:
    python shop_reader.py                  # press F8 in-game with a shop open; Ctrl+C to quit
    python shop_reader.py --image FILE     # parse a saved screenshot (no clicking, no DB write)
"""
import argparse
import bisect
import concurrent.futures
import copy
import difflib
from collections import Counter
import hashlib
import json
import math
import os
import pickle
import random
import re
import sys
import sqlite3
import time
import unicodedata
from datetime import datetime

import cv2
import threading
import numpy as np
from rapidocr_onnxruntime import RapidOCR
import nx_trade

import font_reader
import game_io as gio   # the window, screenshots, mouse and keys (Windows: game_io/win.py; macOS: game_io/mac.py; Linux: game_io/linux.py)
import sales
import schema

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "market.db")
CAPTURE_DIR = os.path.join(ROOT, "captures")
TEMPLATE = cv2.imread(os.path.join(ROOT, "templates", "shop_buttons.png"))
WINDOW_TITLE = "MapleStory"
ANCHOR_MIN_SCORE = 0.8

# All offsets are relative to the top-left of the SELLER INFO / BUY ITEM / LEAVE STORE
# button block (the template), measured at 1366x768.
TITLE_BOX = (-123, -57, 160, -40)   # x0, y0, x1, y1 (starts just right of the title bar's grip)
SELLER_BOX = (-126, 72, -40, 88)
SELLER_PAD_TOP = 4   # rows to add above the name box's text to match a list row's layout
ROW_TOP, ROW_H, ROW_TEXT_H, VISIBLE_ROWS = 92, 40, 38, 6
MAX_PAGES = 10   # safety cap only (60 items): paging stops when the scrollbar reaches the bottom
ROW_X0, TEXT_X0, ROW_X1 = -140, -97, 64   # icon left edge, text left edge, right edge
TEXT_END = -2   # text lines stop this many columns before a row's right edge: the list's scrollbar
                # edge shows in the last column beside some rows, and read as a shape it broke exact
                # reading of long names and prices (text ends ~10 columns earlier)
SCROLL_DOWN = (77, 323)
TOOLTIP_LINE_H = 14   # tooltip title line: tallest letter top to lowest descender
TOOLTIP_MAX_STROKE = 20   # letters' white cores run at most 10 px across; longer runs are background
                          # (pale window behind or above the box: 30-130 px in 22 of 163 tooltips, 2026-10-09)
TOOLTIP_MAX_GAP = 8   # rows of a tooltip that may look un-blue in a row (a line of text, a separator, the picture's edge)
TOOLTIP_SPLIT_GAP = 20   # pieces of one tooltip (same left edge and width) at most this far apart are joined
TOOLTIP_MIN_WAIT = (0.06, 0.1)   # human pause after pointing at an item before looking for its tooltip (s)
TOOLTIP_TIMEOUT = 2.5   # give up on a tooltip after this long (s)
MAX_REHOVERS = 2   # a tooltip that came out incomplete is hovered again at most this often
CURSOR_SIZE = (5, 28, 6, 32)   # the game's hand cursor around its point: left, right, up, down (px)
PARK_RADIUS = (40, 140)   # how far from the item list's scrollbar the cursor parks (pixels)
SCROLL_TRACK = (107, 318)   # scrollbar track, top to bottom, relative to the anchor
# Equipment tooltip stat names (OCR'd names are snapped to these; unknown ones are flagged).
KNOWN_STATS = ["Type", "Attack Speed", "Weapon Attack", "Magic Attack", "Weapon Def.", "Magic Def.",
               "STR", "DEX", "INT", "LUK", "MaxHP", "MaxMP", "Accuracy", "Avoidability", "Evasion",
               "Speed", "Jump", "Critical Damage", "Critical Rate", "Knockback Chance",
               "Remaining Enhancements"]
TEXT_STATS = {   # stats whose value is a word, with the values they can have
    "Type": ["Hat", "Top", "Bottom", "Overall", "Outfit", "Shoes", "Gloves", "Cape", "Shield", "Earrings",
             "Pendant", "Belt", "Ring", "Face Accessory", "Eye Accessory", "Medal", "Shoulder",
             "One-handed Sword", "Two-handed Sword", "One-handed Axe", "Two-handed Axe",
             "One-handed Blunt Weapon", "Two-handed Blunt Weapon", "Spear", "Polearm", "Bow",
             "Crossbow", "Claw", "Dagger", "Wand", "Staff", "Knuckle", "Gun", "Pet Equipment"],
    "Attack Speed": ["Faster", "Fast", "Average", "Normal", "Slow", "Slower", "Very Fast", "Very Slow"],
}
DOUBLE_CLICK_S = gio.double_click_seconds()   # the system's (Windows') double-click window   # a spot on the shop window's chat log, away from the item list and buttons
ICON_INSIDE = (4, 34, 6, 36)   # y0, y1, x0, x1 inside the icon box, within a row image
OCR_SCALE = 3
SOLD_TEXT_GRAY = (180, 194)   # a sold-out row's letters are this grey (187); a normal row's are black:
BLACK_TEXT_MAX = 10           # at most this
MINIMAP_BOX = (0, 0, 300, 110)   # client coords; holds the map name, e.g. "Hidden Street : Free Market <11>"
CHANNEL = 1   # set from the game's Change Channel window (channel.py) by room_crawler / room_mover
QTY_X, QTY_Y = 5, 26   # top-left of the quantity digits drawn on the item icon, within a row image
DIGIT_MIN_MATCH = 0.9
DIGIT_DOUBT = 0.5   # where the digits stop, the best digit scores below this: in 8,577 rows of 2026-10-09
                    # always <= 0.49 (a correct digit: >= 0.9). Between the two, a digit may have been
                    # missed ("100" read as "10"): the quantity is doubtful.


def load_digits():
    """The game's item-count digits 0-9 (UI.wz/Basic.img/ItemNo), as grayscale + opaque-pixel mask."""
    digits = {}
    for d in range(10):
        im = cv2.imread(os.path.join(ROOT, "templates", "digits", f"{d}.png"), cv2.IMREAD_UNCHANGED)
        digits[str(d)] = (cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2GRAY).astype(float), im[:, :, 3] >= 128)
    return digits


DIGITS = load_digits()
FONT = font_reader.load_font()
# Whose screenshots are read: "mac" (the Mac's own, or a Linux PC's: Wine draws the game there too; game_io.LOOK) or
# "win" (desk1's, desk2's). Each PC reads its own; the website PC (the Mac) checking the desks' uploaded screenshots
# (deploy/verify_central.py) sets MM_READ_AS=win for them.
READ_AS = os.environ.get("MM_READ_AS") or gio.LOOK
if READ_AS == "mac":
    # On the Mac the game draws a few shapes differently: "d" with a rounder bottom, and some letter pairs touch
    # ("st", "sy", "mw"); 29% of name lines didn't read exactly (2026-10-11). Learned from the Mac's own shop
    # lists by tools/learn_mac_font.py, plus 8 touching pairs in shop titles labelled by eye ("s/", "my", "sw", "/W",
    # "//", "s-", "sf", "s/W": Mac titles read exactly 96.3% -> 98.6%) and 6 in seller names ("sty", "mt", "KW", "fx",
    # "wx", "ZZ"); only shapes the Windows font doesn't have.
    FONT.update({k: t for k, t in font_reader.load_font(os.path.join(ROOT, "templates", "shop_font_mac.json")).items()
                 if k not in FONT})
    # It also leaves 3 blank columns after a capital M inside a word ("M ithril Pole Arm", "M achete", "M okbi
    # Throwing Stars" in ch12 rooms 1-2); spaces there are 4-5 wide after every letter.
    FONT[font_reader.SPACE_AFTER_KEY] = {**FONT.get(font_reader.SPACE_AFTER_KEY, {}), "M": 4}
LEARN_TOOLTIPS = False   # set by room_crawler --learn-tooltips: hover every item (saves whole tooltips)
# Screenshots of what was read (room shots, a screen-read shop's rows/title/seller crops, hovered tooltips) are no longer
# written (owner, 2026-11-24: "don't have it screenshot anything that isn't going to be saved in server"; the server keeps
# none, packet data checks the rows). Failure shots (captures/<day>/failed/) still are: the server keeps them a week.
SAVE_SHOP_IMAGES = False
# Equipment isn't hovered (owner, 2026-10-11: equipment isn't traded, only stat scrolls and NX items; scrape faster):
# it's saved without its stats (not read: stats and stats_checked NULL), and a cut-off name that several equipment
# names fit stays cut off, unverified. True: hovered for its stats as before.
HOVER_EQUIPMENT = False
# ... except a sold one: hovered for its stats, which are what its price paid for (owner, 2026-11-12: "if it is a item that
# is sold and it is an equipment which can have altered stats, please hover it. and stop hovering all work gloves. just
# hover work gloves that have been sold"; until then Work Gloves 1082000 were hovered on every scan, 2026-10-17)
HOVER_SOLD_EQUIPMENT = True
HOVER_SOLD_MIN_PRICE = 100_000   # sold equipment hovered only at this price or more (owner, 2026-11-12)
ITEM_KINDS = {}   # item name -> 1 if its tooltip has stats, 0 if not (loaded by open_db)
REUSE_PREVIOUS = True   # reuse full names of unchanged listings from the seller's last scan
CURRENT_SIGN = None   # the sign point of the shop being read (set by room_crawler; for buy orders)
CURRENT_TITLE = None  # its title as read (set by scan_live; for buy orders)
CURRENT_SELLER_ID = None   # its owner's account number, from the shop's header packet (packet_shop; None when the screen
#                            read it): sent with buy orders, the money account finds the shop by it in the room's list
BUY_HOOK = None   # buyer.on_page, set by room_crawler: the buy check at the end of each page
GAME_ITEMS, GAME_SORTED = {}, []   # game item names (build_game_items.py), loaded at the end of this file


class CachedOCR:
    """An OCR engine that, once use_ocr_cache() has been called (tests and audits do), remembers
    each result on disk by the exact image it was given. Re-checking saved screenshots then only
    runs OCR on images it hasn't seen; the live crawler doesn't use the cache."""
    db = None

    def __init__(self, name, engine):
        self.name, self.engine = name, engine

    def __call__(self, img, *args, **kwargs):
        if CachedOCR.db is None:
            return self.engine(img, *args, **kwargs)
        img = np.ascontiguousarray(img)
        key = self.name + ":" + hashlib.sha1(str(img.shape).encode() + img.tobytes()).hexdigest()
        row = CachedOCR.db.execute("SELECT result FROM ocr WHERE key = ?", (key,)).fetchone()
        if row:
            return pickle.loads(row[0])
        result = self.engine(img, *args, **kwargs)
        CachedOCR.db.execute("INSERT OR REPLACE INTO ocr (key, result) VALUES (?, ?)", (key, pickle.dumps(result)))
        CachedOCR.db.commit()
        return result

    def __getattr__(self, attr):   # e.g. ocr.text_rec
        return getattr(self.engine, attr)


def use_ocr_cache(path=os.path.join(ROOT, "ocr_cache.db")):
    CachedOCR.db = sqlite3.connect(path)
    CachedOCR.db.execute("CREATE TABLE IF NOT EXISTS ocr (key TEXT PRIMARY KEY, result BLOB)")


# CPU threads per OCR engine. Left at the default (one per core), each of the engines running at once
# spins up a thread on every core and they wait on each other: on a 20-core Core Ultra 7 265 (8 fast,
# 12 efficiency cores) a tooltip took 2.6 s, against 0.56 s at 4 threads (2026-10-09, 40 tooltips,
# two at a time like STATS_POOL), and the game lagged meanwhile.
# Per machine (tools/ocr_bench.py measures it): 4 threads x 2 readers suited desk2's 20-core Core Ultra 7; on an
# 8-core Apple M2 (4 fast + 4 efficiency cores) 2 threads x 2 readers read a tooltip in 119 ms against 172 ms at
# 4 x 2, and more threads were slower still (2026-10-11). Override with "ocr_threads" / "stats_workers" in
# config.local.json.
def _local_setting(key, default):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.local.json"), encoding="utf-8") as f:
            return json.load(f).get(key, default)
    except (OSError, ValueError):
        return default


OCR_THREADS = {"intra_op_num_threads": int(_local_setting("ocr_threads", 2 if sys.platform == "darwin" else 4)),
               "inter_op_num_threads": 1}
# One set of OCR models for every reader (owner, 2026-12-11: "what is using all that memory [in the runner]. and what
# is actually needed vs we can cut or tighten" / "Yes, build them"): the readers differed only in their detector's size
# settings, yet each loaded its own copy of the same models (~35 MB a reader, 2 in every runner and 2 more for the
# tooltip workers when stats are read from the screen). A reader is now _ENGINE's models with its own detector settings
# and per-read state (TextDetector keeps its preprocessing on itself for each read); onnxruntime runs one session from
# several threads at once. The angle classifier (use_cls=False: shop text is never rotated) is never called: dropped.
_ENGINE = RapidOCR(use_cls=False, **OCR_THREADS)
_ENGINE.text_cls = None


def same_models(limit_type=None, limit_side_len=None):
    """A reader sharing _ENGINE's loaded models, its detector sized by limit_type / limit_side_len (RapidOCR's
    det_limit_type / det_limit_side_len; None: _ENGINE's)."""
    e = copy.copy(_ENGINE)
    e.text_det = copy.copy(_ENGINE.text_det)
    e.text_det.postprocess_op = copy.copy(_ENGINE.text_det.postprocess_op)   # (a read's box_thresh / unclip_ratio set it)
    if limit_type is not None:
        e.text_det.limit_type = limit_type
    if limit_side_len is not None:
        e.text_det.limit_side_len = limit_side_len
    return e


ocr = CachedOCR("ocr", same_models())
# For one small strip of text: by default OCR enlarges every image to at least 736px before
# looking for text, which costs ~0.7s even for a tiny crop. This instance doesn't (~80ms).
ocr_small = CachedOCR("ocr_small", same_models("max", 2000))
# Tooltip stats are read on background threads while the cursor moves on to the next item, each
# thread with its own reader (same settings and cache name as ocr_small, so results are identical).
# Two at once: with one, the tooltips hovered on a page queued up, and the end of the page waited.
STATS_WORKERS = int(_local_setting("stats_workers", 2))


class PerThreadOCR:
    """A separate OCR reader for each thread that uses it (a reader's per-read state isn't shared between threads; its
    models are: same_models)."""
    def __init__(self):
        self.local = threading.local()

    def engine(self):
        if getattr(self.local, "ocr", None) is None:
            self.local.ocr = CachedOCR("ocr_small", same_models("max", 2000))
        return self.local.ocr

    def __call__(self, *args, **kwargs):
        return self.engine()(*args, **kwargs)

    def __getattr__(self, attr):
        return getattr(self.engine(), attr)


stats_ocr = PerThreadOCR()
STATS_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=STATS_WORKERS)


# ---------- screen + input ----------

GAME_HWND = None   # the game window, once found
MOUSE_MARGIN = 3   # the cursor never goes closer than this to the game window's edges
RESUME_IDLE_S = 10   # paused (another window in front): resume after this long without keyboard/mouse use
PAUSE_LIMIT_S = 30 * 60
FORCE_FRONT = [0]   # > 0 (a swap or trade is on: money_swap.give/receive): the game brought to the front at once
                    # when another window is in front, no idle wait (owner, 2026-10-16: "for a swap you should be able to
                    # bring the maplestory client to the front even if im in claude")
PAUSES = 0   # how many times a run has paused (someone used the PC): what we knew about the game may be stale


def find_game_window():
    global GAME_HWND
    hwnd = gio.find_window(WINDOW_TITLE)
    if not hwnd:
        raise RuntimeError(f"No window titled '{WINDOW_TITLE}' found")
    GAME_HWND = hwnd
    return hwnd


def _seconds_since_input():
    """How long since the last keyboard or mouse input on this PC (anyone's). On a display of the game's own
    (MM_NESTED) the owner's input never reaches it: whatever came in front there (the sign-in's Chrome, 18:26) is put
    behind the game at once, not after a pause waiting for an idle owner."""
    if getattr(getattr(gio, "linux", None), "NESTED", False):
        return float("inf")
    return gio.seconds_since_input()


def _game_is_in_front(hwnd):
    global GAME_HWND
    # (While loading a map the game can briefly show another window of its own: GAME_HWND follows it.)
    front, GAME_HWND = gio.game_is_in_front(hwnd, GAME_HWND, WINDOW_TITLE)
    return front


def require_game_in_front():
    """Keys, clicks and screenshots only make sense with the game in front. If another window came
    to the front (someone is using the PC), pause: send nothing and read nothing, and once the
    keyboard and mouse have been idle for RESUME_IDLE_S, bring the game back and carry on. Give up
    (stop the run) after PAUSE_LIMIT_S."""
    hwnd = GAME_HWND or find_game_window()
    if _game_is_in_front(hwnd):
        return
    for _ in range(10):   # a moment's flicker (e.g. a map loading) isn't a pause
        time.sleep(0.1)
        if _game_is_in_front(GAME_HWND):
            return
    if FORCE_FRONT[0]:   # (a swap or trade: no waiting for the PC to be idle)
        for _ in range(5):
            try:
                bring_to_front(GAME_HWND)
            except RuntimeError:
                pass
            time.sleep(0.3)
            if _game_is_in_front(GAME_HWND):
                print(f"  the game brought to the front (a swap or trade is on; {gio.foreground_title()!r} was)",
                      flush=True)
                release_keys()
                time.sleep(0.3)
                return
    global PAUSES
    PAUSES += 1
    print(f"  paused: {gio.foreground_title()!r} is in front; resuming after "
          f"{RESUME_IDLE_S}s without keyboard or mouse use", flush=True)
    start = time.time()
    while time.time() - start < PAUSE_LIMIT_S:
        if _game_is_in_front(GAME_HWND):
            break
        if _window_gone(GAME_HWND):
            # (no game window to wait for: closed, or replaced by the game's maintenance popup, 2026-10-15 09:00:
            # the pass ends now and the next one's login, login.ensure_in_game, takes it from there; was: paused 30 min)
            raise RuntimeError("the game window is gone (closed, or the game's maintenance popup)")
        if _seconds_since_input() >= RESUME_IDLE_S:
            try:
                bring_to_front(GAME_HWND)
            except RuntimeError:
                pass
            if _game_is_in_front(GAME_HWND):
                break
        time.sleep(1.0)
    else:
        raise RuntimeError(f"The game stayed in the background for {PAUSE_LIMIT_S // 60} minutes; stopped")
    print(f"  resumed after {time.time() - start:.0f}s", flush=True)
    release_keys()   # (a key held when the pause came: its release may have gone to the other window)
    time.sleep(0.5)


def _window_gone(hwnd):
    try:
        client_rect(hwnd)
        return False
    except Exception:   # noqa: BLE001  (its rectangle can't be read: no such window)
        return True


def client_rect(hwnd):
    """(left, top, width, height) of the game's client area in screen coordinates (macOS: points)."""
    return gio.client_rect(hwnd)


SKIP_BLANK = False   # while True (during a crawl), grab() waits out all-black screenshots
BLANK_WAIT_S = 4.0


def is_blank(frame):
    """An all-black screenshot: the game sometimes draws nothing for a moment (seen while a shop
    window was open, 2026-10-09), which once got a shop saved with no seller and no items."""
    return frame.max() < 16


MOVED_WAIT_S = 10.0   # a game window moving under a screenshot: grabbed again for this long, then used as it is


def grab(hwnd):
    require_game_in_front()   # a screenshot of another window would be read as the game
    rect = client_rect(hwnd)
    end = time.time() + BLANK_WAIT_S
    moved_end = time.time() + MOVED_WAIT_S
    while True:
        frame = gio.capture(hwnd, rect)
        # (The window moved or was resized while the picture was taken: it shows another part of the screen, and
        # everything read from it is off: 2026-10-14 23:30, a room's 29 'shops' all shifted ~(95, 25) px, every
        # click on a neighbour. Read the window again and grab again until it holds still.)
        now = client_rect(hwnd)
        if now != rect and time.time() < moved_end:
            print(f"  the game window moved while a screenshot was taken ({rect} -> {now}): taking it again", flush=True)
            time.sleep(0.3)
            rect = now
            continue
        # (Map changes fade to black on purpose, and the mover watches for that: only crawls skip it.)
        if not SKIP_BLANK or not is_blank(frame) or time.time() > end:
            return frame
        time.sleep(0.1)


def bring_to_front(hwnd):
    """Bring the game window to the front (Windows: see game_io.win.activate)."""
    if gio.activate(hwnd):
        return
    if not gio.is_foreground(hwnd):
        # Fallback: clicking a window's title bar always activates it, and is outside the game.
        move_mouse(*gio.title_bar_point(hwnd), keep_inside=False)   # the window's own title bar
        time.sleep(0.1)
        gio.mouse_down()
        time.sleep(0.05)
        gio.mouse_up()
        time.sleep(0.3)
    if not gio.is_foreground(hwnd):
        raise RuntimeError("Couldn't bring the game window to the front")


SCRAPER_GLIDE = 0.43   # the scraper's glide: the one distance curve every glide follows (rush_glide_s) times this, chosen to
# keep its time: 100 px 0.09-0.12 s, 300 px 0.13-0.17 s, 600 px 0.17-0.23 s, 900 px 0.21-0.28 s, 1,400 px 0.27-0.36 s
# (owner, 2026-12-05: "all gliders should have their speed distance adjusted to match. but try not to slow the entire
# operations down"). Was 0.081 s + distance / 4900 px/s capped at 0.286 s (2026-11-15: "move roughly 35% faster", then
# "roughly 10% slower"): about the same up to 900 px, but no longer for anything past ~1,000 px
FAST = False   # a buy order trip (owner, 2026-10-12: "you don't even need to humanize the mouse"): the cursor jumps
               # straight to the point, clicks without jitter or random pauses (room_mover.serve_orders set it until
               # 2026-11-24; owner then: "i want it humanized in terms of input speed": nothing sets it now)
FAST_HOVER_S = 0.1    # (FAST) the pause on the point before pressing: the game must see the cursor there first (0.05:
                      # a double-click on a shop's row opened no box, 2026-10-12 test order 218)
HUMAN = False   # the buy-order runner (task_runner --orders-only): a person's timings for every glide, click and key
# (owner, 2026-11-25: "i still feel like your inputs in the buy order shop runner to be too fast ... the only faster
#  actions i want are when you go and actually execute the buy order, nothing else"), except while RUSH
RUSH = False    # on the way to a buy order's purchase (room_mover._serve_orders, until buyer.after_buy_pause): the scraper's
# (owner, 2026-11-25 later: "make the humanized speed a little faster ... faster for just everything else not the buy
#  process": every HUMAN_ time ~25% shorter than ced167c's, the buy's RUSH as it was)
HUMAN_GLIDE = 1.0   # a person's glide: the distance curve every glide follows (rush_glide_s) times this: 100 px ~0.22 s,
#                     300 px ~0.35 s, 600 px ~0.47 s, 900 px ~0.57 s (owner, 2026-12-05: "all gliders should have their speed
#                     distance adjusted to match"; was 0.08 s + 0.07 s per bit of log2(distance / 20 px + 1), capped at 0.6 s:
#                     the same up to ~400 px, then barely longer however far)
HUMAN_LOOK_S = (0.12, 0.3)       # before a click or a new key: seeing and deciding (the scraper: none)
HUMAN_HOVER_S = (0.09, 0.18)     # the cursor resting on its point before the press (the scraper: 0.10-0.14, placed 0.01)
HUMAN_KEY_S = (0.06, 0.1)        # a key held (the scraper: 0.04-0.08)
HUMAN_REPEAT_S = (0.05, 0.11)    # between taps of the same key (backspaces), no look
HUMAN_DOUBLE_S = (0.07, 0.12)    # between a double-click's presses (the scraper: 0.06-0.10)
BUYER_PACE = [1.0]   # every glide, press, rest before a press and key of this process times this: the buy-order runner's
# (task_runner --orders-only: buyer.ORDER_PACE, its quantity entry buyer.QTY_PACE; owner, 2026-11-28: "slow it down by 5
# to 10%. its just a little too fast"), the scrapers' 1.0
HUMAN_PACE = [1.0]   # the look, glide, key and typing times above times this; the rest on a point before a press isn't
                     # (the game must see the cursor there first; it is for a placed point the cursor rests on already): store.add_listing's LIST_PACE while it fills the store
_last_key = [None, 0.0]
# A buy order's trip (RUSH): as fast as the fastest people manage every time (the top 10%), never faster (owner,
# 2026-11-30: "slowed down to what is concievably the fastest human consistently can do. not average human. the top 90
# percentile fast human"). Order 523's own inputs (xinput on :8, 00:29): glides of 580 px in 0.24 s (~3,700 px/s at
# peak), the channel's double-click 0.18 s after Enter (its glide begun 1 ms after it, before the window showed), the row
# glide 6 ms after the shop's double-click, a 5-15 ms rest on a placed point, Down and Shift in the same millisecond, Up
# held 32-49 ms. Every one of these times BUYER_PACE, as the rest of the buy-order runner's inputs.
RUSH_GLIDE = (0.07, 0.05, 0.8, 4000)   # 0.07 s + 0.05 s per bit of log2(distance / 20 px + 1) + distance / 4000 px/s,
# capped: 100 px 0.22 s, 300 px 0.35 s, 600 px 0.47 s, 900 px 0.57 s (times BUYER_PACE: 0.7 at top speed). The last term
# since 2026-12-05 (owner: "farther distances should take longer to glide"): by the log alone 900 px took 1.7x 100 px's
# time, ~3,700 px/s on average at top speed; was the scraper's (0.24 s) before 2026-11-25


def rush_glide_s(dist):
    """A buy trip's glide over dist px, before its randomness and BUYER_PACE (RUSH_GLIDE)."""
    a, per_bit, cap, px_s = RUSH_GLIDE
    return min(cap, a + per_bit * math.log2(dist / 20 + 1) + dist / px_s)
RUSH_LOOK_S = (0.15, 0.22)        # seeing a new window or target before the first input on it (was none)
RUSH_HOVER_S = (0.06, 0.10)       # resting on the point before a press, a placed one too (was 0.005-0.015 placed)
RUSH_KEY_S = (0.055, 0.09)        # a key held (was the scraper's 0.04-0.08; the rush's Up 0.03-0.06)
RUSH_DROP_GAP_S = (0.025, 0.06)   # Down held, then Shift: never in the same moment
# Top speed (owner, 2026-12-01: "i want a timing set where it is the 99.9 percentile human speed as our top speed ... if
# the expected profit of any single buy order is 200k or higher, to use that top speed instead"): a trip with such an
# order (buyer.top_speed) has BUYER_PACE = TOP_PACE, so every person-bound time of it (glides, the look at a new
# target, the rest before a press, the double-click's gap, keys, typing, the settle before Enter, the drop's gap, the
# rush's Up taps) is this share of the top 10%'s. 0.7: people's speeds spread about lognormally, sigma ~0.2, so the
# fastest 0.1% (z 3.09) are exp(-0.2 x (3.09 - 1.28)) = 0.70 of the fastest 10% (z 1.28). Not scaled, the game's own
# limits: a press held 80-130 ms (shorter, the game missed double-clicks), the Up taps' timing after arriving, and every
# wait for the game (a window, a box, a map, a page).
TOP = False
TOP_PACE = 0.7
GLIDE_SPREAD = (0.85, 1.15)       # a glide's time, times this
TOP_GLIDE_SPREAD = (0.85, 1.265)  # ... on a buy trip: as fast as before at its fastest, 10% slower at its slowest (owner,
#                                   2026-12-17: "10% more variability with existing speed to a slightly slower one ... i like
#                                   the speed as is", "no small correction and no overshooting"; OWNER_DECISIONS 285)


def press_pace():
    """BUYER_PACE for reactions and presses (a look, a hover, a key or button held, a double-click's gap): never under 1,
    so top speed and QTY_PACE shorten only glides and waits, not these below a quick person's (owner, 2026-12-05: "slow
    everything to just what you said a quick person is": a box's Enter 0.06 s after it showed, a look 0.10-0.15 s, keys
    held 0.04-0.06 s, a double-click's gap 0.04-0.07 s, all at 0.7). Since 2026-12-14 a buy's own boxes don't wait this
    look (buyer.RUSH_SETTLE_S) and its double-click has none (click's looked; OWNER_DECISIONS 218)."""
    return max(1.0, BUYER_PACE[0])


def rush():
    """On the way to a buy order's purchase (RUSH): the fastest people's pace."""
    return RUSH and not FAST


def react():
    """A buy trip's reaction to a new window or target (RUSH_LOOK_S); nothing otherwise (a person's pace looks before
    each click and key already, the scraper doesn't)."""
    if rush():
        time.sleep(random.uniform(*RUSH_LOOK_S) * press_pace())


def human():
    """A person's pace now: the buy-order runner, not on the way to a purchase."""
    return HUMAN and not RUSH and not FAST


def human_s(lo, hi, floor=0.0):
    """A person's wait: uniform(lo, hi) stretched by a lognormal factor of mean 1, so mostly near it and now and then
    much shorter or longer, the average unchanged (owner, 2026-11-27: "a little more randomness ... keep overall speed
    roughly the same"); never under floor."""
    return max(floor, random.uniform(lo, hi) * random.lognormvariate(-0.045, 0.3))


def quick_wait(least, typical):
    """A quick person's short wait: never under least (the game's limit), mostly near typical, now and then longer; no two
    alike (human_s with a floor this close lands on the floor itself a third of the time). OWNER_DECISIONS 218."""
    return least + (typical - least) * random.lognormvariate(0, 0.6)


FAST_PRESS_S, FAST_GAP_S = 0.06, (0.07, 0.1)   # (FAST) a press held, and the gap between a double-click's two presses
                                              # (random within: owner, 2026-11-23, "slightly random. not always the same")


def move_mouse(x, y, keep_inside=True, margin=MOUSE_MARGIN, duration=None):
    """Glide the cursor from where it is to screen point (x, y) along a slightly curved path,
    speeding up then slowing down, with a randomized duration and bend. The point is kept inside
    the game window (a few pixels in from its edges): outside it, clicks and hovers go nowhere. duration: the glide's
    own length in seconds (randomized the same way) instead of the one from its distance."""
    if keep_inside and GAME_HWND:
        left, top, w, h = client_rect(GAME_HWND)
        x = min(max(x, left + margin), left + w - 1 - margin)
        y = min(max(y, top + margin), top + h - 1 - margin)
    if FAST:
        gio.set_cursor_pos(round(x), round(y))
        return
    sx, sy = gio.cursor_pos()
    dx, dy = x - sx, y - sy
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    if duration is None and human():
        duration = rush_glide_s(dist) * HUMAN_GLIDE * HUMAN_PACE[0]
    elif duration is None and rush():
        duration = rush_glide_s(dist)
    duration = (duration or rush_glide_s(dist) * SCRAPER_GLIDE) * BUYER_PACE[0] \
        * random.uniform(*(TOP_GLIDE_SPREAD if TOP and rush() else GLIDE_SPREAD))
    # Bend the path by pushing control points off the straight line: one to one side; a person's (human) two, each to
    # either side (an arc or an S), and the speed's peak early or late (skew), the same time taken (owner, 2026-11-27)
    side = lambda f, b: (sx + dx * f - dy / dist * b, sy + dy * f + dx / dist * b)   # noqa: E731
    if human() or rush():
        b1, b2 = (random.uniform(-0.18, 0.18) * dist for _ in range(2))
        skew = random.uniform(0.75, 1.35)
    else:   # (the scraper's path as before: a quadratic curve bent at its middle, as the cubic it equals)
        b1 = b2 = random.uniform(0.08, 0.2) * dist * random.choice((-1, 1)) * 2 / 3
        skew = 1.0
    (c1x, c1y), (c2x, c2y) = side(1 / 3, b1), side(2 / 3, b2)
    steps = max(8, int(duration * 100))
    for i in range(1, steps + 1):
        t = (i / steps) ** skew
        t = t * t * (3 - 2 * t)   # ease in and out
        u = 1 - t
        px = u ** 3 * sx + 3 * u * u * t * c1x + 3 * u * t * t * c2x + t ** 3 * x
        py = u ** 3 * sy + 3 * u * u * t * c1y + 3 * u * t * t * c2y + t ** 3 * y
        gio.set_cursor_pos(round(px), round(py))
        time.sleep(duration / steps)
    gio.set_cursor_pos(x, y)


def glide_to(x, y):
    """move_mouse with the cursor gliding, even on a FAST trip: a tooltip only shows for a cursor that moves over the
    item (owner, 2026-10-17: "you can't just shift the mouse to the item position for tooltip. you have to hover
    over"; a buy order trip that reads a shop the old way, or checks an NX order's tooltip, runs in FAST)."""
    global FAST
    fast, FAST = FAST, False
    try:
        move_mouse(x, y)
    finally:
        FAST = fast


def press_key(key):
    """Press and release a key, held a human-ish random time. key: a name from game_io.KEY_NAMES
    ("left", "right", "up", "down", "shift", "esc", "enter", "alt", "ctrl", or a letter/digit like "m")."""
    if human():
        again = _last_key[0] == key and time.time() - _last_key[1] < 0.6
        time.sleep(random.uniform(*(HUMAN_REPEAT_S if again else HUMAN_LOOK_S)) * HUMAN_PACE[0] * press_pace())
    key_down(key)
    time.sleep((random.uniform(*HUMAN_KEY_S) * HUMAN_PACE[0] if human() else random.uniform(*RUSH_KEY_S) if rush()
                else random.uniform(0.04, 0.08)) * press_pace())
    key_up(key)
    _last_key[:] = [key, time.time()]


def key_down(key):
    require_game_in_front()
    gio.key_down(key)


def key_up(key):
    """Let a key go, in the game: keys go to the window in front, so if another one came to the front meanwhile (someone
    clicked it mid-walk), the game is brought back for the release (owner, 2026-10-15: AMWF walked to the Entrance's
    left end and stayed there: its Left's release went to the Claude window, the game kept Left held)."""
    hwnd = GAME_HWND
    if hwnd is not None and not _game_is_in_front(hwnd):
        try:
            bring_to_front(hwnd)
        except Exception:   # noqa: BLE001
            pass
    gio.key_up(key)


MOVE_KEYS = gio.MOVE_KEYS


def release_keys():
    """Every key a walk or a jump holds let go, in the game (only with the game in front: never into another window)."""
    hwnd = GAME_HWND
    if hwnd is None or not _game_is_in_front(hwnd):
        return
    for k in MOVE_KEYS:
        gio.key_up(k)


def hold_key(key, seconds):
    """Hold a key down for a while (walking: hold an arrow key); let go early if the game stops being in front."""
    key_down(key)
    try:
        end = time.time() + seconds
        while time.time() < end:
            time.sleep(min(0.1, max(0.0, end - time.time())))
            if GAME_HWND is not None and not _game_is_in_front(GAME_HWND):
                break
    finally:
        key_up(key)


def press():
    """One left press and release, held for a human-ish random time."""
    require_game_in_front()
    gio.mouse_down()
    # (a game on a display of its own, with another game running: held as long as the owner's own presses, 52-104 ms,
    # 2026-11-12 15:05; at 40-90 ms the game missed whole double-clicks on a channel and on shops under load)
    nested = getattr(getattr(gio, "linux", None), "NESTED", False)
    hold = random.uniform(0.08, 0.13) if nested else FAST_PRESS_S if FAST else random.uniform(0.04, 0.09)
    time.sleep(hold if FAST else hold * press_pace())   # (never shorter at top speed: the game's limit, a person's too)
    gio.mouse_up()


_last_click = (0.0, -1000, -1000)   # time and screen position of the last press


PLACED_PX = 3              # (placed) the cursor this close to the point already: no glide
PLACED_HOVER_S = (0.005, 0.015)   # ... and this short a pause before pressing: it has rested there while the last shop
                                 # opened, was read and closed (~0.5 s; owner, 2026-11-23: "minimum wait time between shop
                                 # close confirmation and next shop open click")


def click(hwnd, x, y, double=False, jitter_x=2, jitter_y=2, margin=MOUSE_MARGIN, placed=False, looked=False):
    """Glide to client coordinates (x, y), give or take a couple of pixels (jitter_x sideways,
    jitter_y up and down), and
    left-click (or double-click: two presses a random 70-160 ms apart, sometimes drifting a pixel).
    placed: (x, y) is the exact point (its wobble chosen already, room_crawler's pre-move to the next shop while the
    last one opened; owner, 2026-11-23): no wobble added, no glide when the cursor is there already, a short pause.
    looked: a buy trip's target known already (the row it just checked): no look before the hand moves (218)."""
    global _last_click
    if human():
        time.sleep(human_s(*HUMAN_LOOK_S) * HUMAN_PACE[0] * press_pace())   # (a person sees the target, then moves)
    elif not placed and not looked:
        react()   # (a buy trip: the target seen first; a placed point was looked at before the cursor went there)
    left, top, _, _ = client_rect(hwnd)
    if FAST:
        jitter_x = jitter_y = 0
    if placed:
        tx, ty = left + x, top + y
        cx, cy = gio.cursor_pos()
        there = abs(cx - tx) <= PLACED_PX and abs(cy - ty) <= PLACED_PX
    else:
        tx, ty = left + x + random.randint(-jitter_x, jitter_x), top + y + random.randint(-jitter_y, jitter_y)
        there = False
    if not there:
        move_mouse(tx, ty, margin=margin)
    tx, ty = gio.cursor_pos()   # where it actually went (kept inside the game window)
    # Let the game register the hover before pressing; a press it doesn't see coming can be
    # taken as a drag that moves the window instead of pressing the button.
    # (a placed point the cursor already rests on: its hover at HUMAN_PACE too, the game saw it there)
    time.sleep(FAST_HOVER_S if FAST and not human() and not there else press_pace() * (
        human_s(*HUMAN_HOVER_S, floor=HUMAN_HOVER_S[0]) * (HUMAN_PACE[0] if there else 1) if human()
        else random.uniform(*RUSH_HOVER_S) if there and rush()
        else random.uniform(*PLACED_HOVER_S) if there
        else quick_wait(0.1, 0.12) if rush()
        else random.uniform(0.1, 0.14)))
    if not double:
        # Two single clicks on the same spot within the double-click time count as a double-click
        # (e.g. the scroll arrow scrolling two pages). Wait that out.
        t, px, py = _last_click
        wait = DOUBLE_CLICK_S + 0.1 - (time.time() - t)
        if wait > 0 and abs(tx - px) <= 10 and abs(ty - py) <= 10:
            time.sleep(wait + random.uniform(0, 0.1))
    press()
    if double:
        time.sleep(random.uniform(*FAST_GAP_S) if FAST else press_pace() * (random.uniform(*HUMAN_DOUBLE_S) if human()
                   else random.uniform(0.06, 0.1)))
        if not FAST and random.random() < 0.4:
            # (a pixel's drift between the presses, at once: as a glide it added ~0.08 s to 40% of double-clicks;
            #  owner, 2026-11-23: "i want fast ones. so don't make it slow at all")
            drift = random.choice((-1, 1)) if jitter_x else 0
            gio.set_cursor_pos(tx + drift, ty + random.choice((-1, 0, 1)))
        press()
    _last_click = (time.time(), tx, ty)


# ---------- shop window parsing ----------

# A whole-screen template search for less CPU (owner, 2026-12-12: "make it less cpu draining but the exact same scraper
# outcome"; py-spy on linux-B's :7: the room start's whole-screen searches, a shop window (find_anchor, ~180 ms of CPU),
# a CHARACTER INFO window (~150 ms for its title bar, as much for its X) and a message box, were ~30% of the runner's CPU):
# first at half size, where it costs about a quarter, for the places that could match; then at full size around each of
# those alone. The answer is the full search's wherever that one is at_least or better: a real match scores well above
# COARSE_MIN at half size (tests/test_best_match.py: on live frames, put in at both pixel parities, partly covered too).
# Only for the big templates, the shop window's buttons (85 x 68) and CHARACTER INFO's title bar (312 x 18): at half size a
# small one (the OK button, 45 x 16; CHARACTER INFO's X, 22 x 18) can score 0.3 where it is, so those keep the plain search.
COARSE_MIN = 0.35          # half-size score a place needs to be looked at closely (a real match: 0.51 or more)
COARSE_MAX_PLACES = 48     # more places than this (a busy screen): the plain full-size search
COARSE_NEAR = 3            # full-size pixels around a half-size place (its 2 parities, and the peak's spread)
_HALF = {}


def _half(img):
    return cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2), interpolation=cv2.INTER_AREA)


def best_match(frame, template, at_least):
    """(score, (x, y)) of cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED))'s maximum, the same
    when it is at_least or more; below at_least, a score below at_least (callers only compare it with at_least)."""
    th, tw = template.shape[:2]
    if frame.shape[0] < 2 * th + 4 or frame.shape[1] < 2 * tw + 4 or at_least < COARSE_MIN:
        _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED))
        return score, loc
    key = (id(template), template.shape)
    if key not in _HALF:
        _HALF[key] = _half(template)
    coarse = cv2.matchTemplate(_half(frame), _HALF[key], cv2.TM_CCOEFF_NORMED)
    ys, xs = np.nonzero(coarse >= COARSE_MIN)
    if len(xs) == 0:
        return min(float(coarse.max()), COARSE_MIN - 0.01), None
    order = np.argsort(-coarse[ys, xs])
    if len(order) > COARSE_MAX_PLACES * 9:
        _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED))
        return score, loc
    best, seen, looked = (-1.0, None), [], 0
    for i in order:
        x, y = int(xs[i]), int(ys[i])
        if any(abs(x - sx) <= 1 and abs(y - sy) <= 1 for sx, sy in seen):
            continue   # (next to a place looked at already: its area covered that)
        seen.append((x, y))
        looked += 1
        if looked > COARSE_MAX_PLACES:
            _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED))
            return score, loc
        x0, y0 = max(0, 2 * x - COARSE_NEAR), max(0, 2 * y - COARSE_NEAR)
        area = frame[y0:2 * y + th + COARSE_NEAR + 1, x0:2 * x + tw + COARSE_NEAR + 1]
        if area.shape[0] < th or area.shape[1] < tw:
            continue
        _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED))
        if score > best[0]:
            best = (score, (x0 + loc[0], y0 + loc[1]))
    return best


_LAST_ANCHOR = [None]   # where the shop window was found last (it opens in the same place every time)


def find_anchor(frame, local_only=False):
    """Top-left of the shop window's buttons, or None. Looks where it was last time first (a small
    area: ~1 ms instead of ~170 ms for the whole screen on the Linux PC), then everywhere; local_only (and a place
    known): only there (room_crawler's quick checks, which search the whole screen now and then)."""
    th, tw = TEMPLATE.shape[:2]
    last = _LAST_ANCHOR[0]
    if last is not None:
        x0, y0 = max(0, last[0] - 30), max(0, last[1] - 30)
        area = frame[y0:last[1] + th + 30, x0:last[0] + tw + 30]
        if area.shape[0] >= th and area.shape[1] >= tw:
            _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(area, TEMPLATE, cv2.TM_CCOEFF_NORMED))
            if score >= ANCHOR_MIN_SCORE:
                return x0 + loc[0], y0 + loc[1]
        if local_only:
            return None
    score, loc = best_match(frame, TEMPLATE, ANCHOR_MIN_SCORE)
    if score >= ANCHOR_MIN_SCORE:
        _LAST_ANCHOR[0] = loc
        return loc
    return None


def crop(frame, anchor, box):
    ax, ay = anchor
    x0, y0, x1, y1 = box
    return frame[ay + y0:ay + y1, ax + x0:ax + x1]


def row_images(frame, anchor):
    """The visible item rows (icon + text), top to bottom."""
    rows = []
    for k in range(VISIBLE_ROWS):
        y = ROW_TOP + k * ROW_H
        rows.append(crop(frame, anchor, (ROW_X0, y, ROW_X1, y + ROW_TEXT_H)).copy())
    return rows


def is_empty_row(row):
    """Empty slots have a plain icon box; every item (even a faded sold one) has a picture."""
    y0, y1, x0, x1 = ICON_INSIDE
    return cv2.cvtColor(row[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).std() < 5


def same_image(a, b):
    return np.abs(a.astype(int) - b.astype(int)).mean() < 8


def ocr_text(img):
    big = cv2.resize(img, None, fx=OCR_SCALE, fy=OCR_SCALE, interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE)   # margin keeps spaces between words
    res, _ = ocr(big)
    return " ".join(r[1] for r in (res or [])).strip()


def parse_qty_price(text):
    """'1 for 3,999 mesos' -> (1, 3999). OCR sometimes reads ',' as '.', '0' as 'o'/'O' and '1' as 'l'/'I'.
    The bundle size can have a gap or comma inside it too ("1 000 for 850")."""
    m = re.search(r"(?:^|\s)([\dlIoO][\d.,\slIoO]*?)\s*for\s*([\d.,\slIoO]+)", text)
    if not m:
        return None, None
    to_digits = str.maketrans("lIoO", "1100")
    qty = re.sub(r"\D", "", m.group(1).translate(to_digits))
    price = re.sub(r"\D", "", m.group(2).translate(to_digits))
    return int(qty), int(price) if price else None


def read_quantity(row, doubts=None):
    """Read the count drawn on the item icon, left to right. Compares light/dark patterns rather
    than exact colors, so it also works on the faded icons of sold rows. doubts (a list): gets an
    entry when the reading stopped at something digit-like that didn't match well enough
    (DIGIT_DOUBT), so a digit may be missing."""
    gray = cv2.cvtColor(row, cv2.COLOR_BGR2GRAY).astype(float)
    x, digits = QTY_X, ""
    while len(digits) < 5:
        best = None
        for d, (tpl, mask) in DIGITS.items():
            h, w = tpl.shape
            patch = gray[QTY_Y:QTY_Y + h, x:x + w]
            if patch.shape != tpl.shape or patch[mask].std() < 1:
                continue
            score = np.corrcoef(patch[mask], tpl[mask])[0, 1]
            if best is None or score > best[0]:
                best = (score, d, w)
        if best is None or best[0] < DIGIT_MIN_MATCH:
            if best is not None and best[0] >= DIGIT_DOUBT and doubts is not None:
                doubts.append((digits, round(float(best[0]), 2)))
            break
        digits += best[1]
        x += best[2]
    return int(digits) if digits else None


def ocr_row_texts(batch):
    """OCR up to 6 rows in one pass (stacked). Returns (name line, price line) text per row."""
    tx = TEXT_X0 - ROW_X0
    stacked = np.vstack([r[:, tx:] for r in batch])
    big = cv2.resize(stacked, None, fx=OCR_SCALE, fy=OCR_SCALE, interpolation=cv2.INTER_CUBIC)
    res, _ = ocr(big)
    lines = [[] for _ in batch]   # per row: [(y, x, text), ...]
    for box, text, _ in res or []:
        y_mid = (box[0][1] + box[2][1]) / 2 / OCR_SCALE
        k = min(int(y_mid // ROW_TEXT_H), len(batch) - 1)
        lines[k].append((y_mid - k * ROW_TEXT_H, box[0][0], text))
    texts = []
    for words in lines:
        words = sorted(words, key=lambda w: w[1])   # words on the same line, left to right
        texts.append((" ".join(t for y, x, t in words if y < ROW_TEXT_H / 2).strip(),
                      " ".join(t for y, x, t in words if y >= ROW_TEXT_H / 2).strip()))
    return texts


def row_is_sold(row):
    """A sold-out row's letters are drawn grey (187) instead of black (0). Judged by the letters' own
    exact colours: more grey than black letter pixels. A cursor, a tooltip's edge or the list's
    scrollbar edge drawn over the row is neither colour, so it doesn't count (by the darkest pixels
    anywhere, 93 sold rows had been taken as unsold, 2026-10-09)."""
    area = row[:, TEXT_X0 - ROW_X0:TEXT_END]
    gray = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
    letters = np.concatenate([gray[1:20][font_reader.ink_mask(area[1:20])], gray[21:38][font_reader.ink_mask(area[21:38])]])
    grey = int(((letters >= SOLD_TEXT_GRAY[0]) & (letters <= SOLD_TEXT_GRAY[1])).sum())
    return grey > int((letters <= BLACK_TEXT_MAX).sum())


_PRICE_LINE = re.compile(r"\s*([\d.,\s]*\d)\s*for\s+([\d.,\s]*\d)\s+(?:mesos|m(?:e(?:s(?:o)?)?)?(?:\.{2,}|…))\s*")
_GROUPED = re.compile(r"\d+|\d{1,3}(?:[.,]\d{3})+")


def price_line_complete(line):
    """True if a price line read exactly is whole: "N for X mesos" from start to end, both numbers
    with their thousands groups complete (the font reader's "1 for 1 9.999 mesos" is 19,999: its
    "," reads as "." and "1" leaves a space-wide gap). A line too long for the list is cut by the game
    inside "mesos" ("1 for 499.999.999.999 me..."): the space and "m" after the price show it ended.
    Anything else (e.g. a line cut inside its digits, which parse_qty_price would still take a number
    from) can't be verified."""
    m = _PRICE_LINE.fullmatch(line or "")
    return bool(m) and all(_GROUPED.fullmatch(re.sub(r"\s", "", g)) for g in m.groups())


def make_item(row, name, price_line, name_checked, price_checked=False):
    tx = TEXT_X0 - ROW_X0
    bundle_size, price = parse_qty_price(price_line)
    sold = row_is_sold(row)
    doubts = []
    quantity = 0 if sold else read_quantity(row, doubts)
    return {
        "item_name": name,
        "name_checked": name_checked,   # True: every letter matched the font exactly; False: OCR guess
        # How many are available: the number on the icon, or 0 once sold out.
        "quantity": quantity,
        "quantity_doubtful": bool(doubts),   # (no column: a scan with one is left out of the sales history)
        "bundle_size": bundle_size,       # the N in "N for X mesos"
        "price": price,
        # True: the price line was read exactly, and whole (it ends in "mesos").
        "price_checked": bool(price_checked) and price is not None and price_line_complete(price_line),
        "sold": sold,
        "raw_price": price_line,
    }


def parse_rows_ocr(rows):
    """Rows into item dicts using OCR only (used to teach font_reader). Empty rows are dropped."""
    items = []
    for i in range(0, len(rows), VISIBLE_ROWS):
        batch = rows[i:i + VISIBLE_ROWS]
        for row, (name, price_line) in zip(batch, ocr_row_texts(batch)):
            if name or price_line:
                items.append({"position": len(items), **make_item(row, name, price_line, False)})
    return items


TOOLTIP_NAVY_B_OVER_R, TOOLTIP_NAVY_B_OVER_G = 40, 35   # how much bluer than red / green the tooltip's navy is
OVERLAY_MIN_PX = 20   # tooltip-navy pixels in a row's text area that make it covered


def overlay_start(line):
    """The first column of a line of list text that a tooltip's navy is drawn over, or None."""
    a = line.astype(np.int16)
    b, g, r = a[..., 0], a[..., 1], a[..., 2]
    navy = (b - r > TOOLTIP_NAVY_B_OVER_R) & (b - g > TOOLTIP_NAVY_B_OVER_G) & (a.max(axis=2) < 170)
    cols = np.nonzero(navy.sum(axis=0) >= 2)[0]
    return int(cols[0]) if len(cols) and navy.sum() >= OVERLAY_MIN_PX else None


def line_overlaid(line):
    """True if a tooltip's navy is drawn over a line of list text where letters could be hidden
    under it: from the line's start, or within MAX_TEXT_GAP columns of the last letter before it (no
    name has a wider gap). Its exact reading can't be trusted then: a box over most of a line moves
    the line's background level (font_reader.ink_mask goes by the median), and the letters under it
    vanish instead of making the line unreadable (a navy box over "Stinger" read exactly "Sti" in
    tests/test_reader_integrity.py). A box further right, past the end of the text, is harmless
    (~120 saved scans of 2026-10-09 have one there: the cursor was left on the list)."""
    n0 = overlay_start(line)
    if n0 is None:
        return False
    ink = np.nonzero(font_reader.ink_mask(line[:, :n0]).any(axis=0))[0] if n0 else []
    return not len(ink) or n0 - (ink[-1] + 1) <= font_reader.MAX_TEXT_GAP


def exact_lines(row):
    """(name line, price line) of a row read exactly, None where a line doesn't read (or a tooltip
    covers the row's text, see text_overlaid)."""
    tx = TEXT_X0 - ROW_X0
    name, price = row[1:20, tx:TEXT_END], row[21:38, tx:TEXT_END]
    return (None if line_overlaid(name) else font_reader.read_line(name, FONT),
            None if line_overlaid(price) else font_reader.read_line(price, FONT))


def name_from_visible_start(line):
    """The game name on a name line whose end is hidden (2026-10-09: the cursor, or the tooltip of the
    row under it, drawn over the list): its start read exactly, up to the first shape the font doesn't
    know and less the letter before it (it can be partly covered), when only one game name starts that
    way; else None. (As for a name the list cut off with "...": the start decides.)"""
    # Only the part left of a tooltip over the line is read: with the box in it, the line's background
    # level moves and letters under it vanish instead of reading as unknown (see line_overlaid).
    n0 = overlay_start(line)
    part = line if n0 is None else line[:, :n0]
    read = font_reader.read_line(part, FONT, guess=lambda img: "?")
    if read is None or not (read[1] or n0 is not None):
        return None
    if not read[1]:
        # Every letter read, and the text ends more than a word gap before the box (no name has a gap
        # that wide; something between, like the cursor's outlined hand, would have shown as ink next to
        # letters it covered): the whole name is visible ("Bunny Ears" with the cursor and a tooltip after).
        runs = font_reader.split_shapes(font_reader.ink_mask(part), FONT.get(font_reader.JOIN_GAP_KEY, 0))
        if runs and n0 - runs[-1][1] > font_reader.MAX_TEXT_GAP:
            return read[0] if read[0] in GAME_ITEMS else game_name_same_glyphs(read[0])
    start = read[0].split("?")[0][:-1].rstrip(" .…")
    names = game_names_starting(start) if start else []
    return names[0] if len(names) == 1 else None


def price_from_visible(line):
    """A price line that the cursor or a tooltip is drawn over, read exactly left of it (as in
    name_from_visible_start): the line when the whole "N for X mesos" shows before it (a covered digit
    would read as unknown before "mesos"), else None. (2026-10-10: "1 for 7,500 mesos" with the
    cursor after it was left unverified.)"""
    n0 = overlay_start(line)
    read = font_reader.read_line(line if n0 is None else line[:, :n0], FONT, guess=lambda img: "?")
    if read is None:
        return None
    # The digits end where " m" follows them (as for a line the game cut inside "mesos"); a letter of
    # "mesos" the font doesn't know ("me?s", grey sold-out text) doesn't matter.
    m = re.match(r"(\s*[\d.,\s]*\d\s*for\s+[\d.,\s]*\d) m", read[0].split("?")[0])
    return m.group(1) + " mesos" if m and price_line_complete(m.group(1) + " mesos") else None


def parse_rows(rows):
    """Rows into item dicts. Each line is read exactly with the game font's letter shapes
    (font_reader); only lines with a shape it hasn't learned (or under a tooltip) fall back to OCR,
    and those items are marked name_checked=False. Empty rows are dropped."""
    tx = TEXT_X0 - ROW_X0
    items = []
    for i in range(0, len(rows), VISIBLE_ROWS):
        batch = [r for r in rows[i:i + VISIBLE_ROWS] if not is_empty_row(r)]
        exact = [exact_lines(r) for r in batch]
        ocr_texts = ocr_row_texts(batch) if any(None in pair for pair in exact) else None
        for k, (row, (name, price_line)) in enumerate(zip(batch, exact)):
            if name is None:
                name = name_from_visible_start(row[1:20, tx:TEXT_END])
            if price_line is None:
                price_line = price_from_visible(row[21:38, tx:TEXT_END])
            checked, price_checked = name is not None, price_line is not None
            if name is None:
                name = ocr_texts[k][0]
            if price_line is None:
                price_line = ocr_texts[k][1]
            # A row with an item picture is kept even if its text couldn't be read: dropping it
            # would shift every later slot.
            items.append({"position": len(items), **make_item(row, name or "", price_line or "", checked, price_checked)})
    return items


def title_line(frame, anchor):
    """The shop title as a line of the list's font: the title uses the same font, one pixel higher
    in its box than item names are in theirs, so pad to the item-name line's layout."""
    t = crop(frame, anchor, TITLE_BOX)
    blank = np.full((1, t.shape[1], 3), 255, np.uint8)
    return np.vstack([blank, t] + [blank] * max(0, 19 - 1 - t.shape[0]))[:19]


def guess_shape(img):
    """OCR one letter shape the exact reader doesn't know yet (e.g. a symbol only seen in titles)."""
    big = cv2.resize(img, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
    big = cv2.copyMakeBorder(big, 16, 16, 24, 24, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    res, _ = ocr.text_rec([big])
    text = unicodedata.normalize("NFKC", res[0][0]).strip() if res else ""   # "？" -> "?"
    return text or None


def seller_line(frame, anchor):
    """The seller's name as a line of the list's font (black letters on white). The name box shows
    the same letters in pure white on navy; only the pure-white pixels are kept, which also leaves
    out the small blue icon some name boxes show and the box's border. Padded to the item-name
    line's layout (the text sits 4 rows lower in the name box than in a list row)."""
    box = crop(frame, anchor, SELLER_BOX)[1:, :-3]   # without the box's border
    return clean_seller_line(np.vstack([np.zeros((SELLER_PAD_TOP, box.shape[1], 3), np.uint8), box]), white_text=True)


def seller_hidden(frame, anchor):
    """Where the seller's name box is covered (by the seller's character, an effect): pixels that are
    neither the box's navy nor the name's white. Laid out like seller_line."""
    return seller_hidden_in_box(crop(frame, anchor, SELLER_BOX))


def seller_hidden_in_box(box):
    """seller_hidden, from the name box as cropped (SELLER_BOX; saved as *_sellerbox.png)."""
    box = box[1:, :-3].astype(int)
    b, g, r = box[..., 0], box[..., 1], box[..., 2]
    text = box.min(axis=2) > 200
    navy = (b - r > 35) & (b < 130) & (r < 70)
    hidden = ~text & ~navy
    out = np.zeros((19, hidden.shape[1]), bool)
    out[SELLER_PAD_TOP:SELLER_PAD_TOP + hidden.shape[0]] = hidden[:19 - SELLER_PAD_TOP]
    return out


def clean_seller_line(img, white_text=False):
    """Black text on white, 19 rows: from the name box (white_text) or from a saved seller line
    (dark text on light)."""
    text = img.min(axis=2) > 200 if white_text else img.max(axis=2) < 55
    line = np.where(text[..., None], 0, 255).astype(np.uint8).repeat(3, axis=2)
    return np.vstack([line, np.full((19, line.shape[1], 3), 255, np.uint8)])[:19]


TITLE_ICON_W = 40   # some shops show a picture over the left end of the title box (it hides the first letters)


def read_title_visible(line):
    """The title as far as it can be seen, read exactly: letters under the picture some shops show
    at the box's left end, or cut by the box's edges, are left out and marked "…" ("…h Bubble ring").
    None if a letter in the visible part isn't in the library."""
    ink = font_reader.ink_mask(line)
    colored = (line.max(axis=2).astype(int) - line.min(axis=2)) > 80
    icon_end = TITLE_ICON_W if colored[:, :TITLE_ICON_W].sum() >= 20 else 0
    # (The whole box: text after a wide gap is part of the title, see read_title.)
    runs = font_reader.split_shapes(ink, FONT.get(font_reader.JOIN_GAP_KEY, 0), max_gap=None)
    clean = line.copy()
    cut_left = cut_right = False
    for s, e in runs:
        if s < max(icon_end, 1):
            clean[:, s:e], cut_left = 255, True
        elif e >= line.shape[1] - 1:
            clean[:, s:e], cut_right = 255, True
    if icon_end:
        clean[:, :icon_end] = 255
    if not (cut_left or cut_right):
        return None   # nothing hidden: an unknown letter is just unknown
    text = font_reader.read_line(clean, FONT, max_gap=None)
    if text is None:
        return None
    if not text.strip():
        return "…"   # nothing of the title shows
    return ("…" if cut_left else "") + text.strip() + ("…" if cut_right else "")


def read_title(line, guess=True):
    """(shop title, read exactly?) from its line image. Read with the list's exact letter shapes;
    with guess, shapes the library hasn't learned yet (e.g. symbols item names never have) are
    guessed by OCR one at a time, and the title is then unverified (without guess: (None, False)).
    The whole box counts: the letter splitter stops at a gap wider than any inside an item name,
    and titles were saved without what follows one, as verified (scan 305, 2026-10-09: "TOWN
    SCROLLS", 47 blank columns, then "<3", saved as "TOWN SCROLLS"). Text after a wide gap is kept after a
    run of spaces as wide as the gap; if it can't be read exactly (3 of 1,027 titles: a picture at
    the box's right end), the title is kept without it but unverified."""
    if guess:
        title, guessed = font_reader.read_line(line, FONT, guess=guess_shape)
    else:
        title = font_reader.read_line(line, FONT)
        guessed = int(title is None)
    if guessed:
        visible = read_title_visible(line)   # a picture over the title, or a title too long for its box
        if visible is not None:
            return visible, True
        return title, False
    whole = font_reader.read_line(line, FONT, max_gap=None)
    if whole is None:
        print(f"  note: the shop title {title!r} has something after a wide gap that doesn't read exactly; "
              "saved without it, unverified")
        return title, False
    return whole, True


def cover_changes_seller(sline, hidden):
    """True if something drawn over the seller's name box (hidden, laid out like the seller line) may
    have changed what the name reads as: a cover only removes ink, so a covered letter can read
    exactly as another one ("Renshi" read "Rensh1" with the i's dot covered, "Mambaout" as
    "Mambaou" with its t covered, 2026-10-09: 22 of 1,027 name boxes had a cover next to the
    letters). See font_reader.cover_is_harmless."""
    return not font_reader.cover_is_harmless(sline, hidden, FONT)


def read_header(frame, anchor):
    """(shop title, seller name, title read exactly?, title line image, seller read exactly?,
    seller line image). Both are read with the list's exact letter shapes; shapes the library
    hasn't learned yet (e.g. symbols item names never have) are guessed by OCR one at a time, and
    then that one is marked unverified."""
    line = title_line(frame, anchor)
    title, title_checked = read_title(line)
    sline = seller_line(frame, anchor)
    hidden = seller_hidden(frame, anchor)
    seller, guessed = font_reader.read_line(sline, FONT, guess=guess_shape)
    if guessed:
        # Part of the name may be covered (the seller's character stands over the box): read the
        # covered letters as the one letter that fits everything still showing.
        through = font_reader.read_line_hidden(sline, hidden, FONT)
        if through is not None:
            seller, guessed = through[0], 0
    # Character names are letters and digits only; anything else is an icon or speck misread as text.
    seller = re.sub(r"[^A-Za-z0-9]", "", seller)
    # A name wider than the box is clipped by the game itself (centred, so at both ends): letters
    # touching the box's edge mean part of the name isn't shown, so it can't be verified.
    text_cols = np.nonzero((sline[..., 0] < 128).any(axis=0))[0]
    clipped = len(text_cols) and (text_cols[0] <= 1 or text_cols[-1] >= sline.shape[1] - 2)
    seller_checked = guessed == 0 and bool(seller) and not clipped and not cover_changes_seller(sline, hidden)
    if not seller:   # nothing readable: whole-box OCR as a last resort (unverified)
        big = cv2.resize(crop(frame, anchor, SELLER_BOX), None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        res, _ = ocr_small(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
        seller = re.sub(r"[^A-Za-z0-9]", "", " ".join(r[1] for r in sorted(res or [], key=lambda r: r[0][0][0])))
    return title, seller, title_checked, line, seller_checked, sline


BULLET_BGR = np.array((0, 102, 255), np.int16)   # the orange bullet starting each tooltip line
BULLET_X = (8, 15)   # its columns, from the box's left edge
BULLET_NEXT = 20     # the next line's bullet is within this many rows (lines are 16 apart)
BULLET_FIRST = 90    # the first stat line's bullet, below the requirements and the job-class bar
BULLET_BELOW = 9     # rows of a line's text below its bullet's lowest row


TOOLTIP_SEE_THROUGH = 0.29   # the tooltip box shows this much of what's behind it:
TOOLTIP_TINT = (58, 10.4, 8.6)   # every pixel of its background is 0.29 x behind + this (BGR) (fitted on
                                 # 24 hovers over the sky, the shop window, grass and stone, 2026-10-09)
TOOLTIP_BLEND_TOL = 6   # per colour; the fitted pixels are within 6, and only ~2 pixels elsewhere on screen fit


def tooltip_box_over(frame, ref, cx, cy):
    """The tooltip's box by what it does to the screen: ref is the same screen without it (taken with
    the cursor parked), and every pixel of the box's background is exactly TOOLTIP_SEE_THROUGH x the
    pixel behind it + TOOLTIP_TINT, whatever the background is. (The colour test in find_tooltip only
    sees the box where the background makes it navy enough: over grass, stone or a busy room it found
    it too small or not at all, and names and stats came out cut off, 2026-10-09.) Text, the picture
    and anything that moved behind the box don't fit; the box is the large, solid area that does.
    (box image, x, y) like find_tooltip, or None."""
    x0, y0 = max(0, cx - 80), max(0, cy - 400)
    area, behind = frame[y0:cy + 400, x0:cx + 560], ref[y0:cy + 400, x0:cx + 560]
    expected = np.clip(behind.astype(np.float32) * TOOLTIP_SEE_THROUGH + np.float32(TOOLTIP_TINT), 0, 255).astype(np.uint8)
    fits = ((cv2.absdiff(area, expected).max(axis=2) <= TOOLTIP_BLEND_TOL)
            & (cv2.absdiff(area, behind).max(axis=2) > TOOLTIP_BLEND_TOL)).astype(np.uint8)   # (and not unchanged)
    fits = cv2.morphologyEx(fits, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))   # fill text holes
    n, _, stats, _ = cv2.connectedComponentsWithStats(fits)
    boxes = [s for s in stats[1:n] if s[2] >= 80 and s[3] >= 25 and s[4] >= 5000 and s[4] >= 0.5 * s[2] * s[3]]
    if not boxes:
        return None
    x, y, w, h, _ = max(boxes, key=lambda s: s[4])
    # Something that changed behind the box between the two screenshots (chat scrolling under its lower
    # part, 2026-10-10 desk2: rows 5-6's tooltips, which open above the cursor and reach the chat box) breaks
    # the fit across its whole width: the box comes out in pieces, one above the other, with the same left
    # edge and width. Put them together.
    merged = True
    while merged:
        merged = False
        for bx, by, bw, bh, _ in boxes:
            if (abs(bx - x) <= 3 and abs(bw - w) <= 6 and (by, bh) != (y, h)
                    and by <= y + h + TOOLTIP_PIECES_GAP and y <= by + bh + TOOLTIP_PIECES_GAP):
                y, h = min(y, by), max(y + h, by + bh) - min(y, by)
                boxes = [s for s in boxes if (s[1], s[3]) != (by, bh)]
                merged = True
                break
    top, bottom = y0 + y, y0 + y + h
    if top < cy + TOOLTIP_BELOW_CURSOR:
        # Placed above its usual spot (no room below the cursor): the game pushes it up just enough, so it
        # ends TOOLTIP_SCREEN_MARGIN rows above the screen's bottom, whatever was found of its lower part.
        bottom = frame.shape[0] - TOOLTIP_SCREEN_MARGIN
    else:
        # Its lower part lost (nothing below to rejoin): each stat line starts with an opaque orange bullet a
        # fixed distance in from the box's left edge, the same on any background; carry on down while they do.
        col = frame[:, x0 + x + BULLET_X[0]:x0 + x + BULLET_X[1]].astype(np.int16)
        bullets = (np.abs(col - BULLET_BGR).max(axis=2) <= 6).any(axis=1)
        # (the first bullet can be further down, when what was found ends above the job-class bar)
        reach = BULLET_NEXT if bullets[top:bottom].any() else BULLET_FIRST
        while True:
            below = np.nonzero(bullets[bottom:bottom + reach])[0]
            if len(below) == 0:
                break
            bottom = min(frame.shape[0], bottom + below[-1] + 1 + BULLET_BELOW)
            reach = BULLET_NEXT
    return frame[top:bottom, x0 + x:x0 + x + w], x0 + x, top


TOOLTIP_PIECES_GAP = 80   # rows between pieces of one tooltip that something moving behind it split apart
TOOLTIP_BELOW_CURSOR = 21   # a tooltip's top is this far below the cursor's point when there's room below
TOOLTIP_SCREEN_MARGIN = 5   # else it's pushed up to end this far above the screen's bottom (24 lab hovers, 2026-10-09)


def find_tooltip(frame, cx, cy, ref=None):
    """The hover tooltip's box near the cursor at (cx, cy), or None. It's a dark navy box, usually
    below-right of the cursor but above it when there's no room below. With ref (the same screen
    without the tooltip), found exactly by tooltip_box_over; this colour test is for when that
    finds nothing."""
    if ref is not None:
        found = tooltip_box_over(frame, ref, cx, cy)
        if found is not None:
            return found
    x0, y0 = max(0, cx - 80), max(0, cy - 400)
    area = np.ascontiguousarray(frame[y0:cy + 400, x0:cx + 560])
    b, g, r = cv2.split(area)
    brightest = cv2.max(cv2.max(b, g), r)
    b_over_r, b_over_g = cv2.subtract(b, r), cv2.subtract(b, g)   # (saturating: 0 when not bluer; fast 8-bit maths)
    # The tooltip's navy (blue well above red and green, and dark); the sky and the shop window's
    # blues don't match it.
    navy = ((b_over_r > TOOLTIP_NAVY_B_OVER_R) & (b_over_g > TOOLTIP_NAVY_B_OVER_G) & (brightest < 170)).astype(np.uint8)
    navy = cv2.morphologyEx(navy, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))   # fill text/picture holes
    n, _, stats, _ = cv2.connectedComponentsWithStats(navy)
    # A solid box of tooltip size (other navy bits on screen are small or sparse).
    boxes = [s for s in stats[1:n] if s[2] >= 80 and s[3] >= 25 and s[4] >= 5000 and s[4] >= 0.5 * s[2] * s[3]]
    if not boxes:
        return None
    x, y, w, h, _ = max(boxes, key=lambda s: s[4])
    # A pale band across the tooltip can split it into pieces stacked one above the other: same
    # left edge and width. Put them back together.
    merged = True
    while merged:
        merged = False
        for bx_, by_, bw_, bh_, _ in boxes:
            if (abs(bx_ - x) <= 3 and abs(bw_ - w) <= 6 and (by_, bh_) != (y, h)
                    and by_ <= y + h + TOOLTIP_SPLIT_GAP and y <= by_ + bh_ + TOOLTIP_SPLIT_GAP):
                y, h = min(y, by_), max(y + h, by_ + bh_) - min(y, by_)
                boxes = [s for s in boxes if (s[1], s[3]) != (by_, bh_)]
                merged = True
                break
    # The tooltip is see-through: over a bright or busy background part of it is a paler, greyer
    # blue that the test above misses (that cut the stats off equipment tooltips in FM9). Extend
    # the box down while most of each row across its width is still a darkish blue. (Not up: the
    # top part, with the item's picture and coloured requirement lines, isn't blue enough row by
    # row, and the stats don't need it.)
    bluish = ((b_over_r > 15) & (b_over_g > 10) & (brightest < 190))[:, x:x + w].mean(axis=1) >= 0.5

    bottom, gap, k = y + h - 1, 0, y + h
    while k < len(bluish) and gap <= TOOLTIP_MAX_GAP:
        if bluish[k]:
            bottom, gap = k, 0
        else:
            gap += 1   # a line of white text or a separator
        k += 1
    # Over a dark background (the stone floor) the bottom of the box isn't blue enough to be seen, and
    # the stats were cut off. Each stat line starts with an opaque orange bullet, the same on any
    # background, a fixed distance in from the box's left edge: carry on down while bullets follow.
    bullets = (np.abs(area[:, x + BULLET_X[0]:x + BULLET_X[1]].astype(np.int16) - BULLET_BGR).max(axis=2) <= 6).any(axis=1)
    # (The first bullet can be further down, when the box was cut above the job-class bar.)
    reach = BULLET_NEXT if bullets[y:bottom + 1].any() else BULLET_FIRST
    while True:
        below = np.nonzero(bullets[bottom + 1:bottom + 1 + reach])[0]
        if len(below) == 0:
            break
        bottom = min(len(bullets) - 1, bottom + 1 + below[-1] + BULLET_BELOW)
        reach = BULLET_NEXT
    return frame[y0 + y:y0 + bottom + 1, x0 + x:x0 + x + w], x0 + x, y0 + y


TITLE_LINE2_GAP = (12, 18)   # a wrapped title's 2nd line starts this many rows below the 1st's top (15 measured: the
#   Ink-and-Wash Painting Name Tag Ring, 2026-10-18); a one-line title has nothing there (the picture starts lower)


def tooltip_title_line(box, cursor, second=False):
    """The tooltip's first text line (the item name) as black-on-white, keeping only the letters'
    pure-white cores: the box is see-through, so the letters' soft edges vary with what's behind.
    cursor: the cursor's point within the box; the game's white hand cursor is drawn over the box.
    second: the title's 2nd line instead (a long name wraps: "Ink-and-Wash Painting / Name Tag Ring",
    owner 2026-10-18), or None if the title has one line."""
    white = box.min(axis=2) >= 250
    cx, cy = cursor
    white[max(0, cy - CURSOR_SIZE[2]):max(0, cy + CURSOR_SIZE[3]),
          max(0, cx - CURSOR_SIZE[0]):max(0, cx + CURSOR_SIZE[1])] = False
    # The box's border lines: white along most of a column or row, which text never is.
    white[:, white.mean(axis=0) > 0.6] = False
    white[white.mean(axis=1) > 0.6, :] = False
    white[:, :8] = False   # left edge (border plus the title's bullet area)
    # The box can be found reaching above the tooltip onto the shop window, whose pale areas are
    # white for long stretches: those rows (with slivers of the window's frame left in them) would
    # pass for the title (2026-10-09). Letters are short strokes, and the tooltip is dark behind
    # them: a row with a long run of white is background, not the title.
    for row in white:
        edges = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        if (np.nonzero(edges == -1)[0] - np.nonzero(edges == 1)[0] > TOOLTIP_MAX_STROKE).any():
            row[:] = False
    # The title is the first run of 8+ rows that all have white in them (letters are ~10-13 rows
    # tall; stray fragments are shorter). Cut it at a fixed height: the item picture below the
    # title would otherwise join it to the description.
    # Rows of title text have white spread across the name; stray fragments are narrow.
    spread = [np.ptp(np.nonzero(r)[0]) if r.any() else 0 for r in white]
    has_white = [s >= 10 for s in spread]
    top, run = None, 0
    for y, w in enumerate(has_white):
        run = run + 1 if w else 0
        if run == 8:
            top = y - 7
            break
    if top is None:
        return None
    if second:
        top2, run = None, 0
        for y in range(top + TITLE_LINE2_GAP[0], min(len(has_white), top + TITLE_LINE2_GAP[1] + 8)):
            run = run + 1 if has_white[y] else 0
            if run == 8:
                top2 = y - 7
                break
        if top2 is None or top2 > top + TITLE_LINE2_GAP[1]:
            return None
        top = top2
    line = white[max(0, top - 2):top + TOOLTIP_LINE_H]
    return cv2.cvtColor(np.where(line, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def read_tooltip(frame, cx, cy, ref=None):
    """The hover tooltip near the cursor at (cx, cy): (title line image, whole tooltip image),
    or None if there's no tooltip (yet). The title line is None when the box was found without its
    top (over a pale background); the stats below can still be read. ref: see find_tooltip."""
    found = find_tooltip(frame, cx, cy, ref)
    if found is None:
        return None
    box, bx, by = found
    return tooltip_title_line(box, (cx - bx, cy - by)), box


def tooltip_title_text(line):
    """OCR of a tooltip's title line at one size, or "" (in 300 saved tooltips: ~88% within a slip
    or two of the item's name, the rest empty or a fragment; the bold font often loses its spaces)."""
    big = cv2.resize(line, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    res, _ = stats_ocr(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
    return " ".join(r[1] for r in sorted(res or [], key=lambda r: r[0][0][0])).strip()


TITLE_OTHER_MIN, TITLE_OTHER_MARGIN = 0.8, 0.15   # see tooltip_shows_other_item


def tooltip_shows_other_item(title, name, page_names):
    """The name of another item listed on the page that a tooltip's title (OCR) clearly is, instead
    of the hovered row's name; else None. Only a clear case counts (fits the other name at least
    TITLE_OTHER_MIN and TITLE_OTHER_MARGIN better than this one): OCR of the title is often only a
    fragment, which proves nothing either way."""
    squash = lambda s: re.sub(r"[\W_]", "", s).lower()
    t = squash(title or "")
    if len(t) < 5:
        return None
    ratio = lambda n: difflib.SequenceMatcher(None, t, squash(n)).ratio()
    mine = ratio(name)
    others = {n: ratio(n) for n in set(page_names) if squash(n) != squash(name)}
    best = max(others, key=others.get, default=None)
    if best is not None and others[best] >= TITLE_OTHER_MIN and others[best] >= mine + TITLE_OTHER_MARGIN:
        return best
    return None


def per_copy_stats(name):
    """True if every game item with this name is equipment whose stats differ per copy (non-NX)."""
    entries = GAME_ITEMS.get(name)
    return bool(entries) and all(e[1] for e in entries)


def flag_missing_stats(it, why):
    """Equipment whose stats couldn't be read: saved with none, marked unverified (before 2026-10-09
    these were saved as if the item had no stats, unflagged)."""
    it["has_stats"], it["stats"], it["stats_checked"] = True, {}, False
    print(f"  warning: stats of {it['item_name']!r} not read ({why}); saved unverified")


RE_LABEL = (cv2.imread(os.path.join(ROOT, "templates", "remaining_enhancements.png"), cv2.IMREAD_GRAYSCALE) > 0).astype(np.float32)
# The Mac client draws this text with slightly different letter pixels (the same words; the Windows template
# scores 0.685 on Mac tooltips, so every equipment tooltip was hovered again as "stats cut off", 2026-10-11). Mac
# variant cut from a Mac tooltip: 1.000 on 12 Mac equipment tooltips, 0.32 on the 3 without the line.
RE_LABELS = [RE_LABEL] + ([(cv2.imread(os.path.join(ROOT, "templates", "remaining_enhancements_mac.png"),
                                       cv2.IMREAD_GRAYSCALE) > 0).astype(np.float32)]
                          if gio.LOOK == "mac" else [])
RE_LABEL_MIN_MATCH = 0.8   # tooltips whose stats OCR read the line score 1.0 (a few over pale backgrounds ~0.35); without it, at most 0.36


def shows_last_stat_line(name, box):
    """stats_complete from the picture, without waiting for OCR: equipment with upgrade slots ends
    with its "Remaining Enhancements" line, white text that's the same every time. (Rarely, over a
    pale background, it isn't recognised: that only costs a hover again.)"""
    if not UPGRADE_SLOTS.get(name):
        return True
    white = (box.min(axis=2) >= 200).astype(np.float32)
    return any(white.shape[0] >= t.shape[0] and white.shape[1] >= t.shape[1]
               and float(cv2.matchTemplate(white, t, cv2.TM_CCOEFF_NORMED).max()) >= RE_LABEL_MIN_MATCH
               for t in RE_LABELS)


def stats_complete(name, stats):
    """False if the tooltip's stats were cut off: equipment with upgrade slots always ends with
    its "Remaining Enhancements" line."""
    return not UPGRADE_SLOTS.get(name) or "Remaining Enhancements" in stats


def parse_stat_line(text):
    """One tooltip line -> (stat, value, ok), or None if it isn't a stat line (e.g. description).
    value is {"value": n} or {"value": n, "base": b} for numbers, a word for TEXT_STATS. The tooltip
    is see-through, so OCR can read text behind it in front of the stat ("60% I PM ofi + MaxHP: +20"):
    the stat starts after the line's bullet (read as "+" or "•"), so a line whose start isn't a stat
    is tried again from each bullet-like mark on."""
    first = _parse_stat_line(text)
    if first is not None and first[0] in KNOWN_STATS:
        return first
    for m in re.finditer(r"[+•·]", text):
        again = _parse_stat_line(text[m.start():])
        if again is not None and again[0] in KNOWN_STATS:
            return again
    return first


def _parse_stat_line(text):
    t = text.strip().lstrip("+•·*-':;. ").strip()   # bullets, sometimes misread
    if ":" in t:
        raw_key, raw_value, had_colon = *t.split(":", 1), True
    else:   # OCR sometimes drops the colon: "Weapon Def. +9" (and may misread the number: "+!")
        m = re.match(r"^(.*?[A-Za-z.])\s*([+-].*)$", t)
        if not m:
            return None
        raw_key, raw_value, had_colon = m.group(1), m.group(2), False
    raw_key, raw_value = raw_key.strip(), raw_value.strip()
    squashed = {re.sub(r"\W", "", k).lower(): k for k in KNOWN_STATS}
    close = difflib.get_close_matches(re.sub(r"\W", "", raw_key).lower(), squashed, n=1, cutoff=0.75)
    if not close and not had_colon:
        return None
    key = squashed[close[0]] if close else raw_key
    ok = bool(close)
    if key in TEXT_STATS:
        # Fixed per item, but snap OCR slips ("Polealm") to the real values.
        options = TEXT_STATS[key]
        match = difflib.get_close_matches(raw_value.lower(), [o.lower() for o in options], n=1, cutoff=0.6)
        return key, (next(o for o in options if o.lower() == match[0]) if match else raw_value), ok and bool(match)
    # OCR slips: "O"/"o" for 0, "*" for %, stray trailing punctuation.
    cleaned = raw_value.replace("O", "0").replace("o", "0").replace("*", "%").rstrip(" ,.;")
    # A "%" read as '"' or "*:" ("Knockback Chance: 20*:", '30"': 5 tooltips on 2026-10-10)
    trailing = re.fullmatch(r"(.*\d)\s*[%:\"'`]+", cleaned)
    if trailing:
        cleaned = trailing.group(1) + "%"
    if key == "Remaining Enhancements" and re.fullmatch(r"[\d+OolI|SBZg]+", cleaned):
        # Shown without a sign, so a "+" is OCR's slip for its bold "4" (Cloy's earrings, 2026-10-10:
        # "Remaining Enhancements: +"); check_stats_against_game bounds it by the item's slots.
        cleaned = "".join(OCR_DIGIT_SLIPS.get(c, c) for c in cleaned)
    n = re.fullmatch(r"\+?\s*(-?\d+)\s*%?\s*(?:\(\s*(\d+)\s*([+-])\s*(\d+)\s*\))?\s*", cleaned)
    if not n:
        return key, raw_value, False
    value = {"value": int(n.group(1))}
    if n.group(2):
        value["base"] = int(n.group(2))
        diff = int(n.group(4)) * (1 if n.group(3) == "+" else -1)
        ok = ok and value["base"] + diff == value["value"]
    return key, value, ok


STATS_ONLY = True   # OCR only the part under the job-class bar's separator line (about half the work)


def stats_separator(box):
    """The row of the white line under an equipment tooltip's job-class bar (the stats are below
    it), or None."""
    white = box.min(axis=2) > 200
    inner = [y for y in range(40, box.shape[0] - 30) if white[y].mean() > 0.6]
    return inner[0] if inner else None


def stat_bullet_rows(box, start):
    """The middle row of each stat line's orange bullet below row start, and the bullets' column.
    Every stat line has one; text without one is the background showing through the box. The
    bullets are small squares in one column, a line (about 16 rows) apart; other orange on screen
    (an icon beside the box) isn't spaced like that. ([], None) if no such column."""
    orange = (np.abs(box[start:].astype(np.int16) - BULLET_BGR).max(axis=2) <= 6)
    best, best_x, best_rows = 0, None, []
    for x in sorted(set(np.nonzero(orange)[1].tolist())):
        rows = np.flatnonzero(orange[:, x:x + 3].any(axis=1))
        groups = [g for g in np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1) if 2 <= len(g) <= 4]
        mids = [(g[0] + g[-1]) / 2 for g in groups]
        spaced = [m for m in mids if any(abs(abs(m - o) - 16) <= 2 for o in mids)]
        if len(spaced) > best:
            best, best_x, best_rows = len(spaced), x, spaced
    return [start + m for m in best_rows], best_x


BULLET_LINE_TOL = 6   # rows between a stat line's OCR middle and its bullet's middle


def read_bullet_line(box, row, x):
    """OCR one stat line by its bullet (row, x): its white text only, at two sizes. The parsed
    (key, value, ok) of the first clean reading, else of the last, else None."""
    strip = box[max(0, int(row) - 8):int(row) + 9, x + 6:]
    img = cv2.cvtColor(np.where(strip.min(axis=2) >= 200, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    parsed = None
    for scale in (3, 4):
        big = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        r, _ = stats_ocr(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
        parsed = parse_stat_line(" ".join(t for _, t, _ in sorted(r or [], key=lambda q: q[0][0][0]))) or parsed
        if parsed and parsed[2]:
            break
    return parsed


STATS_TEXT_MIN = 190   # a stats pixel this bright (its brightest channel) is text, dimmer ones are dropped
STATS_CUTS_MAC = (160, 175, 150)   # see read_tooltip_stats


def read_tooltip_stats(box, stats_only=None):
    """Equipment stats from a whole tooltip: (is_equipment, {stat: value}, checked); see _read_tooltip_stats_at.
    On the Mac, read at more than one brightness cut, and checked only when two readings agree: the Mac draws tooltip
    text with twice the soft edge pixels (2026-10-11: 0.146 vs desk2's 0.073 per bright pixel); at the 190 cut its
    digits lost their edges (3% of stats unverified, some read wrong AND verified: "Remaining Enhancements 3" for
    5), and no one cut read every digit (a "5" over a bright patch read as 6 at 160 and 165, 5 at 150 and 170+).
    Read at STATS_CUTS_MAC[0] and [1]: both checked and the same, done; else a third reading at [2] decides (two
    checked readings the same); else the first reading, not checked."""
    if READ_AS != "mac":
        return _read_tooltip_stats_at(box, stats_only, STATS_TEXT_MIN)
    readings = [_read_tooltip_stats_at(box, stats_only, c) for c in STATS_CUTS_MAC[:2]]
    if readings[0][2] and readings[1][2] and readings[0][1] == readings[1][1]:
        return readings[0]
    if not readings[0][0] and not readings[1][0]:
        return readings[0]   # (not equipment)
    readings.append(_read_tooltip_stats_at(box, stats_only, STATS_CUTS_MAC[2]))
    good = [r for r in readings if r[0] and r[2]]
    for i, a in enumerate(good):
        if any(a[1] == b[1] for b in good[i + 1:]):
            return a
    first = readings[0]
    return first[0], first[1], False


def _read_tooltip_stats_at(box, stats_only, cut):
    """Equipment stats from a whole tooltip, text taken as the pixels at least cut bright: (is_equipment,
    {stat: value}, checked).
    Numeric stats are {"value": 54} or, when the tooltip shows how this copy differs from the
    item's base, {"value": 54, "base": 55}. A stat line that won't parse is re-read from its own
    crop at other sizes; if it still won't, its text is kept under "_unread" and checked is False.
    checked is also False when a stat name isn't a known one or the numbers don't add up (e.g.
    "+54 (55 -1)" must satisfy 55 - 1 = 54)."""
    clean = box.copy()
    clean[box.max(axis=2) < cut] = (90, 50, 45)   # the tooltip is see-through: drop dim text behind it
    sep = stats_separator(box) if (STATS_ONLY if stats_only is None else stats_only) else None
    start = sep + 1 if sep is not None else 0   # (OCR only below the job-class bar: the stats)
    big = cv2.resize(clean[start:], None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    res, _ = stats_ocr(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
    lines = []   # [y_mid, y_top, y_bottom, [(x, text)]] in box pixels; words within 4px are one line
    for b, text, _ in sorted(res or [], key=lambda r: (r[0][0][1] + r[0][2][1]) / 2):
        top, bottom = (b[0][1] - 20) / 3 + start, (b[2][1] - 20) / 3 + start
        y = (top + bottom) / 2
        if lines and abs(y - lines[-1][0]) < 4:
            lines[-1][1], lines[-1][2] = min(lines[-1][1], top), max(lines[-1][2], bottom)
            lines[-1][3].append((b[0][0], text))
        else:
            lines.append([y, top, bottom, [(b[0][0], text)]])
    texts = [" ".join(t for x, t in sorted(words)).strip() for _, _, _, words in lines]
    # Equipment tooltips have the job-class bar; stats are listed under it.
    jobs = [i for i, t in enumerate(texts) if re.search(r"BEGINNER|WARRIOR|MAGICIAN|BOWMAN|THIEF", t)]
    if start:
        jobs = [-1]   # read from under the job-class bar: every line is a stat line
    if not jobs:
        # A box found without its top (over a pale background) has lost the job-class bar, but the
        # stats start with the "Type:" line: if that's in the box, so is every stat line (2026-10-09:
        # 18 items in a channel saved without their stats).
        types = [i for i, t in enumerate(texts) if (parse_stat_line(t) or (None,))[0] == "Type"]
        if not types:
            return False, {}, True
        jobs = [types[0] - 1]
    stats, checked = {}, True
    bullets, bullet_x = stat_bullet_rows(box, start) if start else ([], None)
    read_bullets = set()
    for i in range(jobs[0] + 1, len(lines)):
        if bullets:
            near = [c for c in bullets if abs(lines[i][0] - c) <= BULLET_LINE_TOL]
            if not near:
                continue   # no bullet: text behind the see-through box (chat, a shop's sign)
            read_bullets.add(near[0])
        parsed = parse_stat_line(texts[i])
        if parsed and not parsed[2]:
            # Re-read just this line at other sizes; keep the first reading that parses cleanly.
            _, top, bottom, _ = lines[i]
            strip = clean[max(0, int(top) - 3):int(bottom) + 4]
            for scale in (4, 2, 5):
                s_big = cv2.resize(strip, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                r2, _ = stats_ocr(cv2.copyMakeBorder(s_big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
                again = parse_stat_line(" ".join(t for _, t, _ in sorted(r2 or [], key=lambda r: r[0][0][0])))
                if again and again[2]:
                    parsed = again
                    break
        if parsed is None:
            continue   # description text
        key, value, ok = parsed
        if key == "Type":
            stats[key] = value   # the item's kind: the same for every copy, so set from the game data (read_page)
            continue
        if ok or key in TEXT_STATS:
            stats[key] = value
        else:
            stats.setdefault("_unread", []).append(texts[i])
        checked = checked and ok
    # A stat line the whole-box OCR missed (its letters lost against a bright background): read it
    # on its own.
    for c in bullets:
        if c in read_bullets:
            continue
        parsed = read_bullet_line(box, c, bullet_x)
        if parsed is None:
            stats.setdefault("_unread", []).append(f"(unread line at row {int(c)})")
            checked = False
            continue
        key, value, ok = parsed
        if key == "Type" or (ok and key not in stats):
            stats.setdefault(key, value)
        elif not ok:
            stats.setdefault("_unread", []).append(f"{key}: {value}")
        checked = checked and (ok or key == "Type")
    return True, stats, checked


def safe_file_part(v):
    return re.sub(r"[^\w-]+", "_", str(v)).strip("_")[:60]


# A tooltip's file name: time to the millisecond and the listing's slot (its position in the shop,
# from 0), then seller and item. Until 2026-10-09 it was <HHMMSS>_<seller>_<item>.png: two copies of
# an item in one shop hovered within a second shared one file (the second overwrote the first), and
# a later re-read could give one copy's tooltip to the other (scans 41, 409, 484, 752).
TOOLTIP_FILE = re.compile(r"(\d{6})_(\d{3})ms_slot(\d+)_([^_]*)_(.*?)(?:-\d+)?\.png")   # time, ms, slot, seller, item


def capture_path(kind, room=None, seller=None, item=None, what=None, slot=None):
    """Where a saved image goes:
        captures/<date>/ch<channel>-fm<room>/<time>_<seller>_rows.png   (and _title.png, _seller.png)
        captures/<date>/ch<channel>-fm<room>/<time>_room.png
        captures/<date>/ch<channel>-fm<room>/tooltips/<time>_<ms>ms_slot<slot>_<seller>_<item>.png
        captures/<date>/failed/<time>_<what>.png"""
    now = datetime.now()
    day = os.path.join(CAPTURE_DIR, f"{now:%Y-%m-%d}")
    safe = safe_file_part
    if kind == "failed":
        folder, name = os.path.join(day, "failed"), f"{now:%H%M%S}_{safe(what)}.png"
    else:
        folder = os.path.join(day, f"ch{CHANNEL}-fm{room if room is not None else 'unknown'}")
        if kind == "tooltip":
            folder = os.path.join(folder, "tooltips")
            name = f"{now:%H%M%S}_{now.microsecond // 1000:03d}ms_slot{slot}_{safe(seller)}_{safe(item)}.png"
        elif kind == "room":
            name = f"{now:%H%M%S}_room.png"
        else:   # rows, title
            name = f"{now:%H%M%S}_{safe(seller)}_{kind}.png"
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def save_tooltip_image(box, room, seller, name, slot):
    """Keep a whole hover tooltip (name, stats, description), as evidence for what was read. slot:
    the listing's position in the shop. Never overwrites a file (a re-hover of the same listing in
    the same millisecond gets a "-2" name). Returns the path."""
    if not (SAVE_SHOP_IMAGES or LEARN_TOOLTIPS):
        return None
    path = capture_path("tooltip", room, seller, item=name, slot=slot)
    k = 1
    while os.path.exists(path):
        k += 1
        path = re.sub(r"(-\d+)?\.png$", f"-{k}.png", path)
    cv2.imwrite(path, box)
    return path


def complete_name(cut_name, tooltip_name):
    """Combine a name the game cut off ("Two-handed Sword Attac...") with the full name from its
    tooltip. The row text keeps its spaces reliably; the bold tooltip font sometimes loses them,
    so keep the row's part and take only the missing ending from the tooltip, then restore
    spacing ("AttackScroll:Intermediate" -> "Attack Scroll: Intermediate")."""
    prefix = re.sub(r"(\.+|…)$", "", cut_name).rstrip()
    tail = re.sub(r"\s", "", prefix)[-4:].lower()
    tip = re.sub(r"\s", "", tooltip_name)
    i = tip.lower().find(tail, max(0, len(re.sub(r"\s", "", prefix)) - 8)) if tail else -1
    full = prefix + tip[i + len(tail):] if i >= 0 else tooltip_name
    full = re.sub(r":(?=\S)", ": ", full)
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", full)


def read_room(frame):
    """Free Market room number from the minimap title, or None if unreadable. The title is black
    text when the minimap is collapsed and white when expanded; keeping only those pixels also
    removes the yellow scrolling announcement that sometimes passes over it."""
    x0, y0, x1, y1 = MINIMAP_BOX
    area = frame[y0:y1, x0:x1]
    for mask in (area.max(axis=2) < 60, area.min(axis=2) > 190):
        clean = cv2.cvtColor(np.where(mask, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        m = re.search(r"Market\s*\W*\s*(\d+)", ocr_text(clean))
        if m:
            return int(m.group(1))
    return None


def read_room_live(hwnd, frame):
    """read_room on fresh frames until two readings agree (a misread room would make every shop in
    it look like a newly listed one to the sales history); None if they never do. Retrying also
    gets past the scrolling announcement when it covers the minimap title."""
    readings = []
    for k in range(6):
        if k:
            time.sleep(0.4)
            frame = grab(hwnd)
        room = read_room(frame)
        if room is not None and room in readings:
            return room
        readings.append(room)
    print(f"  warning: couldn't read the Free Market room from the minimap (readings: {readings})")
    return None


def name_ending(prefix, read):
    """The part of an OCR read of a full name that comes after the (exactly known) cut-off start,
    with the read's own spacing: "Two-lhanded Sword Atack Scroll: Intermediate" after
    "Two-handed Sword Attac" -> "k Scroll: Intermediate". None if the start can't be lined up."""
    squash = lambda s: re.sub(r"\s", "", s).lower()
    sp, sr_ = squash(prefix), squash(read)
    for n in range(min(6, len(sp)), 2, -1):   # line up on the last few letters of the start
        i = sr_.find(sp[-n:], max(0, len(sp) - n - 6))
        if i >= 0:
            cut_at = i + n   # in letters (spaces not counted); map back into the read
            seen = 0
            for k, c in enumerate(read):
                if seen == cut_at:
                    return read[k:]
                seen += not c.isspace()
            return ""
    return None


def complete_cut_name(it, line):
    """Fill in a name the list cut off ("Claw Attack Scroll: Interm...") from its tooltip title.
    The start is known exactly from the list; the ending is read by OCR at three sizes (OCR's
    slips change with size). All three agree: checked. Two agree: kept but flagged. Else the cut
    name stays, flagged."""
    prefix = re.sub(r"(\.+|…)$", "", it["item_name"]).rstrip()
    endings = []
    for scale in (2, 3, 4):
        big = cv2.resize(line, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        res, _ = ocr_small(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
        read = " ".join(r[1] for r in sorted(res or [], key=lambda r: r[0][0][0])).strip()
        ending = name_ending(prefix, read) if read else None
        # (keeps a leading space; drops punctuation OCR adds at the end, e.g. "Intermediate.")
        endings.append(re.sub(r"\s+", " ", ending).rstrip().rstrip(".,;:'") if ending else None)
    decide_cut_name(it, prefix, endings)


TITLE_SEARCH_UP = 10   # the title of a tooltip opening below the cursor (a taller strip found no more, 8x slower)


def complete_cut_name_from_screen(it, frame, cx, cy):
    """For a cut-off name whose tooltip box couldn't be found (over a dark background the see-through
    box isn't navy enough: 2026-10-09), read the strip under the cursor, where the tooltip's title
    is: only OCR lines that line up with the name's known start count."""
    prefix = re.sub(r"(\.+|…)$", "", it["item_name"]).rstrip()
    strip = frame[max(0, cy - TITLE_SEARCH_UP):cy + 70, max(0, cx - 40):cx + 460]
    endings = []
    for scale in (2, 3, 4):
        big = cv2.resize(strip, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        res, _ = ocr_small(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
        found = None
        # OCR can split a line into several boxes: join the boxes of each text line, left to right.
        lines = []
        for b, t, _ in sorted(res or [], key=lambda r: (r[0][0][1] + r[0][2][1]) / 2):
            y = (b[0][1] + b[2][1]) / 2
            if lines and abs(y - lines[-1][0]) < 6 * scale:
                lines[-1][1].append((b[0][0], t))
            else:
                lines.append([y, [(b[0][0], t)]])
        for _, words in lines:
            text = " ".join(t for _, t in sorted(words)).strip().lstrip("•·*. ")
            head = re.sub(r"\s", "", text).lower()[:len(re.sub(r"\s", "", prefix))]
            if re.search(r"(\.\.+|…)$", text):
                continue   # the cut-off list row itself, also inside the strip
            if difflib.SequenceMatcher(None, head, re.sub(r"\s", "", prefix).lower()).ratio() >= 0.8:
                found = name_ending(prefix, text)
                if found:
                    break
        endings.append(re.sub(r"\s+", " ", found).rstrip().rstrip(".,;:'") if found else None)
    decide_cut_name(it, prefix, endings)


def decide_cut_name(it, prefix, endings):
    """The full name from readings of a cut-off name's ending (see complete_cut_name). Verified
    (it["name_checked"] left True) only if the visible start was read exactly (name_checked True
    on the way in), and either every reading voted clearly for the same candidate, or all three
    spell the same ending and the result is a game item name (one of the candidates, if known).
    Until 2026-10-09 the crawler also verified any 2-of-3 result that was a game name (15 of 120
    re-checked cut names, the readings correlated) and a candidate vote with an unreadable third
    reading; OCR's 2 of 3 picks a wrong neighbour in sets like "Ticket to Construction Site
    B1/B2/B3"."""
    it["endings_read"] = [prefix + e for e in endings if e]   # for choosing among candidates if they disagree
    start_exact = bool(it.get("name_checked"))
    # Vote on the letters (spacing aside: "Greater" and " Greater" agree), then use the most
    # common spelling among the agreeing readings.
    candidates = it.get("candidates") or []
    if candidates:
        # The game list says which endings are possible ("Chaos", "Greater", "Intermediate",
        # "Lesser"): each reading votes for the one it's closest to, so OCR slips ("Greter",
        # "crll:") don't matter. Verified when every reading votes, clearly, for the same one.
        squash = lambda t: re.sub(r"\s", "", t).lower()
        picks = []
        for e in endings:
            if e:
                full = squash(prefix + e)
                score = {c: difflib.SequenceMatcher(None, full, squash(c)).ratio() for c in candidates}
                best = sorted(score, key=score.get, reverse=True)
                if len(best) == 1 or score[best[0]] - score[best[1]] >= 0.05:
                    picks.append(best[0])
        if len(picks) == len(endings) >= 3 and len(set(picks)) == 1:
            it["item_name"], it["name_checked"] = picks[0], start_exact
            return
    votes = Counter(re.sub(r"\s", "", e) for e in endings if e)
    letters, count = votes.most_common(1)[0] if votes else (None, 0)
    ending = Counter(e for e in endings if e and re.sub(r"\s", "", e) == letters).most_common(1)[0][0] if letters else None
    if count >= 2:
        name = complete_name(prefix + "...", prefix + ending)
        known_set = candidates or GAME_ITEMS
        spaced = re.sub(r":(?=\S)", ": ", prefix + ending)   # (complete_name drops the ending's own spaces: "60%")
        it["item_name"] = spaced if known_set and name not in known_set and spaced in known_set else name
    known = (it["item_name"] in candidates) if candidates else (not GAME_ITEMS or it["item_name"] in GAME_ITEMS)
    it["name_checked"] = start_exact and count >= 3 and known
    if not it["name_checked"]:
        print(f"  warning: full name of {prefix}... unverified (readings of the ending: {endings}"
              f"{'' if start_exact else '; its start is an OCR reading'}); saved {it['item_name']!r}")


ITEM_CATEGORIES = {}   # item_id -> category (Equip, Use, Etc, Setup, Cash, Pet), filled by load_game_items
ITEM_IS_CASH = {}     # item_id -> True for an NX (cash) item, filled by load_game_items (nx_trade, buyer.nx_blocked)
GAME_ITEMS_FROM = [None]   # the game data's stamp the game_items read in was built from (build_game_items.built_stamp)
GAME_ITEMS_GEN = [0]       # +1 each time game_items is read in again: lists made from it (buyer.traded) are made again
_CURRENT_TRIED = [None]    # the data's stamp game_items_current last built for (a failed build isn't tried every call)


def _built_stamp():
    """build_game_items.built_stamp(DB_PATH), read here (that module isn't imported at start: it needs wz_reader)."""
    try:
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            row = db.execute("SELECT stamp FROM game_items_stamp").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def load_game_items():
    """{name: [(item_id, has_stats, is_cash, stackable)]} from the game_items table (built from the
    game's data files by build_game_items.py). has_stats: non-NX equipment, whose stats differ
    between copies. stackable: not equipment or a pet (those are always one per listing)."""
    names = {}
    try:
        db = sqlite3.connect(DB_PATH)
        rows = db.execute("SELECT item_id, name, category, is_cash FROM game_items "
                          "WHERE sub_category IS NULL OR sub_category NOT IN ('Hair', 'Face', 'Skin')").fetchall()
    except sqlite3.OperationalError:
        return {}
    for item_id, name, category, is_cash in rows:
        ITEM_CATEGORIES[item_id] = category
        ITEM_IS_CASH[item_id] = bool(is_cash)
        names.setdefault(name, []).append((item_id, int(category == "Equip" and not is_cash), int(bool(is_cash)),
                                           int(category not in ("Equip", "Pet"))))
    return names


def reload_game_items():
    """Read game_items again into every table loaded from it at start (after build_game_items.refresh), in place:
    the modules holding them see the new ones."""
    ITEM_CATEGORIES.clear()
    ITEM_IS_CASH.clear()
    items = load_game_items()
    if not items:
        return   # (the table missing: keep what was loaded)
    GAME_ITEMS.clear()
    GAME_ITEMS.update(items)
    GAME_SORTED[:] = sorted(GAME_ITEMS)
    GAME_BY_GLYPHS.clear()
    for n in GAME_SORTED:
        GAME_BY_GLYPHS.setdefault(_glyphs(n), []).append(n)
    for table, load in ((UPGRADE_SLOTS, load_upgrade_slots), (ITEM_TYPES, load_item_types), (BASE_STATS, load_base_stats)):
        table.clear()
        table.update(load())
    GAME_ITEMS_FROM[0] = _built_stamp()
    GAME_ITEMS_GEN[0] += 1


def game_items_current(log=lambda s: print(s, flush=True)):
    """game_items built again from this display's game data when that is newer than what was read in, and read in
    everywhere (owner, 2026-12-14: "make sure traders can trade what scrapers send and all new items are automatically
    included": Brahma's table had 7,581 items, the other displays' 8,463, missing the 12-08 patch's 884 for 6 days
    since its runner rebuilt it only for a shop's unknown item, and its buyer turned down order 5103, an Ascetic Path at
    66,666 on a 209,999 fair, as "not an item we buy"). Once per change of the data files. True when read in again."""
    import build_game_items
    want = build_game_items.stamp_text()
    if want is None or want == GAME_ITEMS_FROM[0] or want == _CURRENT_TRIED[0]:
        return False
    _CURRENT_TRIED[0] = want
    if build_game_items.built_stamp(DB_PATH) != want:
        log(f"  game item data in {DB_PATH} not built from this display's game data as it is now: building it again "
            f"({build_game_items.DATA})")
        t0 = time.time()
        try:
            n = build_game_items.refresh(DB_PATH)
        except Exception as e:   # noqa: BLE001  (said; the table as it was is used)
            log(f"  ... the build failed: {type(e).__name__}: {e}")
            return False
        log(f"  game_items: {n} items ({time.time() - t0:.1f}s)")
    reload_game_items()
    return True


def require_game_data(log=lambda s: print(s, flush=True)):
    """Refuse to read shops without the game's item list: every name check (verified names, cut-off
    names completed, item ids, NX vs equipment) silently turns off without it, and nothing said so.
    A table missing or empty (a new display's market.db starts empty) is built first from this display's own game data
    and read in everywhere (build_game_items.refresh, as packet_shop after a game update), so the runner's first pass
    goes on (owner, 2026-12-03: "Yes, add it"; mini-4 :8 stopped every pass here until the table was built by hand and
    the runner started again, as it loaded the table once, and the keeper waits 10 min between restarts). A table built
    from older game data is built again first (game_items_current)."""
    if GAME_ITEMS:
        game_items_current(log)
        return
    import build_game_items
    if build_game_items.data_stamp() is not None:
        log(f"  no game item data in {DB_PATH}: building it from the game's data ({build_game_items.DATA})")
        t0 = time.time()
        try:
            n = build_game_items.refresh(DB_PATH)
        except Exception as e:   # noqa: BLE001  (said, then refused below)
            log(f"  ... the build failed: {type(e).__name__}: {e}")
        else:
            reload_game_items()
            log(f"  game_items: {n} items ({time.time() - t0:.1f}s)")
    if not GAME_ITEMS:
        raise RuntimeError(f"No game item data (the game_items table in {DB_PATH} is missing or empty, and no game data "
                           f"to build it from in {build_game_items.DATA}: install the game, or run "
                           "build_game_items.py): names can't be checked, so no shop is read")


STAT_COLUMNS = {"Weapon Attack": "weapon_attack", "Magic Attack": "magic_attack", "Weapon Def.": "weapon_def",
                "Magic Def.": "magic_def", "STR": "str", "DEX": "dex", "INT": "int", "LUK": "luk", "MaxHP": "max_hp",
                "MaxMP": "max_mp", "Accuracy": "accuracy", "Avoidability": "evasion", "Evasion": "evasion",
                "Speed": "speed", "Jump": "jump", "Critical Damage": "critical_damage", "Critical Rate": "critical_rate",
                "Knockback Chance": "knockback_chance"}
MISSING_STAT_MAX = 4   # a stat this small can roll down to 0, and the game doesn't show a 0 stat


def load_base_stats():
    """{name: {stat column: base value}} for regular (non-NX) equipment: names whose items (some
    names have several) all have the same base stats."""
    try:
        db = sqlite3.connect(DB_PATH)
        names = sorted(set(STAT_COLUMNS.values()))
        rows = db.execute(f"SELECT name, {', '.join(names)} FROM game_items WHERE category = 'Equip' AND is_cash = 0").fetchall()
    except sqlite3.OperationalError:
        return {}
    by_name = {}
    for r in rows:
        by_name.setdefault(r[0], set()).add(tuple(v or 0 for v in r[1:]))
    return {n: dict(zip(names, next(iter(v)))) for n, v in by_name.items() if len(v) == 1}


OCR_DIGIT_SLIPS = {"+": "4", "O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8", "Z": "2", "g": "9"}


def _seen_as(text, number):
    """True if OCR's text for a number is that number, allowing its known slips (bold "4" read as "+")."""
    t = re.sub(r"\s", "", text).lstrip("+")
    digits = str(number)
    return len(t) == len(digits) and all(c == d or OCR_DIGIT_SLIPS.get(c) == d for c, d in zip(t, digits))


def check_stats_against_game(name, stats):
    """Equipment stats checked against the game's base stats for the item. In the tooltip a stat
    shows its base value, or "+value (base +/-n)" when this copy differs; a stat whose value rolled
    down to 0 isn't shown. So: every base must be the game's, a value without a note must equal the
    game's, and a missing stat must be one that can be 0. A line OCR couldn't parse is filled in from
    the game when what OCR did see agrees (e.g. "Weapon Def.: +2+" for base 24: "+" is how OCR misreads
    a bold "4"). Returns (stats, ok); without game data for the item: (stats, None)."""
    base = BASE_STATS.get(name)
    if base is None:
        return stats, None
    stats, ok = dict(stats), True
    unread = []
    for line in stats.pop("_unread", []):
        parsed = parse_stat_line(line)
        if parsed and parsed[0] in TEXT_STATS and parsed[2] and parsed[0] not in stats:
            stats[parsed[0]] = parsed[1]   # e.g. "Attack Speed: Slow" with text from behind in front
            continue
        t = line.strip().lstrip("+•·*-':;. ").strip()
        for m in re.finditer(r"[+•·]", line):   # (background text in front: from the bullet on)
            cand = line[m.start():].strip().lstrip("+•·*-':;. ").strip()
            k = cand.partition(":")[0]
            if difflib.get_close_matches(re.sub(r"\W", "", k).lower(), [re.sub(r"\W", "", x).lower() for x in KNOWN_STATS], cutoff=0.75):
                t = cand
                break
        raw_key, _, raw_value = t.partition(":")
        squashed = {re.sub(r"\W", "", k).lower(): k for k in STAT_COLUMNS}
        close = difflib.get_close_matches(re.sub(r"\W", "", raw_key).lower(), squashed, n=1, cutoff=0.75)
        key = squashed[close[0]] if close else None
        if key is None and difflib.get_close_matches(re.sub(r"\W", "", raw_key).lower()[-4:], ["type"], cutoff=0.7):
            continue   # a garbled "Type" line: the type is set from the game data
        if key is None or key in stats:
            unread.append(line)
            continue
        game = base[STAT_COLUMNS[key]]
        m = re.fullmatch(r"\s*(\S+)\s*\(\s*(\d+)\s*([+-])\s*(\d+)\s*\)\s*\S{0,3}\s*", raw_value)   # (stray specks after)
        if m and int(m.group(2)) == game:
            value = game + int(m.group(4)) * (1 if m.group(3) == "+" else -1)
            if _seen_as(m.group(1), value):
                stats[key] = {"value": value, "base": game}
                continue
        elif not m and game and _seen_as(raw_value.split()[0] if raw_value.split() else "", game):
            stats[key] = {"value": game}   # (just the number: OCR can add text from behind after it)
            continue
        unread.append(line)
    # A line of text from behind the tooltip, with no stat's name in it, isn't a stat line. (One that
    # might hide a stat, e.g. "TLuk FMb: 3", stays unread.)
    names = [re.sub(r"\W", "", k).lower() for k in KNOWN_STATS if k != "Type"]
    unread = [u for u in unread if any(n in re.sub(r"\W", "", u).lower() for n in names)]
    if unread:
        stats["_unread"], ok = unread, False
    for key, v in stats.items():
        if key in STAT_COLUMNS and isinstance(v, dict):
            game = base[STAT_COLUMNS[key]]
            if v.get("base", v["value"]) != game and not (game == 0 and "base" not in v):
                ok = False   # (a stat the item doesn't have can come from a scroll: not checkable)
    shown = {STAT_COLUMNS[k] for k in stats if k in STAT_COLUMNS}
    if any(v > MISSING_STAT_MAX and col not in shown for col, v in base.items()):
        ok = False   # a stat that can't be 0 isn't there: a line wasn't read
    if UPGRADE_SLOTS.get(name, 0) > 0 and "Remaining Enhancements" not in stats:
        ok = False   # always the last line for items with upgrade slots: the tooltip was cut short
    left = stats.get("Remaining Enhancements")
    if isinstance(left, dict) and UPGRADE_SLOTS.get(name) and left["value"] > UPGRADE_SLOTS[name]:
        ok = False   # more slots left than the item has: misread (none of 51,953 verified readings, 2026-10-10)
    return stats, ok


def load_item_types():
    """{name: equipment type ("Dagger", "Hat", ...)} from game_items, for names with one type."""
    try:
        db = sqlite3.connect(DB_PATH)
        return dict(db.execute("SELECT name, MIN(item_type) FROM game_items WHERE category = 'Equip' "
                               "AND item_type IS NOT NULL GROUP BY name HAVING COUNT(DISTINCT item_type) = 1").fetchall())
    except sqlite3.OperationalError:
        return {}


def load_upgrade_slots():
    """{name: most upgrade slots any item of that name has} from game_items."""
    try:
        db = sqlite3.connect(DB_PATH)
        return dict(db.execute("SELECT name, MAX(upgrade_slots) FROM game_items WHERE category = 'Equip' "
                               "GROUP BY name HAVING MAX(upgrade_slots) > 0").fetchall())
    except sqlite3.OperationalError:
        return {}


def _glyphs(name):
    return name.strip().replace("I", "l")


GAME_BY_GLYPHS = {}   # game names keyed by what they look like in the list font (filled with GAME_ITEMS)


def game_name_same_glyphs(name):
    """The game item name that looks exactly like name in the list font (I/l, end spaces), if one does."""
    found = GAME_BY_GLYPHS.get(_glyphs(name), [])
    return found[0] if len(found) == 1 else None


def game_names_starting(prefix):
    """Game item names that start with prefix."""
    prefix = prefix.replace("''", '"')   # (as set_game_item: the font's double quote read as two apostrophes)
    i = bisect.bisect_left(GAME_SORTED, prefix)
    out = []
    while i < len(GAME_SORTED) and GAME_SORTED[i].startswith(prefix):
        out.append(GAME_SORTED[i])
        i += 1
    return out


def nx_unknown(it):
    """True if the item's name is an NX item (every game item of that name is cash) whose tooltip hasn't been read
    for nx_trade yet (owner, 2026-10-13: each NX item hovered once, to know if it's untradable after a transaction)."""
    entries = GAME_ITEMS.get(it.get("item_name") or "", [])
    return bool(entries) and all(e[2] for e in entries) and any(nx_trade.status(e[0]) is None for e in entries)


def set_game_item(it):
    """Fill in it["item_id"] when its name is a known game item. A few names belong to several ids
    (e.g. "Leaf" is an Etc drop, an NX face accessory and a pair of gloves), so narrow them down
    by what was seen: stats in the tooltip (non-NX equipment) or a hover with none (not that), and
    more than one for sale (stackable, so not equipment). If several still fit, take the non-NX
    one; it["item_id_checked"] is False only if those left differ in category."""
    if it.get("item_name") and "''" in it["item_name"]:
        # (the shop font's double quote reads as two apostrophes: Black ''Hit Me'' Shirt, 41 listings from 2026-11-11, is
        # the game's Black "Hit Me" Shirt)
        it["item_name"] = it["item_name"].replace("''", '"')
    entries = sorted(GAME_ITEMS.get(it["item_name"], []))
    if not entries:
        it["item_id"], it["item_id_checked"] = None, False
        return
    fit = entries
    if it.get("stats"):
        fit = [e for e in fit if e[1]] or fit
    elif it.get("has_stats") is False:   # hovered: no stats
        fit = [e for e in fit if not e[1]] or fit
    if (it.get("quantity") or 0) > 1:
        fit = [e for e in fit if e[3]] or fit
    # The non-NX one when there is one (owner, 2026-10-10: which of the same-named items it is doesn't
    # matter, only NX or not); and the item is settled when all that still fit are classified alike (NX or
    # not, and category): two NX "White Label Ring"s, two "Blue Potion"s.
    pick = [e for e in fit if not e[2]] or fit
    it["item_id"] = pick[0][0]
    # Verified only for a verified name: an unverified one may be a neighbour's (8 listings had
    # name_checked 0 but item_id_checked 1, 2026-10-09).
    it["item_id_checked"] = bool(it.get("name_checked")) and len({ITEM_CATEGORIES.get(e[0]) for e in pick}) == 1


def check_against_game(it):
    """Confirm, complete or correct a name read from the list using the game's item names.
    - exact game name: verified if it was read exactly (an OCR guess stays unverified)
    - cut-off name whose visible start fits exactly one game name: completed (no hover needed)
    - a name read without "..." that is the start of several game names is taken as cut off (OCR
      can drop the dots)
    - otherwise a close misread is snapped to the closest game name, but stays flagged.
    Sets it["candidates"] for cut-off names that fit several game names."""
    name = it["item_name"]
    it["candidates"] = None
    if not GAME_ITEMS:
        return
    longer = [n for n in game_names_starting(name.strip()) if n != name.strip()] if name.strip() else []
    if re.search(r"(\.+|…)$", name):
        prefix = re.sub(r"(\.+|…)$", "", name).rstrip()
        candidates = game_names_starting(prefix)
        if len(candidates) == 1:
            it["item_name"] = candidates[0]   # keeps name_checked: verified if the start was read exactly
        elif not candidates:
            it["name_checked"] = False   # no game item starts like this: can't be verified
        elif candidates:
            it["candidates"] = candidates
    elif name in GAME_ITEMS and (it["name_checked"] or not longer):
        # Verified only if read exactly: until 2026-10-09 an OCR guess that happened to be a game
        # name was marked verified here, but many names are a word or a letter apart ("Black
        # Sneak" / "Black Sneak Pants", "Garnet" / "Garnet Ore", DEF / DEX, HP / MP, Shirt / Skirt).
        pass
    elif longer and (len(longer) >= 2 or name.strip() in GAME_ITEMS):
        # The start of several game names, without "...": OCR dropped the dots of a cut-off name
        # (2026-10-09: "Overall Armor LUK Scroll:" was snapped to "...: Chaos"; it was "...: Greater").
        # Read it as cut off: the hover's tooltip tells which (unverified, the start being OCR's).
        it["name_checked"] = False
        it["item_name"] = name.strip() + "..."
        it["candidates"] = game_names_starting(name.strip())
        print(f"  note: {name!r} is the start of {len(it['candidates'])} game item names; read as cut off (flagged)")
    elif longer:
        # The start of exactly one game name: that one, with the dots lost; flagged.
        it["name_checked"] = False
        it["item_name"] = longer[0]
        print(f"  note: {name!r} is not a game item name; saved as the one it starts, {longer[0]!r} (flagged)")
    elif game_name_same_glyphs(name):
        # The same letters as a game name, once the two things this font can't show are allowed
        # for: capital I and lowercase l are the same glyph, and spaces at the ends are invisible.
        it["item_name"] = game_name_same_glyphs(name)
    else:
        # Not a game item name: a misread (snap to the closest game name) or an item this game
        # version doesn't have. Either way it can't be verified, so it's flagged.
        it["name_checked"] = False
        if len(game_names_starting(name.rstrip())) > 1:
            # The start of several game names, the rest (and the "...") hidden: cut off, so it's
            # hovered for the whole name. (Snapped, 'Overall Armor INT Scroll:' became the shortest
            # of them, '...: Chaos', 2026-10-09.)
            it["item_name"] = name.rstrip() + "..."
            return check_against_game(it)
        close = difflib.get_close_matches(name, GAME_SORTED, n=2, cutoff=0.88)
        if close:
            ratio = lambda n: difflib.SequenceMatcher(None, name, n).ratio()
            if len(close) == 1 or ratio(close[0]) - ratio(close[1]) >= 0.04:
                print(f"  note: {name!r} is not a game item name; saved as the closest one, {close[0]!r} (flagged)")
                it["item_name"] = close[0]
    set_game_item(it)


def park_cursor(hwnd, anchor):
    """Move the cursor off the item list (the game draws its cursor into screenshots, and it would
    cover the rows): onto the scrollbar's track near its top, away from the down-arrow button (never
    clicked: pages turn with the mouse wheel only, which works there, so turning pages needs no
    movement). The hand, drawn down-right of its point, hides only the top ~35 rows of the track;
    the thumb's lower end, which says whether there's more below, stays visible."""
    left, top, _, _ = client_rect(hwnd)
    x, y = park_spot(anchor)
    if rush():   # (a buy trip: anywhere on the track between its arrows, PARK_TRACK_MARGIN clear of them)
        x, y = x + random.randint(-2, 2), anchor[1] + random.randint(SCROLL_TRACK[0] + PARK_TRACK_MARGIN,
                                                                     SCROLL_TRACK[1] - PARK_TRACK_MARGIN)
    else:
        x, y = x + random.randint(-2, 2), y + random.randint(-1, 2)
    move_mouse(left + x, top + y)
    time.sleep(random.uniform(0.02, 0.06))


# A buy trip parks anywhere on the scrollbar's track, not always at its top (owner, 2026-11-30: "you can place it on the
# scroll bar anywhere between the up and down arrow. only placing it at the top right is too narrow"). The buy path
# reads no thumb (the server's list gives the slot, a page turn is seen in the rows), and the game draws the hand there
# over the thumb as well: 139 of 139 fast-buy shops at the top spot, which the first page's thumb covers, showed it.
# A scraper's read and our own store keep the top spot: their thumb_position needs the thumb's lower end in view.
PARK_TRACK_MARGIN = 8   # px kept clear of the up and down arrows (the track's ends, SCROLL_TRACK)


def park_spot(anchor):
    """Where the cursor waits while a shop is read: on the scrollbar track, near its top."""
    return anchor[0] + SCROLL_DOWN[0], anchor[1] + SCROLL_TRACK[0] + 14


def parked_at(anchor, x, y):
    """True when the cursor (client point x, y) is where park_cursor leaves it: at park_spot, or on a buy trip anywhere
    on the track between its arrows."""
    px, py = park_spot(anchor)
    if abs(x - px) <= 4 and abs(y - py) <= 4:
        return True
    return rush() and abs(x - px) <= 4 and anchor[1] + SCROLL_TRACK[0] <= y <= anchor[1] + SCROLL_TRACK[1]


# The game draws its own cursor (a white hand) into its picture, a moment after the mouse moves: the
# first screenshot after parking still showed it elsewhere in 2 of 4 shops (2026-10-09), and a list
# read in such a moment had the cursor and the tooltip of the row under it over the rows (desk2:
# "Hat Accuracy Scroll: In DCOII"). The palm only: over the scrollbar's thumb the hand is drawn a
# few pixels further left with another finger (and arrows).
CURSOR_HAND = cv2.imread(os.path.join(ROOT, "templates", "cursor_hand.png"), cv2.IMREAD_UNCHANGED)
CURSOR_HAND_POINT = (2, 6)   # the cursor's point in that picture
CURSOR_SEARCH = 6   # pixels around the cursor's point to look for the hand
CURSOR_MIN_MATCH = 0.9   # share of the palm's pixels exactly as drawn: 0.95-1.0 where it is, at most 0.13 elsewhere
CURSOR_WAIT_S = 1.5   # how long to wait for the game to draw the cursor where it was moved


def cursor_point(hwnd):
    """Where the mouse is, in the game's client coordinates."""
    left, top, _, _ = client_rect(hwnd)
    x, y = gio.cursor_pos()
    return x - left, y - top


def cursor_drawn_at(frame, x, y):
    """True if this screenshot shows the game's cursor at client point (x, y): the game has caught up
    with the mouse, so what it shows is for the cursor being there (the tooltip of the row under it,
    or none at all when it's parked off the list)."""
    tpl, mask = CURSOR_HAND[..., :3].astype(np.int16), CURSOR_HAND[..., 3] > 0
    th, tw = mask.shape
    best = 0.0
    for dy in range(-CURSOR_SEARCH, CURSOR_SEARCH + 1):
        for dx in range(-CURSOR_SEARCH, CURSOR_SEARCH + 1):
            x0, y0 = x - CURSOR_HAND_POINT[0] + dx, y - CURSOR_HAND_POINT[1] + dy
            if x0 < 0 or y0 < 0 or x0 + tw > frame.shape[1] or y0 + th > frame.shape[0]:
                continue
            win = frame[y0:y0 + th, x0:x0 + tw].astype(np.int16)
            best = max(best, float((np.abs(win - tpl).max(axis=2) <= 3)[mask].mean()))
    return best >= CURSOR_MIN_MATCH


def parked_screen(hwnd, anchor):
    """A screenshot with the cursor parked off the item list, as the game shows it (see CURSOR_HAND):
    the list is read only from such a screenshot, never while the cursor or a tooltip could still be
    over its rows. Parks the cursor again if the game hasn't drawn it there in CURSOR_WAIT_S.
    (frame, anchor, parked); parked is False if it never showed (then frame is the last screenshot)."""
    frame, found = None, anchor
    for attempt in range(2):
        if attempt:
            park_cursor(hwnd, found or anchor)
        end = time.time() + CURSOR_WAIT_S
        while time.time() < end:
            frame = grab(hwnd)
            found = find_anchor(frame)
            if found is not None and cursor_drawn_at(frame, *cursor_point(hwnd)):
                return frame, found, True
            time.sleep(0.05)
    print("  warning: the game didn't show the cursor parked off the item list")
    return frame, found or anchor, False


def park_cursor_away(hwnd, anchor):
    """(The old way: a random spot near the scrollbar, off the list and buttons.)"""
    left, top, width, height = client_rect(hwnd)
    cx, cy = anchor[0] + SCROLL_DOWN[0], anchor[1] + (SCROLL_TRACK[0] + SCROLL_TRACK[1]) // 2
    while True:
        angle = random.uniform(0, 2 * math.pi)
        dist = random.uniform(*PARK_RADIUS)
        x, y = int(cx + dist * math.cos(angle)), int(cy + dist * math.sin(angle))
        on_screen = 5 <= x <= width - 5 and 5 <= y <= height - 80   # stay above the bottom status bar
        over_list = anchor[0] + ROW_X0 - 5 <= x <= anchor[0] + SCROLL_DOWN[0] + 12 and anchor[1] + ROW_TOP - 5 <= y <= anchor[1] + 340
        over_buttons = anchor[0] - 5 <= x <= anchor[0] + 90 and anchor[1] - 5 <= y <= anchor[1] + 75
        if on_screen and not over_list and not over_buttons:
            break
    move_mouse(left + x, top + y)
    time.sleep(random.uniform(0.06, 0.25))


# The scrollbar's thumb and an empty row of its track, as the game draws them (exact pixels, the
# columns of the crop in thumb_position; from captures/2026-10-09/failed/211220_*.png, the same in
# 185043_*.png with the thumb at the bottom).
THUMB_IMG = cv2.imread(os.path.join(ROOT, "templates", "scroll_thumb.png")).astype(np.int16)
# The same thumb lit up, as the game draws it while the cursor is over the scrollbar (parked on its track:
# the cursor shows as a red up-down arrow). Same outline, lighter blues: from 2026-10-10's
# failed/003019_onepage_verti.png, where only the normal one was known and every lit thumb read "unknown"
# (the first run after the audit fixes left multi-page shops incomplete). Either one places the thumb.
THUMB_IMGS = (THUMB_IMG, cv2.imread(os.path.join(ROOT, "templates", "scroll_thumb_lit.png")).astype(np.int16))
TRACK_ROW = cv2.imread(os.path.join(ROOT, "templates", "scroll_track.png")).astype(np.int16)[0]
THUMB_TOL = 3   # the game's pixels are exact; allow a little
THUMB_MIN_SEEN = 60   # pixels of the thumb (of 350) that must show to place it (the parked cursor hides
                      # its right part when it's at the top: ~146 still show)
THUMB_MIN_MATCH = 0.9   # of those, this share must be exactly the thumb's
CURSOR_MARGIN = 3   # extra pixels around the cursor's drawn area (CURSOR_SIZE) treated as hidden


def thumb_position(frame, anchor, cursor=None):
    """(state, offset): where the item list's scrollbar thumb is. state "above" (more items below),
    "bottom", "none" (the track is all visible and has no thumb) or "unknown" (no thumb seen, and
    something other than the track is drawn over it, e.g. a tooltip); offset: the thumb's top row
    in the track, or None. The thumb is recognised by its own exact pixels within the track only.
    cursor: the cursor's point (client coordinates), whose drawn hand is left out of the comparison.
    (Until 2026-10-09 any blue-ish row counted as thumb: a tooltip's navy over the track's lower end
    read as "at the bottom", and 138+ shops were saved, as complete, with only their first page.)"""
    ax, ay = anchor
    x0, y0 = ax + SCROLL_DOWN[0] - 7, ay + SCROLL_TRACK[0]
    track = frame[y0:ay + SCROLL_TRACK[1], x0:x0 + THUMB_IMG.shape[1]].astype(np.int16)
    n, th = track.shape[0], THUMB_IMG.shape[0]
    visible = np.ones(track.shape[:2], bool)
    if cursor is not None:
        cx, cy = cursor[0] - x0, cursor[1] - y0
        visible[max(0, cy - CURSOR_SIZE[2] - CURSOR_MARGIN):max(0, cy + CURSOR_SIZE[3] + CURSOR_MARGIN),
                max(0, cx - CURSOR_SIZE[0] - CURSOR_MARGIN):max(0, cx + CURSOR_SIZE[1] + CURSOR_MARGIN)] = False
    background = np.abs(track - TRACK_ROW).max(axis=2) <= THUMB_TOL
    best = None
    for t in range(n - th + 1):
        seen = visible[t:t + th]
        k = int(seen.sum())
        if k < THUMB_MIN_SEEN:
            continue
        match = max(int(((np.abs(track[t:t + th] - img).max(axis=2) <= THUMB_TOL) & seen).sum()) for img in THUMB_IMGS)
        if match >= THUMB_MIN_MATCH * k and (best is None or match / k > best[1]):
            best = (t, match / k)
    if best is not None:
        return ("bottom" if best[0] >= n - th else "above"), best[0]
    if (~background & visible).any():
        return "unknown", None
    return "none", None


LIST_CLEAR_WAIT_S = 1.5   # how long to wait for a tooltip over the item list to go away


def tooltip_over_list(frame, anchor):
    """True if a tooltip box (its dark navy, as find_tooltip looks for it) covers part of the item
    list or its scrollbar track. Item pictures are smaller than this and the thumb's blues aren't
    navy enough (blue only 34 over green)."""
    ax, ay = anchor
    area = np.ascontiguousarray(frame[max(0, ay + ROW_TOP):ay + ROW_TOP + VISIBLE_ROWS * ROW_H,
                                      max(0, ax + ROW_X0):ax + SCROLL_DOWN[0] + 8])
    b, g, r = cv2.split(area)
    brightest = cv2.max(cv2.max(b, g), r)
    navy = ((cv2.subtract(b, r) > TOOLTIP_NAVY_B_OVER_R) & (cv2.subtract(b, g) > TOOLTIP_NAVY_B_OVER_G)
            & (brightest < 170)).astype(np.uint8)
    navy = cv2.morphologyEx(navy, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(navy)
    return any(s[2] >= 40 and s[3] >= 12 and s[4] >= 400 and s[4] >= 0.5 * s[2] * s[3] for s in stats[1:n])


def page_signature(rows):
    """What a page of the list shows, to tell pages apart: per row None (empty) or (name line, price
    line, quantity, sold), the lines read exactly (None where a line doesn't read, see exact_lines)."""
    sig = []
    for r in rows:
        if is_empty_row(r):
            sig.append(None)
            continue
        sold = row_is_sold(r)
        sig.append((*exact_lines(r), 0 if sold else read_quantity(r), sold))
    return sig


def compare_pages(a, b):
    """"different" if two page signatures show other text (a line read exactly on both differs, or a
    row is empty on one only), "same" if every row reads exactly the same (text, quantity, sold),
    else "unknown" (a line that doesn't read, or only a quantity or sold mark differs: something drawn
    over a row could do that). Pictures aren't compared: until 2026-10-09 pages were compared by mean
    pixel difference (< 8), and rows differing only in price or quantity differ by as little as 0.06,
    while a tooltip going away differs by more."""
    if len(a) != len(b):
        return "different"
    differ = unknown = False
    for x, y in zip(a, b):
        if (x is None) != (y is None):
            differ = True
        elif x is None:
            continue
        else:
            for p, q in zip(x[:2], y[:2]):
                if p is None or q is None:
                    unknown = True
                elif p != q:
                    differ = True
            if x[2:] != y[2:]:
                unknown = True
    return "different" if differ else "unknown" if unknown else "same"


def judge_scroll(sig_before, sig_after, thumb_before, thumb_after, at_top=False):
    """Did turning the page move the list? "scrolled", "not scrolled" or "unknown", from evidence an
    overlay can't fake: the thumb's position when it's seen both times (it moves at least ~18 rows a
    page); otherwise the text read exactly on the page (a different line: moved; the same text with no
    thumb on a clear track both times: didn't move). The same text with the thumb not seen could be a
    bulk seller's next page of identical rows: unknown.
    at_top: the page before was the first (a shop opens at the top of its list): the thumb was at the
    top even when the parked cursor hid it (2026-10-10, FPMage "oops all ryden": page 1's thumb hidden,
    then seen at the bottom, the pages alike; the scan was left incomplete)."""
    (state_b, off_b), (state_a, off_a) = thumb_before, thumb_after
    if state_b == "none" and state_a == "none":
        # No thumb on a clear track, before and after: the list fits on one page and can't scroll, whatever
        # the rows read (2026-10-10, Realtalk: 6 items, a row that didn't read exactly made it "unknown").
        return "not scrolled"
    if at_top and off_b is None and state_b == "unknown":
        off_b = 0
    if off_b is not None and off_a is not None:
        return "scrolled" if off_a > off_b else "not scrolled" if off_a == off_b else "unknown"
    content = compare_pages(sig_before, sig_after)
    if content == "different":
        return "scrolled"
    return "unknown"


def previous_listings(db, seller, channel=None, room=None):
    """{slot: listing} from this seller's latest fully read scan (in this room and channel when there is
    one, as sales.previous_scan: a seller can have two shops open at once), to reuse what an earlier
    hover read about the same listing (same slot, name and price = the same physical item). save_scan
    un-verifies what was reused if the shop turns out to have been relisted since."""
    if db is None:
        return {}
    prev = None
    for here, args in (("AND channel IS ? AND room IS ? ", (channel, room)), ("", ())):
        prev = db.execute(f"SELECT id, shop_title FROM scans WHERE seller = ? COLLATE NOCASE {here}AND excluded IS NULL "
                          "AND complete IS NOT 0 ORDER BY id DESC LIMIT 1", (seller, *args)).fetchone()
        if prev:
            break
    if not prev:
        return {}
    slots = {r[0]: {"item_name": r[1], "price": r[2], "name_checked": r[3],
                    "stats": json.loads(r[4]) if r[4] else None, "stats_checked": r[5], "listing_id": r[6],
                    "quantity": r[7], "bundle_size": r[8], "sold": r[9]}
             for r in db.execute("SELECT position, item_name, price, name_checked, stats, stats_checked, id, "
                                 "quantity, bundle_size, sold FROM listings WHERE scan_id = ?", (prev[0],))}
    slots["title"] = prev[1]
    return slots


def scroll_list_down(hwnd, anchor, pages=1):
    """One notch of the mouse wheel: moves the list exactly one page (the scroll arrow sometimes
    moved two, so it's never clicked). The cursor stays parked on the scrollbar track, where the
    wheel works. pages: that many notches at once (a buy order whose slot the server's list gave)."""
    left, top, _, _ = client_rect(hwnd)
    cx, cy = gio.cursor_pos()
    if not parked_at(anchor, cx - left, cy - top):
        park_cursor(hwnd, anchor)   # (it's normally already there: parked when the shop opened)
    require_game_in_front()
    gio.wheel_down(pages)


def scroll_list_up(hwnd, anchor):
    """One notch of the wheel up: the list one page back (a buy order bought out of the list's order:
    room_crawler.buy_in_shop, the most profitable first)."""
    left, top, _, _ = client_rect(hwnd)
    cx, cy = gio.cursor_pos()
    if not parked_at(anchor, cx - left, cy - top):
        park_cursor(hwnd, anchor)
    require_game_in_front()
    gio.wheel_up()


class ScanInterrupted(Exception):
    """scan_live stopped part way: SCAN_INTERRUPT said a buy order waits (the shop isn't saved)."""


SCAN_INTERRUPT = None   # the money account's crawl (room_crawler): a function, True when a buy order waits: stop reading
                        # the shop now, mid-list (owner, 2026-10-12: "stop the buyer scraper bot mid shop")


def _check_interrupt():
    if SCAN_INTERRUPT is not None and SCAN_INTERRUPT():
        raise ScanInterrupted()


def scan_live(hwnd, room=None, db=None):
    """Scroll through the open shop and return {title, title_checked, title_img, seller, room,
    items, rows_img}. Pass room when it's already known (it's the same for every shop in a room)
    to skip reading it. Pass db to reuse full names read by hovering in this seller's
    previous scan."""
    require_game_data()
    started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    bring_to_front(hwnd)
    anchor = None
    for _ in range(45):   # the game can take a moment to come to the front
        time.sleep(0.05)
        frame = grab(hwnd)
        anchor = find_anchor(frame)
        if anchor:
            break
    if anchor is None:
        raise RuntimeError("No shop window found on screen")
    # The game draws its own cursor into the picture; if it's resting on the item list (e.g. where
    # the shop's sign was double-clicked) it corrupts what's read. Park it off the list first, and
    # read the list from a screenshot that shows it parked (then clear_view waits out a tooltip left
    # over the list, before the first page is judged).
    park_cursor(hwnd, anchor)
    frame, anchor, _ = parked_screen(hwnd, anchor)

    def cursor_point():
        """The cursor's point in client coordinates (its drawn hand is left out of the scrollbar check)."""
        left, top, _, _ = client_rect(hwnd)
        x, y = gio.cursor_pos()
        return x - left, y - top

    def clear_view():
        """A fresh screenshot with nothing over the item list: the cursor parked on the scrollbar
        track (it may still be where the sign was double-clicked, or on the last item hovered), then
        up to LIST_CLEAR_WAIT_S for a tooltip over the list to go away (one over the track made the
        scrollbar read "at the bottom": 2026-10-09). Updates frame and anchor; returns the
        scrollbar's (state, offset), "unknown" while something still covers the track."""
        nonlocal frame, anchor
        cx, cy = cursor_point()
        if not parked_at(anchor, cx, cy):
            park_cursor(hwnd, anchor)
        deadline, seen = time.time() + LIST_CLEAR_WAIT_S, False
        while True:
            f = grab(hwnd)
            a = find_anchor(f)
            if a is not None:
                frame, anchor = f, a
                if not tooltip_over_list(f, a):
                    if seen:
                        print("  note: a tooltip over the item list went away; reading on", flush=True)
                    break
                seen = True
            if time.time() >= deadline:
                print(f"  note: a tooltip stayed over the item list for {LIST_CLEAR_WAIT_S}s; "
                      "what the scrollbar shows is not trusted", flush=True)
                break
            time.sleep(0.1)
        return thumb_position(frame, anchor, cursor_point())

    def rows_differ(a, b):
        """Any row with more than a few pixels clearly changed (a digit of a price is ~20)."""
        return any(x.shape != y.shape or int((np.abs(x.astype(np.int16) - y).max(axis=2) > 40).sum()) > 8
                   for x, y in zip(a, b))

    def next_page(rows):
        """Turn one page (one wheel notch), wait for the list to redraw, and look again with nothing
        over it: (rows, scrollbar (state, offset)). Whether it moved is for judge_scroll to say."""
        nonlocal anchor, frame
        scroll_list_down(hwnd, anchor)
        prev = None
        for _ in range(25):   # up to ~1.25 s for the game to redraw
            time.sleep(0.05)
            f = grab(hwnd)
            found = find_anchor(f)   # re-find the window in case it moved
            if found is None:
                continue
            anchor, frame = found, f
            new = row_images(f, anchor)
            if (rows_differ(rows, new) and prev is not None and not rows_differ(prev, new)
                    and cursor_drawn_at(f, *cursor_point())):
                break   # changed, the same on two grabs in a row (done drawing), and the cursor shown parked
            prev = new
        thumb = clear_view()
        return row_images(frame, anchor), thumb

    def read_page(rows, first_slot):
        """Parse a page's rows, then hover items to read what the list can't show: full names the
        game cut off ("..."), and equipment stats. Not hovered: items known (from an earlier hover)
        to have no stats, and listings seen in this seller's previous scan (same slot, name and
        price), whose full name is reused (equipment is still hovered for its stats)."""
        ref = frame   # the page's screenshot (cursor parked, no tooltip): what's behind each tooltip
        page = parse_rows(rows)
        for it in page:
            p = previous.get(first_slot + it["position"])
            shown = re.sub(r"(\.+|…)$", "", it["item_name"]).rstrip()
            if not (p and p["price"] == it["price"] and p["bundle_size"] == it["bundle_size"]
                    and (p["item_name"] == it["item_name"] or p["item_name"].startswith(shown))
                    and (it["sold"] or not p["sold"])
                    and (it["sold"] or p["quantity"] is None or it["quantity"] is None or it["quantity"] <= p["quantity"])):
                same_listing["so_far"] = False   # something changed: relisted (or a new seller)
        to_hover = []   # (item, its name is cut off)
        for it in page:   # empty rows only come at the end, so position = row on this page
            it["stats"], it["stats_checked"], it["has_stats"] = None, None, None
            check_against_game(it)
            cut = re.search(r"(\.+|…)$", it["item_name"])   # still cut off: the game list didn't settle it
            prev = previous.get(first_slot + it["position"])
            shown = re.sub(r"(\.+|…)$", "", it["item_name"]).rstrip()   # the visible start, if cut off
            # (A cut-off name is reused only while the whole shop so far is exactly as last scan: after
            # a relist, the same start and price could be a different item, so it's hovered instead.)
            if (REUSE_PREVIOUS and not LEARN_TOOLTIPS and prev and prev["name_checked"] and prev["price"] == it["price"]
                    and (prev["item_name"] == it["item_name"] or (cut and same_listing["so_far"] and prev["item_name"].startswith(shown)))):
                # The same listing as last scan: reuse its full name.
                it["reused"] = {"listing_id": prev["listing_id"], "name": bool(cut), "stats": False}
                it["item_name"], it["name_checked"], cut = prev["item_name"], True, None
                game = GAME_ITEMS.get(it["item_name"])
                known_kind = max(e[1] for e in game) if game else ITEM_KINDS.get(it["item_name"])
                if known_kind == 1 and same_listing["so_far"] and prev["stats"] and prev["stats_checked"]:
                    # Equipment, and the whole shop so far (title, every slot's item, price and
                    # bundle; no quantity up, no sold item back) is exactly as last scan: the same
                    # listing, so the same copy. If the rest of the list shows a relist after all,
                    # save_scan marks these stats unverified and the next visit hovers them again.
                    it["stats"], it["stats_checked"], it["has_stats"] = prev["stats"], prev["stats_checked"], True
                    it["reused"]["stats"] = True
                if (known_kind != 1 or it["reused"]["stats"]) and not nx_unknown(it):
                    set_game_item(it)
                    continue   # nothing left to read by hovering
            # Does it have stats that differ per copy? The game data knows; otherwise an earlier hover.
            game = GAME_ITEMS.get(it["item_name"])
            kind = max(e[1] for e in game) if game else ITEM_KINDS.get(it["item_name"])   # None: unknown
            # Learning mode hovers everything, to collect whole tooltips.
            if not (cut or LEARN_TOOLTIPS or kind is None or kind == 1 or nx_unknown(it)):
                continue
            if not (HOVER_EQUIPMENT or LEARN_TOOLTIPS):
                # Equipment (owner, 2026-10-11): not hovered, only when every game item it could be is regular
                # equipment: a cut-off name that could also be a scroll or an NX item, or a name shared with an NX
                # item (Black Cat Gloves, Red Headband, Rose, ...: the hover tells them apart), is hovered as before.
                names = (it.get("candidates") or game_names_starting(shown)) if cut else [it["item_name"]]
                sold = HOVER_SOLD_EQUIPMENT and it["sold"] and (it["price"] is None or it["price"] >= HOVER_SOLD_MIN_PRICE)
                if names and not sold and all(n in GAME_ITEMS and all(e[1] == 1 for e in GAME_ITEMS[n]) for n in names):
                    if cut:
                        it["name_checked"] = False   # (several equipment names fit: which one isn't known)
                    set_game_item(it)
                    continue
            it["start_exact"] = bool(cut) and bool(it["name_checked"])   # (its start read exactly: finish_stats)
            to_hover.append((it, cut))

        def hover(it, band=None):
            """Point at the item's row and wait for its tooltip: (title line, box, (x, y)) or None.
            band "upper"/"lower" points at that half of the row (a re-hover puts the tooltip
            somewhere else than last time)."""
            left, top, _, _ = client_rect(hwnd)
            # Anywhere on the item's row, like a person would point at it.
            hx = anchor[0] + TEXT_X0 + random.randint(5, 120)
            dy = {"upper": (3, 14), "lower": (20, 32)}.get(band, (4, 30))
            hy = anchor[1] + ROW_TOP + it["position"] * ROW_H + random.randint(*dy)
            glide_to(left + hx, top + hy)   # (gliding even on a FAST buy order trip: no tooltip for a jump)
            it["hovered_at"] = (hx, hy)
            return wait_for_tooltip(hx, hy)

        def wait_for_tooltip(hx, hy):
            """A short human pause, then the tooltip as soon as two grabs in a row show it the same
            (fully drawn), from screenshots that show the game's cursor on the item (until the game
            catches up with the mouse, a tooltip on screen is the previous item's); None if none
            shows up."""
            time.sleep(random.uniform(*TOOLTIP_MIN_WAIT))
            last, deadline = None, time.time() + TOOLTIP_TIMEOUT
            while time.time() < deadline:
                f = grab(hwnd)
                found = read_tooltip(f, hx, hy, ref) if cursor_drawn_at(f, hx, hy) else None
                if found is not None:
                    if last is not None and found[1].shape == last[1].shape and same_image(found[1], last[1]):
                        return found + ((hx, hy),)
                    last = found
                time.sleep(0.04)
            return None if last is None else last + ((hx, hy),)

        # Hover the items one after another; each tooltip's stats (and, for a full name, its title
        # line, see other_item) are read in the background (STATS_POOL) while the cursor moves on.
        page_names = [x["item_name"] for x in page]

        def submit(it, cut, found):
            """Background readings of a tooltip: (stats, title text or None)."""
            stats = STATS_POOL.submit(read_tooltip_stats, found[1])
            title = None if cut or found[0] is None else STATS_POOL.submit(tooltip_title_text, found[0])
            return stats, title

        def other_item(it, title):
            """The other listed item a tooltip's title shows instead of this row's, or None (see
            tooltip_shows_other_item). Until 2026-10-09 nothing checked that the tooltip read was the
            hovered row's: for a full name its title was never compared with the row."""
            return None if title is None else tooltip_shows_other_item(title.result(), it["item_name"], page_names)

        pending = []
        for it, cut in to_hover:
            _check_interrupt()
            found = hover(it)
            pending.append((it, cut, found, *(submit(it, cut, found) if found is not None else (None, None))))

        # Before leaving the page: collect the readings. A tooltip that came out without what's
        # needed (the title line for a cut-off name, or stats down to their last line; a tooltip
        # over a pale background can be found without its top or bottom), or whose title is another
        # listed item's, is hovered again and read on the spot until it's complete.
        for it, cut, found, future, title in pending:
            result, stats = (found[:2], future) if found is not None else (None, None)
            tries = 0
            while (result is None or (cut and result[0] is None) or not shows_last_stat_line(it["item_name"], result[1])
                   or other_item(it, title)) and tries < MAX_REHOVERS:
                tries += 1
                why = ("no tooltip" if result is None else "name line hidden" if cut and result[0] is None
                       else f"its tooltip shows {other_item(it, title)!r}" if other_item(it, title) else "stats cut off")
                print(f"  re-hovering {it['item_name']!r} ({why})", flush=True)
                again = hover(it, "lower" if tries % 2 else "upper")
                if again is None:
                    continue
                if (result is None or other_item(it, title) or (again[0] is not None and result[0] is None)
                        or (shows_last_stat_line(it["item_name"], again[1]) and not shows_last_stat_line(it["item_name"], result[1]))):
                    result, (stats, title) = again[:2], submit(it, cut, again)
            if result is not None and other_item(it, title):
                # Still another item's tooltip: its stats aren't this listing's.
                print(f"  warning: the tooltip of {it['item_name']!r} shows {other_item(it, title)!r}; "
                      "its stats are not used")
                save_tooltip_image(result[1], room, seller, it["item_name"] + "_OTHER", first_slot + it["position"])
                if per_copy_stats(it["item_name"]):
                    flag_missing_stats(it, "the tooltip was another item's")
                continue
            start_exact = bool(it["name_checked"])   # (a cut name's visible start read exactly)
            if result is None:
                path = capture_path("failed", what=f"tooltip_{seller}_{it['item_name']}")
                now = grab(hwnd)   # (the cursor is still on this item, from its last hover)
                cv2.imwrite(path, now)
                print(f"  warning: couldn't read the tooltip of {it['item_name']!r}; screenshot: {path}")
                if cut and it.get("candidates") and it.get("hovered_at"):
                    # The box wasn't found, but its title can still be read off the screen.
                    complete_cut_name_from_screen(it, now, *it["hovered_at"])
                    if it["name_checked"] and it["item_name"] in GAME_ITEMS:
                        print(f"  ... read its title off the screen instead: {it['item_name']!r}")
                        set_game_item(it)
                        continue
                if cut:
                    it["name_checked"] = False
                elif per_copy_stats(it["item_name"]):
                    flag_missing_stats(it, "no tooltip")
                continue
            line, box = result
            save_tooltip_image(box, room, seller, it["item_name"], first_slot + it["position"])
            if not cut and nx_unknown(it):   # (an NX item read once: untradable after a transaction or not, nx_trade.py)
                ids = [e[0] for e in GAME_ITEMS.get(it["item_name"], []) if e[2]]
                bad = nx_trade.learn(ids, it["item_name"], box, f"ch{CHANNEL} fm{room} {seller}")
                print(f"  NX {it['item_name']!r}: " + ("UNTRADABLE after a transaction: never bought" if bad else
                                                      "no 'untradable' line: tradable"), flush=True)
            if cut and line is None:
                print(f"  warning: couldn't find the name line in the tooltip of {it['item_name']!r}; name left unverified")
                it["name_checked"] = False
            elif cut:
                cut_name = it["item_name"]
                complete_cut_name(it, line)
                verified = lambda: it["name_checked"] and it["item_name"] in GAME_ITEMS
                # The best reading so far: verified, else a game name (flagged), else anything.
                rank = lambda: 2 if verified() else 1 if it["item_name"] in GAME_ITEMS else 0
                best = (rank(), it["item_name"], it["name_checked"], it.get("endings_read"))
                tries = 0
                # (A start read by OCR can't be verified however often it's hovered: only an
                # unreadable ending is worth another hover then.)
                while (it.get("candidates") and tries < MAX_REHOVERS
                       and (it["item_name"] not in GAME_ITEMS or (start_exact and not verified()))):
                    # The title line gave no full name, or not a verified one: the box can be found
                    # narrower than the tooltip (a pale background beside it) and cut the name's
                    # ending off (2026-10-09). Hover again: the new tooltip's title, else the title
                    # read off the screen under the cursor, which doesn't depend on finding the box's edges.
                    tries += 1
                    print(f"  re-hovering {cut_name!r} (name ending {'unread' if it['item_name'] not in GAME_ITEMS else 'unverified'})", flush=True)
                    again = hover(it, "lower" if tries % 2 else "upper")
                    if again is not None and again[0] is not None:
                        it["item_name"], it["name_checked"] = cut_name, start_exact
                        complete_cut_name(it, again[0])
                    if not verified():
                        it["item_name"], it["name_checked"] = cut_name, start_exact
                        complete_cut_name_from_screen(it, grab(hwnd), *it["hovered_at"])
                        if verified():
                            print(f"  ... read its title off the screen instead: {it['item_name']!r}")
                    if rank() > best[0]:
                        best = (rank(), it["item_name"], it["name_checked"], it.get("endings_read"))
                _, it["item_name"], it["name_checked"], it["endings_read"] = best
                if verified():
                    # (decide_cut_name verified it: the start read exactly, and the ending three
                    # times the same, or every reading voting for one of the names it can be)
                    if tries:   # (after an "unverified" warning from the first reading)
                        print(f"  ... re-hover read it: {it['item_name']!r} (checked)")
                elif it["item_name"] in GAME_ITEMS:
                    it["name_checked"] = False   # (a game name, from readings that didn't all agree: flagged)
                elif it.get("candidates") and it.get("endings_read"):
                    # The readings didn't agree: take the game name that's closest to them (e.g.
                    # "croll:Greater" / "crll:Great" -> "...Scroll: Greater"), still flagged.
                    # (With no readings at all there's nothing to be closest to: the cut-off name
                    # stays as it was, instead of an arbitrary pick.)
                    readings = it["endings_read"]
                    closeness = lambda n: sum(difflib.SequenceMatcher(None, re.sub(r"\s", "", r).lower(),
                                                                      re.sub(r"\s", "", n).lower()).ratio() for r in readings)
                    closest = max(it["candidates"], key=closeness)
                    print(f"  note: {it['item_name']!r} is not a game item; saved the closest that fits, {closest!r} (flagged)")
                    it["item_name"], it["name_checked"] = closest, False
                set_game_item(it)
            # The stats are still being read in the background: finish this item once the whole shop
            # has been read (finish_stats), instead of waiting here before turning the page.
            deferred.append((it, stats))
        if BUY_HOOK is not None:
            # This page's equipment stats first (read in the background since their hover): the buy check prices an
            # equipment copy by its stats (equip_value.py, owner 2026-10-11). Finished here instead of at the end.
            for d_it, future in deferred:
                if not d_it.get("stats_done") and any(d_it is p for p in page):
                    finish_stats(d_it, future)
                    d_it["stats_done"] = True
            # The buy check, while this page is still shown (names completed above; buyer.on_page). A buy changes the
            # page (a row grey, or a quantity lower): then the page as it is now is what the next page turn is
            # judged against (bought_here), not the rows read before it. (What's saved is the page as read.)
            try:
                # (a star or bullet set as one item at its price, as save_scan and the packet path have it: per star
                #  against a fair per set, any set was a buy, audit 2026-11-29; copies, the page stays as read)
                if BUY_HOOK([sales.one_set(dict(p)) for p in page], first_slot, hwnd, anchor, seller, room):
                    bought_here["page_changed"] = True
            except Exception as e:   # a failed check never stops the reading of the shop
                print(f"  warning: buy check failed: {type(e).__name__}: {e}", flush=True)
        return page

    bought_here = {"page_changed": False}

    def after_buy(rows, sig, thumb):
        """(rows, signature, scrollbar) of the page shown, looked at again if a buy was tried on it."""
        if not bought_here["page_changed"]:
            return rows, sig, thumb
        bought_here["page_changed"] = False
        thumb = clear_view()   # (the cursor back on the scrollbar track, any message box gone)
        rows = row_images(frame, anchor)
        return rows, page_signature(rows), thumb

    def finish_stats(it, future):
        """An item's equipment stats (they differ between copies, so they matter for price), from its
        tooltip read in the background."""
        is_equipment, stats, stats_ok = future.result()
        if is_equipment and re.search(r"(\.+|…)$", it["item_name"]) and it.get("candidates") and it.get("start_exact"):
            # A cut name its tooltip's title didn't settle (it wraps onto two lines: "Orihalcon Master /
            # Sergeant Kilt", 2026-10-10): of the game names starting that way, the one of the type its
            # stats show ("Type: Bottom"; the Sergeant is a top, the Kilt a bottom).
            fits = [c for c in it["candidates"] if ITEM_TYPES.get(c) and ITEM_TYPES.get(c) == stats.get("Type")]
            if len(fits) == 1:
                print(f"  ... its stats' type ({stats['Type']}) settles {it['item_name']!r}: {fits[0]!r}")
                it["item_name"], it["name_checked"] = fits[0], True
        if is_equipment and ITEM_TYPES.get(it["item_name"]):
            stats["Type"] = ITEM_TYPES[it["item_name"]]   # (OCR reads e.g. "Dagger" as "[ayyel")
        if is_equipment:
            stats, game_ok = check_stats_against_game(it["item_name"], stats)
            if game_ok is not None:
                stats_ok = game_ok   # the game's base stats decide (they also repaired what they could)
        if not stats_complete(it["item_name"], stats):
            stats_ok = False   # cut off: the lines below the last one read are missing
        it["has_stats"] = any(isinstance(v, dict) for v in stats.values())
        if it["has_stats"]:
            it["stats"], it["stats_checked"] = stats, stats_ok
            if not stats_ok:
                print(f"  warning: stats of {it['item_name']!r} unverified: {stats}")
        elif per_copy_stats(it["item_name"]):
            flag_missing_stats(it, "the tooltip showed none (cut off above them)")
        set_game_item(it)   # stats or none tells NX and regular versions of a name apart
        if it["name_checked"]:
            ITEM_KINDS[it["item_name"]] = int(it["has_stats"])

    # The game draws its own cursor into the picture; if it's resting on the item list (e.g. where
    # the shop's sign was double-clicked) it corrupts what's read, and the item under it shows its
    # tooltip over the list (and the scrollbar). Park it on the scrollbar's track and let any
    # tooltip go before reading anything.
    thumb = clear_view()
    if room is None:
        room = read_room_live(hwnd, frame)
    title, seller, title_checked, title_img, seller_checked, seller_img = read_header(frame, anchor)
    global CURRENT_TITLE, CURRENT_SELLER_ID
    CURRENT_TITLE = title
    CURRENT_SELLER_ID = None   # (the screen doesn't show it: an order from this read is found by its title)
    for _ in range(4):
        # Something drawn over the name box for a moment (a notification icon, an effect) hides
        # letters: look again before settling for an unverified name.
        if seller_checked:
            break
        time.sleep(0.3)
        f = grab(hwnd)
        a = find_anchor(f)
        if a is not None:
            again = read_header(f, a)
            if again[4]:
                seller, seller_checked, seller_img = again[1], True, again[5]
    previous = previous_listings(db, seller, CHANNEL, room)
    deferred = []   # (item, its tooltip's stats being read in the background): finished at the end
    # Stays True while everything read matches this seller's previous scan (see read_page).
    same_listing = {"so_far": bool(previous) and REUSE_PREVIOUS and not LEARN_TOOLTIPS
                    and sales._norm(previous.get("title")) == sales._norm(title)}
    text_x = TEXT_X0 - ROW_X0

    def row_text(r):
        """A row's two lines read exactly (None for a line that doesn't)."""
        return font_reader.read_line(r[1:20, text_x:TEXT_END], FONT), font_reader.read_line(r[21:38, text_x:TEXT_END], FONT)

    def readable(r):
        # (exact_lines, not row_text: a tooltip over a line can make its letters vanish and still read)
        return is_empty_row(r) or None not in exact_lines(r)

    def settle(rows):
        """Rows that don't read exactly may have something drawn over them for a moment (effects;
        the cursor and the tooltip of the row under it, 2026-10-09: GeeZ's first row hovered, its
        tooltip over five rows' prices): take the page again from a fresh screenshot that shows the
        cursor parked, up to 3 times, if it's still the same page: every row that read reads the
        same. (Not "looks the same": where a tooltip went away the rows that did read look different
        too, and comparing pictures turned every fresh screenshot down; desk2 then read "Hat
        Accuracy Scroll: In DCOII" from under a tooltip.)"""
        nonlocal frame, anchor
        for k_try in range(3):
            bad = [k for k, r in enumerate(rows) if not readable(r)]
            if not bad:
                break
            if k_try == 0:
                park_cursor(hwnd, anchor)
            time.sleep(0.25)
            f, a, _ = parked_screen(hwnd, anchor)
            fresh = row_images(f, a)
            if len(fresh) != len(rows) or any(row_text(rows[k]) != row_text(fresh[k]) for k in range(len(rows)) if k not in bad):
                continue
            rows, frame, anchor = fresh, f, a
        return rows

    rows = settle(row_images(frame, anchor))
    collected = list(rows)
    items = read_page(rows, 0)
    sig = page_signature(rows)
    rows, sig, thumb = after_buy(rows, sig, thumb)
    # Turn pages until the end of the list is confirmed: an empty row, the scrollbar's thumb (seen
    # clearly, see thumb_position) at the bottom, or a page turn that verifiably didn't move the list
    # (judge_scroll). Anything else (the thumb says more below but the list won't move, or it can't be
    # told whether it moved) leaves the scan incomplete: saved, but left out of the sales history.
    # (2026-10-09: a tooltip over the scrollbar read as "at the bottom", and 138+ shops were saved
    # complete with their first 6 items; then a one-page shop whose first screenshot had a tooltip
    # "changed" when the tooltip went, and its 6 listings were read twice, scan 569.)
    end, short = None, None   # how the end was confirmed / why it wasn't
    pages = 1
    while True:
        _check_interrupt()
        if any(is_empty_row(r) for r in rows):
            end = "an empty row"
            break
        if thumb[0] == "bottom" and pages > 1:
            end = "the scrollbar at the bottom"
            break
        if pages >= MAX_PAGES:
            short = f"still more after {MAX_PAGES} pages"
            break
        # (On the first page, a full list whose scrollbar doesn't show more below is either exactly 6
        # items or a scrollbar not read: turn the page to see.)
        new, new_thumb = next_page(rows)
        new_sig = page_signature(new)
        verdict = judge_scroll(sig, new_sig, thumb, new_thumb, at_top=pages == 1)
        for _ in range(2):   # the wheel notch didn't register (the thumb, seen both times, didn't move): again
            if verdict != "not scrolled" or thumb[0] != "above":
                break
            print("  note: the list didn't move; turning the page again", flush=True)
            new, new_thumb = next_page(rows)
            new_sig = page_signature(new)
            verdict = judge_scroll(sig, new_sig, thumb, new_thumb, at_top=pages == 1)
        if verdict == "not scrolled":
            if thumb[0] == "bottom" or (thumb[0] == "none" and pages == 1):
                end = f"a page turn that didn't move the list (scrollbar {thumb[0]})"
                if pages == 1:
                    print(f"  note: one page: turning it didn't move the list (scrollbar {thumb[0]} -> {new_thumb[0]})", flush=True)
            else:   # the thumb shows more below, or no thumb past the first page: something's wrong
                short = f"the list didn't move, but the scrollbar shows {thumb[0]!r}"
            break
        if verdict == "unknown":
            short = f"couldn't tell whether the list moved (scrollbar {thumb[0]} -> {new_thumb[0]}, page {compare_pages(sig, new_sig)})"
            path = capture_path("failed", what=f"scroll_unknown_{seller}")
            cv2.imwrite(path, frame)
            print(f"  note: {short}; screenshot: {path}", flush=True)
            break
        # (On page 1 "unknown" is the usual answer, not worth a note: the cursor waits on the track's top,
        # where page 1's thumb is, and its hand and red arrow hide most of it; 2026-10-10. A thumb read
        # as "bottom" or "none" that the list then contradicts is worth a look.)
        if thumb[0] in ("bottom", "none"):
            path = capture_path("failed", what=f"onepage_{seller}")
            cv2.imwrite(path, frame)
            print(f"  note: the scrollbar showed no more items ({thumb[0]}), but the list moved: reading on; "
                  f"screenshot: {path}", flush=True)
        new = settle(new)
        collected.extend(new)
        items += read_page(new, len(items))
        rows, sig, thumb = after_buy(new, page_signature(new), new_thumb)
        pages += 1
    for i, it in enumerate(items):
        it["position"] = i
    for it, future in deferred:
        if not it.pop("stats_done", False):   # (done already for the buy check)
            finish_stats(it, future)

    # Read to the end of the list? A shop read only partly would look like a relisted shop to the
    # sales history, so it's marked and left out of it.
    complete = end is not None
    unreadable = [it["position"] + 1 for it in items if not it["item_name"] or it["price"] is None]
    if unreadable:
        print(f"  warning: rows {unreadable} couldn't be read; this scan is left out of the sales history")
        complete = False
    doubtful = [it["position"] + 1 for it in items if it.get("quantity_doubtful")]
    if doubtful:
        # (No column flags a quantity: the whole scan is left out instead. Never seen in 8,577 rows.)
        print(f"  warning: the quantities of rows {doubtful} may be missing a digit; this scan is left out of "
              "the sales history")
        complete = False
    if not complete and short:
        print(f"  warning: couldn't confirm the end of the list ({short}; {len(items)} items read); "
              "this scan is saved but left out of the sales history")
    seller, seller_checked, seller_img = confirm_seller(hwnd, seller, seller_checked, seller_img)
    # The name box as the game drew it (colour), so a name can be read again later with what's
    # known then, cover included (the saved seller line keeps only the white letters).
    seller_box = crop(frame, anchor, SELLER_BOX).copy()
    return {"title": title, "seller_box_img": seller_box, "title_checked": title_checked, "title_img": title_img, "seller": seller,
            "seller_checked": seller_checked, "seller_img": seller_img,
            "room": room, "items": items, "rows_img": np.vstack(collected), "complete": complete,
            "started_at": started_at}


SELLER_CONFIRM_TRIES = 5


def confirm_seller(hwnd, seller, checked, img):
    """A seller name counts as verified only when two screenshots read it exactly the same.
    Animated effects (sparkles from the seller's character) are drawn over the name box now and
    then, and their pure-white specks were once read as letters ("Mambaout" read as "MaImbia0",
    2026-10-09). The first reading is from when the shop opened; this reads it again from the screen
    now (the list was read in between, so the effects have moved), and more times if they differ."""
    readings = [seller] if checked else []
    for k in range(SELLER_CONFIRM_TRIES):
        if k:
            time.sleep(0.25)
        f = grab(hwnd)
        a = find_anchor(f)
        if a is None:
            continue
        again = read_header(f, a)
        if again[4]:
            if again[1] in readings:
                if again[1] != seller:
                    print(f"  seller read as {seller!r} at first, but {again[1]!r} twice since; using {again[1]!r}")
                return again[1], True, again[5]
            readings.append(again[1])
    print(f"  warning: the seller's name didn't read the same twice ({readings or [seller]}); saved unverified")
    return seller, False, img


def scan_image(path):
    frame = cv2.imread(path)
    anchor = find_anchor(frame)
    if anchor is None:
        raise RuntimeError("No shop window found in image")
    title, seller = read_header(frame, anchor)[:2]
    return title, seller, read_room(frame), parse_rows(row_images(frame, anchor))


# ---------- storage ----------

def open_db():
    require_game_data()   # (before a crawl moves anything)
    db = sqlite3.connect(DB_PATH)
    # WAL (kept in the file): the uploader's reads (sync_client, every minute, ~10 s) no longer hold up the crawler's
    # writes; with the default journal a shop stayed open up to ~6 s while its scan waited to be saved (2026-10-11).
    db.execute("PRAGMA journal_mode=WAL")
    schema.ensure(db)
    ensure_reuse_columns(db)
    import sync_client
    sync_client.ensure_change_log(db)   # (the uploader then compares only what changed: owner, 2026-10-18)
    ITEM_KINDS.update(db.execute("SELECT item_name, has_stats FROM item_kinds"))
    return db


def ensure_reuse_columns(db):
    """listings.reused_name / reused_stats: 1 if that listing's full name / stats were copied from the
    seller's previous scan (reused_from) instead of read in this one, 0 if read here, NULL for rows
    saved before 2026-10-09 (unverify_stale_reuse works those out)."""
    have = {r[1] for r in db.execute("PRAGMA table_info(listings)")}
    missing = [col for col in ("reused_name", "reused_stats") if col not in have]
    for col in missing:
        db.execute(f"ALTER TABLE listings ADD COLUMN {col} INTEGER")
    if missing:
        db.commit()


def _copied_name_legacy(row, images):
    """For a listing saved before reused_name existed: was its name copied (True) or read in its own
    scan? Only a cut-off name was ever copied. Re-read from the scan's saved rows image: an exact
    reading that is the whole name means it was read; a cut-off one, another name, or none (no image,
    unreadable row) counts as copied (when in doubt, unverify)."""
    path = row["image_path"]
    if path not in images:
        images.clear()
        images[path] = cv2.imread(path) if path and os.path.exists(path) else None
    im = images[path]
    if im is None or (row["position"] + 1) * ROW_TEXT_H > im.shape[0]:
        return True
    shown = exact_lines(im[row["position"] * ROW_TEXT_H:(row["position"] + 1) * ROW_TEXT_H])[0]
    return shown is None or bool(re.search(r"(\.+|…)$", shown)) or _glyphs(shown) != _glyphs(row["item_name"])


def unverify_stale_reuse(db, scan_ids=None):
    """Un-verify names and stats copied from a seller's previous scan (read_page reuses them while a
    shop looks unchanged) where that copy no longer holds: the listing's scan doesn't continue the
    source's session (session_note not 'continues', or another session), the source scan is no longer
    usable (complete = 0, excluded), or the source listing itself is no longer verified or now says
    something else. save_scan did this once, at save time; nothing looked again after rebuilds or later
    corrections (2026-10-09: 109 copied stats and 30 copied names still verified in scans that no longer
    continued their source). For rows saved before the reused_name / reused_stats columns, works out
    which fields were copied (stats equal to the source's; a cut-off name, see _copied_name_legacy) and
    records it. A copy of a copy loses its verification with its source (passes repeat until nothing
    changes). scan_ids: only those scans (default all). Doesn't commit. Returns {"names": n,
    "stats": n, "scans": {scan ids changed}}."""
    ensure_reuse_columns(db)
    out = {"names": 0, "stats": 0, "scans": set()}
    for _ in range(20):
        before = (out["names"], out["stats"])
        _unverify_stale_reuse_pass(db, scan_ids, out)
        if (out["names"], out["stats"]) == before:
            break
    return out


def _unverify_stale_reuse_pass(db, scan_ids, out):
    where = "" if scan_ids is None else f" AND l.scan_id IN ({','.join(str(int(s)) for s in scan_ids)})"
    db_rf = db.row_factory
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute(f"""SELECT l.id, l.scan_id, l.position, l.item_name, l.stats, l.name_checked, l.stats_checked,
                                     l.reused_name, l.reused_stats, s.session_note, s.session_id, s.image_path,
                                     o.item_name AS src_name, o.stats AS src_stats, o.name_checked AS src_name_checked,
                                     o.stats_checked AS src_stats_checked, os.complete AS src_complete,
                                     os.excluded AS src_excluded, os.session_id AS src_session, o.id AS src_id
                              FROM listings l JOIN scans s ON s.id = l.scan_id
                              LEFT JOIN listings o ON o.id = l.reused_from
                              LEFT JOIN scans os ON os.id = o.scan_id
                              WHERE l.reused_from IS NOT NULL{where}
                              ORDER BY l.scan_id, l.position""").fetchall()
    finally:
        db.row_factory = db_rf
    images = {}
    for r in rows:
        name_copied, stats_copied = r["reused_name"], r["reused_stats"]
        if name_copied is None or stats_copied is None:   # saved before the columns: work it out once
            if stats_copied is None:
                stats_copied = int(bool(r["stats"]) and (r["src_id"] is None or r["stats"] == r["src_stats"]))
            if name_copied is None:
                name_copied = int(_copied_name_legacy(r, images))
            db.execute("UPDATE listings SET reused_name = ?, reused_stats = ? WHERE id = ?",
                       (name_copied, stats_copied, r["id"]))
        if not ((name_copied and r["name_checked"]) or (stats_copied and r["stats_checked"])):
            continue
        holds = (r["src_id"] is not None and r["session_note"] == "continues" and r["src_complete"] != 0
                 and r["src_excluded"] is None and r["session_id"] is not None and r["src_session"] == r["session_id"])
        if name_copied and r["name_checked"] and not (holds and r["src_name_checked"] and r["src_name"] == r["item_name"]):
            db.execute("UPDATE listings SET name_checked = 0, item_id_checked = 0 WHERE id = ?", (r["id"],))
            out["names"] += 1
            out["scans"].add(r["scan_id"])
        if stats_copied and r["stats_checked"] and not (holds and r["src_stats_checked"] and r["src_stats"] == r["stats"]):
            db.execute("UPDATE listings SET stats_checked = 0 WHERE id = ?", (r["id"],))
            out["stats"] += 1
            out["scans"].add(r["scan_id"])
    return out


def save_scan(db, scan):
    """Store a scan (from scan_live) and its row and title images, and record the sales seen since
    this seller's last scan (sales.py) in the same transaction; returns those sales."""
    now = datetime.now().astimezone()
    title, seller, room, items = scan["title"], scan["seller"], scan["room"], scan["items"]
    for it in items:
        sales.one_set(it)   # (a star or bullet set: one item at its price, owner 2026-11-19)
    image_path = title_path = None   # (none from the crawl's packet-driven visits: no screenshot, packet_shop.scan)
    if scan.get("rows_img") is not None and SAVE_SHOP_IMAGES:
        image_path = capture_path("rows", room, seller)
        cv2.imwrite(image_path, scan["rows_img"])
    if scan.get("title_img") is not None and SAVE_SHOP_IMAGES:
        title_path = capture_path("title", room, seller)
        cv2.imwrite(title_path, scan["title_img"])
    seller_path = None
    if scan.get("seller_img") is not None and SAVE_SHOP_IMAGES:
        seller_path = capture_path("seller", room, seller)
        cv2.imwrite(seller_path, scan["seller_img"])
        if scan.get("seller_box_img") is not None:
            cv2.imwrite(seller_path.replace("_seller.png", "_sellerbox.png"), scan["seller_box_img"])
    cur = db.execute(
        "INSERT INTO scans (scanned_at, channel, room, seller, shop_title, image_path, title_checked, title_image, "
        "sign_x, sign_y, crawl_id, complete, started_at, seller_checked, seller_image, source, seller_id, shop_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (now.isoformat(timespec="seconds"), CHANNEL, room, seller, title, image_path,
         int(scan["title_checked"]), title_path, *(scan.get("sign") or (None, None)), scan.get("crawl_id"),
         int(scan.get("complete", True)), scan.get("started_at"),
         None if scan.get("seller_checked") is None else int(scan["seller_checked"]), seller_path,
         scan.get("source"), scan.get("seller_id"), scan.get("shop_id")))
    scan_id = cur.lastrowid
    ensure_reuse_columns(db)
    db.executemany(
        "INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, raw_price, "
        "name_checked, stats, stats_checked, item_id, price_checked, reused_from, item_id_checked, "
        "reused_name, reused_stats, listed_quantity, serial, upgrades, expires_at, tag, pet_name, pet_level) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(scan_id, it["position"], it["item_name"], it["quantity"], it["bundle_size"], it["price"],
          int(it["sold"]), it["raw_price"], int(it["name_checked"]),
          json.dumps(it["stats"]) if it.get("stats") else None,
          None if it.get("stats_checked") is None else int(it["stats_checked"]), it.get("item_id"),
          int(it.get("price_checked", False)), (it.get("reused") or {}).get("listing_id"),
          int(bool(it.get("item_id_checked"))),
          *((int(it["reused"]["name"]), int(it["reused"]["stats"])) if it.get("reused") else (None, None)),
          *(it.get(k) for k in ("listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name", "pet_level")))
         for it in items])
    db.executemany("INSERT OR REPLACE INTO item_kinds (item_name, has_stats) VALUES (?, ?)",
                   [(it["item_name"], int(it["has_stats"])) for it in items
                    if it.get("has_stats") is not None and it["name_checked"]])
    if scan.get("seller_checked"):
        # Character names are unique whatever their capitals: earlier scans that saved this seller
        # with other capitals (OCR, before names were read exactly) get the exact spelling.
        for table in ("scans", "sales"):
            db.execute(f"UPDATE {table} SET seller = ? WHERE seller = ? COLLATE NOCASE AND seller != ?",
                       (seller, seller, seller))
    events = sales.record_for_scan(db, scan_id)   # also works out whether the shop was relisted
    # A full name or stats copied from the previous scan (instead of hovering) belong to the same
    # listing only if the shop wasn't relisted in between. If it was, they're no longer verified
    # (the next visit hovers them again), and the sales are worked out again with that. Copies in
    # earlier scans are looked at again too: recording this scan can leave one of them no longer
    # continuing its source (e.g. its source scan excluded as misread).
    note = db.execute("SELECT session_note FROM scans WHERE id = ?", (scan_id,)).fetchone()[0]
    # Only the scans recording this one can affect: this seller's (any spelling), and this room's of the last day (a
    # misread seller name's scan excluded as misread). The whole database took ~0.7 s per shop and growing
    # (2026-10-11); reverify.py --apply still looks at every scan.
    related = [r[0] for r in db.execute(
        "SELECT id FROM scans WHERE seller = ? COLLATE NOCASE OR (channel IS ? AND room IS ? "
        "AND julianday(scanned_at) >= julianday('now') - 1)", (seller, CHANNEL, room))]
    stale = unverify_stale_reuse(db, related)
    if scan_id in stale["scans"]:
        print(f"  note: the shop was relisted ({note}); names/stats copied from the last scan are marked unverified")
        events = sales.record_for_scan(db, scan_id)
    if stale["scans"] - {scan_id}:
        print(f"  note: copied names/stats un-verified in earlier scans {sorted(stale['scans'] - {scan_id})} "
              "(their source no longer holds); their sales' flags update at the next sales rebuild (reverify.py)")
    db.commit()
    return events


# ---------- main ----------

def print_shop(title, seller, room, items):
    print(f"Channel {CHANNEL}  Free Market {room}  Shop: {title!r}  Seller: {seller!r}  Items: {len(items)}")
    for it in items:
        price = f"{it['price']:,}" if it["price"] is not None else "?"
        flag = "  SOLD" if it["sold"] else ""
        print(f"  {it['position']:>3}. {it['item_name']:<30} qty {it['quantity']}  "
              f"{it['bundle_size']} for {price} mesos{flag}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", help="parse a saved screenshot instead of the live game")
    ap.add_argument("--unverify-stale-reuse", action="store_true",
                    help="un-verify copied names/stats whose source no longer holds (see unverify_stale_reuse); "
                         "with --apply it's saved, then rebuild the sales (python sales.py --rebuild)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--db", default=DB_PATH, help="the database (default market.db)")
    args = ap.parse_args()

    if args.image:
        print_shop(*scan_image(args.image))
        return
    if args.unverify_stale_reuse:
        db = sqlite3.connect(args.db)
        stale = unverify_stale_reuse(db)
        print(f"{stale['names']} copied names and {stale['stats']} copied stats un-verified, in {len(stale['scans'])} scans")
        if args.apply:
            db.commit()
            print("saved; now rebuild the sales: python sales.py --rebuild")
        else:
            db.rollback()
            print("(nothing saved: run with --apply)")
        return

    from pynput import keyboard

    hwnd = find_game_window()
    db = open_db()
    pending = []
    listener = keyboard.Listener(on_press=lambda k: pending.append(1) if k == keyboard.Key.f8 else None)
    listener.start()
    print("Open a shop in-game and press F8 to log it. Ctrl+C to quit.")
    try:
        while True:
            if pending:
                pending.clear()
                try:
                    scan = scan_live(hwnd, db=db)
                    print_shop(scan["title"], scan["seller"], scan["room"], scan["items"])
                    for ev in save_scan(db, scan):
                        print("  " + sales.describe(ev))
                except RuntimeError as e:
                    print(f"  {e}")
                pending.clear()   # ignore F8 presses made during the scan
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass


GAME_ITEMS = load_game_items()
GAME_ITEMS_FROM[0] = _built_stamp()
GAME_SORTED = sorted(GAME_ITEMS)
for _n in GAME_SORTED:
    GAME_BY_GLYPHS.setdefault(_glyphs(_n), []).append(_n)
UPGRADE_SLOTS = load_upgrade_slots()
ITEM_TYPES = load_item_types()
BASE_STATS = load_base_stats()

if __name__ == "__main__":
    gio.set_dpi_aware()   # (Windows: so window coordinates are real pixels)
    main()

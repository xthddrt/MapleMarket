"""A new character's first login, set up as the owner did on 2026-11-27 (owner: "first part is done. which is getting the
set up to exactly what it needs to be. record it and code it"; segment 2a of new-to-fm/docs/LEVEL15_RECORDING.md):

  1. at character select, the character (its slot), then "Select a character";
  2. the first-login key layout box ("... WASD for movement ..."): Classic Style as it comes, CONFIRM;
  3. in the game: OK on the Maple Administrator's controls guide; the chat window minimised (-), the quick slots
     hidden (the arrow at the end of the icon row);
  4. MENU > GAME OPTION > Graphics: Graphic Quality "Very Low (Faster Performance)", CONFIRM (C 0x2e5: option 0x2b = 5);
  5. \\ (Key Bindings): Jump from Alt to Shift, Attack from Ctrl to C; CONFIRM (C 0x199: Ctrl and Alt cleared, Shift =
     5/0x35 jump, C = 5/0x34 attack).

Steps 2-5 read the screen and check what they did (owner, 2026-12-03: "after character creation you have to upgrade the
code to account for closing the first information popup. then have an OCR style logic to update all the settings"): the
words on it and where they stand (OCR: the key layout box, MENU, GAME OPTION, the options window, its Graphics tab, the
Graphic Quality setting and its list, the actions on the keys, CONFIRM, the "Save changes before exit?" box), a box by
its own button wherever it stands (the controls guide by its END CHAT, as maple_island's NPC boxes; Key Bindings by its
title bar), the chat and the
quick slots by their buttons' two looks (chat_box, quick_slots: the runner's own, after every login). A step acts only
when its setting isn't so already, and checks the setting after: run again on a character set up, nothing changes.
Was: each click when the screen around the owner's point looked like the owner's screen there. On mini-4 :8
(2026-12-03 07:38) the controls guide stood 47 px higher than the owner's (MOVE_PX was 40): OK missed, and the chat, quick
slots and MENU clicks fell on the guide; then the sky behind the options window failed 'Graphic tab' (0.73), and each Key
Bindings click was checked against the owner's screen two clicks earlier (STEPS lost the owner's first Jump try on
2026-11-28, data/ref/setup didn't): 'Shift' 0.57, 'Ctrl (Attack)' 0.58. Only character select (1) still compares with
the owner's screens (data/ref/setup 00, 01): its signs and slots stand where they stood for the owner on every client.

The runner's person-paced clicks and keys (shop_reader).

    DISPLAY=:9 MM_NESTED=1 python new-to-fm/setup_character.py [--slot 1] [--from "key bindings"]
"""
import argparse
import difflib
import json
import os
import re
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
KIT = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(KIT, "data", "templates")
SLOTS = {1: (474, 460), 2: (655, 460), 3: (833, 451)}   # the characters at character select (display points)

STEPS = ["the character", "Select a character", "key layout box", "controls guide", "chat window", "quick slots",
         "graphics", "key bindings"]
OLD_NAMES = {   # (--from by the step names of before 2026-12-03)
    "CONFIRM Classic Style": "key layout box", "OK on the controls guide": "controls guide",
    "chat window -": "chat window", "quick slots hidden": "quick slots",
    **{n: "graphics" for n in ("MENU", "GAME OPTION", "Graphic tab", "Graphic Quality list", "Very Low", "CONFIRM options")},
    **{n: "key bindings" for n in ("Key Bindings", "Alt (Jump)", "Shift", "Ctrl (Attack)", "C", "CONFIRM key bindings")}}

# --- character select: the owner's screens ----------------------------------------------------------------------------
# (what, display point, seconds to wait for the owner's screen there); each checked at CHECK_AT, by the signs: the
# characters differ by which is selected, and the top sign sways against moving sky (0.62 live, below it 0.86)
SELECT = [("the character", "slot", 10), ("Select a character", (958, 257), 10)]
CHECK_AT = (958, 345)
PATCH = (110, 70)   # half width, half height of the screen compared around a point
HAND = (-6, -6, 34, 40)   # the game's hand cursor around its point (left, top, right, bottom)
SAME = 0.65   # (0.75 until 2026-12-05: the clouds behind the signboards move; :7 passed at 0.76, :9 read 0.72-0.75 on the right screen;
#               0.70 until 2026-12-06: mini-5 :11 read 0.68 at "Select a character" on the right screen, its new character's stats box up)

# --- the screen read (client coordinates) -----------------------------------------------------------------------------
LIKE = 0.75          # a word read is the word looked for at this likeness (difflib), or when it holds it: "MENI" for MENU
                     # (0.75), "CAHCEL" for CANCEL (0.83), "Grareics" for Graphics (0.75), all read on mini-4 :8
LOOK_S = 0.5         # between two looks while waiting for something
STRIP_PX = 120       # a crop this thin is read as it comes, not enlarged (words())
IN_GAME_S = 60       # character select to the map: the first login's loading, at most
# The first-login key layout box: its text, and CONFIRM / CANCEL under it (the owner's recording: "... layout using WASD
# for movement and ... Quickslots."; Classic Style is the choice it comes with)
LAYOUT_WORDS = ("wasd", "quickslots", "classic", "layout")
LAYOUT_AREA = (200, 150, 1166, 700)
LAYOUT_WAIT_S = 10   # once the game is on the screen
# The controls guide: an NPC box, found by its END CHAT (maple_island.NPC_BUTTONS: the template's top-left to OK's
# centre; mini-4 :8 2026-12-03: END CHAT at (430, 489), OK clicked at (916, 494): the template 1.00 there, 0.57 once closed)
NPC_ENDCHAT = "ui-npc-endchat.png"
NPC_OK = (486, 6)
NPC_FOUND = 0.8
GUIDE_WAIT_S = 25
# Game options: MENU on the status bar, GAME OPTION in its list, the OPTIONS window (MENU_AT: the owner's, when MENU isn't
# read; mini-4 :8 read MENU at (969, 759), OPTIONS at (526, 151), its tabs 24 px under it, Graphic Quality at (560, 353)
# with its setting at (712, 352), CONFIRM (763, 616), CANCEL (832, 616))
MENU_AREA = (850, 735, 1100, 768)
MENU_AT = (977, 748)
MENU_LIST_AREA = (840, 380, 1110, 740)
OPTIONS_AREA = (150, 60, 1216, 520)
VERY_LOW = "verylow"
# Key Bindings: the window by its title bar (TEMPLATES/ui-keybindings.png), wherever the client left it; the keys from the
# template's top-left (mini-4 :8, the window at the owner's place: the template at (186, 184)): each key's square
# (x0, y0, x1, y1), its letter at its top, the action on it at its bottom ("JUMP", "ATTACK"); CONFIRM and CANCEL
KB_TITLE = "ui-keybindings.png"
KB_FOUND = 0.8
KEYS = {"Shift": (28, 215, 61, 247), "C": (163, 215, 196, 247), "Ctrl": (17, 248, 50, 280), "Alt": (119, 248, 152, 280)}
KB_BUTTONS = {"CONFIRM": (521, 424), "CANCEL": (591, 424)}   # (when not read)
# Both windows close with CONFIRM, the owner's way, even when nothing changed: their CANCEL asks "Save changes before
# exit?" (OK / CANCEL) after a tab was only looked at (mini-4 :8, 2026-12-03 08:07). That box, if it comes: its OK, which
# isn't read (too small), from its question's centre (the question at (682, 367), OK at (734, 411))
SAVE_ASK = "Save changes before exit"
SAVE_OK = (52, 44)
SAVE_AREA = (150, 100, 1216, 700)
KB_BUTTON_AREA = (300, 400, 640, 450)
MOVES = [("JUMP", "Alt", "Shift"), ("ATTACK", "Ctrl", "C")]   # (the action, the key it comes on, the key it goes to)
HOLDS = 0.7   # a key's word is its action at this likeness ("JUme" for JUMP: 0.75; "BTTACK" for ATTACK: 0.83)


def log(s):
    print(time.strftime("%H:%M:%S"), s, flush=True)   # (each step's time: where the 2 min of a set-up go)


def stop(what, why):
    sys.exit(f"STOPPED at '{what}': {why}; nothing more pressed")


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def likeness(text, target):
    """How much a word read is the word looked for: 1.0 when it holds it, else difflib's ratio."""
    a, b = norm(text), norm(target)
    if not a or not b:
        return 0.0
    return 1.0 if b in a else difflib.SequenceMatcher(None, a, b).ratio()


def find(ws, target, need=LIKE, right_of=None):
    """The word read ((text, x, y)) most like target, or None; right_of: only words further right than that x."""
    best = None
    for w in ws:
        if right_of is not None and w[1] <= right_of:
            continue
        r = likeness(w[0], target)
        if r >= need and (best is None or r > best[0]):
            best = (r, w)
    return best[1] if best else None


def row_text(ws, label, gap=60, dy=8):
    """The words on label's row right of it: a setting's value ("Very Low (Faster Performance)")."""
    return " ".join(w[0] for w in sorted(ws, key=lambda w: w[1]) if abs(w[2] - label[2]) <= dy and w[1] > label[1] + gap)


def holds(key_words, action):
    """A key's square, read, holds the action ("JUMP", "ATTACK")."""
    return any(likeness(w, action) >= HOLDS for w in key_words)


def layout_box(ws):
    """The key layout box's CONFIRM ((text, x, y)) among the words read, or None when the box isn't open."""
    text = next((w for w in ws if any(likeness(w[0], t) >= 0.85 for t in LAYOUT_WORDS)), None)
    confirm = find(ws, "CONFIRM", need=0.8)
    return confirm if text and confirm and confirm[2] > text[2] else None


def words(frame, box=None, scale=1):
    """[(text, x, y)] read on the client frame (BGR), in client coordinates: the centre of each word; box (x0, y0, x1, y1)
    only there; scale: enlarged first (small text)."""
    import shop_reader as sr
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = box or (0, 0, w, h)
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(w, int(x1)), min(h, int(y1))
    crop = frame[y0:y1, x0:x1]
    if crop.size == 0:
        return []
    if scale != 1:
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    pad = 12   # (a margin: words at the crop's edge are read too)
    crop = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    # (a strip under STRIP_PX high: sr.ocr_small, as it comes. sr.ocr enlarges any image to 736 px on its short side first:
    #  MENU_AREA's 33 px strip 22 times, 5.4 s a read on mini-5 :11 with the game running, 0.47 s as it comes, the same
    #  words, 2026-12-06: owner, "there is huge slowness in the press login to getting a new account into the game")
    res, _ = (sr.ocr_small if scale != 1 or min(y1 - y0, x1 - x0) < STRIP_PX else sr.ocr)(crop)
    return [(t.strip(), int(((b[0][0] + b[2][0]) / 2 - pad) / scale) + x0,
             int(((b[0][1] + b[2][1]) / 2 - pad) / scale) + y0) for b, t, _ in res or [] if t.strip()]


def template_at(frame, name, box=None):
    """(score, (x, y)): TEMPLATES/name's best place in the client frame (its top-left), only within box."""
    t = cv2.imread(os.path.join(TEMPLATES, name), cv2.IMREAD_GRAYSCALE)
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    x0, y0, x1, y1 = box or (0, 0, g.shape[1], g.shape[0])
    x0, y0 = max(0, x0), max(0, y0)
    area = g[y0:y1, x0:x1]
    if area.shape[0] < t.shape[0] or area.shape[1] < t.shape[1]:
        return -1.0, (0, 0)
    _, v, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(area, t, cv2.TM_CCOEFF_NORMED))
    return float(v), (x + x0, y + y0)


def npc_ok(frame):
    """The client point of an NPC box's OK (the controls guide's), or None when no NPC box is open."""
    v, (x, y) = template_at(frame, NPC_ENDCHAT)
    return (x + NPC_OK[0], y + NPC_OK[1]) if v >= NPC_FOUND else None


def kb_window(frame):
    """The Key Bindings window's title bar template's top-left in the client frame, or None when it isn't open."""
    v, at = template_at(frame, KB_TITLE)
    return at if v >= KB_FOUND else None


def key_state(frame, origin):
    """{key: [words read on its square]} for the four keys of the Key Bindings window at origin."""
    out = {}
    for key, (x0, y0, x1, y1) in KEYS.items():
        ws = words(frame, (origin[0] + x0, origin[1] + y0, origin[0] + x1, origin[1] + y1), scale=4)
        out[key] = [w[0] for w in ws]
    return out


def save_box_ok(ws):
    """The "Save changes before exit?" box's OK (a client point) from the words read, or None when it isn't open."""
    q = find(ws, SAVE_ASK, need=0.8)
    return (q[1] + SAVE_OK[0], q[2] + SAVE_OK[1]) if q else None


def options_title(ws):
    return find(ws, "OPTIONS", need=0.85)


def options_window(title):
    """The OPTIONS window's area from its title read (at its top left): its tabs, settings, CONFIRM and CANCEL."""
    return title[1] - 120, title[2] - 15, title[1] + 420, title[2] + 500


# --- the game ---------------------------------------------------------------------------------------------------------
class Game:
    """The game's window, looked at and clicked in client coordinates."""

    def __init__(self):
        import shop_reader as sr
        sr.HUMAN = True
        self.sr = sr

    def hwnd(self):
        return self.sr.find_game_window()   # (the game's window changes between character select and the game)

    def frame(self):
        return self.sr.grab(self.hwnd())

    def click(self, x, y):
        self.sr.click(self.hwnd(), int(x), int(y), jitter_x=1, jitter_y=1)

    def key(self, name):
        self.sr.press_key(name)

    def park(self):
        """The cursor on the status bar: off the keys and buttons read (one under it isn't read)."""
        import store
        store.park(self.hwnd())
        time.sleep(0.3)

    def wait(self, look, seconds):
        """look(frame) until it returns something, up to seconds: that, or None."""
        end = time.time() + seconds
        while True:
            got = look(self.frame())
            if got or time.time() > end:
                return got
            time.sleep(LOOK_S)


def in_game(frame):
    """The status bar is on the screen (the chat's or the quick slots' button seen)."""
    import chat_box
    import quick_slots
    return chat_box.state(frame)[0] is not None or quick_slots.state(frame)[0] is not None


# --- the steps --------------------------------------------------------------------------------------------------------
def ref_frames():
    """The owner's screen 0.35 s before each of the two character-select presses (data/ref/setup 00, 01), and where the
    owner's cursor was then."""
    d = os.path.join(KIT, "data", "ref", "setup")
    cur = json.load(open(os.path.join(d, "cursors.json")))
    return {i: (cv2.imread(os.path.join(d, f"{i:02d}.png"), cv2.IMREAD_GRAYSCALE), tuple(cur[f"{i:02d}"]))
            for i in range(len(SELECT))}


def score(live, live_origin, live_cursor, ref, ref_cursor, point):
    """Correlation of the screen around a display point, live vs the owner's, both cursors blanked in both."""
    (x, y), (w, h) = point, PATCH
    ox, oy = live_origin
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


def character_select(g, step, slot):
    """'the character' or 'Select a character': clicked once the screen looks like the owner's there."""
    i = [s[0] for s in SELECT].index(step)
    what, target, wait_s = SELECT[i]
    p = SLOTS[slot] if target == "slot" else target
    ref, ref_cur = ref_frames()[i]
    end, best = time.time() + wait_s, -1.0
    while True:
        hwnd = g.hwnd()
        left, top, _, _ = g.sr.client_rect(hwnd)
        live = cv2.cvtColor(g.sr.grab(hwnd), cv2.COLOR_BGR2GRAY)
        s = score(live, (left, top), g.sr.gio.cursor_pos(), ref, ref_cur, CHECK_AT)
        best = max(best, s)
        if s >= SAME:
            break
        if time.time() > end:
            stop(what, f"the screen doesn't look like the owner's ({best:.2f})")
        time.sleep(0.25)
    g.sr.click(hwnd, p[0] - left, p[1] - top)
    log(f"  {what} ({s:.2f})")


def key_layout_box(g):
    """The first-login key layout box: CONFIRM (Classic Style, as it comes). Up to IN_GAME_S for the game, then up to
    LAYOUT_WAIT_S more for the box; none (not a first login): skipped."""
    what = "key layout box"
    end, seen_game = time.time() + IN_GAME_S, None
    while True:
        f = g.frame()
        confirm = layout_box(words(f, LAYOUT_AREA))
        if confirm:
            g.click(confirm[1], confirm[2])
            # (15 s, was 5: on a loaded PC the box went away after more than 5 s, work-1 :5 2026-12-03 14:42)
            if not g.wait(lambda f: not layout_box(words(f, LAYOUT_AREA)), 15):
                stop(what, "CONFIRM clicked, the box is still there")
            log(f"  {what}: CONFIRM (Classic Style)")
            return
        if seen_game is None and in_game(f):
            seen_game = time.time()
        if seen_game is not None and time.time() - seen_game > LAYOUT_WAIT_S:
            log(f"  {what}: not shown, skipped")
            return
        if time.time() > end:
            stop(what, f"the game isn't on the screen after {IN_GAME_S} s (no status bar)")
        time.sleep(LOOK_S)


def controls_guide(g):
    """The Maple Administrator's controls guide (an NPC box): OK, found from its END CHAT wherever the box stands; Esc when
    two clicks didn't close it. Up to GUIDE_WAIT_S for it; none: skipped."""
    what = "controls guide"
    ok = g.wait(npc_ok, GUIDE_WAIT_S)
    if not ok:
        log(f"  {what}: not shown, skipped")
        return
    for attempt in range(3):
        if attempt < 2:
            g.click(*ok)
        else:
            g.key("esc")
        if g.wait(lambda f: npc_ok(f) is None, 4):
            log(f"  {what}: closed ({'OK at %s' % (ok,) if attempt < 2 else 'Esc'})")
            return
        ok = npc_ok(g.frame()) or ok
    stop(what, "neither OK nor Esc closed it")


def chat_window(g):
    import chat_box
    state = chat_box.keep_minimized(g.hwnd(), log, wait_s=10)
    if state != "minimized":
        stop("chat window", f"the chat box is {state or 'not seen'}")
    log("  chat window: minimized")


def quick_slots_hidden(g):
    import quick_slots
    state = quick_slots.keep_hidden(g.hwnd(), log, wait_s=10)
    if state != "hidden":
        stop("quick slots", f"the quick slots are {state or 'not seen'}")
    log("  quick slots: hidden")


def close_save_box(g, what):
    """A "Save changes before exit?" box on the screen: its OK (saves what the window shows), checked gone. True if one
    was there."""
    ok = save_box_ok(words(g.frame(), SAVE_AREA))
    if not ok:
        return False
    g.click(*ok)
    g.park()
    if not g.wait(lambda f: save_box_ok(words(f, SAVE_AREA)) is None, 5):
        stop(what, "OK clicked on 'Save changes before exit?', the box is still there")
    log(f"  {what}: 'Save changes before exit?': OK")
    return True


def graphics(g):
    """MENU > GAME OPTION > Graphics: Graphic Quality to Very Low (unless it is already), CONFIRM."""
    what = "graphics"
    g.park()
    close_save_box(g, what)   # (one left from a run before)
    title = options_title(words(g.frame(), OPTIONS_AREA))
    if not title:
        menu = find(words(g.frame(), MENU_AREA), "MENU")
        g.click(*(menu[1:] if menu else MENU_AT))
        item = g.wait(lambda f: find(words(f, MENU_LIST_AREA), "GAME OPTION", need=0.8), 5)
        if not item:
            g.key("esc")
            stop(what, "MENU's list has no GAME OPTION")
        g.click(item[1], item[2])
        g.park()
        title = g.wait(lambda f: options_title(words(f, OPTIONS_AREA)), 5)
        if not title:
            stop(what, "GAME OPTION clicked, no OPTIONS window")
    ox, oy = title[1], title[2]
    area = options_window(title)

    def quality(f, very_low=False):
        """(the Graphic Quality label, its setting, the words) read in the window; very_low: only once it's Very Low."""
        ws = words(f, area)
        label = find(ws, "Graphic Quality", need=0.85)
        if not label or (very_low and not norm(row_text(ws, label)).startswith(VERY_LOW)):
            return None
        return label, row_text(ws, label), ws
    got = quality(g.frame())
    if not got:
        tab = find(words(g.frame(), (ox - 60, oy + 8, ox + 360, oy + 45)), "Graphics")
        if not tab:
            stop(what, "no Graphics tab read in the OPTIONS window")
        g.click(tab[1], tab[2])
        g.park()
        got = g.wait(quality, 5)
        if not got:
            stop(what, "the Graphics tab has no Graphic Quality")
    label, value, ws = got
    if norm(value).startswith(VERY_LOW):
        log(f"  {what}: Graphic Quality is {value!r} already")
    else:
        log(f"  {what}: Graphic Quality is {value!r}")
        # (4 tries, 5 s each: a new account's first OPTIONS window can be slow to open its list; with 2 tries of 3 s mini-3
        #  :10 stopped here 2026-12-25 and the same step went at once when run again)
        for attempt in range(4):
            g.click(label[1] + 150, label[2])   # (the setting's list)
            item = g.wait(lambda f: find(words(f, (label[1] + 40, label[2] - 120, label[1] + 360, label[2] + 200)),
                                         "Very Low", need=0.85, right_of=label[1] + 40), 5)
            if item:
                g.click(item[1], item[2])
            g.park()
            got = g.wait(lambda f: quality(f, very_low=True), 5)
            if got:
                break
        else:
            g.key("esc")
            stop(what, "Graphic Quality didn't go to Very Low")
        label, value, ws = got
        log(f"  {what}: Graphic Quality {value!r}")
    button = find(ws, "CONFIRM", need=0.8)
    if not button:
        stop(what, "no CONFIRM read in the OPTIONS window")
    g.click(button[1], button[2])
    g.park()
    if not g.wait(lambda f: not options_title(words(f, OPTIONS_AREA)), 5) and not (
            close_save_box(g, what) and g.wait(lambda f: not options_title(words(f, OPTIONS_AREA)), 5)):
        stop(what, "CONFIRM clicked, the OPTIONS window is still open")
    log(f"  {what}: CONFIRM, the window closed")


def key_bindings(g):
    """\\ (Key Bindings): Jump from Alt to Shift, Attack from Ctrl to C (a click on the key holding it picks it up, one on
    the key it goes to puts it down), read back, CONFIRM (also when they were so already: CANCEL asks to save)."""
    what = "key bindings"
    close_save_box(g, what)   # (one left from a run before)
    origin = kb_window(g.frame())
    if not origin:
        g.key("backslash")
        origin = g.wait(kb_window, 5)
        if not origin:
            stop(what, "\\ pressed, no Key Bindings window")
    ox, oy = origin

    def centre(key):
        x0, y0, x1, y1 = KEYS[key]
        return ox + (x0 + x1) // 2, oy + (y0 + y1) // 2

    def read():
        g.park()
        keys = key_state(g.frame(), origin)
        log(f"  {what}: " + ", ".join(f"{k} {' '.join(v) or '-'}" for k, v in keys.items()))
        return keys
    keys, moved = read(), False
    for attempt in range(2):
        todo = [(action, frm, to) for action, frm, to in MOVES if not holds(keys[to], action)]
        if not todo:
            break
        for action, frm, to in todo:
            if not holds(keys[frm], action):
                g.key("esc")
                stop(what, f"{action} is on neither {to} nor {frm}")
            g.click(*centre(frm))
            time.sleep(0.4)
            g.click(*centre(to))
            time.sleep(0.4)
            moved = True
        keys = read()
    if any(not holds(keys[to], action) for action, _, to in MOVES):
        g.key("esc")
        stop(what, "Jump isn't on Shift or Attack isn't on C after two tries")
    b = find(words(g.frame(), (ox + KB_BUTTON_AREA[0], oy + KB_BUTTON_AREA[1], ox + KB_BUTTON_AREA[2],
                               oy + KB_BUTTON_AREA[3])), "CONFIRM", need=0.8)
    g.click(*(b[1:] if b else (ox + KB_BUTTONS["CONFIRM"][0], oy + KB_BUTTONS["CONFIRM"][1])))
    g.park()
    if not g.wait(lambda f: kb_window(f) is None, 5) and not (
            close_save_box(g, what) and g.wait(lambda f: kb_window(f) is None, 5)):
        stop(what, "CONFIRM clicked, the Key Bindings window is still open")
    log(f"  {what}: Jump on Shift, Attack on C{'' if moved else ' already'}; CONFIRM, the window closed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, default=1, choices=sorted(SLOTS))
    ap.add_argument("--from", dest="start", default="the character",
                    help="the step to start at: " + ", ".join(STEPS) + " (or a step name of before 2026-12-03)")
    a = ap.parse_args()
    start = OLD_NAMES.get(a.start, a.start)
    if start not in STEPS:
        sys.exit(f"--from: no step {a.start!r} ({', '.join(STEPS)})")
    g = Game()
    t_start = time.time()
    run = {"the character": lambda: character_select(g, "the character", a.slot),
           "Select a character": lambda: character_select(g, "Select a character", a.slot),
           "key layout box": lambda: key_layout_box(g), "controls guide": lambda: controls_guide(g),
           "chat window": lambda: chat_window(g), "quick slots": lambda: quick_slots_hidden(g),
           "graphics": lambda: graphics(g), "key bindings": lambda: key_bindings(g)}
    for step in STEPS[STEPS.index(start):]:
        run[step]()
    log(f"SET UP in {time.time() - t_start:.1f} s (check C 0x2e5 and C 0x199 in the packets)")


if __name__ == "__main__":
    main()

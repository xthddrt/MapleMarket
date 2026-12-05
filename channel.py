"""Which channel the game is on, and changing it.

Esc opens the game menu (above the MENU button) with CHANGE CHANNEL as its first item; Enter opens
the Change Channel window: a grid of CH.1 ... CH.40 buttons, 8 per row (40 channels since 2026-11; was 20, and 18 before 2026-10-14), with the current channel's
button blue and the rest grey. Double-clicking a channel's button goes there (a single click only
selects it). Esc closes the window.

    python channel.py                 read the channel (Windows: needs admin, like everything that presses keys)
    python channel.py 3               change to channel 3
"""
import os
import random
import sqlite3
import sys
import time
from datetime import datetime

import cv2
import numpy as np

import shop_reader as sr

ROOT = os.path.dirname(os.path.abspath(__file__))
MENU_TITLE = cv2.imread(os.path.join(ROOT, "templates", "game_menu_title.png"))         # "GAME MENU"
WINDOW_TITLE = cv2.imread(os.path.join(ROOT, "templates", "channel_window_title.png"))  # "CHANGE CHANNEL"
MATCH_MIN = 0.9
# Measured on the window (offsets from the top-left of its title template):
GRID = (1, 61)            # CH.1 button's top-left
BUTTON = (68, 20)         # a channel button's size
PITCH = (70, 22)          # button to button, across and down
PER_ROW = 8
CHANNELS = 40               # (the game has 40 channels since 2026-11; was 20 from 2026-10-14, 18 before)
CHANGE_TIMEOUT_S = 20     # double-clicking a channel until the game has loaded it (once the screen has gone dark)
CHANGE_REFUSED_S = 3.0    # no darkening this long after the double-click: refused (full or busy). 442 changes on
                          # 2026-10-12: the new map showed 1.6-2.4 s after (p99), the dark comes before it; a refused
                          # one waited all 20 s (+2 s), owner: "we wait for a very long time until we try again"
SETTLE_S = 0.3            # after the new channel's map shows


def _find(frame, template):
    res = cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    return loc if score >= MATCH_MIN else None


def find_window(frame):
    """Top-left of the Change Channel window's title, or None if it isn't open."""
    return _find(frame, WINDOW_TITLE)


def menu_open(frame):
    return _find(frame, MENU_TITLE) is not None


def button_box(anchor, ch):
    """(x, y, w, h) of channel ch's button, in client coordinates."""
    k = ch - 1
    x = anchor[0] + GRID[0] + (k % PER_ROW) * PITCH[0]
    y = anchor[1] + GRID[1] + (k // PER_ROW) * PITCH[1]
    return x, y, BUTTON[0], BUTTON[1]


def button_states(frame, anchor):
    """{channel: "blue" | "dark" | "grey" | None} from each button's left margin (left of its CH.n
    text). Blue = selected; dark grey (with a small arrow) = the channel we're on, shown once another
    one is selected; light grey = the rest."""
    states = {}
    for ch in range(1, CHANNELS + 1):
        x, y, _, _ = button_box(anchor, ch)
        patch = frame[y + 3:y + 17, x + 2:x + 7].reshape(-1, 3).astype(int)
        b, g, r = np.median(patch, axis=0)
        neutral = abs(b - r) < 12 and abs(g - r) < 12
        if b > 190 and r < 110 and b - r > 100:
            states[ch] = "blue"
        elif neutral and 150 < r < 200:
            states[ch] = "grey"
        elif neutral and 85 < r < 125:
            states[ch] = "dark"
        else:
            states[ch] = None
    return states


def _only(states, kind):
    found = [ch for ch, s in states.items() if s == kind]
    return found[0] if len(found) == 1 else None


def on_channel(frame, anchor):
    """The channel we're on: the dark button once another is selected, else the blue one (when the
    window opens, our channel is the one selected). None if that isn't clear."""
    states = button_states(frame, anchor)
    if None in states.values():
        return None
    darks = [ch for ch, s in states.items() if s == "dark"]
    if darks:
        return darks[0] if len(darks) == 1 and _only(states, "blue") else None
    return _only(states, "blue")


def _key(vk):
    """Press a key held ~0.15 s: shorter taps were sometimes missed right after the game came to the front."""
    if sr.human():
        time.sleep(random.uniform(*sr.HUMAN_LOOK_S) * sr.BUYER_PACE[0])
    else:
        sr.react()   # (a buy trip: the menu or the map seen first, not Enter 0.13 s after Esc)
    sr.key_down(vk)
    time.sleep(random.uniform(0.13, 0.2))
    sr.key_up(vk)


def _wait_for(hwnd, test, timeout):
    deadline = time.time() + timeout
    while True:
        f = sr.grab(hwnd)
        got = test(f)
        if got or time.time() > deadline:
            return got, f
        time.sleep(0.03)


def cursor_off_window(hwnd, anchor):
    """Move the cursor off the window's buttons if it's over them (2026-10-12: left there from the last double-click,
    it covered a button: 'couldn't read the current channel' five times over, the run stuck). Just below the buttons,
    straight down; nothing when it isn't over them."""
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = sr.gio.cursor_pos()
    x0, y0 = left + anchor[0] - 10, top + anchor[1] - 10
    x1 = left + anchor[0] + GRID[0] + PER_ROW * PITCH[0] + 10
    y1 = top + anchor[1] + GRID[1] + -(-CHANNELS // PER_ROW) * PITCH[1] + 10
    if x0 <= cx <= x1 and y0 <= cy <= y1:
        sr.move_mouse(cx, y1 + 40)
        time.sleep(0.15)   # (the button's hover look goes)


MENU_AREA = (870, 500, 1070, 720)   # client x0, y0, x1, y1 where the game menu opens (above the MENU button)
CURSOR_REST = (683, 160)            # where the cursor goes when it's in MENU_AREA (the sky over the Entrance)


def cursor_off_menu(hwnd, to=None):
    """Move the cursor out of where the game menu opens (2026-10-14 14:31: left on the menu's 'GAME MENU' title, it hid
    the title from menu_open, and 'Esc didn't open the game menu' cost three channels in a row). to: the client point to
    go to instead of CURSOR_REST (the next channel's button: owner, 2026-12-02, "the mouse moves very high then back to
    the channel itself"). True if the cursor moved."""
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = sr.gio.cursor_pos()
    x0, y0, x1, y1 = MENU_AREA
    if not (left + x0 <= cx <= left + x1 and top + y0 <= cy <= top + y1):
        return False
    if to is None or (x0 <= to[0] <= x1 and y0 <= to[1] <= y1):
        to = CURSOR_REST
    sr.move_mouse(left + to[0], top + to[1])
    time.sleep(0.15)
    return to != CURSOR_REST


LAST_ANCHOR = [None]   # where the Change Channel window last opened (it opens in the same place)
AIMED = [None]         # (that anchor, the point on the aimed channel's button the cursor went to: client x, y)


def open_window(hwnd, log=print, aim=None):
    """Open the Change Channel window (Esc, then Enter on CHANGE CHANNEL). Returns its anchor, or None. aim: a channel
    whose button the cursor goes to while the window opens (where it opened last time): straight there, if the cursor
    has to leave the menu's place anyway."""
    aim_at, AIMED[0] = None, None   # (not the last change's point, if the window is open already)
    if aim is not None and LAST_ANCHOR[0] is not None:
        x, y, w, h = button_box(LAST_ANCHOR[0], aim)
        aim_at = (x + w // 2 + random.randint(-8, 8), y + h // 2)
    placed = cursor_off_menu(hwnd, to=aim_at)   # (on the aimed button already: no move after Enter)
    f = sr.grab(hwnd)
    anchor = find_window(f)
    if anchor:
        return anchor
    for attempt in range(3):
        if not menu_open(f):
            _key("esc")
            # (the Mac: the menu can show later than 1.5 s; the next Esc then closed it again: two "didn't open" tries
            # at every one-off script's start, 2026-10-16; 3 s there, and on Linux, also under Wine)
            ok, f = _wait_for(hwnd, menu_open, 3.0 if sr.gio.WINE else 1.5)
            if not ok:
                log(f"  Esc didn't open the game menu (try {attempt + 1})")
                continue
        # Enter: the menu's first item, CHANGE CHANNEL (owner, 2026-11-24: "the fastest way ... press esc then enter";
        # clicking it took ~0.6 s more). Alt let go first: one held from the desktop made Enter Alt+Enter, full screen,
        # 2026-11-12 15:07 (a release alone isn't a jump: Alt is the second account's jump on its press)
        sr.key_up("alt")
        _key("enter")
        AIMED[0] = None
        if aim_at is not None:
            if not placed:
                sr.react()   # (a buy trip: the hand moves once Enter is seen to open the window, not 1 ms after it)
                left, top, _, _ = sr.client_rect(hwnd)
                sr.move_mouse(left + aim_at[0], top + aim_at[1])
                placed = True
            AIMED[0] = (LAST_ANCHOR[0], aim_at)
        anchor, f = _wait_for(hwnd, find_window, 2.0)
        if anchor:
            LAST_ANCHOR[0] = anchor
            return anchor
        log(f"  Enter didn't open the Change Channel window (try {attempt + 1})")
        if menu_open(f):   # still on the menu, or something else opened: close it and start over
            _key("esc")
            time.sleep(0.5)
            f = sr.grab(hwnd)
    return None


def close_window(hwnd, log=print):
    for _ in range(3):
        f = sr.grab(hwnd)
        if not find_window(f) and not menu_open(f):
            return True
        _key("esc")
        time.sleep(0.5)
    f = sr.grab(hwnd)
    if find_window(f) or menu_open(f):
        log("  couldn't close the channel window")
        return False
    return True


# ---------- the record: which channel every crawl was on ----------
# The channel we're on as far as we know, since when, and sr.PAUSES when it was last read from the game.
STATE = {"channel": None, "since": None, "pauses": 0}
LAST_REFUSED = False   # the last change_channel failed as a refusal (the window closed, the screen never went dark: the
                       # server's "full or busy", S 0x1b4), not a client that is stuck: not counted as stuck
LAST_UNANSWERED = False   # the last change_channel failed with no answer from the game server at all (its connection
                          # may be dead): room_mover.enter_stalest looks at the VPN exit at once
MISMATCHES = []   # reads that showed another channel than the one data was being labelled with


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _log_db(event, channel, expected=None, note=None):
    db = sqlite3.connect(sr.DB_PATH)
    db.execute("""CREATE TABLE IF NOT EXISTS channel_log (   -- every read of the Change Channel window, and every change
        id INTEGER PRIMARY KEY, at TEXT NOT NULL,
        event TEXT NOT NULL,      -- 'read': the window showed this channel; 'changed': moved to it;
                                  -- 'mismatch': the window showed another channel than the data was labelled with
        channel INTEGER, expected INTEGER, note TEXT)""")
    db.execute("INSERT INTO channel_log (at, event, channel, expected, note) VALUES (?, ?, ?, ?, ?)",
               (_now(), event, channel, expected, note))
    return db


def confirm_from_earlier_reads():
    """Crawls of a run that was stopped never get the later read that confirms their channel. Each
    still had one just before it (right after changing to the channel, and again after any pause):
    mark a crawl channel_confirmed = 2 when the last entry before it is a read of the Change Channel
    window showing its channel. A 'changed' entry doesn't count: it only says the screen faded after
    the double-click, not which channel the game is on. Returns how many were marked."""
    db = sqlite3.connect(sr.DB_PATH)
    n = 0
    try:
        crawls = db.execute("SELECT id, channel, started_at FROM crawls WHERE channel_confirmed IS NULL").fetchall()
        for cid, ch, start in crawls:
            # (id: a read right after a change is logged in the same second as the change)
            last = db.execute("SELECT event, channel FROM channel_log WHERE julianday(at) <= julianday(?) "
                              "ORDER BY julianday(at) DESC, id DESC LIMIT 1", (start,)).fetchone()
            if last is not None and last[0] == "read" and last[1] == ch:
                db.execute("UPDATE crawls SET channel_confirmed = 2 WHERE id = ?", (cid,))
                n += 1
        db.commit()
    except sqlite3.OperationalError:   # (no crawls or no channel_log table yet, or locked: tried at the next start)
        return 0
    finally:
        db.close()
    return n


def _record_read(read, log=print):
    """The window shows we're on channel `read`. That confirms the channel every crawl since the last
    change was labelled with (or, if it shows another channel, marks those crawls wrong). False on a
    mismatch."""
    expected, since = STATE["channel"], STATE["since"]
    db = _log_db("read" if expected in (None, read) else "mismatch", read, expected)
    ok = expected is None or read == expected
    if expected is not None:
        n = db.execute("UPDATE crawls SET channel_confirmed = ? WHERE channel = ? AND julianday(started_at) >= julianday(?) "
                       "AND channel_confirmed IS NULL", (1 if ok else 0, expected, since)).rowcount
        if not ok:
            MISMATCHES.append((since, expected, read, n))
            log(f"  !!! the game is on channel {read}, but data since {since} was labelled channel {expected}: "
                f"{n} crawls marked wrong (channel_confirmed = 0)")
    db.commit()
    if not ok or expected is None:
        STATE.update(channel=read, since=_now())
    STATE["pauses"] = sr.PAUSES
    return ok


def read_window(hwnd, log=print):
    """The channel the game is on, from the Change Channel window (opens it, reads the blue button,
    closes it), not recorded. None if it can't be read: counts only when two readings agree."""
    anchor = open_window(hwnd, log)
    if anchor is None:
        return None
    cursor_off_window(hwnd, anchor)
    readings = [on_channel(sr.grab(hwnd), anchor) for _ in range(2)]
    close_window(hwnd, log)
    if readings[0] is None or readings[0] != readings[1]:
        log(f"  couldn't read the channel (readings {readings})")
        return None
    return readings[0]


MENU_BUTTON = cv2.imread(os.path.join(ROOT, "templates", "menu_button.png"))   # the bottom bar's MENU (Windows)
CHANGE_ITEM = (44, 33)    # the game menu's CHANGE CHANNEL item, from the top-left of its "GAME MENU" title (probe 2026-10-16)
CANCEL_BUTTON = (525, 147)   # the Change Channel window's CANCEL, from the top-left of its title (probe 2026-10-16)


def read_by_clicks(hwnd, log=print):
    """The channel, read with mouse clicks only: MENU on the bottom bar -> CHANGE CHANNEL -> the blue button -> CANCEL
    (no Esc / Enter: with a store window up, Esc may close it and letters go into its title; owner 2026-10-16: a store
    set up by hand must have its channel recorded too). None if any step isn't seen; the window closed either way.
    The game server's own channel first (packet_shop.channel_now: nothing clicked; owner, 2026-11-26: "everything that
    can be packeted be done as a primary")."""
    import packet_shop
    ch = packet_shop.channel_now()
    if ch is not None:
        return ch
    if MENU_BUTTON is None:
        return None
    f = sr.grab(hwnd)
    anchor = find_window(f)
    if anchor is None:
        if not menu_open(f):
            res = cv2.matchTemplate(f, MENU_BUTTON, cv2.TM_CCOEFF_NORMED)
            _, score, _, (x, y) = cv2.minMaxLoc(res)
            if score < MATCH_MIN:
                log(f"  the MENU button isn't seen ({score:.2f})")
                return None
            sr.click(hwnd, x + MENU_BUTTON.shape[1] // 2, y + MENU_BUTTON.shape[0] // 2, jitter_x=0, jitter_y=0)
            ok, f = _wait_for(hwnd, menu_open, 2.0)
            if not ok:
                log("  MENU didn't open the game menu")
                return None
        m = _find(f, MENU_TITLE)
        if m is None:
            return None
        sr.click(hwnd, m[0] + CHANGE_ITEM[0], m[1] + CHANGE_ITEM[1], jitter_x=0, jitter_y=0)
        anchor, f = _wait_for(hwnd, find_window, 2.0)
        if not anchor:
            log("  CHANGE CHANNEL didn't open the channel window")
            if menu_open(sr.grab(hwnd)):   # (closed again by its own button: MENU)
                res = cv2.matchTemplate(sr.grab(hwnd), MENU_BUTTON, cv2.TM_CCOEFF_NORMED)
                _, score, _, (x, y) = cv2.minMaxLoc(res)
                if score >= MATCH_MIN:
                    sr.click(hwnd, x + MENU_BUTTON.shape[1] // 2, y + MENU_BUTTON.shape[0] // 2, jitter_x=0, jitter_y=0)
            return None
    cursor_off_window(hwnd, anchor)
    readings = [on_channel(sr.grab(hwnd), anchor) for _ in range(2)]
    sr.click(hwnd, anchor[0] + CANCEL_BUTTON[0], anchor[1] + CANCEL_BUTTON[1], jitter_x=0, jitter_y=0)
    gone, _ = _wait_for(hwnd, lambda fr: not find_window(fr), 2.0)
    if not gone:
        log("  CANCEL didn't close the channel window")
    if readings[0] is None or readings[0] != readings[1]:
        log(f"  couldn't read the channel (readings {readings})")
        return None
    _record_read(readings[0], log)
    return readings[0]


def current_channel(hwnd, log=print):
    """Read the channel the game is on: from the game server's latest "set field" (packet_shop.channel_now, no window
    opened, ~2 s saved), else the Change Channel window (read_window). None if it can't be read. Each read is
    recorded, and confirms the channel of the crawls since the last change."""
    import packet_shop
    read = packet_shop.channel_now()
    if read is None:
        read = read_window(hwnd, log)
    if read is not None:
        _record_read(read, log)
    return read


def change_channel(hwnd, ch, log=print, confirm=True, after_click=None):
    """Go to channel ch. True if the game changed to it (or was already on it). Opens the Change
    Channel window once: reads our channel (which also confirms the channel of everything crawled
    since the last change), double-clicks ch's button, and confirms the change by watching the game
    load the channel (the window closes and the screen goes dark, then comes back) rather than
    opening the window again; the next read (the next change, or the end of the run) confirms it.
    Changing channel inside a Free Market room lands in the Free Market Entrance (seen live
    2026-10-08), so channels are only changed in the Entrance: anywhere else this refuses (returns False).
    confirm=False (a buy order trip, owner 2026-10-12: "stop double checking channels"): no read of the window after the
    change (~1.9 s); the fade says it happened, and the next change's read (before its click) confirms it."""
    global LAST_REFUSED, LAST_UNANSWERED
    LAST_REFUSED = LAST_UNANSWERED = False
    import room_mover   # (imports this module)
    where = room_mover.where_am_i(hwnd)   # (no reading if it's known: e.g. we just came out of a room)
    if where != "entrance":
        log(f"  not changing channel: only done in the Free Market Entrance, and the map reads {where!r}")
        return False
    t0 = time.time()
    import packet_shop
    server = packet_shop.channel_now()   # (the game server's latest set field)
    if server == ch:   # (already there, no window opened)
        _record_read(ch, log)
        log(f"  already on channel {ch} (the game server's message)")
        return True
    anchor = open_window(hwnd, log, aim=ch)
    if anchor is None:
        return False
    if server is not None:
        # (the server's channel, not the window's blue button read off the screen: owner, 2026-11-17, "we should trust
        #  packet information vs ocr. always")
        now = server
    else:
        cursor_off_window(hwnd, anchor)   # (the buttons are read off the screen: the cursor mustn't cover one)
        f = sr.grab(hwnd)
        now = on_channel(f, anchor)
        if now is None or now != on_channel(sr.grab(hwnd), anchor):
            log("  couldn't read the current channel")
            close_window(hwnd, log)
            return False
    if not _record_read(now, log):
        close_window(hwnd, log)
        return False
    if now == ch:
        log(f"  already on channel {ch}")
        close_window(hwnd, log)
        return True
    x, y, w, h = button_box(anchor, ch)
    asked = time.time()   # (before the click: the request can leave before click() returns)
    if AIMED[0] is not None and AIMED[0][0] == anchor:   # (the cursor is on it already: no glide, a short hover)
        sr.click(hwnd, *AIMED[0][1], double=True, placed=True)
    else:
        sr.click(hwnd, x + w // 2, y + h // 2, double=True, jitter_x=8)
    t1 = time.time()
    if after_click is not None:   # (while the channel loads: a buy trip's hand to the order's sign, room_mover.pre_aim_early)
        after_click()
    deadline, darkest, closed, f, again = t1 + CHANGE_TIMEOUT_S, 255.0, False, None, 0
    while time.time() < deadline:
        if packet_shop.channel_refused(since=asked):
            # The server's refusal, at once (not CHANGE_REFUSED_S without a fade): the game closes the window itself and
            # stays where it was, no message to close (failed/210633_channel_1.png): the next try can start right away
            return _refused(hwnd, ch, asked, log)
        f = sr.grab(hwnd)
        level = float(f[30:690:4, ::4].mean())
        darkest = min(darkest, level)
        closed = closed or find_window(f) is None
        by_server = packet_shop.channel_now(since=asked) == ch
        if not by_server and darkest >= room_mover.FADE_DARK and time.time() - t1 > CHANGE_REFUSED_S:
            # The window still open with the current channel selected: neither click was taken (2026-11-12 15:01, a
            # display of its own: the pointer on CH.38, CH.27 still selected; by hand it went), not a refusal: again.
            if not closed and again < 2 and [c for c, s in button_states(f, anchor).items() if s == "blue"] == [now]:
                again += 1
                log(f"  the double-click on channel {ch} wasn't taken (channel {now} still selected; in front: "
                    f"{sr.gio.foreground_title()!r}): again")
                asked = time.time()
                sr.click(hwnd, x + w // 2, y + h // 2, double=True, jitter_x=8)
                t1, deadline, darkest = time.time(), time.time() + CHANGE_TIMEOUT_S, 255.0
                continue
            break   # (never went dark: the game didn't start loading a channel)
        if by_server or (closed and darkest < room_mover.FADE_DARK and level > 2 * room_mover.FADE_DARK):
            # (the new channel's map from the game server: on at once, not after the screen's fade and SETTLE_S;
            # owner, 2026-11-24: "see from packets if you immediately can go to next step")
            if not by_server:
                time.sleep(SETTLE_S)   # the map is showing; let it finish fading in
            STATE.update(channel=ch, since=_now(), pauses=sr.PAUSES)
            _log_db("changed", ch, now).commit()
            t2 = time.time()
            if not confirm:
                log(f"  channel {now} -> {ch}: {time.time() - t0:.1f}s (window and double-click {t1 - t0:.1f}s, "
                    f"loading {t2 - t1:.1f}s; not read again)")
                return True
            # The fade only says the game loaded a map, not which channel: read it now, so every crawl on this
            # channel has a real read before it (confirm_from_earlier_reads, for a run that's stopped before the read
            # after them): from the new channel's "set field" (the game server's own message, no window: ~1.8 s
            # saved a change), else the window (~2 s)
            import packet_shop
            read = packet_shop.channel_now(since=t1, wait_s=1.0)
            if read is None:
                read = read_window(hwnd, log)
            if read is not None and read != ch:
                log(f"  !!! the screen faded after the change to channel {ch}, but the game is on channel {read}")
                _log_db("read", read, ch, note="right after a change that seemed to happen").commit()
                STATE.update(channel=read, since=_now(), pauses=sr.PAUSES)
                room_mover.set_location(None)
                return False
            if read is None:
                log(f"  couldn't read the channel after changing to {ch}; the next read confirms it")
            else:
                _log_db("read", read, ch, note="right after the change").commit()
            log(f"  channel {now} -> {ch}: {time.time() - t0:.1f}s (window and double-click {t1 - t0:.1f}s, "
                f"loading {t2 - t1:.1f}s, reading it {time.time() - t2:.1f}s)")
            return True
        time.sleep(0.05)
    log(f"  the change to channel {ch} didn't happen ({time.time() - t1:.1f}s after the double-click; window "
        f"{'closed' if closed else 'still open'}, darkest screen {darkest:.0f}): channel full or change refused?")
    if f is not None:
        cv2.imwrite(sr.capture_path("failed", what=f"channel_{ch}"), f)
    close_window(hwnd, log)
    if darkest < room_mover.FADE_DARK:   # (the screen went dark: something happened, read the map before anything
        room_mover.set_location(None)    # else; never dark, a refusal: still where we were, no read before the retry)
    STATE.update(channel=None, since=None)   # (read again before any crawl)
    LAST_REFUSED = closed and darkest >= room_mover.FADE_DARK
    # The game server's own answer, when the recording runs: a refusal (S 0x1b4) comes ~5 ms after the request. None
    # came: the server didn't answer at all, a dead connection the client hasn't noticed, not "full or busy"
    # (2026-11-16 21:05: the PC's Wi-Fi address changed under the game; 40+ changes "refused" for 5 min, never counted
    # as stuck). Counted as stuck then, so STUCK_CHANNELS of them restart the client.
    import packet_shop
    if LAST_REFUSED and packet_shop.channel_refused(t1) is False:
        LAST_REFUSED, LAST_UNANSWERED = False, True
        log("  (no refusal from the game server either: it didn't answer, its connection may be dead)")
    return False


REFUSED_CLOSE_S = 0.5   # after the server's refusal: the longest to wait for the game to close the window itself


def _refused(hwnd, ch, asked, log):
    """change_channel's end when the server refused the change (packet_shop.channel_refused): the window is let close by
    the game (an Esc while it closes would open the game menu), closed by hand only if it stays."""
    global LAST_REFUSED
    log(f"  channel {ch}: the server refused it (full or busy), {time.time() - asked:.2f}s after the double-click")
    deadline = time.time() + REFUSED_CLOSE_S
    while time.time() < deadline and find_window(sr.grab(hwnd)):
        time.sleep(0.03)
    close_window(hwnd, log)
    STATE.update(channel=None, since=None)   # (read again before any crawl)
    LAST_REFUSED = True
    return False


if __name__ == "__main__":
    import sys
    hwnd = sr.find_game_window()
    sr.bring_to_front(hwnd)
    time.sleep(0.5)
    if len(sys.argv) > 1:
        print("changed" if change_channel(hwnd, int(sys.argv[1])) else "change failed")
    print("channel:", current_channel(hwnd))

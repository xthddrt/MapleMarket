"""Back into the game from its login screens, e.g. after the server disconnected us (the owner's steps,
2026-10-09): Login (the game has the ID and password saved; nothing is typed), the world Windia, a channel
(CH.18, double-click; another one if it's greyed out), Select a character (the one highlighted, the last
played). That lands in a Free Market room or the Entrance, where the mover carries on.

The login screens' buttons are found by reading their text on the screen (OCR); a fixed position is clicked only
for Login while its word isn't read, and for logout's LOGOUT (from the menu's title) and Back.
"""
import random
import time

import cv2

import account_block
import shop_reader as sr

LOGIN_CHANNEL = 18
LOAD_TIMEOUT_S = 120  # from the login screen to standing in the game
POLL_S = 0.3          # between two looks at the login screens: the next step as soon as its screen shows
CLICK_AGAIN_S = 2.5   # ... but a screen's button clicked again only after this long (the server may still be answering)
LOGIN_BUTTON = (985, 345)   # the login screen's Login button (client coordinates), where its word isn't read
LOGIN_AGAIN_S = 10    # the Login button clicked again, unread, after this long on the login screen with nothing changed
#   (the cursor left on the button after its click hides the word: OCR read "Losin" or "LOC", mini-5 :8, 2026-12-04)
CHANNEL_LIT_SATURATION = 110   # ~160-170 on a channel you can pick, ~57-64 greyed out (2026-10-09)


def words(frame):
    """[(text, x, y)] of the text on screen (centre of each OCR box), in client coordinates."""
    res, _ = sr.ocr(frame)
    return [(t.strip(), int((b[0][0] + b[2][0]) / 2), int((b[0][1] + b[2][1]) / 2)) for b, t, _ in res or []]


def find(ws, test, right_of=0):
    hits = [w for w in ws if test(w[0].replace(" ", "").lower()) and w[1] >= right_of]
    return min(hits, key=lambda w: w[2]) if hits else None   # the highest one


WORLD = "windia"   # the world every runner plays (the market it reads)


def selected_world(ws):
    """The world whose channels the world/channel screen lists: its name over them, one of the world tabs' names at the
    top (a new account's client: tabs ZENITH (185) and WINDIA, ZENITH's channels under its name at y 372)."""
    tabs = {t.replace(" ", "").lower() for t, x, y in ws if y < 250}
    return next((t.replace(" ", "").lower() for t, x, y in ws if y > 300 and t.replace(" ", "").lower() in tabs), None)


def screen(ws):
    """Which login screen this is: "login", "world", "channels", "character", or None (the game, or loading)."""
    if find(ws, lambda t: t.startswith("ch.") and t[3:].isdigit()):
        return "channels"
    if find(ws, lambda t: "log-in" in t) or (find(ws, lambda t: t == "password") and find(ws, lambda t: t == "login")):
        return "login"
    if find(ws, lambda t: "world/channel" in t):
        return "world"
    if find(ws, lambda t: t in ("character", "characfer")) and find(ws, lambda t: t.startswith("select"), right_of=700):
        return "character"
    return None


def in_game(frame):
    """In the game, not on its login screens. The game's own messages first (owner, 2026-11-26): a map load since its
    latest login-server connection (packet_shop.back_at_login); else its status bar at the bottom of the screen (level,
    HP/MP/EXP, Cash Shop, Menu), read."""
    import packet_shop
    back = packet_shop.back_at_login()
    if back is not None and packet_shop.FEED is not None and packet_shop.FEED.room_at is not None:
        return not back
    text = sr.ocr_text(frame[frame.shape[0] - 60:, 280:1100]).upper()
    return sum(k in text for k in ("LV", "HP", "MP", "EXP", "CASH", "MENU")) >= 3


def channel_lit(frame, x, y):
    """A channel tile you can pick is coloured (its gauge); a full or closed one is greyed out."""
    gauge = frame[int(y) + 6:int(y) + 16, int(x) - 25:int(x) + 35]   # the bar under the "CH.n" label
    if gauge.size == 0:
        return False
    return float(cv2.cvtColor(gauge, cv2.COLOR_BGR2HSV)[..., 1].mean()) > CHANNEL_LIT_SATURATION


def recover_module():
    """account_recover (Windows) or account_recover_mac (the Mac, and Linux: the same launcher under Wine): the same
    run(log, why)."""
    import sys
    if sys.platform != "win32":
        import account_recover_mac
        return account_recover_mac
    import account_recover
    return account_recover


def _forget_place():
    """The channel and place known before a login are gone (the login puts us on LOGIN_CHANNEL or the first one lit, on
    another map): forgotten, so the next channel read is a fresh read, not a "mismatch" that stops the pass.
    After a client restart too: the new game can come up already in the game, its login screens never seen
    (2026-11-17)."""
    import channel
    import room_mover
    channel.STATE.update(channel=None, since=None)
    room_mover.set_location(None)


DROPS_BEFORE_RESTART = 3   # drops in a row tolerated; the next one restarts everything (owner, 2026-11-17)
DROP_ROW_S = 10 * 60       # a drop within this of the previous one is "in a row"
_drops = {"n": 0, "last": 0.0}


def drop_in_a_row(now=None):
    """A drop of the game's server connection (a pass ended by Disconnected), counted: True when it's more than
    DROPS_BEFORE_RESTART in a row, each within DROP_ROW_S of the one before (the count starts again then): the caller
    restarts everything, as a fresh start had run 20-30 min without a drop (2026-11-17)."""
    now = time.time() if now is None else now
    _drops["n"] = _drops["n"] + 1 if now - _drops["last"] < DROP_ROW_S else 1
    _drops["last"] = now
    if _drops["n"] > DROPS_BEFORE_RESTART:
        _drops["n"] = 0
        return True
    return False


def restart_client(why, log=print, pause_s=0, fresh=False, new_exit=False, force=False):
    """The owner's client restart (account_recover: close the game and the launcher, sign in with Google, PLAY): the
    new game window, or None (it couldn't: alerted). The Mac's own steps: account_recover_mac. pause_s: a wait between
    closing and starting again (client_refresh's 12-hour restart: 2 minutes). fresh: everything restarted before PLAY
    (Linux, the game's own display: the sandbox and the display; account_recover_mac.restart_everything). new_exit: the
    VPN tunnel connected again on the way (a moved exit, exit_drift). force: past the restart guard. Any restart while
    the VPN exit has moved (a stall, a lost connection) is done as that one: on a new exit, past the guard."""
    if not new_exit:
        d = exit_drift()
        if d:
            log(f"  {why}: {d[0]}")
            log(f"=== {d[0]}: restarting everything now, on a new VPN exit")
            why, fresh, new_exit, force = d[0], True, True, d[1]
    try:
        account_recover = recover_module()
    except ImportError as e:
        log(f"  {why}; the game can't be restarted by itself on this PC ({e}): stopping for the owner")
        return None
    try:
        # (fresh, new_exit and force only where run takes them: account_recover_mac; Windows' account_recover as before)
        fresh_kw = {}
        if getattr(account_recover, "__name__", "") == "account_recover_mac":
            fresh_kw = {k: True for k, v in (("fresh", fresh), ("new_exit", new_exit), ("force", force)) if v}
        hwnd = account_recover.run(log, why, pause_s=pause_s, **fresh_kw)
        if hwnd:
            _forget_place()   # (a new game: it may come up already in the game, its login screens never seen)
            import room_mover
            room_mover.minimap_new_game()   # (its minimap panel set up again: top left, maybe collapsed)
        return hwnd
    except Exception as e:   # noqa: BLE001  (Stuck is alerted inside run; anything else here: alerted the same way)
        account_recover._alert(f"{why}; the restart hit an error ({type(e).__name__}: {e})", log)
        return None


# The VPN exit's address changed under the tunnel (exit_watch.py): the game's connection went with it, so a stall's cause
# is known. Everything is restarted at once (owner, 2026-11-29), on a new exit (the tunnel taken down: the sandbox's
# start connects another; a residential node that moved once moves again: 4 times in a day, Mini-5 2026-11-29), past the
# restart guard (MM_RESTART_GUARD_MIN). At most DRIFT_FORCED_MAX such in DRIFT_FORCED_S, then the guard as ever.
DRIFT_FORCED_MAX = 3
DRIFT_FORCED_S = 3600
_drift_forced = []


def exit_drift(look=True):
    """(why, force) when this display's VPN exit changed its address since the sandbox started (exit_watch), taken as
    handled (not reported again); None otherwise or with no watch (no VPN of its own, not Linux). look: a look of its
    own through the tunnel (up to ~4 s) when the watch's last (every 20 s) saw nothing: for a stall. force: past the
    restart guard, while under DRIFT_FORCED_MAX in DRIFT_FORCED_S."""
    try:
        import exit_watch
        drift = exit_watch.drifted() or (exit_watch.check_now() if look else None)
    except Exception:   # noqa: BLE001  (no watch here: nothing known)
        return None
    if not drift:
        return None
    exit_watch.acknowledge(drift[1])
    now = time.time()
    _drift_forced[:] = [t for t in _drift_forced if now - t < DRIFT_FORCED_S]
    force = len(_drift_forced) < DRIFT_FORCED_MAX
    if force:
        _drift_forced.append(now)
    return (f"the VPN exit changed by itself ({exit_watch.masked(drift[0])} -> {exit_watch.masked(drift[1])}): "
            "the game's connection goes with it"), force


def restart_on_drift(log=print, look=True):
    """exit_drift, and if so everything restarted on a new exit: GameRestarted once back in the game. None: no drift.
    False: the restart couldn't be done (alerted)."""
    d = exit_drift(look)
    if not d:
        return None
    log(f"=== {d[0]}: restarting everything now, on a new VPN exit")
    return restart_or_stop(d[0], log, fresh=True, new_exit=True, force=d[1])


# A game that showed none of its login screens in a whole try (LOAD_TIMEOUT_S): its start hung, not a restart loop.
# Everything (the sandbox, which ends a game that won't close, and the display) is restarted at once, past the guard, on
# any try (owner, 2026-12-04: linux-home-2 :5's window stayed white after PLAY; the guard and the login loop's own waits
# would have kept it ~17 min). At most NOSHOW_FORCED_MAX in NOSHOW_FORCED_S, then the guard as for any restart. Only on
# a display of its own (restart_everything).
NOSHOW_FORCED_MAX = 3
NOSHOW_FORCED_S = 3600
_noshow_forced = []


def noshow_restart_ok():
    """True (a restart taken) when a game that showed none of its login screens may be restarted now, past the guard:
    on a display of its own, under NOSHOW_FORCED_MAX in NOSHOW_FORCED_S."""
    try:
        if not recover_module()._own_display():
            return False
    except Exception:   # noqa: BLE001  (Windows' account_recover has none: as before)
        return False
    now = time.time()
    _noshow_forced[:] = [t for t in _noshow_forced if now - t < NOSHOW_FORCED_S]
    if len(_noshow_forced) >= NOSHOW_FORCED_MAX:
        return False
    _noshow_forced.append(now)
    return True


def restart_or_stop(why, log=print, pause_s=0, fresh=False, new_exit=False, force=False):
    """Stuck and nothing else fixed it (owner, 2026-10-14): the client restarted, then the login, then GameRestarted
    (the runner's next turn). False: it couldn't (alerted). The arguments: as in restart_client."""
    hwnd = restart_client(why, log, pause_s, fresh=fresh, new_exit=new_exit, force=force)
    if hwnd is None:
        return False
    if ensure_in_game(hwnd, log):
        raise GameRestarted(f"the game was started again ({why})")
    return False


def says_unverified(words_text):
    """The game's "This account has not been verified. Please follow the instructions in your email to complete
    verification before playing MapleStory." box (2026-10-14, AMWF after a disconnect)."""
    t = (words_text or "").lower().replace(" ", "")
    return "notbeenverified" in t or ("verification" in t and "email" in t)


class Disconnected(Exception):
    """The game left the field mid-pass (its connection to the server lost): the crawl stops at once, and the runner's
    next pass logs back in (ensure_in_game). Not a RuntimeError, which the crawl's own handlers catch. (2026-11-15
    13:21: the channel connection was cut; 20 shops "didn't open" for 4 min behind the login screen's box.)"""


def check_connected():
    """Disconnected at once when the game went back to its login server (packet_shop.back_at_login: its channel server
    cut it off): the runner's next pass logs back in, instead of the scraper's next steps failing one by one on the
    login screen first (owner, 2026-11-17)."""
    import packet_shop
    if packet_shop.back_at_login():
        raise Disconnected("the game server cut the connection (the game is back at its login server)")


LOST_BOX = ("unabletoconnect", "disconnected", "connectionwiththeserver", "lostconnection")
LOST_BOX_OK_TRIES = 2   # the box closed with OK and the login tried again this often, then the client restarted


def connection_lost(words_text):
    """The game's lost-connection box, e.g. "Unable to connect to the game server. Please try again later." with an
    OK button (2026-11-15 13:21, over the login screen after the channel connection was cut)."""
    t = (words_text or "").lower().replace(" ", "")
    return any(k in t for k in LOST_BOX)


class GameRestarted(Exception):
    """The game was closed and started again (account_recover) and we're back in it: its window is new, so the runner
    starts its next turn (task_runner) instead of going on with the old window."""


class AccountBlocked(BaseException):
    """Nexon blocked this account (its box over the login screen; account_block.py): nothing more is tried. A
    BaseException, as SystemExit is: every retry on the way (ensure_in_game, restart_client, the runner's passes) catches
    Exception, and none of them can help here (mini-5 :8, 2026-12-05: 7 restarts in 2.5 h)."""


def _blocked(frame, text, log):
    """The blocked box seen: the screen saved, the mark written, one alert; AccountBlocked raised. Nothing clicked (its
    OK closes the game; the box stays for the owner to see)."""
    path = sr.capture_path("failed", what="blocked_login")   # (a login screen: pc_share never uploads it)
    try:
        cv2.imwrite(path, frame)
    except Exception:   # noqa: BLE001  (the mark and the alert matter more)
        path = None
    mark = account_block.note(text, path)
    why = account_block.why(mark)
    log(f"=== login: the game says this account has been {mark['kind'] or ''}{' ' if mark['kind'] else ''}blocked "
        f"by Nexon; screenshot: {path}")
    log(f"=== {why}: no more logins, restarts or sign-ins for it; this runner ends, its keeper too")
    try:
        import money_swap
        money_swap._alert(f"{money_swap.account() or 'this PC'}: {why}", kind="account_blocked")
    except Exception:   # noqa: BLE001
        pass
    raise AccountBlocked(why)


TRIES_BEFORE_WAIT = 5    # login tries in a row (each up to LOAD_TIMEOUT_S) before a long wait (owner, 2026-10-15)
# ... for a round that saw maintenance (the launcher saying so, maintenance.seen) the wait is until the next
# :10 or :40 (maintenance.next_try; owner, 2026-12-17), begun at once when there's no game window left to try on. Any
# other round of failed tries (Google's check left for the owner, a launcher that didn't come up) waits 5 min (owner,
# 2026-11-28)
WAIT_NO_MAINTENANCE_S = 5 * 60
BETWEEN_TRIES_S = 30
# ... and 1 min when the round's sandbox couldn't start for want of its VPN (linux/sandbox.sh touches
# logs/sandbox-N.novpn then; owner, 2026-12-16)
WAIT_NO_VPN_S = 60


def _no_vpn_since(t):
    """True when this display's sandbox was refused for want of its VPN at or after t (sandbox.sh's mark)."""
    import os
    n = os.environ.get("DISPLAY", "").lstrip(":")
    try:
        return os.path.getmtime(os.path.join(sr.ROOT, "logs", f"sandbox-{n}.novpn")) >= t
    except (OSError, AttributeError):
        return False


def ensure_in_game(hwnd, log=print):
    """In the game, logging in if needed, and never giving up (owner, 2026-10-15): a try is _login_try (the login
    screens for up to LOAD_TIMEOUT_S; the first try of each round may also restart the client, within account_recover's
    restart guard); after TRIES_BEFORE_WAIT failed tries in a row, alerted, a wait (WAIT_NO_MAINTENANCE_S or
    WAIT_NO_VPN_S; to :10 or :40 in a maintenance), then the next round. Maintenance seen and no game window left: no
    more tries in that round (only its first one starts the client). True once in the game (GameRestarted when the
    client was started again on the way); False only when the client was started here but its login didn't get in."""
    import maintenance   # (the game's "cannot access the game" popup: closed, then on as below)
    fails, tries, round_start = 0, 0, time.time()   # (tries: in this round)
    while True:
        first = tries == 0
        if first:
            round_start = time.time()
        try:
            popup = maintenance.close(log)   # (the launcher next, on any try: it says whether it's a maintenance)
            if popup:
                hwnd = None
            elif hwnd is None or sr.grab(hwnd) is None:
                hwnd = _game_window()
            if hwnd is None and (first or popup):
                # (no game at all: closed, or a restart in a maintenance couldn't start it again): started through the
                # launcher, once a round, and after its popup (owner, 2026-12-17)
                new = restart_client("the game showed its popup" if popup else "the game isn't open", log)
                if new is not None:
                    return _login_try(new, log, may_restart=False) and _restarted(log)
            if hwnd is not None and _login_try(hwnd, log, may_restart=first):
                if fails:
                    log(f"  login: in the game after {fails} failed tries")
                import overlay
                overlay.close(log)   # (Nexon's overlay, ~0.57 GB, unused: owner, 2026-12-10; at most once a minute)
                return True
        except GameRestarted:
            raise
        except Exception as e:   # noqa: BLE001  (the window gone, a read failing: another try)
            log(f"  login: try failed ({type(e).__name__}: {e})")
            hwnd = None
        fails, tries = fails + 1, tries + 1
        down = maintenance.seen_since(round_start)
        if tries < TRIES_BEFORE_WAIT and not (down and _game_window() is None):
            log(f"  login: not in the game (try {tries} of {TRIES_BEFORE_WAIT}); trying again in "
                f"{BETWEEN_TRIES_S} s")
            time.sleep(BETWEEN_TRIES_S)
            continue
        tries = 0
        if down:
            at = maintenance.next_try()
            wait_s = max(1.0, at - time.time())
            # (the PCs tab reads the time from this line: central_server.pc_maintenance)
            msg = (f"not in the game (the game is down for maintenance): trying again at "
                   f"{time.strftime('%H:%M', time.localtime(at))}, then at every :10 and :40 while it lasts")
        else:
            wait_s = WAIT_NO_VPN_S if _no_vpn_since(round_start) else WAIT_NO_MAINTENANCE_S
            msg = (f"not in the game after {TRIES_BEFORE_WAIT} login tries in a row (no maintenance seen): waiting "
                   f"{wait_s // 60} min, then trying again")
        log(f"=== login: {msg}")
        try:
            import money_swap
            money_swap._alert(f"{money_swap.account() or 'this PC'}: {msg}", kind="login_waiting")
        except Exception:   # noqa: BLE001
            pass
        time.sleep(wait_s)
        hwnd = _game_window() or hwnd


TARGET_CHANNEL = [None]        # the channel the next login picks instead of LOGIN_CHANNEL (the lone buyer logging in for
                               # a buy order), or a random one when it can't be picked (owner, 2026-11-25)
LOGOUT_BELOW_CHANGE = 4 * 26   # the game menu's LOGOUT, its fifth item, under CHANGE CHANNEL (channel.CHANGE_ITEM)
BACK_BUTTON = (250, 610)       # the character and the world screens' Back, the same place on both


def logout(hwnd, log=print):
    """Out of the game to its first login page, where the lone buyer holding nothing idles (owner, 2026-11-25): the game
    menu's LOGOUT and the OK of "Are you sure you want to logout?" (the character screen ~3 s later), its Back (the
    world screen), Back again and the OK of "Return to the login screen?". ensure_in_game goes back in from there
    (11 s, no launcher, while the passport is still good). True once the login page shows; False with a step not seen
    (only a box that says logout, or return to the login screen, gets its OK)."""
    import channel
    import room_crawler
    import store
    channel.cursor_off_menu(hwnd)
    frame = sr.grab(hwnd)
    a = sr.find_anchor(frame)
    if a is not None and store.is_own_store(frame, a):
        # (Esc on our own store asks "close your store?", which no step here answers)
        log("  logout: our store is open: not logging out (store.close_store closes it)")
        return False
    for _ in range(3):
        if channel.menu_open(frame):
            break
        channel._key("esc")
        frame = channel._wait_for(hwnd, channel.menu_open, 3.0)[1]
    at = channel._find(frame, channel.MENU_TITLE)
    if at is None:
        log("  logout: Esc didn't open the game menu")
        return False
    sr.click(hwnd, at[0] + channel.CHANGE_ITEM[0], at[1] + channel.CHANGE_ITEM[1] + LOGOUT_BELOW_CHANGE,
             jitter_x=8, jitter_y=3)
    ok = None
    for _ in range(30):
        time.sleep(0.1)
        frame = sr.grab(hwnd)
        ok = room_crawler.popup_ok_button(frame)
        if ok is not None:
            break
    if ok is None or "logout" not in (room_crawler.popup_text(frame, ok) or "").lower().replace(" ", ""):
        log("  logout: the game didn't ask about logging out" + ("" if ok is None else ": that box left alone"))
        return False
    sr.click(hwnd, *ok)
    deadline, clicked = time.time() + 45, 0.0
    left, top, _, _ = sr.client_rect(hwnd)
    while time.time() < deadline:
        time.sleep(0.4)
        ws = words(sr.grab(hwnd))
        if "returntotheloginscreen" in "".join(w for w, _, _ in ws).replace(" ", "").lower():
            w = find(ws, lambda t: t == "ok")
            if w and time.time() - clicked > 1.5:
                sr.click(hwnd, w[1], w[2])
                clicked = time.time()
            continue
        now = screen(ws)
        if now == "login":
            log(f"  logout: out of the game, on its login page ({_hms()})")
            return True
        if now is not None and time.time() - clicked > 2.0:   # (the character screen, then the world's)
            sr.click(hwnd, *BACK_BUTTON, jitter_x=12, jitter_y=4)
            sr.move_mouse(left + 683, top + 300)   # (off the button: the next look reads the screen's words)
            clicked = time.time()
    log("  logout: the login page didn't show in 45 s")
    return False


def _game_window():
    """The game's window, or None (sr.find_game_window raises when there's none)."""
    try:
        return sr.find_game_window()
    except Exception:   # noqa: BLE001
        return None


def window_gone(hwnd):
    """True when the game's window we hold is gone (closed, or a maintenance popup in its place: another window)."""
    return sr._window_gone(hwnd)


def _hms():
    return time.strftime("%H:%M:%S")


def _at_login_server():
    try:
        import packet_shop
        return packet_shop.at_login_server()
    except Exception:   # noqa: BLE001  (not known: the screen decides)
        return None


def _close_launcher(log):
    """Linux, the game on its own display: the Nexon launcher (about 1 GB with its Chrome parts) closed once the game is
    in a map, which runs without it (owner, 2026-11-22). Only this game's (its Wine prefix); a later sign-in opens it
    again (account_recover_mac)."""
    import os
    import sys
    if not (sys.platform.startswith("linux") and os.environ.get("MM_SANDBOX")):
        return
    try:
        import account_recover_mac
        account_recover_mac.close_launcher(log)
    except Exception as e:   # noqa: BLE001  (left running: only memory)
        log(f"  login: the Nexon launcher couldn't be closed ({type(e).__name__}: {e}); left running")


def _login_try(hwnd, log=print, may_restart=True, stop_at=None):
    """One try: if the game is on its login screens, go through them into the game. True when in the game. The game's
    "This account has not been verified" box: the owner's fix (account_recover; owner, 2026-10-14), then the login
    from the new game's screen, and GameRestarted once in; not fixed: False at once. may_restart: stuck at
    the login, the client restarted once (else only when no login screen showed: noshow_restart_ok).
    stop_at="character": True on reaching character select, nothing picked there (a new account has no character yet:
    new-to-fm/to_character_select.py)."""
    deadline, last, restarted, connecting = time.time() + LOAD_TIMEOUT_S, None, False, False
    lost, clicked, box, login_at = 0, {}, False, LOGIN_BUTTON
    char_at = None   # (when character select came up; None off it, or once the server answers "connecting")

    def may_click(what):   # (the same button not again within CLICK_AGAIN_S)
        if time.time() - clicked.get(what, 0.0) < CLICK_AGAIN_S:
            return False
        clicked[what] = time.time()
        return True

    while time.time() < deadline:
        frame = sr.grab(hwnd)
        ws = words(frame)
        text = " ".join(w for w, _, _ in ws)
        if account_block.says_blocked(text):
            # (Nexon's "This ID has been permanently blocked" box over the login screen: first, as no click can help)
            _blocked(frame, text, log)
        if connection_lost(text):
            # (the owner, 2026-11-15: click OK and sign in again, or restart through the launcher: OK first, as it's
            # quick; the box back again means the login itself fails (a passport already used?): a fresh sign-in)
            again, box = box, True
            if again and time.time() - clicked.get("ok", 0.0) < CLICK_AGAIN_S:
                time.sleep(POLL_S)   # (the same box, OK clicked a moment ago: on its way out)
                continue
            clicked["ok"] = time.time()
            lost += 1
            if lost > LOST_BOX_OK_TRIES and not restarted:
                log(f"  login: the game still can't connect after OK and {LOST_BOX_OK_TRIES} logins: restarting it")
                new = restart_client("the game lost its connection to the server", log)
                if new is None:
                    return False
                hwnd, restarted, last, lost = new, True, None, 0
                deadline = time.time() + LOAD_TIMEOUT_S
                continue
            ok = find(ws, lambda t: t == "ok")
            log(f"  login: the game says it lost its connection to the server ({lost}): OK, then signing in again")
            if ok:
                sr.click(hwnd, ok[1], ok[2])
            time.sleep(POLL_S)
            continue
        box = False
        if says_unverified(text):
            log("  login: the game says this account has not been verified")
            new = restart_client("the account isn't verified", log)
            if new is None:
                return False
            hwnd, restarted, last = new, True, None
            deadline = time.time() + LOAD_TIMEOUT_S
            continue
        # A shop title such as "CH.18" also looks like the channel screen; the game's status bar wins. Not looked for
        # when the words show a login screen and the recording has the game at its login server (4-6 s of OCR a look;
        # packet_shop.at_login_server)
        now = screen(ws)
        playing = False if now is not None and _at_login_server() else in_game(frame)
        now = None if playing else now
        if now is None:
            if playing:
                if last is not None:
                    log(f"  login: back in the game ({_hms()})")
                import chat_box
                chat_box.keep_minimized(hwnd, log, wait_s=10)   # (a login opens it; owner, 2026-10-13: always minimized)
                import quick_slots
                quick_slots.keep_hidden(hwnd, log, wait_s=3)   # (a login shows them; owner, 2026-12-01)
                _close_launcher(log)
                import new_account
                new_account.mark_in_game()   # (a character: no new-to-fm run for this account on this display)
                if restarted:
                    raise GameRestarted("the game was started again (account_recover)")
                return True
            if may_click("front"):
                # (nothing of the game's seen: maybe another window over it, as the launcher after PLAY, :6 2026-12-01,
                #  where every look read the launcher till the login server dropped the game)
                try:
                    sr.bring_to_front(hwnd)
                except Exception:   # noqa: BLE001  (not in front: the next look tries again)
                    pass
            time.sleep(POLL_S)   # loading
            continue
        if now != last:
            log(f"  login: on the {now} screen ({_hms()})")
        if last is None:
            # As soon as a login screen is seen, whether or not this call gets back into the game: the 120 s can run
            # out while the character loads.
            _forget_place()
        last = now
        if now == "login":
            w = find(ws, lambda t: t == "login", right_of=800)
            if w:
                login_at = (w[1], w[2])
                if may_click(now):
                    sr.click(hwnd, w[1], w[2])
            elif time.time() - clicked.get(now, 0.0) >= LOGIN_AGAIN_S:
                # (the word unread: the cursor on the button, from this try's click or a pass before: its spot)
                clicked[now] = time.time()
                log(f"  login: Login (its word unread, the cursor on it; {_hms()})")
                sr.click(hwnd, *login_at)
        elif now == "world":
            w = find(ws, lambda t: t == WORLD)
            if w and may_click(now):
                sr.click(hwnd, w[1], w[2])
        if find(ws, lambda t: "connecting" in t):
            # (a step taken, the server answering, on any screen: no more clicks. A double-click on another channel
            # every 2.5 s kept it "Connecting to server" for 2 min, 2026-11-12)
            if not connecting:
                log("  login: connecting to the server; waiting")
            connecting, char_at = True, None
            time.sleep(1.0)
            continue
        connecting = False
        if now != "character":
            char_at = None
        if now == "channels":
            # (another world's channels listed, as a new account's client opens: its WORLD tab first. A new account's
            #  character was made in ZENITH, work-1 :5, 2026-12-03)
            shown = selected_world(ws)
            if shown and shown != WORLD:
                w = find(ws, lambda t: t == WORLD)
                if w and w[2] < 250 and may_click("world"):
                    log(f"  login: {shown.upper()}'s channels shown: the {WORLD.upper()} tab ({_hms()})")
                    sr.click(hwnd, w[1], w[2])
                time.sleep(1.0)
                continue
            tiles = {}
            for t, x, y in ws:
                t = t.replace(" ", "").upper()
                if t.startswith("CH.") and t[3:].isdigit():
                    tiles[int(t[3:])] = (x, y)
            order = [LOGIN_CHANNEL] + sorted(c for c in tiles if c != LOGIN_CHANNEL)
            if TARGET_CHANNEL[0] is not None:   # (a buy order's channel; one that can't be picked: any other, at random)
                order = [TARGET_CHANNEL[0]] + random.sample(sorted(tiles), len(tiles))
            pick = next((c for c in order if c in tiles and channel_lit(frame, *tiles[c])), None)
            if pick is None:
                log("  login: no channel can be picked right now; waiting")
                time.sleep(5)
                continue
            if may_click(now):
                log(f"  login: channel {pick} ({_hms()})")
                sr.click(hwnd, *tiles[pick], double=True)
        elif now == "character":
            if stop_at == "character":
                return True
            import new_account
            if char_at is None:
                char_at = time.time()
                deadline = max(deadline, char_at + new_account.NEW_ACCOUNT_AFTER_S + 15)
            if new_account.wanted():
                # (this account has no character here: Create a character at once, no Select a character first; owner,
                #  2026-12-16)
                new_account.make(log)
                raise GameRestarted("a new character was made and walked to the Free Market (new_account.py)")
            w = find(ws, lambda t: t.startswith("select"), right_of=700)
            if may_click(now):
                sr.click(hwnd, w[1], w[2] + 8)   # the sign's middle ("Select a / character")
        time.sleep(POLL_S)
    path = sr.capture_path("failed", what="login")
    cv2.imwrite(path, sr.grab(hwnd))
    log(f"  login: not in the game after {LOAD_TIMEOUT_S} s (last screen: {last}); screenshot: {path}")
    noshow = last is None and not restarted and noshow_restart_ok()   # (none of its login screens: its start hung)
    if not restarted and (may_restart or noshow):   # (stuck at the login: the client restarted once, owner 2026-10-14)
        if noshow:
            log(f"  login: none of the game's login screens in {LOAD_TIMEOUT_S} s (its window blank or hidden: its "
                "start hung): everything restarted now, past the restart guard")
        new = restart_client(f"the game showed none of its login screens in {LOAD_TIMEOUT_S} s" if noshow else
                             f"not in the game after {LOAD_TIMEOUT_S} s at the login (last screen: {last})", log,
                             fresh=noshow, force=noshow)
        if new is not None:
            return _login_try(new, log, may_restart=False) and _restarted(log)
    return False


def _restarted(log=print):
    import overlay
    overlay.close(log, force=True)   # (the game just started: its overlay too; 2026-12-10, Brahma's start)
    raise GameRestarted("the game was started again (stuck at the login)")

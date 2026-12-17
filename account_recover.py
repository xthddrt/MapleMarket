"""account_recover.py: the game said "This account has not been verified. Please follow the instructions in your email ..." at its channel
screen (AMWF, 2026-10-14 15:11, after a disconnect): the owner's fix, done the same way (owner, 2026-10-14, shown on
desk2, captures/desktop_20261014_175739/):

    1. close the MapleStory client (its X, then OK on "Are you ready to exit?")
    2. close the Nexon launcher
    3. open the Nexon launcher (the runner's own rights: the game then starts without Windows' "allow this app" prompt,
       which only the owner may answer)
    4. "Continue with Google"
    5. in the browser's "Choose an account", the PC's Google account (config.local.json "google_account"; desk2:
       richardzhangg@gmail.com; desk1 and the Mac have their own)
    6. back in the launcher: close the "What's New" popup, PLAY
    7. wait for the game; login.ensure_in_game goes on from its login screen

Nothing is ever typed: if Google asks for a password, a code or anything but the account choice, or Windows shows a
prompt, it stops and alerts (the owner's to answer). Every step's screen is saved (captures/<day>/account_fix/).
"""
import json
import os
import subprocess
import time

import cv2
import numpy as np
import win32api
import win32con
import win32gui
from PIL import ImageGrab

import shop_reader as sr

ROOT = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = r"C:\Program Files (x86)\Nexon\Nexon Launcher\nexon_launcher.exe"
LAUNCHER_TITLES = ("Nexon Global Launcher", "NEXON")
GAME_TITLE = "MapleStory"
STEP_TIMEOUT_S = 90
BROWSER_TOP = 140   # a browser window's tabs, address bar and bookmarks bar: above this (window pixels; Chrome's ~125)
GAME_START_S = 240
STOP_WORDS = ("password", "verification code", "2-step", "verify it", "confirm it", "enter the code", "try another way")
_state = {"last": 0.0}


class Stuck(Exception):
    """A step that didn't happen (the launcher not loading, a button not showing): the launcher closed and opened again,
    up to LAUNCH_TRIES (owner, 2026-10-14: "it looks like you got stuck at nexon launcher not launching properly. in
    this case close the nexon launcher and start again from launching it step"); then alerted."""


class OwnersTurn(Stuck):
    """Something only the owner may answer (a password, a code, a Windows prompt): stopped at once, alerted."""


LAUNCH_TRIES = 3
LAUNCHER_WAIT_S = 10   # the launcher's window and page (its Google button, or PLAY once signed in) within this, or it's
                       # taken as stuck and opened again (owner, 2026-10-14: "in this stage you should only wait up to
                       # 10 seconds. if its not there restart launcher"; was 45)
POLL_S = 0.3           # between looks (owner: "you don't need to wait that long")


def _cfg():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _letters(text):
    return "".join(c for c in (text or "").lower() if c.isalnum())


def is_google_button(w):
    """'Continue with Google' as OCR reads it (recorded: 'Continue with Googie')."""
    t = _letters(w)
    return "continue" in t and "goog" in t


def is_account(w, account):
    """The account's line in Google's "Choose an account" (recorded: 'richardzhangggmal.com' for richardzhangg@gmail.com):
    its name before the @ in it, or 80% alike."""
    import difflib
    t, a = _letters(w), _letters(account)
    local = _letters(account.split("@")[0])
    return bool(t) and (local in t or difflib.SequenceMatcher(None, t, a).ratio() >= 0.8)


def says_unverified(words_text):
    import login
    return login.says_unverified(words_text)


def _alert(msg, log):
    log(f"  account fix: {msg}")
    try:
        import alerts
        alerts.record("account_fix_stuck", msg)
    except Exception:   # noqa: BLE001
        pass


def _shot(img, what):
    folder = os.path.join(sr.CAPTURE_DIR, time.strftime("%Y-%m-%d"), "account_fix")
    os.makedirs(folder, exist_ok=True)
    cv2.imwrite(os.path.join(folder, f"{time.strftime('%H%M%S')}_{what}.png"), img)


def _windows(test):
    found = []

    def each(h, _):
        if win32gui.IsWindowVisible(h) and test(win32gui.GetWindowText(h) or ""):
            found.append(h)
    win32gui.EnumWindows(each, None)
    return found


def _rect(h):
    try:
        l, t, r, b = win32gui.GetWindowRect(h)
    except Exception as e:   # noqa: BLE001  (the window closed under us, 2026-10-15 20:50 at "Continue with Google": the
        raise Stuck(f"a window went away ({e})")   # restart broke off with the game closed; now the launcher is tried again)
    return max(0, l), max(0, t), r, b


def _grab(h):
    """(the window's picture, its screen left, top)."""
    l, t, r, b = _rect(h)
    img = cv2.cvtColor(np.array(ImageGrab.grab(bbox=(l, t, r, b), all_screens=True)), cv2.COLOR_RGB2BGR)
    return img, l, t


def _words(img):
    res, _ = sr.ocr(img)
    return [(txt.strip(), int((b[0][0] + b[2][0]) / 2), int((b[0][1] + b[2][1]) / 2)) for b, txt, _ in res or []]


def _front(h):
    try:
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(h)
    except Exception:   # noqa: BLE001  (Windows refuses now and then: the click still lands)
        pass
    time.sleep(0.15)


def _click(x, y):
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.1)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0)
    time.sleep(0.08)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)


def _find_and_click(h, test, what, log, timeout=STEP_TIMEOUT_S, stop_words=(), ready=None, min_y=0):
    """Click the first text on window h that test() accepts; waits up to timeout. ready: a phrase the window must show
    first (its page loaded); min_y: text above this (window pixels) is never clicked (a browser's tabs, address bar and
    bookmarks). Raises Stuck (screen saved) if it never shows, or if any of stop_words shows (a page that wants typing)."""
    end = time.time() + timeout
    img = None
    while time.time() < end:
        _front(h)
        img, l, t = _grab(h)
        ws = _words(img)
        joined = " ".join(w for w, _, _ in ws).lower()
        bad = next((s for s in stop_words if s in joined), None)
        if bad:
            _shot(img, f"stuck_{what.replace(' ', '_')}")
            raise OwnersTurn(f"{what}: the page asks for something only the owner can give ('{bad}'): stopped, nothing "
                             "typed")
        if ready and _letters(ready) not in _letters(joined):   # (OCR drops spaces: 'Chooseanaccount')
            time.sleep(POLL_S)
            continue
        hit = next(((x, y) for w, x, y in ws if y >= min_y and test(w.lower())), None)
        if hit:
            _shot(img, what.replace(" ", "_"))
            log(f"  account fix: {what}")
            _click(l + hit[0], t + hit[1])
            return True
        time.sleep(POLL_S)
    if img is not None:
        _shot(img, f"missing_{what.replace(' ', '_')}")
    raise Stuck(f"{what}: not seen in {timeout} s")


CLOSE_TRIES = 3     # owner, 2026-10-14: interrupted while closing the client, "try to close the client 2 more times"
CLOSE_WAIT_S = 30


def _close_once(h, log):
    """One try: the game in front, its X (WM_CLOSE), OK on its box ("Are you sure you want to quit?" in the game, "Are
    you ready to exit?" on its login screens), read and clicked with the game's own capture and clicks (shop_reader: a
    window over the game hid the box's OK from a screen grab, the first live test, 18:11). True once the window is gone."""
    sr.GAME_HWND = h
    try:
        sr.bring_to_front(h)
    except Exception:   # noqa: BLE001
        pass
    win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
    end, clicked = time.time() + CLOSE_WAIT_S, 0
    while time.time() < end and win32gui.IsWindow(h):
        try:
            f = sr.grab(h)
            ws = _words(f)
            if any("quit" in w.lower() or "exit" in w.lower() for w, _, _ in ws):
                ok = next(((x, y) for w, x, y in ws if w.replace(" ", "").replace(".", "").upper() in ("OK", "0K")),
                          None)
                if ok and clicked < 3:
                    _shot(f, "game_quit_box")
                    sr.click(h, ok[0], ok[1], jitter_x=0, jitter_y=0)
                    clicked += 1
        except Exception:   # noqa: BLE001  (the window went away under us)
            pass
        time.sleep(POLL_S)
    return not win32gui.IsWindow(h)


def close_game(log):
    """The game closed: up to CLOSE_TRIES tries (an interruption, e.g. someone using the PC, can spoil one)."""
    for h in _windows(lambda t: t == GAME_TITLE):
        for attempt in range(1, CLOSE_TRIES + 1):
            log("  account fix: closing the game (its X, then OK)" + (f": try {attempt} of {CLOSE_TRIES}"
                                                                      if attempt > 1 else ""))
            if _close_once(h, log):
                log("  account fix: the game is closed")
                break
            try:
                _shot(sr.grab(h), f"game_didnt_close_{attempt}")
            except Exception:   # noqa: BLE001
                pass
        else:
            raise Stuck(f"the game didn't close ({CLOSE_TRIES} tries, {CLOSE_WAIT_S} s each)")


LAUNCHER_PROCESSES = ("nexon_client.exe", "nexon_runtime.exe", "nexon_launcher.exe")


def _launcher_running():
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.lower()
    return [p for p in LAUNCHER_PROCESSES if f'"{p}"' in out]


def close_launcher(log):
    """Its window closed (as the owner did: the taskbar's Close window); if it keeps running in the background, its
    own processes ended, so it opens fresh (signed out, as the owner's did)."""
    for h in _windows(lambda t: t in LAUNCHER_TITLES):
        log("  account fix: closing the Nexon launcher")
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
    end = time.time() + 5
    while time.time() < end and _launcher_running():
        time.sleep(POLL_S)
    left = _launcher_running()
    if left:
        log(f"  account fix: the launcher is still running in the background ({', '.join(left)}): ended")
        for p in left:
            subprocess.run(["taskkill", "/IM", p, "/F"], capture_output=True)
        time.sleep(1)


def open_launcher(log):
    if not os.path.exists(LAUNCHER):
        raise Stuck(f"the Nexon launcher isn't at {LAUNCHER}")
    log("  account fix: opening the Nexon launcher")
    subprocess.Popen([LAUNCHER], cwd=os.path.dirname(LAUNCHER))
    end = time.time() + LAUNCHER_WAIT_S
    while time.time() < end:
        hs = _windows(lambda t: t in LAUNCHER_TITLES)
        if hs:
            return hs[0]   # (its page: the next step waits up to LAUNCHER_WAIT_S for it)
        time.sleep(POLL_S)
    raise Stuck(f"the Nexon launcher's window didn't show in {LAUNCHER_WAIT_S} s")


def sign_in_with_google(launcher, account, log):
    """The launcher's "Continue with Google", then the account in the browser's "Choose an account". Skipped when the
    launcher already shows PLAY (signed in)."""
    img, _, _ = _grab(launcher)
    if any(w.strip().upper() == "PLAY" for w, _, _ in _words(img)):
        log("  account fix: the launcher is signed in already")
        return
    _find_and_click(launcher, is_google_button, "Continue with Google", log, timeout=LAUNCHER_WAIT_S)
    end = time.time() + STEP_TIMEOUT_S
    chooser = None
    while time.time() < end and chooser is None:
        hs = _windows(lambda t: "Google Accounts" in t or ("Sign in" in t and "Google" in t))
        chooser = hs[0] if hs else None
        if chooser is None:   # (Google may sign in without asking: the launcher shows PLAY)
            img, _, _ = _grab(launcher)
            if any(w.strip().upper() == "PLAY" for w, _, _ in _words(img)):
                log("  account fix: signed in (Google didn't ask for the account)")
                return
        time.sleep(POLL_S)
    if chooser is None:
        raise Stuck("the Google sign-in window didn't open")
    # (only on the loaded "Choose an account" page, never in the browser's toolbar: desk1's Chrome has a bookmark
    # "Inbox - reception@..." that matched the account while the new tab was still loading, 2026-10-14 18:36; the
    # owner's recording, captures/desktop_20261014_183832: the account's row on the loaded chooser)
    _find_and_click(chooser, lambda w: is_account(w, account), f"the account {account}", log, stop_words=STOP_WORDS,
                    ready="choose an account", min_y=BROWSER_TOP)
    time.sleep(1)
    # (anything after the account choice that wants input: the owner's)
    for h in _windows(lambda t: "Google Accounts" in t):
        img, _, _ = _grab(h)
        joined = " ".join(w for w, _, _ in _words(img)).lower()
        if any(s in joined for s in STOP_WORDS):
            _shot(img, "stuck_google")
            raise OwnersTurn("Google asks for more than the account choice: stopped, nothing typed")


WHATS_NEW_X = (13, 13)   # its X: this far in from the popup window's upper-right corner (desk1, 2026-10-14: the popup at
                         # (537, 231)-(1339, 757), its X at (1326, 244))


def close_whats_new(launcher, log):
    """The launcher's "What's New" popup is a window of its own with the launcher's title (desk1, 2026-10-14: a second
    "Nexon Global Launcher" window, 802 x 526; inside the launcher's own picture it never shows, so PLAY was clicked
    with it open and nothing happened): any such window other than the launcher that shows "What's New" is closed by
    its upper-right X (the owner: "you have to click close on it. the upper right box"). True if one was closed."""
    closed = False
    for h in _windows(lambda t: t in LAUNCHER_TITLES):
        if h == launcher:
            continue
        try:
            img, l, t = _grab(h)
        except Exception:   # noqa: BLE001  (gone meanwhile)
            continue
        if not any("what's new" in w.lower() or "whats new" in w.lower() for w, _, _ in _words(img)):
            continue
        r = _rect(h)[2]
        log("  account fix: closing the What's New popup (its X)")
        _shot(img, "whats_new")
        _front(h)
        _click(r - WHATS_NEW_X[0], t + WHATS_NEW_X[1])
        for _ in range(20):
            time.sleep(0.25)
            if not win32gui.IsWindow(h) or not win32gui.IsWindowVisible(h):
                break
        else:
            log("  account fix: the X didn't close it: closing it by its window")
            win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
            time.sleep(1)
        closed = True
    return closed


def play(launcher, log):
    """Close the "What's New" popup if it's up, then PLAY; wait for the game's window. PLAY not shown within
    LAUNCHER_WAIT_S (the launcher's page blank after the sign-in: live test 4, 18:20): Stuck."""
    end = time.time() + LAUNCHER_WAIT_S
    while time.time() < end:
        if close_whats_new(launcher, log):
            time.sleep(0.5)
        _front(launcher)
        img, l, t = _grab(launcher)
        ws = _words(img)
        if any("what's new" in w.lower() or "whats new" in w.lower() for w, _, _ in ws):
            close = next(((x, y) for w, x, y in ws if w.strip().lower() == "close"), None)
            if close:
                log("  account fix: closing the What's New popup")
                _click(l + close[0], t + close[1])
                time.sleep(0.5)
                continue
        p = next(((x, y) for w, x, y in ws if w.strip().upper() == "PLAY"), None)
        if p:
            _shot(img, "play")
            log("  account fix: PLAY")
            _click(l + p[0], t + p[1])
            break
        time.sleep(POLL_S)
    else:
        try:
            _shot(_grab(launcher)[0], "no_play")
        except Exception:   # noqa: BLE001
            pass
        raise Stuck("the launcher's PLAY button didn't show (its page didn't load)")
    # After PLAY (owner, 2026-10-15, shown after the maintenance: PLAY downloaded the patch first, the launcher showing
    # its progress, 0% .. 61% of 212 MB; then PLAY came back and a second PLAY started the game): the launcher read
    # every UPDATE_LOOK_S while we wait: "under maintenance" -> Stuck at once (PLAY is greyed then; the login loop tries
    # again next round); a download or install in progress -> waited for, up to UPDATE_MAX_S; PLAY back -> PLAY again.
    end = time.time() + GAME_START_S
    hard_end = time.time() + UPDATE_MAX_S
    plays, said_pct, looked = 1, None, 0.0
    while time.time() < end:
        hs = _windows(lambda t: t == GAME_TITLE)
        if hs:
            log("  account fix: the game is starting")
            time.sleep(5)   # (then the login waits for its screens)
            return hs[0]
        if time.time() - looked >= UPDATE_LOOK_S:
            looked = time.time()
            try:
                launcher = (_windows(lambda t: t in LAUNCHER_TITLES) or [launcher])[0]
                img, l, t = _grab(launcher)
                ws = _words(img)
            except Exception:   # noqa: BLE001  (the launcher hidden by the starting game, a prompt: look again)
                ws = []
            text = " ".join(w for w, _, _ in ws).lower()
            if "under maintenance" in text:
                _shot(img, "maintenance")
                import maintenance
                maintenance.seen()   # (the login's rounds: at :10 and :40 while it lasts, login.ensure_in_game)
                raise Stuck("the game is under maintenance (the launcher's PLAY is greyed)")
            pct = next((w for w, _, _ in ws if w.strip().endswith("%") and w.strip()[:-1].isdigit()), None)
            if pct is not None or "downloaded" in text or "installed" in text:
                end = min(hard_end, time.time() + GAME_START_S)   # (an update: as long as it goes on)
                if pct != said_pct and pct is not None:
                    log(f"  account fix: the launcher is updating the game ({pct})")
                    said_pct = pct
            else:
                p = next(((x, y) for w, x, y in ws if w.strip().upper() == "PLAY"), None)
                if p and plays < PLAY_TRIES:
                    _shot(img, "play_again")
                    log("  account fix: PLAY again (the update is done)")
                    _click(l + p[0], t + p[1])
                    plays += 1
                    end = min(hard_end, time.time() + GAME_START_S)
        time.sleep(1)
    try:
        _shot(cv2.cvtColor(np.array(ImageGrab.grab(all_screens=True)), cv2.COLOR_RGB2BGR), "no_game")
    except OSError:   # (a Windows prompt on the secure desktop: no screen to grab)
        pass
    raise OwnersTurn(f"the game didn't start in {GAME_START_S} s (a Windows prompt? the owner's to answer)")


UPDATE_LOOK_S = 2         # how often the launcher is read while waiting for the game after PLAY
UPDATE_MAX_S = 30 * 60    # a patch download after PLAY waited for at most this long
PLAY_TRIES = 3            # PLAY clicked at most this many times in one start (the 2nd: after the update)


GUARD_S = 30 * 60
GUARD_FILE =os.path.join(ROOT, "logs", "client_restart.json")   # (the last restart, kept across runner restarts)


def _last_restart():
    try:
        return float(json.load(open(GUARD_FILE, encoding="utf-8"))["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0.0


def run(log=print, why="the account isn't verified", pause_s=0):
    """The whole fix: the owner's client restart (owner, 2026-10-14: for the unverified box, and "run this protocol
    anytime you just get stuck and nothing is fixing it"). Returns the new game window, or None (alerted; the owner's
    to finish). At most once per GUARD_S, kept in GUARD_FILE across runner restarts."""
    account = _cfg().get("google_account")
    if not account:
        _alert(f"{why}, and there's no google_account in config.local.json: can't restart the game by myself", log)
        return None
    try:
        game_open = sr.find_game_window() is not None
    except Exception:   # noqa: BLE001  (no game window)
        game_open = False
    # (no game open: always started again through the launcher, no guard; owner, 2026-10-15: "if you don't see game
    # then you go to the step where you relaunch nexon launcher". The guard only stops a restart loop on an open game)
    if game_open and time.time() - max(_state["last"], _last_restart()) < GUARD_S:
        _alert(f"{why}, but the game was restarted less than {GUARD_S // 60} min ago: stopped for the owner", log)
        return None
    _state["last"] = time.time()
    try:
        os.makedirs(os.path.dirname(GUARD_FILE), exist_ok=True)
        json.dump({"at": _state["last"], "why": why}, open(GUARD_FILE, "w", encoding="utf-8"))
    except OSError:
        pass
    log(f"=== {why}: the owner's fix (close the game and launcher, sign in with Google as {account}, PLAY)")
    try:
        close_game(log)
        close_launcher(log)
        if pause_s:   # (client_refresh's 12-hour restart: owner, 2026-10-15, "wait for 2 minutes then start it again")
            log(f"  waiting {pause_s:g} s before starting the game again")
            time.sleep(pause_s)
        for attempt in range(1, LAUNCH_TRIES + 1):
            try:
                launcher = open_launcher(log)
                sign_in_with_google(launcher, account, log)
                launcher = (_windows(lambda t: t in LAUNCHER_TITLES) or [launcher])[0]
                hwnd = play(launcher, log)
                break
            except OwnersTurn:
                raise
            except Stuck as e:
                if attempt == LAUNCH_TRIES:
                    raise Stuck(f"{e} ({LAUNCH_TRIES} tries, the launcher closed and opened again each time)")
                log(f"  account fix: {e}: closing the launcher and starting again from opening it "
                    f"(try {attempt + 1} of {LAUNCH_TRIES})")
                close_launcher(log)
    except Stuck as e:
        _alert(str(e), log)
        return None
    sr.GAME_HWND = hwnd
    log("  account fix: done; logging in from the game's login screen")
    return hwnd

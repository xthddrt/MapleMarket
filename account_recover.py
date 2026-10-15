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
GAME_START_S = 240
STOP_WORDS = ("password", "verification code", "2-step", "verify it", "confirm it", "enter the code", "try another way")
_state = {"last": 0.0}


class Stuck(Exception):
    """A step the fix can't do by itself (alerted): the owner's."""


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
    t = words_text.lower().replace(" ", "")
    return "notbeenverified" in t or ("verification" in t and "email" in t)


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
    l, t, r, b = win32gui.GetWindowRect(h)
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
    time.sleep(0.6)


def _click(x, y):
    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.25)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0)
    time.sleep(0.08)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)


def _find_and_click(h, test, what, log, timeout=STEP_TIMEOUT_S, stop_words=()):
    """Click the first text on window h that test() accepts; waits up to timeout. Raises Stuck (screen saved) if it never
    shows, or if any of stop_words shows (a page that wants typing)."""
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
            raise Stuck(f"{what}: the page asks for something only the owner can give ('{bad}'): stopped, nothing typed")
        hit = next(((x, y) for w, x, y in ws if test(w.lower())), None)
        if hit:
            _shot(img, what.replace(" ", "_"))
            log(f"  account fix: {what}")
            _click(l + hit[0], t + hit[1])
            return True
        time.sleep(2)
    if img is not None:
        _shot(img, f"missing_{what.replace(' ', '_')}")
    raise Stuck(f"{what}: not seen in {timeout} s")


def close_game(log):
    for h in _windows(lambda t: t == GAME_TITLE):
        log("  account fix: closing the game (its X, then OK)")
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
        end = time.time() + 20
        while time.time() < end and win32gui.IsWindow(h):
            try:
                img, l, t = _grab(h)
                ws = _words(img)
                if any("ready to exit" in w.lower() for w, _, _ in ws):
                    ok = next(((x, y) for w, x, y in ws if w.strip().upper() in ("OK", "0K", "O K")), None)
                    if ok:
                        _click(l + ok[0], t + ok[1])
            except Exception:   # noqa: BLE001  (the window went away under us)
                pass
            time.sleep(1.5)
        if win32gui.IsWindow(h):
            raise Stuck("the game didn't close in 20 s")


def close_launcher(log):
    for h in _windows(lambda t: t in LAUNCHER_TITLES):
        log("  account fix: closing the Nexon launcher")
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
    time.sleep(5)


def open_launcher(log):
    if not os.path.exists(LAUNCHER):
        raise Stuck(f"the Nexon launcher isn't at {LAUNCHER}")
    log("  account fix: opening the Nexon launcher")
    subprocess.Popen([LAUNCHER], cwd=os.path.dirname(LAUNCHER))
    end = time.time() + STEP_TIMEOUT_S
    while time.time() < end:
        hs = _windows(lambda t: t in LAUNCHER_TITLES)
        if hs:
            time.sleep(4)   # (its page loads)
            return hs[0]
        time.sleep(2)
    raise Stuck("the Nexon launcher's window didn't show")


def sign_in_with_google(launcher, account, log):
    """The launcher's "Continue with Google", then the account in the browser's "Choose an account". Skipped when the
    launcher already shows PLAY (signed in)."""
    img, _, _ = _grab(launcher)
    if any(w.strip().upper() == "PLAY" for w, _, _ in _words(img)):
        log("  account fix: the launcher is signed in already")
        return
    _find_and_click(launcher, is_google_button, "Continue with Google", log)
    end = time.time() + STEP_TIMEOUT_S
    chooser = None
    while time.time() < end and chooser is None:
        hs = _windows(lambda t: "Google Accounts" in t or "Sign in" in t and "Google" in t)
        chooser = hs[0] if hs else None
        time.sleep(1.5)
    if chooser is None:
        raise Stuck("the Google sign-in window didn't open")
    _find_and_click(chooser, lambda w: is_account(w, account), f"the account {account}", log, stop_words=STOP_WORDS)
    time.sleep(4)
    # (anything after the account choice that wants input: the owner's)
    for h in _windows(lambda t: "Google Accounts" in t):
        img, _, _ = _grab(h)
        joined = " ".join(w for w, _, _ in _words(img)).lower()
        if any(s in joined for s in STOP_WORDS):
            _shot(img, "stuck_google")
            raise Stuck("Google asks for more than the account choice: stopped, nothing typed")


def play(launcher, log):
    """Close the "What's New" popup if it's up, then PLAY; wait for the game's window."""
    end = time.time() + STEP_TIMEOUT_S
    while time.time() < end:
        _front(launcher)
        img, l, t = _grab(launcher)
        ws = _words(img)
        if any("what's new" in w.lower() or "whats new" in w.lower() for w, _, _ in ws):
            close = next(((x, y) for w, x, y in ws if w.strip().lower() == "close"), None)
            if close:
                log("  account fix: closing the What's New popup")
                _click(l + close[0], t + close[1])
                time.sleep(2)
                continue
        p = next(((x, y) for w, x, y in ws if w.strip().upper() == "PLAY"), None)
        if p:
            _shot(img, "play")
            log("  account fix: PLAY")
            _click(l + p[0], t + p[1])
            break
        time.sleep(2)
    else:
        raise Stuck("the launcher's PLAY button didn't show")
    end = time.time() + GAME_START_S
    while time.time() < end:
        hs = _windows(lambda t: t == GAME_TITLE)
        if hs:
            log("  account fix: the game is starting")
            time.sleep(15)
            return hs[0]
        time.sleep(3)
    try:
        _shot(cv2.cvtColor(np.array(ImageGrab.grab(all_screens=True)), cv2.COLOR_RGB2BGR), "no_game")
    except OSError:   # (a Windows prompt on the secure desktop: no screen to grab)
        pass
    raise Stuck(f"the game didn't start in {GAME_START_S} s (a Windows prompt? the owner's to answer)")


def run(log=print):
    """The whole fix. Returns the new game window, or None (alerted; the owner's to finish)."""
    account = _cfg().get("google_account")
    if not account:
        _alert("no google_account in config.local.json: can't sign in again by myself", log)
        return None
    if time.time() - _state["last"] < 30 * 60:
        _alert("the fix already ran in the last 30 min and the message is back: stopped for the owner", log)
        return None
    _state["last"] = time.time()
    log(f"=== the account isn't verified: the owner's fix (close the game and launcher, sign in with Google as "
        f"{account}, PLAY)")
    try:
        close_game(log)
        close_launcher(log)
        launcher = open_launcher(log)
        sign_in_with_google(launcher, account, log)
        launcher = (_windows(lambda t: t in LAUNCHER_TITLES) or [launcher])[0]
        hwnd = play(launcher, log)
    except Stuck as e:
        _alert(str(e), log)
        return None
    sr.GAME_HWND = hwnd
    log("  account fix: done; logging in from the game's login screen")
    return hwnd

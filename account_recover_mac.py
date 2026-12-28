"""account_recover_mac.py: the client restart (account_recover.py) on the Mac and on Linux, as the owner did it on the
Mac (2026-10-14; recorded, captures/desktop_20261014_031501/, local only):

    1. close the game: its window's red close button, then OK on "Are you ready to exit?"
    2. quit the MapleStory Launcher app
    3. open it again (/Applications/MapleStory Launcher.app; it starts in about 12 s under its Windows layer)
    4. "Continue with Google": the launcher says "Please log in on your browser" and Chrome opens Google's
       "Choose an account"
    5. the Mac's account there (config.local.json "google_account"); Chrome's page then says "Returning to the
       Launcher"
    6. back in the launcher: PLAY (on the Mac its "What's New" popup shows after PLAY: closed)
    7. wait for the game's window, bring it in front; login.ensure_in_game goes on from its login screen

Same rules as account_recover.py (its STOP_WORDS, the restart guard, kept in the same GUARD_FILE, LAUNCH_TRIES): nothing
is ever typed; a page that wants a password or a code stops it for the owner. Every step's screen is saved
(captures/<day>/account_fix/). Needs the input permission (a Terminal tab's), like the scraper.

Linux runs the same Nexon launcher under Wine, so the same steps (see LINUX_PORT.md), with Linux's own ways where the
Mac's are macOS's: the launcher's windows told by their program (WM_CLASS "nexon_client.exe", ...), not an app name;
started only through the display's sandbox; closed by its windows' close request (the game's too), then what keeps
running ended; the browser's sign-in page in Chrome, Chromium or Firefox, read from its own window (game_io.capture:
under XWayland a screenshot of the screen is black).
The browser must be an X11 window for that (under Wayland: Chrome with --ozone-platform=x11, Firefox with
MOZ_ENABLE_WAYLAND=0, or an Xorg session); a sign-in page that can't be seen is a Stuck, alerted like any other.
"""
import difflib
import json
import re
import os
import shlex
import subprocess
import time

import cv2
import mss
import numpy as np

import exit_watch
import game_io as gio
import home_line
import shop_reader as sr

ROOT = os.path.dirname(os.path.abspath(__file__))
LINUX = gio.PLATFORM == "linux"
LAUNCHER_APP = "MapleStory Launcher"
LAUNCHER_PATH = "/Applications/MapleStory Launcher.app"
LAUNCHER_PROCESSES = ("nexon_launcher", "nexon_client", "nexon_runtime")   # (its Windows-layer processes, by name)
LINUX_LAUNCHER = r"C:\Program Files (x86)\Nexon\Nexon Launcher\nexon_launcher.exe"   # (in the Wine prefix)
BROWSERS = ("chrome", "chromium", "firefox") if LINUX else ("chrome",)   # (window owners: WM_CLASS on Linux)
GAME_TITLE = "MapleStory"
STEP_TIMEOUT_S = 90
BROWSER_TOP = 140   # the browser's tabs, address bar and bookmarks bar: above this (window points), never clicked
GAME_START_S = 240
STOP_WORDS = ("password", "verification code", "2-step", "verify it", "confirm it", "enter the code", "try another way")
LAUNCH_TRIES = int(os.environ.get("MM_LAUNCH_TRIES", 3))   # (monitor-filter's relax loop sets 1)
LAUNCHER_WAIT_S = float(os.environ.get("MM_LAUNCHER_WAIT_S", 30))   # its window and page (own_display.sh sets 180, monitor-filter's relax loop 5)
POLL_S = 0.3
CLOSE_TRIES = 3
CLOSE_WAIT_S = 30
GUARD_S = float(os.environ.get("MM_RESTART_GUARD_MIN", 30)) * 60   # (own_display.sh sets 5, monitor-filter's live block testing 0)
GUARD_FILE = os.path.join(ROOT, "logs", "client_restart.json")
# A VPN exit that reaches nothing restarts the game even within GUARD_S, at most DEAD_PAST_GUARD times in DEAD_PAST_GUARD_S
# (run): a known cause, not a restart loop. More than that, the guard stands (and linux/keep_runner.sh's own looks at the
# exit restart it all the same, counted toward its MAX_RESTARTS).
DEAD_PAST_GUARD = 4
DEAD_PAST_GUARD_S = 1800
_state = {"last": 0.0, "dead_past_guard": []}


class Stuck(Exception):
    """A step that didn't happen: the launcher quit and opened again, up to LAUNCH_TRIES; then alerted."""


class OwnersTurn(Stuck):
    """Something only the owner may answer (a password, a code): stopped at once, alerted."""


class EmailAsked(OwnersTurn):
    """Google's "Email or phone" page after the account choice (it forgot the account), or its account choice that never
    went through: everything restarted onto a new VPN exit and the sign-in tried again first, up to EMAIL_RESTARTS times
    in a fix (run); then the owner's, as any OwnersTurn."""


class CheckAsked(EmailAsked):
    """Google's own check ("Verify it's you", a code, 2-step, a phone): one full restart onto a new VPN exit
    (CHECK_RESTARTS), then the owner's at that step (owner, 2026-11-30)."""


class SigninStalled(Stuck):
    """Google's sign-in page left open GOOGLE_STALL_S with no hand-back and nothing asked (the account clicked, the page
    never moving on): on a display of its own, everything restarted at once, up to STALL_RESTARTS times in a fix (run);
    not the launcher opened again."""


class LauncherPageError(Stuck):
    """The launcher's page didn't load (its window titled "Error 404", :7's VPN exit passing no traffic, 2026-11-24; or
    its error page, _launcher_error): no more tries, everything restarted at once (owner; the sandbox's start connects a
    dead exit again)."""


class ExitDead(LauncherPageError):
    """The display's VPN exit reached nothing while the launcher was read or the game waited for after PLAY: no more
    launcher tries (none can work), everything restarted at once onto a new exit (run, _exit_dead). (:6, 2026-12-04: an
    exit resumed after it died was dead again within 5 min, and PLAY's 240 s ran out try after try)"""


class Maintenance(OwnersTurn):
    """The launcher says the game is under maintenance (maintenance.py): this restart stops, the login's next round tries
    again at :10 or :40 (owner, 2026-12-17)."""


def _cfg():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _account():
    """config.local.json's google_account, else, on a display of its own (MM_CHROME_DIR), the one account its Chrome is
    signed in to (:7, built without one, sat ~1 h at the launcher's Google sign-in, 2026-12-05)."""
    acc = _cfg().get("google_account")
    if acc or not os.environ.get("MM_CHROME_DIR"):
        return acc
    try:
        with open(os.path.join(CHROME_DIR, "Local State"), encoding="utf-8") as f:
            names = [p.get("user_name") for p in json.load(f)["profile"]["info_cache"].values() if p.get("user_name")]
    except (OSError, ValueError, KeyError, AttributeError):
        return None
    return names[0] if len(names) == 1 else None


def _letters(text):
    return "".join(c for c in (text or "").lower() if c.isalnum())


def is_google_button(w):
    t = _letters(w)
    return "continue" in t and "goog" in t


def is_account(w, account):
    t, a = _letters(w), _letters(account)
    local = _letters(account.split("@")[0])
    return bool(t) and (local in t or difflib.SequenceMatcher(None, t, a).ratio() >= 0.8)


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


# ---------- windows, screen, clicks ----------

def _windows(owner_test, title_test=lambda t: True, min_size=100):
    """On-screen windows (front to back) whose app name and title pass the tests."""
    return [w for w in gio.list_windows(True) if owner_test(w["owner"]) and title_test(w["title"])
            and w["w"] >= min_size and w["h"] >= min_size and 0 <= w["layer"] < 1000]


HIDDEN_LAUNCHER_WINDOW = "NexonLauncher"   # (800 x 300, nothing drawn: what shows there is the app behind it)


def _launcher_windows():
    """The launcher's windows that draw something (its page, its What's New popup). Not its invisible helper window: the
    app behind it was read as the launcher (2026-10-15), and a 'PLAY' there could be clicked."""
    owner = (lambda o: any(p in o.lower() for p in LAUNCHER_PROCESSES)) if LINUX else (lambda o: o == LAUNCHER_APP)
    return [w for w in _windows(owner)
            if w["title"] != HIDDEN_LAUNCHER_WINDOW and not (not w["title"] and (w["w"], w["h"]) == (800, 300))]


def _is_browser(owner):
    return any(b in owner.lower() for b in BROWSERS)


def _page(title):
    """The page's title: Chrome on Linux adds " - Google Chrome" to every window's title (the Mac's carry only the
    page's), which would make any Chrome window a "google" one."""
    return title.lower().replace("google chrome", "")


# MM_CHROME_DIR: a Chrome data folder of its own, for a game run on a display of its own (a Chrome already open on the
# desktop would otherwise take Google's page, out of reach of that display)
CHROME_DIR = os.environ.get("MM_CHROME_DIR") or os.path.expanduser("~/.config/google-chrome")


def _chrome_profile(account):
    """The Chrome profile folder signed in as `account` (Chrome's own list in Local State), or None."""
    try:
        with open(os.path.join(CHROME_DIR, "Local State"), encoding="utf-8") as f:
            profiles = json.load(f)["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return None
    return next((d for d, p in profiles.items() if (p.get("user_name") or "").lower() == account.lower()), None)


def _account_profile_in_front(account, log):
    """Linux, on the desktop (not a display of its own): the launcher hands Google's page to Chrome, which opens it in
    its last active profile window (2026-11-11: another account's). A window of the account's own profile, opened just
    before, makes it that one."""
    profile = _chrome_profile(account)
    if not profile:
        log(f"  account fix: no Chrome profile is signed in as {account}; the page opens where Chrome puts it")
        return
    # (--ozone-platform=x11: a Chrome started here must be an X11 window, which _windows finds under XWayland)
    # (MM_SANDBOX: inside the display's sandbox, with the launcher it signs in for: linux/sandbox.sh)
    subprocess.Popen(([os.environ["MM_SANDBOX"]] if os.environ.get("MM_SANDBOX") else [])
                     + ["google-chrome", "--ozone-platform=x11", f"--profile-directory={profile}"]
                     + ([f"--user-data-dir={CHROME_DIR}"] if os.environ.get("MM_CHROME_DIR") else []),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    log(f"  account fix: Chrome's {account} profile ({profile}) in front, for Google's page")
    time.sleep(2)


def _chrome_signin():
    return _windows(_is_browser,
                    lambda t: "google" in _page(t) and ("sign in" in _page(t) or "choose" in _page(t)))


_grabber = {"s": None}


def _grab(wins):
    """(the picture of the area the windows cover, in points, its screen left, top). On the Mac the screen as it is
    there, so the window must be in front."""
    l, t = min(w["x"] for w in wins), min(w["y"] for w in wins)
    r, b = max(w["x"] + w["w"] for w in wins), max(w["y"] + w["h"] for w in wins)
    l, t, r, b = int(max(0, l)), int(max(0, t)), int(r), int(b)
    if LINUX:   # (each window's own picture, back to front: under XWayland a screenshot of the screen is black)
        img = np.zeros((b - t, r - l, 3), np.uint8)
        for w in reversed(wins):
            x0, y0 = max(int(w["x"]), l), max(int(w["y"]), t)
            x1, y1 = min(int(w["x"] + w["w"]), r), min(int(w["y"] + w["h"]), b)
            try:
                img[y0 - t:y1 - t, x0 - l:x1 - l] = gio.capture(w["id"], (x0, y0, x1 - x0, y1 - y0))
            except RuntimeError:   # (gone, or minimised, meanwhile: left black)
                pass
        return img, l, t
    if _grabber["s"] is None:
        _grabber["s"] = mss.mss()
    shot = np.array(_grabber["s"].grab({"left": l, "top": t, "width": r - l, "height": b - t}))
    img = cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)
    if img.shape[1] != r - l:   # (a Retina screen: pixels -> points, so clicks land where the text is)
        img = cv2.resize(img, (r - l, b - t), interpolation=cv2.INTER_AREA)
    return img, l, t


def _words(img):
    res, _ = sr.ocr(img)
    return [(txt.strip(), int((b[0][0] + b[2][0]) / 2), int((b[0][1] + b[2][1]) / 2)) for b, txt, _ in res or []]


def _front(win):
    try:
        gio.activate(win["id"])
    except Exception:   # noqa: BLE001  (the click still lands on what's there)
        pass
    time.sleep(0.2)


def _click(x, y):
    gio.set_cursor_pos(int(x), int(y))
    time.sleep(0.1)
    gio.mouse_down()
    time.sleep(0.08)
    gio.mouse_up()


_BLANK = {"since": None, "clicked": 0.0}


def _page_white(img):
    """The launcher's page area (its middle) mostly white: its frame and title drawn, the page not loaded."""
    if img is None or img.size == 0:
        return False
    h, w = img.shape[:2]
    mid = img[h // 4:h * 3 // 4, w // 4:w * 3 // 4]
    return float((mid.min(axis=2) > 235).mean()) > 0.9


def _nudge_if_blank(win, ws, img=None):
    """A display of its own (MM_NESTED): the launcher's page can stay white until it's clicked (owner, 2026-11-12; a
    click on its title bar doesn't help). Blank (no words read, or white) for 2 s: a click in its page, at most every
    4 s; never once it shows anything."""
    if not (LINUX and gio.linux.NESTED) or (ws and not _page_white(img)):
        _BLANK["since"] = None
        return
    now = time.time()
    if _BLANK["since"] is None:
        _BLANK["since"] = now
    elif now - _BLANK["since"] >= 2 and now - _BLANK["clicked"] >= 4:
        _BLANK["clicked"] = now
        _click(win["x"] + win["w"] // 2, win["y"] + 100)


STEADY_S = 1.0   # steady=True: the text at the same place (STEADY_PX) this long before it's clicked
STEADY_PX = 3


def _find_and_click(get_wins, test, what, log, timeout=STEP_TIMEOUT_S, stop_words=(), ready=None, min_y=0,
                    steady=False, done=None):
    """Click the first text that test() accepts on the windows get_wins() returns (brought in front); waits up to
    timeout. ready: a phrase that must show first (the page loaded); min_y: text above this is never clicked (as in
    account_recover: desk1's bookmark matched the account while the page loaded). steady: only once the text has stayed
    at one place STEADY_S (a page still loading moves: a click on the account in Google's "Choose an account" landed in
    the "Use another account" row, :6 2026-12-03). True once clicked. Raises Stuck (screen saved) if it never shows, or
    CheckAsked if a stop word shows. done: looked at every DONE_LOOK_S; what it returns (a reason) ends the wait with
    False, nothing clicked (_signed_in_meanwhile)."""
    end, img, seen, done_at = time.time() + timeout, None, None, 0.0
    while time.time() < end:
        if done and time.time() - done_at >= DONE_LOOK_S:
            done_at = time.time()
            why = done()
            if why:
                log(f"  account fix: {what}: not needed, signed in ({why})")
                return False
        wins = get_wins()
        if not wins:
            time.sleep(POLL_S)
            continue
        _front(wins[0])
        img, l, t = _grab(wins)
        ws = _words(img)
        if get_wins is _launcher_windows:
            _nudge_if_blank(wins[0], ws, img)
        joined = " ".join(w for w, _, _ in ws).lower()
        bad = next((s for s in stop_words if s in joined), None)
        if bad:
            _shot(img, f"stuck_{what.replace(' ', '_')}")
            # (e.g. Google's "Verify it's you" page left open from the try before: restarted as any check)
            raise CheckAsked(f"{what}: the page asks for something only the owner can give ('{bad}'): stopped, nothing "
                             "typed")
        if ready and _letters(ready) not in _letters(joined):   # (OCR drops spaces: 'Chooseanaccount')
            time.sleep(POLL_S)
            continue
        hit = next(((x, y) for w, x, y in ws if y >= min_y and test(w.lower())), None)
        if hit and steady:   # (where it is now, and since when)
            if not seen or abs(seen[0][0] - (l + hit[0])) > STEADY_PX or abs(seen[0][1] - (t + hit[1])) > STEADY_PX:
                seen = ((l + hit[0], t + hit[1]), time.time())
            if time.time() - seen[1] < STEADY_S:
                time.sleep(POLL_S)
                continue
        if hit:
            _shot(img, what.replace(" ", "_").replace("@", "_at_"))
            log(f"  account fix: {what}")
            _click(l + hit[0], t + hit[1])
            return True
        time.sleep(POLL_S)
    if img is not None:
        _shot(img, f"missing_{what.replace(' ', '_').replace('@', '_at_')}")
    raise Stuck(f"{what}: not seen in {timeout} s")


# Google's sign-in page left open while PLAY is waited for: looked at in front (_google_words), as the launcher raised
# over Chrome hid its "Email or phone" page (Google forgot the account after its choice) and launches stalled 90-200 s
# unseen (linux-home-2, 2026-11-29).
SIGNIN_PAGE_TITLE = lambda t: "google" in _page(t) or "nexon" in _page(t)   # noqa: E731
GOOGLE_STALL_S = 40   # Google's sign-in page open this long while PLAY is waited for, nothing asked of the owner: again
CHOOSER_RECLICK_S = 15   # "Choose an account" up this long in the owner's wait: the account clicked again, once
EMAIL_ASKED = "Google asks for the account's address again (Email or phone): the owner enters it"
# ... but first everything restarted (the display, the sandbox, a new VPN exit) and the sign-in tried again, this many
# times (owner, 2026-11-29 and 30): the page came right after a restart onto a new exit, and another exit got through with
# nothing typed. The retries' log lines aren't the PCs tab's "needs sign-in"
# (central_server.SIGNIN_WAIT): only the hand-over after the last one is.
EMAIL_RESTARTS = int(os.environ.get("MM_EMAIL_RESTARTS", 3))   # (0: the owner's at once)
# Google's own check (CheckAsked): a full restart helps it only rarely, so one, then the owner's at once
CHECK_RESTARTS = min(1, EMAIL_RESTARTS)
# Google's page that never hands back (SigninStalled): everything restarted at once (the display, the sandbox, Chrome;
# the same VPN exit), this many times, then given up (alerted; owner, 2026-11-29). Not the launcher opened again: each such
# try left one more tab in the same stuck Chrome, and a fresh Chrome on the same exit got through at once (:7 that day).
STALL_RESTARTS = 5


def _signin_page():
    return _windows(_is_browser, SIGNIN_PAGE_TITLE)


def _google_words():
    """The words of the sign-in browser's page, brought in front (the launcher raised over it hid it), or None when no
    Google or Nexon page is open."""
    wins = _signin_page()
    if not wins:
        return None
    _front(wins[0])
    img, _, _ = _grab(wins[:1])
    return " ".join(w for w, _, _ in _words(img)).lower()


# ---------- the steps ----------

def _press_close_button(hwnd):
    """The game window's red close button, by Accessibility; else a click where it is. Linux: its close request."""
    info = gio.window_info(hwnd)
    if info is None:
        return
    if LINUX:   # (the window's close request, as its title bar's close button sends it)
        gio.close_window(hwnd)
        return
    try:
        import HIServices as H
        app = H.AXUIElementCreateApplication(info["pid"])
        err, wins = H.AXUIElementCopyAttributeValue(app, "AXWindows", None)
        for w in (wins or []) if err == 0 else []:
            e, btn = H.AXUIElementCopyAttributeValue(w, "AXCloseButton", None)
            if e == 0 and btn is not None and H.AXUIElementPerformAction(btn, "AXPress") == 0:
                return
    except Exception:   # noqa: BLE001
        pass
    _click(info["x"] + 16, info["y"] + 14)   # (recorded: the button 16, 14 points in from the window's corner)


def _game_open(hwnd):
    return gio.window_info(hwnd) is not None


def _close_once(hwnd):
    """One try: the game in front, its close button, OK on its box ("Are you ready to exit?" on its login screens,
    "Are you sure you want to quit?" in the game), read and clicked with the game's own capture and clicks. True once
    its window is gone."""
    sr.GAME_HWND = hwnd
    try:
        sr.bring_to_front(hwnd)
    except Exception:   # noqa: BLE001
        pass
    _press_close_button(hwnd)
    end, clicked = time.time() + CLOSE_WAIT_S, 0
    while time.time() < end and _game_open(hwnd):
        try:
            # (the pointer off the box first: with it resting on OK, as the logout leaves it, the button is drawn lit and
            #  isn't read; HOME-2 :11, 2026-12-15)
            left, top, _, _ = sr.client_rect(hwnd)
            sr.move_mouse(left + 683, top + 150)
            f = sr.grab(hwnd)
            ws = _words(f)
            if any("quit" in w.lower() or "exit" in w.lower() for w, _, _ in ws):
                ok = next(((x, y) for w, x, y in ws if w.replace(" ", "").replace(".", "").upper() in ("OK", "0K")),
                          None)
                if ok and clicked < 3:
                    _shot(f, "game_quit_box")
                    sr.click(hwnd, ok[0], ok[1], jitter_x=0, jitter_y=0)
                    clicked += 1
        except Exception:   # noqa: BLE001  (the window went away under us)
            pass
        time.sleep(POLL_S)
    return not _game_open(hwnd)


def close_game(log):
    import maintenance
    maintenance.close(log)   # (its popup in place of the game: closing it ends the game's process)
    hwnd = gio.find_window(GAME_TITLE)
    if hwnd is None:
        log("  account fix: the game isn't open")
        end_leftover_game(log)
        return
    for attempt in range(1, CLOSE_TRIES + 1):
        log("  account fix: closing the game (its close button, then OK)" + (f": try {attempt} of {CLOSE_TRIES}"
                                                                             if attempt > 1 else ""))
        if _close_once(hwnd):
            log("  account fix: the game is closed")
            return
        try:
            _shot(sr.grab(hwnd), f"game_didnt_close_{attempt}")
        except Exception:   # noqa: BLE001
            pass
    # (Linux: its box left unanswered, HOME-2 2026-12-15: its processes ended; owner, 2026-12-14)
    if end_leftover_game(log, "didn't close by its box"):
        return
    raise Stuck(f"the game didn't close ({CLOSE_TRIES} tries, {CLOSE_WAIT_S} s each)")


GAME_PROCESS_PATH = "\\nexon\\library\\maplestory"   # (MapleStory.exe, its anti-cheat and overlay, in the Wine prefix)


def _game_running():
    """Linux: this prefix's game processes (by their path in the prefix), window or not."""
    if not LINUX:
        return []
    out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
    return [line.split(None, 1)[0] for line in out.splitlines()
            if GAME_PROCESS_PATH in line.lower() and _own_prefix(line.split(None, 1)[0])]


def end_leftover_game(log, why="still runs without its window"):
    """The game's main window gone but its process still running (2026-11-17, after a login-server cut; the launcher's
    PLAY then only spins and every restart fails): ended, so PLAY starts a new one. True once ended (False: none was
    running, or it still runs)."""
    left = _game_running()
    if not left:
        return False
    log(f"  account fix: the game {why} ({len(left)} processes): ended")
    gio.linux.note_closing()
    subprocess.run(["kill", "-9"] + left, capture_output=True)
    end = time.time() + 10
    while time.time() < end and _game_running():
        time.sleep(POLL_S)
    return not _game_running()


_VPNS = {}


def _vpn_script(n):
    """linux/vpn_netns.sh as this PC's sudo runs it: this checkout's copy, else the PC's own (~/MapleMarket), whichever
    `sudo -n ... signed_in N` answers (some PCs allow only the PC's: Mini-1 and Mini-2, 2026-12-03); this checkout's when
    neither does (its error then says why)."""
    if n not in _VPNS:
        mine = os.path.join(ROOT, "linux", "vpn_netns.sh")
        pcs = os.path.join(os.environ.get("MM_MAIN") or os.path.expanduser("~/MapleMarket"), "linux", "vpn_netns.sh")
        _VPNS[n] = mine
        for s in (mine, pcs):
            try:
                if os.access(s, os.X_OK) and subprocess.run(["sudo", "-n", s, "signed_in", n], capture_output=True,
                                                             timeout=30).returncode == 0:
                    _VPNS[n] = s
                    break
            except (OSError, subprocess.SubprocessError):
                pass
    return _VPNS[n]


def new_vpn_exit(disp, log):
    """The display's VPN tunnel (mm<N>) taken down, its sandbox already stopped: the sandbox's next start finds it down
    and connects again (linux/sandbox.sh: vpn_netns.sh up, then connect). For an exit that is dead, moved its address
    under the tunnel (login.exit_drift), or where Google's sign-in didn't go through (EmailAsked). True when taken down;
    False (nothing done) without a VPN of its own (home_line.py) or when it couldn't be (the sandbox then starts on the
    tunnel as it is)."""
    n = disp[1:] if disp.startswith(":") else ""
    if not n.isdigit() or home_line.uses_home_line(_cfg()):   # (this PC's own line: home_line.py)
        return False
    try:
        # ("new" does nothing any more: since 2026-11-30 linux/vpn_netns.sh may connect to the exit just dropped again)
        r = subprocess.run(["sudo", "-n", _vpn_script(n), "down", n, "new"],
                           capture_output=True, text=True, timeout=90)
        ok, why = r.returncode == 0, (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1]
    except (OSError, subprocess.SubprocessError) as e:
        ok, why = False, f"{type(e).__name__}: {e}"
    log(f"  account fix: the VPN tunnel mm{n} taken down: the sandbox's start connects a new exit" if ok else
        f"  account fix: the VPN tunnel mm{n} couldn't be taken down ({why[:120]}): the sandbox starts on it as it is")
    return ok


def _own_display():
    """The game on a display of its own, in a sandbox (linux/own_display.sh): restart_everything can be done."""
    return bool(LINUX and gio.linux.NESTED and os.environ.get("MM_SANDBOX")
                and os.environ.get("DISPLAY", "").startswith(":"))


def _display_keeper():
    """linux/own_display.sh's watch on this display is running (it opens the display again within 5 s): its pid in
    MM_DISPLAY_KEEPER, still a process of own_display.sh. False for a run started without it (new-to-fm, by hand)."""
    try:
        with open(f"/proc/{int(os.environ.get('MM_DISPLAY_KEEPER', ''))}/cmdline", "rb") as f:
            return b"own_display.sh" in f.read()
    except (ValueError, OSError):
        return False


def restart_everything(log, new_exit=False):
    """Linux, the game on a display of its own (linux/own_display.sh): the sandbox ended (the game, the launcher, the
    sign-in Chrome and Wine's server in it) and the display too, then waited for the display to be back (own_display.sh
    opens it again within 5 s) and the sandbox started again. For a launch that failed every try (owner, 2026-11-17).
    new_exit: the VPN tunnel taken down between, so the sandbox's start connects again (new_vpn_exit). True once all is
    back, Stuck when it doesn't come back, False when not on such a display (nothing done)."""
    sandbox, disp = os.environ.get("MM_SANDBOX"), os.environ.get("DISPLAY", "")
    if not _own_display():
        return False
    log(f"  account fix: restarting everything: the sandbox (the game, the launcher, Chrome) and the display {disp}")
    gio.linux.note_closing()
    subprocess.run([sandbox, "--stop"], capture_output=True, timeout=30)
    if new_exit:
        new_vpn_exit(disp, log)
    subprocess.run(["pkill", "-TERM", "-u", str(os.getuid()), "-f", f"^Xwayland {disp}( |$)"], capture_output=True)
    up = lambda: subprocess.run(["xdpyinfo", "-display", disp], capture_output=True).returncode == 0  # noqa: E731
    end = time.time() + 10
    while time.time() < end and up():   # (gone first: else the old server is taken for the new one)
        time.sleep(POLL_S)
    # (waited for only while own_display.sh's watch runs to open it: with none, 60 s for nothing)
    keeper = _display_keeper()
    end = time.time() + (60 if keeper else 0)
    while time.time() < end and not up():
        time.sleep(1)
    if not up():
        # (nothing brought it back, e.g. a run outside own_display.sh, as new-to-fm's: started here as own_display.sh does,
        #  apart from this run, with its backing store, without which the launcher comes back white where Chrome covered
        #  it, linux/backing_store.py)
        log(f"  account fix: the display {disp} " + ("didn't come back by itself" if keeper else
                                                     "has no own_display.sh watch to open it again") + ": starting it")
        env = dict(os.environ, WAYLAND_DISPLAY=os.environ.get("WAYLAND_DISPLAY") or "wayland-0")
        os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
        with open(os.path.join(ROOT, "logs", "xwayland.log"), "ab") as xlog:
            subprocess.Popen(["setsid", "Xwayland", disp, "-geometry", "1440x900", "-decorate", "-ac", "-noreset"],
                             stdout=xlog, stderr=xlog, stdin=subprocess.DEVNULL, env=env)
        end = time.time() + 30
        while time.time() < end and not up():
            time.sleep(0.2)
        if up():
            subprocess.Popen(["setsid", os.path.join(ROOT, ".venv", "bin", "python"),
                              os.path.join(ROOT, "linux", "backing_store.py"), disp],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    if not up():
        raise Stuck(f"the display {disp} didn't come back after it was restarted")
    log(f"  account fix: the display {disp} is back")
    gio.linux.reconnect()   # (the old X connection is to the server that was ended)
    # (the sandbox started here, not by the launcher's opening: its start may connect a dead VPN exit again, 80 s on
    #  2026-11-27, and the launcher's 3 tries ran out before it was up)
    try:
        r = subprocess.run([sandbox, "true"], capture_output=True, text=True, timeout=SANDBOX_START_S)
        problem = r.returncode and (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1]
    except subprocess.TimeoutExpired:
        problem = f"still starting after {SANDBOX_START_S} s"
    if problem:
        raise Stuck(f"the sandbox didn't start again ({problem})")
    log("  account fix: the sandbox is up again")
    return True


SANDBOX_START_S = 420   # (sandbox.sh waits up to 300 s for another start, then its VPN may have to connect again)


def vpn_dead():
    """True when this display's VPN exit reaches nothing (linux/sandbox_exit.py's look at 1.1.1.1 from inside mm<N>,
    one try): the game's connection goes silent with it and no launcher try can work, only the sandbox's start connects it
    again (restart_everything first). False when not known."""
    disp = os.environ.get("DISPLAY", "")
    if not (LINUX and os.environ.get("MM_SANDBOX") and disp[1:].isdigit()) or home_line.uses_home_line(_cfg()):
        return False
    cmd = ["sudo", "-n", "ip", "netns", "exec", f"mm{disp[1:]}", "setpriv", "--reuid", str(os.getuid()),
           "--regid", str(os.getgid()), "--clear-groups", "curl", "-sS", "--fail", "--max-time", "10",
           "https://1.1.1.1/cdn-cgi/trace"]
    try:
        rc = subprocess.run(cmd, capture_output=True, timeout=30).returncode
    except (OSError, subprocess.SubprocessError):
        return False
    return rc not in (0, 1)   # (1: sudo or ip refused, no such namespace: not known; curl's own failures are others)


def _exit_dead(e):
    """A launch that failed for a dead VPN exit (ExitDead, or a launcher page that didn't load with the exit reaching
    nothing now): its drop noted (vpn_quality), and True: everything restarts with the tunnel taken down (new_vpn_exit)."""
    dead = isinstance(e, ExitDead) or (isinstance(e, LauncherPageError) and vpn_dead())
    if dead:
        try:
            import vpn_quality
            vpn_quality.note_drop(os.environ.get("DISPLAY", ":")[1:], "reached nothing")
        except Exception:   # noqa: BLE001
            pass
    return dead


def _launcher_error(ws, img):
    """The launcher's own error page ("Something went terribly wrong. Please click RESTART to restart the launcher."):
    ExitDead when the VPN exit reaches nothing, else LauncherPageError: everything restarted either way, not only the
    launcher (owner, 2026-12-16). Nothing when the page isn't that."""
    if "somethingwentterriblywrong" not in _letters(" ".join(w for w, _, _ in ws)):
        return
    _shot(img, "launcher_error")
    if vpn_dead():
        raise ExitDead("the launcher's error page (Something went terribly wrong), the VPN exit reaching nothing")
    raise LauncherPageError("the launcher's error page (Something went terribly wrong)")


def _launcher_error_window():
    """The launcher's error window's title ("Error 404", "Error ..."), None when there's none."""
    return next((w["title"] for w in gio.list_windows(False) if w["title"].startswith("Error ")
                 and any(p in w["owner"].lower() for p in LAUNCHER_PROCESSES)), None) if LINUX else None


def _launcher_running():
    out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
    pids = [line.split(None, 1)[0] for line in out.splitlines()
            if any(p in line.lower() for p in LAUNCHER_PROCESSES) or f"{LAUNCHER_APP}.app/Contents/MacOS/" in line]
    # Linux: only this game copy's (its Wine prefix): the PC's other displays have launchers of their own (:6's sign-in
    # ended :5's, 2026-11-12)
    return [p for p in pids if _own_prefix(p)] if LINUX else pids


def _own_prefix(pid):
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            env = dict(kv.split(b"=", 1) for kv in f.read().split(b"\0") if b"=" in kv)
    except OSError:
        return False
    prefix = env.get(b"WINEPREFIX", os.path.expanduser("~/.wine").encode()).decode()
    return os.path.realpath(prefix) == os.path.realpath(gio.linux.WINE_PREFIX)


def close_launcher(log):
    """The app quit (Linux: its windows' close request); whatever of it keeps running ended, so it opens fresh."""
    if _launcher_windows() or _launcher_running():
        log("  account fix: quitting the " + ("Nexon launcher" if LINUX else "MapleStory Launcher"))
        if LINUX:
            for w in _launcher_windows():
                gio.close_window(w["id"])
        else:
            subprocess.run(["osascript", "-e", f'tell application "{LAUNCHER_APP}" to quit'], capture_output=True,
                           timeout=20)
    end = time.time() + 10
    while time.time() < end and (_launcher_windows() or _launcher_running()):
        time.sleep(POLL_S)
    left = _launcher_running()
    if left:
        log(f"  account fix: the launcher is still running ({len(left)} processes): ended")
        if LINUX:
            gio.linux.note_closing()   # (the focus going to another app next is the window manager's, not the owner's)
        subprocess.run(["kill", "-9"] + left, capture_output=True)
        time.sleep(1)


def _open_linux_launcher(log):
    """The launcher through the display's sandbox; without one, config.local.json "launcher_command" (a command line, e.g.
    a wrapper script or "lutris lutris:rungame/..."), else wine with nexon_launcher.exe in the game's prefix. Started on
    its own (it outlives this run, as on the Mac)."""
    cmd, env = _cfg().get("launcher_command"), dict(os.environ)
    sandbox = os.environ.get("MM_SANDBOX")
    if sandbox:
        # Whatever "launcher_command" says: a value left on monitor-filter's kf-launcher (it starts Wine through sudo), or
        # plain wine (below), would start the launcher and the game OUTSIDE the sandbox, on this PC's own address, with
        # its own hardware
        cmd = [sandbox, os.path.join(os.path.dirname(sandbox), "nexon-launcher")]
    elif cmd:
        cmd = shlex.split(os.path.expanduser(cmd)) if isinstance(cmd, str) else [os.path.expanduser(c) for c in cmd]
        if _cfg().get("wine_prefix"):   # (else the command's own: a wrapper may pick its prefix itself)
            env["WINEPREFIX"] = gio.linux.WINE_PREFIX
    else:
        exe = os.path.join(gio.linux.WINE_PREFIX, "drive_c", *LINUX_LAUNCHER[3:].split("\\"))
        if not os.path.exists(exe):
            raise Stuck(f"the launcher isn't at {exe} (set \"wine_prefix\" or \"launcher_command\" in config.local.json)")
        cmd, env["WINEPREFIX"] = ["wine", LINUX_LAUNCHER], gio.linux.WINE_PREFIX
    log("  account fix: opening the Nexon launcher")
    try:
        # MM_WINE_LOG: Wine's own output (with WINEDEBUG, e.g. warn+seh,+loaddll: where a crash happened) appended there,
        # not thrown away
        out = open(os.environ["MM_WINE_LOG"], "ab") if os.environ.get("MM_WINE_LOG") else subprocess.DEVNULL
        subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
    except OSError as e:
        raise Stuck(f"the launcher didn't start ({' '.join(cmd)}: {e})") from e


def open_launcher(log):
    if LINUX:
        problem = gio.linux.sandbox_problem()
        if problem:   # (the game never starts outside the display's sandbox; owner, 2026-11-17)
            raise OwnersTurn(f"the launcher wasn't opened: {problem}")
        _open_linux_launcher(log)
    elif not os.path.exists(LAUNCHER_PATH):
        raise Stuck(f"the launcher isn't at {LAUNCHER_PATH}")
    else:
        log("  account fix: opening the MapleStory Launcher")
        subprocess.run(["open", "-a", LAUNCHER_PATH], capture_output=True, timeout=20)
    end = time.time() + LAUNCHER_WAIT_S
    while time.time() < end:
        if _launcher_windows():
            return
        err = _launcher_error_window()
        if err:
            raise LauncherPageError(f"the launcher's page didn't load ({err!r})")
        time.sleep(POLL_S)
    raise Stuck(f"the launcher's window didn't show in {LAUNCHER_WAIT_S} s")


def _launcher_shows_play():
    """PLAY on one of the launcher's windows, each read by itself: on Linux a window's own picture, kept while it is
    covered (linux/backing_store.py), so its What's New popup over the page doesn't hide PLAY."""
    return any(word.strip().upper() == "PLAY" for w in _launcher_windows() for word, _, _ in _words(_grab([w])[0]))


DONE_LOOK_S = 3   # how often a sign-in step's wait looks whether it's signed in meanwhile


def _signed_in_meanwhile():
    """Signed in without the step waited for: the game's window open (PLAY pressed, by the owner or before) or the
    launcher's games page (its hand-back taken). Without this look the step's wait ran out and the launcher was quit,
    ending the game the owner had just started (mini-5 :8, 2026-12-04)."""
    if gio.find_window(GAME_TITLE):
        return "the game is open"
    if _launcher_page() == "signed in":
        return "the launcher shows its games"
    return None


def sign_in_with_google(account, log):
    """The launcher's "Continue with Google", then the account in Chrome's "Choose an account". Skipped when the
    launcher already shows PLAY (signed in)."""
    end = time.time() + LAUNCHER_WAIT_S
    while time.time() < end:   # (its page: the sign-in or, signed in already, PLAY)
        wins = _launcher_windows()
        if wins:
            _front(wins[0])
            img, _, _ = _grab(wins)
            ws = _words(img)
            _nudge_if_blank(wins[0], ws, img)
            # (a popup over the page, its What's New: PLAY under it, read window by window)
            if any(w.strip().upper() == "PLAY" for w, _, _ in ws) or (len(wins) > 1 and _launcher_shows_play()):
                log("  account fix: the launcher is signed in already")
                return
            if gio.find_window(GAME_TITLE):
                log("  account fix: the game is open already")
                return
            if any(is_google_button(w) for w, _, _ in ws):
                break
        time.sleep(POLL_S)
    if not account:   # (needed only now: a launcher that stays signed in restarts without one)
        raise OwnersTurn("the launcher wants a Google sign-in and there's no google_account in config.local.json")
    if LINUX and not gio.linux.NESTED:
        # (a display of its own: no Chrome opened first; the launcher's page opens in that display's own Chrome, its one
        # profile, through linux/xdg-open; owner, 2026-11-12)
        _account_profile_in_front(account, log)
    # (a display of its own: a longer wait, as the launcher's first page is slow after the display came up, and quitting
    # and opening it again doesn't help)
    if not _find_and_click(_launcher_windows, is_google_button, "Continue with Google", log,
                           timeout=30 if LINUX and gio.linux.NESTED else 5, done=_signed_in_meanwhile):
        return
    end = time.time() + STEP_TIMEOUT_S
    while time.time() < end and not _chrome_signin():
        if _launcher_shows_play() or gio.find_window(GAME_TITLE):   # (Google may sign in without asking)
            log("  account fix: signed in (Google didn't ask for the account)")
            return
        err = _launcher_error_window()
        if err:
            raise LauncherPageError(f"the launcher's error page ({err!r}) while Google's page was waited for")
        time.sleep(1)
    if not _chrome_signin():
        raise Stuck("Google's sign-in page didn't open in the browser")
    if not _find_and_click(_chrome_signin, lambda w: is_account(w, account), f"the account {account}", log,
                           # (not "choose an account": OCR read Chrome's dark page as "hoose an account", 2026-11-10)
                           stop_words=STOP_WORDS, ready="hoose an account", min_y=BROWSER_TOP, steady=True,
                           done=_signed_in_meanwhile):
        return
    end, backed = time.time() + 20, False
    while time.time() < end:   # (anything after the account choice that wants input: the owner's)
        wins = _signin_page()
        if not wins:
            break
        _front(wins[0])   # (the launcher, raised over Chrome, hides Google's next page)
        img, _, _ = _grab(wins[:1])
        joined = " ".join(w for w, _, _ in _words(img)).lower()
        if "email or phone" in joined and not backed:
            # (the click may have landed on "Use another account": back to "Choose an account" and the account again,
            #  once, as the owner did, :6 2026-12-03)
            _shot(img, "google_asks_email_back")
            log("  account fix: Google asks for the address: back, and the account again")
            backed = True
            gio.key_down("alt")
            gio.key_down("left")
            gio.key_up("left")
            gio.key_up("alt")
            time.sleep(1)
            try:
                if not _find_and_click(_chrome_signin, lambda w: is_account(w, account), f"the account {account}",
                                       log, stop_words=STOP_WORDS, ready="hoose an account", min_y=BROWSER_TOP,
                                       steady=True, timeout=15, done=_signed_in_meanwhile):
                    return
            except Stuck:   # (no "Choose an account" to go back to: Google forgot the account, as before)
                raise EmailAsked(EMAIL_ASKED)
            end = time.time() + 20
            continue
        if "email or phone" in joined:
            _shot(img, "google_asks_email")
            raise EmailAsked(EMAIL_ASKED)
        if any(s in joined for s in STOP_WORDS):
            _shot(img, "stuck_google")
            raise CheckAsked("Google asks for more than the account choice: stopped, nothing typed")
        # (not "nexon" in the title: Google's own "Sign in to continue to Nexon account" has it)
        if "returning" in joined or "launcher" in joined or "returning" in wins[0]["title"].lower():
            log("  account fix: the browser says it's returning to the launcher")
            break
        time.sleep(1)


def _whats_new_close(ws):
    if any("whatsnew" in _letters(w) for w, _, _ in ws):   # (read as "What'sNew")
        return next(((x, y) for w, x, y in ws if w.strip().lower() == "close"), None)
    return None


POPUP_TRIES = 3   # _close_popup clicks a What's New popup's Close at most this many times in one PLAY step


def _popup_close(wins):
    """(the popup window, the screen point of its Close) of a What's New popup that is a window of its own, each
    launcher window read alone, or None. (Read as one picture with the page, it was under the page's window, which each
    look brings in front, and stayed open over the download, 2026-12-03)"""
    if len(wins) < 2:
        return None
    for w in wins:
        img, l, t = _grab([w])
        c = _whats_new_close(_words(img))
        if c:
            return w, (l + c[0], t + c[1])
    return None


def _close_popup(wins, tries, log):
    """A What's New popup of its own closed: brought in front first (under the page's window a click on its Close went to
    the page: 46 in a row, work-1 :5 2026-12-03), at most POPUP_TRIES a PLAY step (then left: PLAY is on the page). True
    when it clicked."""
    if tries[0] >= POPUP_TRIES:
        return False
    pop = _popup_close(wins)
    if not pop:
        return False
    tries[0] += 1
    log("  account fix: closing the What's New popup" + (f" (try {tries[0]} of {POPUP_TRIES})" if tries[0] > 1 else ""))
    _front(pop[0])
    _click(*pop[1])
    time.sleep(0.5)
    return True


def _percent(ws):
    """The first progress figure ("28%") among a launcher picture's words, or None."""
    return next((t.strip() for t, _, _ in ws if t.strip().endswith("%") and t.strip()[:-1].isdigit()), None)


def _launcher_next(ws, w, h, pick_classic=False):
    """The launcher's page with no PLAY on it: (what, (x, y)) to click next, as the owner does on a new display, ("wait",
    None) while the game downloads, or None. ws: its words, (text, x, y) in its picture, w x h.
      - its games page (a new display's launcher opens there): the MapleStory tab in the bar at its bottom left
      - MapleStory's page, pick_classic: its "Classic World" switch (the game this runner plays), before PLAY or DOWNLOAD
      - MapleStory's page with DOWNLOAD (the game not installed: a display built from nothing), or PLAY NOW (the same
        button for a Nexon account that never played): it, then in the Download window it opens
        (C:\\Nexon\\Library\\maplestorycw, the folder linux/setup_own_display.sh checks) Download
      - UPDATE in PLAY's place (_update_button: a patch after maintenance, let finish, never restarted round; owner,
        2026-12-10, OWNER_DECISIONS 150): taken as DOWNLOAD, no Download window after it
      - its progress ("Downloaded ... / 1.08 GB", "Installed ...", a %, "Verifying"): waited for, then PLAY"""
    joined = _letters(" ".join(t for t, _, _ in ws))
    if "changefolder" in joined or "diskspacerequired" in joined:   # (the Download window)
        # (its button "Download", the lowest of its words so: its title is one too, the page's DOWNLOAD behind it isn't)
        btn = max(((y, x) for t, x, y in ws if t.strip() == "Download"), default=None)
        return ("the Download window's Download", (btn[1], btn[0])) if btn and "cancel" in joined else None
    if _percent(ws) or "downloaded" in joined or "verifying" in joined:
        return "wait", None
    if pick_classic:
        pill = next(((x, y) for t, x, y in ws if _letters(t) == "classicworld" and x < w * 0.45 and y < h * 0.5), None)
        if pill:
            return "Classic World", pill
    d = next(((x, y) for t, x, y in ws if t.strip() == "DOWNLOAD" or _letters(t) == "playnow"
              or _update_button([(t, x, y)], w, h)), None)
    if d:
        return "DOWNLOAD", d
    if "pcgames" in joined and "allgames" in joined:   # (the games page and its bar at the bottom)
        tab = min(((x, y) for t, x, y in ws if _letters(t) == "maplestory" and y > h * 0.85), default=None)
        if tab:
            return "the MapleStory tab", tab
    return None


NEXT_GAP_S = 4             # between two of _launcher_next's clicks (each page's time to come up)
DOWNLOAD_GAP_S = 30        # DOWNLOAD (PLAY NOW) clicked again only this long after (its window can take over 5 s to
#                            open), and never once its window's Download was
INSTALL_MAX_S = 60 * 60    # a download (the game's first: about 1.1 GB) waited for at most this, unless its % still moves


def play(log):
    """PLAY in the launcher (its "What's New" popup closed, before or after); wait for the game's window. No PLAY: the
    launcher's next page (_launcher_next: the MapleStory tab, Classic World, the game's first download, waited for).
    Google's sign-in page still open meanwhile (no hand-back): looked at every 5 s, in front: the address or a check
    asked for, EmailAsked or CheckAsked; open GOOGLE_STALL_S with nothing asked, SigninStalled, instead of the whole
    LAUNCHER_WAIT_S (180 s on a game display). PLAY clicked only once it has stayed at one place STEADY_S, as
    _find_and_click's steady: the launcher's page lays itself out after the sign-in, PLAY first dim and to the right,
    then sliding left, and a click before it settles often starts no game (6 of 13, against 2 of about 100 once settled;
    each cost PLAY_AGAIN_S; linux-home-2, 2026-12-06)."""
    end, reopened = time.time() + LAUNCHER_WAIT_S, False
    google_since, google_look, play_seen, play_moved = None, 0.0, None, False
    navigated, classic, next_at, install_end, said_pct = False, False, 0.0, None, None
    download_at, downloading, popups = None, False, [0]
    signin_closed = False   # (the sign-in's Chrome closed once the launcher showed it signed in: no more Google looks)
    while time.time() < end:
        hwnd = gio.find_window(GAME_TITLE)
        if hwnd:   # (PLAY pressed already, by the owner: the launcher's PLAY only spins while the game runs)
            log("  account fix: the game is open already")
            gio.activate(hwnd)
            return hwnd
        if LINUX and not signin_closed and time.time() - google_look >= 5:
            google_look = time.time()
            joined = _google_words()
            if joined is None or "returning" in joined:
                google_since = None
            else:
                google_since = google_since or time.time()
                if "email or phone" in joined:
                    raise EmailAsked(EMAIL_ASKED)
                if any(s in joined for s in STOP_WORDS):
                    raise CheckAsked("Google asks for more than the account choice (while PLAY was waited for): "
                                     "stopped, nothing typed")
                if time.time() - google_since >= GOOGLE_STALL_S:
                    raise SigninStalled(f"Google's sign-in page still open after {GOOGLE_STALL_S} s, no hand-back "
                                        "to the launcher")
        wins = _launcher_windows()
        if not wins:
            if LINUX and not reopened and not _launcher_running():
                # (no window and no process after Google's "Returning to the Launcher", 2026-11-09: the browser keeps the
                # sign-in, so a fresh launcher comes up signed in, with PLAY)
                log("  account fix: the launcher closed after the sign-in: opening it again")
                open_launcher(log)
                reopened, end = True, time.time() + LAUNCHER_WAIT_S
                continue
            time.sleep(POLL_S)
            continue
        if _close_popup(wins, popups, log):
            continue
        _front(wins[0])
        img, l, t = _grab(wins)
        ws = _words(img)
        if _code_words(ws):
            _code_page(log)
            end = max(end, time.time() + LAUNCHER_WAIT_S)
            continue
        _nudge_if_blank(wins[0], ws, img)
        _launcher_error(ws, img)
        close = _whats_new_close(ws)
        if close:
            log("  account fix: closing the What's New popup")
            _click(l + close[0], t + close[1])
            time.sleep(0.5)
            continue
        size = getattr(img, "shape", None) or (wins[0].get("h", 0), wins[0].get("w", 0))   # (its picture's h, w)
        step = _launcher_next(ws, size[1], size[0], pick_classic=navigated and not classic)
        p = next(((x, y) for w, x, y in ws if w.strip().upper() == "PLAY"), None)
        if LINUX and gio.linux.NESTED and not signin_closed and (p or _launcher_signed_in_words(ws)):
            # (its games page, PLAY or the game's download. The sign-in's Chrome is closed now, not once the game starts:
            #  each 5 s look at Google's page brings Chrome in front of the launcher and back, all through a first
            #  download; owner, 2026-12-17)
            signin_closed = True
            close_signin_browser(log)   # (a display of its own: its Chrome, only for the sign-in, by its processes)
            google_since = None
        if p and not (step and step[0] == "Classic World"):
            at = (l + p[0], t + p[1])   # (where it is now, and since when: see the docstring)
            if not play_seen or abs(play_seen[0][0] - at[0]) > STEADY_PX or abs(play_seen[0][1] - at[1]) > STEADY_PX:
                play_moved = play_moved or play_seen is not None
                play_seen = (at, time.time())
            if time.time() - play_seen[1] < STEADY_S:
                time.sleep(POLL_S)
                continue
            _shot(img, "play")
            log("  account fix: PLAY" + (" (once it stopped moving)" if play_moved else ""))
            code_reset()
            _click(*at)
            break
        if step and step[0] == "wait":   # (a download or a patch: as long as it moves, INSTALL_MAX_S at least)
            install_end = install_end or time.time() + INSTALL_MAX_S
            pct = _percent(ws) or ("verifying" if "verifying" in _letters(" ".join(w for w, _, _ in ws)) else None)
            if pct and pct != said_pct:   # (linux/keep_runner.sh reads this line: no restart mid-patch)
                log(f"  account fix: the launcher is downloading the game ({pct})")
                said_pct = pct
                install_end = max(install_end, time.time() + DOWNLOAD_STALL_S)   # (moving: never cut off)
            end = max(end, min(install_end, time.time() + GAME_START_S))
            time.sleep(2)
            continue
        if step and step[0] == "DOWNLOAD" and not navigated:   # (Classic World picked first)
            navigated = True
            continue
        if step and step[0] == "DOWNLOAD" and (downloading or (download_at and time.time() - download_at < DOWNLOAD_GAP_S)):
            time.sleep(POLL_S)   # (clicked already: its Download window, or the download, on the way)
            continue
        if step and time.time() >= next_at:
            _shot(img, _letters(step[0]))
            log(f"  account fix: {step[0]}")
            _click(l + step[1][0], t + step[1][1])
            navigated = navigated or step[0] in ("the MapleStory tab", "DOWNLOAD")
            classic = classic or step[0] == "Classic World"
            download_at = time.time() if step[0] == "DOWNLOAD" else download_at
            downloading = downloading or step[0] == "the Download window's Download"
            next_at, end = time.time() + NEXT_GAP_S, max(end, time.time() + LAUNCHER_WAIT_S)
            continue
        time.sleep(POLL_S)
    else:
        wins = _launcher_windows()
        if wins:
            _shot(_grab(wins)[0], "no_play")
        if LINUX:   # (what was there instead: the launcher's and the browser's windows, minimised ones too)
            seen = [(w["owner"], w["title"][:50], "shown" if w["onscreen"] else "minimised") for w in gio.list_windows(False)
                    if any(p in w["owner"].lower() for p in LAUNCHER_PROCESSES) or _is_browser(w["owner"])]
            log(f"  account fix: no PLAY; windows: {seen}; launcher processes: {len(_launcher_running())}")
            for w in [w for w in gio.list_windows(True) if _is_browser(w["owner"])][:1]:
                _shot(_grab([w])[0], "no_play_browser")
        raise Stuck("the launcher's PLAY button didn't show (its page didn't load)")
    # After PLAY the launcher is read every UPDATE_LOOK_S while we wait (a patch may download first, its % showing, then
    # PLAY comes back and a second PLAY starts the game): its What's New popup closed (on the Mac it shows after PLAY);
    # "under maintenance" -> Maintenance at once (the login's next round at :10 or :40); a download or install in
    # progress -> waited for, up to UPDATE_MAX_S and for as long as its % moves; PLAY (or UPDATE, _update_button) back
    # after an update (or PLAY_AGAIN_S without one) -> clicked again.
    # Never a restart while the download moves (owner, 2026-12-10, OWNER_DECISIONS 153): the look at the exit (vpn_dead)
    # can fail through a tunnel the download fills, and an update cut off leaves UPDATE in PLAY's place for every start
    # after it (mini-10 :6). So the exit is looked at only once the % has stood still DOWNLOAD_STALL_S.
    import maintenance
    end, hard_end = time.time() + GAME_START_S, time.time() + UPDATE_MAX_S
    plays, said_pct, looked, last_play, updating = 1, None, 0.0, time.time(), False
    vpn_looked, moved_at = time.time(), None
    while time.time() < end:
        if maintenance.close(log):
            # (a maintenance, a banned IP or a bad connection, it doesn't say which: the launcher opened again at once,
            #  _launch, and in a maintenance it says so)
            raise Stuck("the game's popup 'You cannot access the game' came up after PLAY")
        hwnd = gio.find_window(GAME_TITLE)
        if hwnd:
            log("  account fix: the game is starting")
            time.sleep(5)   # (then the login waits for its screens)
            gio.activate(hwnd)   # (it opens behind: the owner clicked its Dock icon)
            return hwnd
        if time.time() - vpn_looked >= VPN_LOOK_S:   # (a dead exit: no game ever, however long the wait)
            vpn_looked = time.time()
            moving = moved_at is not None and time.time() - moved_at < DOWNLOAD_STALL_S
            if not moving and vpn_dead():
                raise ExitDead("the VPN exit reached nothing while the game was waited for after PLAY"
                               + (f" (its download stood still {DOWNLOAD_STALL_S} s)" if moved_at is not None else ""))
        if time.time() - looked >= UPDATE_LOOK_S:
            looked = time.time()
            wins = _launcher_windows()
            ws, img, l, t = [], None, 0, 0
            if wins and _close_popup(wins, popups, log):
                continue
            if wins:
                try:
                    _front(wins[0])   # (read in front: never the app behind it)
                    img, l, t = _grab(wins)
                    ws = _words(img)
                except Exception:   # noqa: BLE001  (gone meanwhile: look again)
                    ws = []
            text = " ".join(w for w, _, _ in ws)
            _launcher_error(ws, img)
            close = _whats_new_close(ws)
            if close:
                log("  account fix: closing the What's New popup")
                _click(l + close[0], t + close[1])
                continue
            if "undermaintenance" in _letters(text):
                _shot(img, "maintenance")
                maintenance.seen()
                raise Maintenance("the game is under maintenance (the launcher says so): trying again at :10 or :40")
            dl = _launcher_next(ws, 10**4, 10**4) if ws else None   # (the Download window after a PLAY that was PLAY NOW)
            if dl and dl[0] == "the Download window's Download":
                _shot(img, "download_window")
                log("  account fix: the Download window's Download")
                _click(l + dl[1][0], t + dl[1][1])
                hard_end = max(hard_end, time.time() + INSTALL_MAX_S)
                continue
            pct = _percent(ws)
            if (pct is not None or "downloaded" in text.lower() or "installed" in text.lower()
                    or "verifying" in _letters(text)):
                updating = True
                if pct is not None and pct != said_pct:
                    log(f"  account fix: the launcher is updating the game ({pct})")
                    said_pct, moved_at = pct, time.time()
                    hard_end = max(hard_end, moved_at + DOWNLOAD_STALL_S)   # (moving: never cut off)
                end = min(hard_end, time.time() + GAME_START_S)   # (an update: as long as it goes on)
            else:
                p, what = next(((x, y) for w, x, y in ws if w.strip().upper() == "PLAY"), None), "PLAY"
                if p is None and img is not None:   # (the update stopped before it finished: UPDATE again)
                    p, what = _update_button(ws, img.shape[1], img.shape[0]), "UPDATE"
                if p and plays < PLAY_TRIES and (updating or time.time() - last_play >= PLAY_AGAIN_S):
                    _shot(img, f"{what.lower()}_again")
                    log(f"  account fix: {what} again" + ((" (the update is done)" if what == "PLAY" else
                                                            " (the update stopped before it finished)") if updating
                                                           else " (the game didn't start)"))
                    _click(l + p[0], t + p[1])
                    plays, last_play, updating = plays + 1, time.time(), False
                    end = min(hard_end, time.time() + GAME_START_S)
        time.sleep(1)
    if LINUX:   # (the launcher's own picture: under XWayland a screenshot of the screen is black)
        wins = _launcher_windows()
        if wins:
            _shot(_grab(wins)[0], "no_game")
    else:
        with mss.mss() as s:
            _shot(cv2.cvtColor(np.array(s.grab(s.monitors[1])), cv2.COLOR_BGRA2BGR), "no_game")
    raise Stuck(f"the game didn't start in {GAME_START_S} s")


UPDATE_LOOK_S = 2         # how often the launcher is read while waiting for the game after PLAY
VPN_LOOK_S = 30           # ... and the VPN exit looked at (vpn_dead: ~0.3 s when it answers, 10 s when dead)
UPDATE_MAX_S = 30 * 60    # a patch download after PLAY waited for at most this long, unless its % still moves
DOWNLOAD_STALL_S = 180    # a download whose % hasn't moved this long is stalled: the exit looked at again, the wait's
#                           end no longer pushed on (1% of the 12-09 patch's 655 MB: ~65 s at 0.1 MB/s)
PLAY_TRIES = 3            # PLAY clicked at most this many times in one start (the 2nd: after the update)
PLAY_AGAIN_S = 45         # PLAY seen again this long after a click, with no update seen: clicked again


def _update_button(ws, w, h):
    """The launcher's UPDATE where PLAY stands (x, y), or None: a patch not downloaded yet, or one that stopped before it
    finished. Only in the left of the page, upper half, where PLAY is: a news tile's "Update" and a banner's "V.3 UPDATE
    PATCH NOTES" are lower or to the right. ws: the launcher's words, (text, x, y) in its w x h picture."""
    return next(((x, y) for t, x, y in ws if t.strip() == "UPDATE" and x < w * 0.3 and y < h * 0.5), None)


def _last_restart():
    try:
        return float(json.load(open(GUARD_FILE, encoding="utf-8"))["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0.0


# Google may ask to verify on an address it hasn't seen for the account (owner, 2026-11-23: flag a new VPN exit, wait for
# the sign-in, then go on). Each account's signed-in exits are kept in SIGNED_EXITS_FILE; on a new one the launcher is
# opened once, the owner alerted (alerts.py: the log again every OWNER_SIGNIN_ALERT_S, a desktop notification at most
# every REPEAT_MIN), and the runner waits for PLAY, up to OWNER_SIGNIN_WAIT_S, without quitting the launcher under the
# owner. It waits only while there is something for the owner to do (Google's or Nexon's page open in the sign-in
# browser); a launcher that isn't going as expected is started again at once instead (owner, 2026-11-28).
SIGNED_EXITS_FILE = os.path.join(ROOT, "logs", "signed_in_exits.json")   # {account: {exit ip: when first signed in}}
OWNER_SIGNIN_WAIT_S = 2 * 3600
OWNER_SIGNIN_ALERT_S = 10 * 60
# The browser says "Returning to the Launcher" but the launcher shows no PLAY: the launcher is read (_launcher_page).
# Signed in: the owner's wait is over (play closes What's New and presses PLAY). Still its "Please log in on your browser"
# page RETURN_STUCK_S on: it missed the hand-back, so CANCEL and Continue with Google again. Neither page (blank)
# RETURN_LOST_S on: everything restarted (SigninStalled). A hand-back takes 6-13 s on a good exit, up to 59 s on a slow
# one (Mini-5, 2026-11-29), so both waits must stay above that: a CANCEL at 30 s may have cut one short. The log says
# how long each took.
RETURN_STUCK_S = 120
RETURN_REDO_MAX = 3    # CANCEL and Continue with Google again this many times, then the launcher started again
RETURN_LOST_S = 75
LAUNCHER_STALL_S = 60  # no PLAY, no game and no sign-in page for the owner this long: the launcher started again
LAUNCHER_SIGNED_IN = ("buynx", "activategame", "whatsnew")   # (its games page's top bar and foot, its What's New popup)
LAUNCHER_WAITING = ("loginonyourbrowser", "cancel")          # (its page while the browser signs in)
# Nexon's "Verify Your Account" page: a code sent to the account's email, which only the owner can read. Counted in a row
# (logs/nexon_code.json, kept across the runner's restarts), as each retry mails a new one; the CODE_STOP-th in a row stops
# every retry and waits for the owner, shown blue on the PCs tab (central_server.CODE_WAIT; owner, 2026-12-24).
LAUNCHER_CODE = ("verifyyouraccount", "verificationcodehasbeensent")
CODE_STOP = 3
CODE_SAY_S = 600   # the wait's line again this often (linux/keep_runner.sh's waits_on_purpose reads its last 40 lines)


def _code_words(ws):
    """A launcher picture's words (_words) are Nexon's emailed-code page."""
    joined = _letters(" ".join(w for w, _, _ in ws))
    return any(k in joined for k in LAUNCHER_CODE)


def _code_file():
    return os.path.join(ROOT, "logs", "nexon_code.json")


def _code_count(account):
    try:
        d = json.load(open(_code_file()))
        return int(d.get("n", 0)) if d.get("account") == account else 0
    except (OSError, ValueError, AttributeError):
        return 0


def code_reset():
    """PLAY pressed: the codes in a row start again from none."""
    try:
        os.remove(_code_file())
    except OSError:
        pass


def _code_page(log):
    """Nexon's emailed-code page seen: counted; under CODE_STOP in a row, Stuck (the usual fix, started again); the
    CODE_STOP-th, nothing pressed and no restart: waited for the owner to enter the code (until the page goes)."""
    import alerts
    account = _account() or "this display's account"
    n = _code_count(account) + 1
    try:
        os.makedirs(os.path.dirname(_code_file()), exist_ok=True)
        json.dump({"account": account, "n": n, "at": time.strftime("%Y-%m-%d %H:%M:%S")}, open(_code_file(), "w"))
    except OSError:
        pass
    disp = os.environ.get("DISPLAY", "")
    if n < CODE_STOP:
        log(f"  account fix: Nexon emailed a sign-in code to {account} ({n} of {CODE_STOP} in a row before it stops)")
        raise Stuck(f"Nexon asks for the code it emailed ({n} in a row)")
    msg = (f"Nexon emailed a sign-in code to {account}, {n} times in a row: stopped, nothing pressed; enter the code on "
           f"the game's display {disp} (Verify Your Account)")
    alerts.record("nexon_code", msg)
    log(f"ALERT nexon_code: {msg}; waiting for the owner")
    said = time.time()
    while True:
        time.sleep(5)   # (a look every 5 s: each one reads the launcher's words)
        if gio.find_window(GAME_TITLE) or _launcher_shows_play():
            log("  account fix: Nexon's code entered: going on")
            return
        wins = _launcher_windows()
        if wins:
            try:
                if not _code_words(_words(_grab(wins)[0])):
                    log("  account fix: Nexon's code page gone: going on")
                    return
            except Exception:   # noqa: BLE001  (a window gone meanwhile: the next look)
                pass
        if time.time() - said >= CODE_SAY_S:
            log(f"  account fix: Nexon's code still asked ({n} in a row); waiting for the owner")
            said = time.time()


def _launcher_signed_in_words(ws):
    """A launcher picture's words (_words) show it signed in: its games page's top bar and foot, or What's New."""
    joined = _letters(" ".join(w for w, _, _ in ws))
    return any(k in joined for k in LAUNCHER_SIGNED_IN)


def _launcher_signed_in():
    """The launcher is open and signed in already: PLAY, or its games page (a game to download), on one of its windows."""
    return bool(_launcher_windows()) and (_launcher_page() == "signed in" or _launcher_shows_play())


def _launcher_page():
    """What the launcher shows while the browser hands back: "code" (Nexon's emailed-code page, _code_page), "signed in"
    (its games page or What's New: the hand-back taken, PLAY to come), "waiting" (its "Please log in on your browser"
    page, with CANCEL), else "lost" (blank, white or empty: nothing to wait for or click). Each of its windows read by
    itself, as _launcher_shows_play."""
    texts = []
    for w in _launcher_windows():
        try:
            img, _, _ = _grab([w])
        except Exception:   # noqa: BLE001  (gone meanwhile: the next look)
            continue
        texts.append(_letters(" ".join(x for x, _, _ in _words(img))))
    if any(k in t for t in texts for k in LAUNCHER_CODE):
        return "code"
    if any(k in t for t in texts for k in LAUNCHER_SIGNED_IN):
        return "signed in"
    if any(k in t for t in texts for k in LAUNCHER_WAITING):
        return "waiting"
    return "lost"


def _signin_page_open():
    """A Google or Nexon page open in the sign-in browser (something the owner may be doing there)."""
    return bool(_signin_page())


def _browser_says_returning():
    """Nexon's "Returning to the Launcher" page in the sign-in browser (the owner's sign-in went through)."""
    wins = _signin_page()
    if not wins:
        return False
    img, _, _ = _grab(wins[:1])
    return "returning" in " ".join(w for w, _, _ in _words(img)).lower()


def current_exit():
    """The VPN exit IP this display's sandbox goes out by (Linux, a display of its own), or None: as the internet sees it
    (linux/vpn_netns.sh status, "seen from inside"; the IP mystvpn says can be stale), else the record
    linux/sandbox_exit.py wrote at the sandbox's start."""
    disp = os.environ.get("DISPLAY", "")
    if not (LINUX and disp.startswith(":") and disp[1:].isdigit()):
        return None
    try:
        # (this PC's own line: a tunnel mm<N> left up from before isn't the sandbox's exit; the record below is)
        out = "" if home_line.uses_home_line(_cfg()) else subprocess.run(
            ["sudo", "-n", _vpn_script(disp[1:]), "status", disp[1:]], capture_output=True, text=True, timeout=30).stdout
        m = re.search(r"seen from inside.*?ip=([0-9a-fA-F:.]+)", out)
        if m:
            return m.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        with open(os.path.expanduser(f"~/.config/maple-sandbox-{disp[1:]}/exit-region.json"), encoding="utf-8") as f:
            return json.load(f).get("ip")
    except (OSError, ValueError):
        return None


def _signed_exits():
    try:
        with open(SIGNED_EXITS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def new_exit(account):
    """The exit IP if the account has never signed in on it, else None (none known, or no account)."""
    ip = current_exit()
    return ip if ip and account and ip not in _signed_exits().get(account, {}) else None


def note_signed_in(account, ip=None):
    """The account is signed in on this exit (the launcher showed PLAY on it)."""
    ip = ip or current_exit()
    if not (ip and account):
        return
    data = _signed_exits()
    if ip in data.get(account, {}):
        return
    data.setdefault(account, {})[ip] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    os.makedirs(os.path.dirname(SIGNED_EXITS_FILE), exist_ok=True)
    tmp = SIGNED_EXITS_FILE + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, SIGNED_EXITS_FILE)


def wait_for_owner_signin(account, ip, log, wait_s=None, alert_s=None):
    """A new exit: the launcher opened and taken as far as it goes by itself (Continue with Google, the account), the
    owner alerted, and PLAY waited for while the owner signs in (Google's verification); OwnersTurn if it never comes.
    Stuck (run starts everything again at once) when the launcher isn't going as expected and nothing waits for the
    owner: a sign-in step failed with no sign-in page open, the hand-back missed more than RETURN_REDO_MAX times or its
    CANCEL not there, or LAUNCHER_STALL_S with no PLAY, no game and no sign-in page."""
    wait_s = OWNER_SIGNIN_WAIT_S if wait_s is None else wait_s
    alert_s = OWNER_SIGNIN_ALERT_S if alert_s is None else alert_s
    msg = (f"{account} is on a new VPN exit ({exit_watch.masked(ip)}): sign in on the game's display "
           f"{os.environ.get('DISPLAY', '')} (Google, and any check it asks for); the runner waits, then plays")
    log(f"=== new VPN exit for {account}: waiting for the owner to sign in")
    import alerts
    alerts.record("new_vpn_exit", msg)
    log(f"ALERT new_vpn_exit: {msg}")
    open_launcher(log)
    try:
        sign_in_with_google(account, log)
    except OwnersTurn as e:   # (Google's verification: the owner's to do)
        if _email_restart_left(e):
            raise
        log(f"  account fix: {e}; waiting for the owner")
    except Stuck as e:   # (a step of ours that failed: the owner's only while Google's page is there to finish)
        if not _signin_page_open():
            raise Stuck(f"the launcher isn't going as expected ({e}; no sign-in page for the owner)") from e
        log(f"  account fix: {e}; waiting for the owner (Google's page is open)")
    _await_owner(account, log, msg, "new_vpn_exit", "on the new exit", f"a new VPN exit ({exit_watch.masked(ip)})", wait_s, alert_s)


def _await_owner(account, log, msg, kind, where, why, wait_s, alert_s):
    """PLAY (or the game) waited for while the owner finishes the sign-in on the display (Google's verification),
    alerted again every alert_s (kind, msg); OwnersTurn if it never comes in wait_s. Stuck as wait_for_owner_signin."""
    import alerts
    end, next_alert = time.time() + wait_s, time.time() + alert_s
    returning_since, redone, idle_since = None, 0, None
    chooser_since, reclicked = None, False   # (Google's "Choose an account" still up after the account's click)
    flagged = False   # (the "needs sign-in" line written once in this wait)
    if LINUX and _own_display() and _state.get("email_restarts_left", 0) <= 0:
        # (every full restart used: the owner's now, whatever the page shows; the PCs tab's "needs sign-in" reads this
        #  line, central_server.SIGNIN_WAIT; owner, 2026-11-30)
        log(f"  account fix: no full restart left ({EMAIL_RESTARTS} done): Google's sign-in is the owner's; "
            "waiting for the owner")
        flagged = True
    handed_at = None   # (the browser's hand-back first seen, for the log: how long the launcher takes, RETURN_STUCK_S)
    took = lambda: f", {time.time() - handed_at:.0f} s after the browser's hand-back" if handed_at else ""  # noqa: E731
    while time.time() < end:
        # (the game opened by the owner: the launcher's PLAY then only spins, never shown; :6, 2026-11-25)
        if gio.find_window(GAME_TITLE):
            log(f"  account fix: signed in {where} (the game is open{took()})")
            return
        if _launcher_shows_play():
            log(f"  account fix: signed in {where} (the launcher shows PLAY{took()})")
            return
        # (Google asking more only after the 20 s look of sign_in_with_google, on a slow exit: while this fix has full
        #  restarts left, any such page restarts onto a new exit as there; owner, 2026-11-29)
        if LINUX and _own_display() and not flagged:
            joined = _google_words()
            if joined and "returning" not in joined:
                check = any(w in joined for w in STOP_WORDS)
                if "email or phone" in joined and _state.get("email_restarts_left", 0) > 0:
                    raise EmailAsked(EMAIL_ASKED)
                if check and _state.get("check_restarts_left", 0) > 0:
                    raise CheckAsked("Google asks for more than the account choice (while the owner was waited for): "
                                     "stopped, nothing typed")
                if check or "email or phone" in joined:   # (its restarts used: the owner's at this step, flagged)
                    log("  account fix: Google asks for " + ("its own check" if check else "the account's address")
                        + ": no full restart left for it; waiting for the owner")
                    flagged = True
                    continue
                # (the account's click lost, made while the page still loaded: clicked again once after
                #  CHOOSER_RECLICK_S; still there after GOOGLE_STALL_S, a restart onto a new exit as for a check)
                if "hooseanaccount" in _letters(joined) and _state.get("email_restarts_left", 0) > 0:
                    chooser_since = chooser_since or time.time()
                    if not reclicked and time.time() - chooser_since >= CHOOSER_RECLICK_S:
                        reclicked = True
                        try:
                            _find_and_click(_chrome_signin, lambda w: is_account(w, account), f"the account {account} "
                                            "again (the first click didn't go through)", log, timeout=10,
                                            stop_words=STOP_WORDS, ready="hoose an account", min_y=BROWSER_TOP)
                        except OwnersTurn:
                            raise
                        except Stuck:
                            pass
                    elif time.time() - chooser_since >= GOOGLE_STALL_S:
                        raise EmailAsked("Google's account choice didn't go through (its page open "
                                         f"{GOOGLE_STALL_S} s, the account clicked twice)")
                else:
                    chooser_since = None
        # (the browser handed back; what the launcher makes of it: RETURN_STUCK_S's comment)
        if _browser_says_returning():
            returning_since, idle_since = returning_since or time.time(), None
            handed_at = handed_at or returning_since
            page = _launcher_page()
            if page == "code":
                _code_page(log)
                continue
            if page == "signed in":   # (PLAY under What's New, or still loading: play takes it from here)
                log(f"  account fix: signed in {where} (the launcher shows its games, PLAY to come{took()})")
                return
            if page == "lost" and time.time() - returning_since >= RETURN_LOST_S:
                raise SigninStalled(f"the launcher missed the browser's hand-back: its page blank, no CANCEL to press, "
                                    f"{RETURN_LOST_S} s after it")
            if page == "waiting" and time.time() - returning_since >= RETURN_STUCK_S:
                if redone >= RETURN_REDO_MAX:
                    raise Stuck(f"the launcher isn't going as expected (it missed the browser's hand-back "
                                f"{redone + 1} times)")
                log("  account fix: the browser handed back but the launcher still waits: CANCEL, Continue with Google "
                    "again")
                redone, returning_since, handed_at = redone + 1, None, None
                try:
                    _find_and_click(_launcher_windows, lambda w: w.strip() == "cancel", "CANCEL", log, timeout=15)
                    sign_in_with_google(account, log)
                except OwnersTurn as e:
                    if _email_restart_left(e):
                        raise
                    log(f"  account fix: {e}; waiting for the owner")
                except Stuck as e:   # (CANCEL not there, or the sign-in again failed: the launcher started again)
                    raise Stuck(f"the launcher isn't going as expected (it missed the browser's hand-back, then {e})") \
                        from e
        else:
            returning_since = None
            if _signin_page_open():
                idle_since = None   # (Google's or Nexon's page: the owner may be signing in there)
            elif _launcher_page() == "code":
                _code_page(log)
                continue
            elif _launcher_page() == "signed in":
                # (its games page with DOWNLOAD, not PLAY: a display built from nothing, the game never installed; play()
                #  downloads it. Waited for PLAY here, it stalled and restarted onto a new exit 3 times, mini-3 :8,
                #  2026-12-13)
                log(f"  account fix: signed in {where} (the launcher shows its games, PLAY to come{took()})")
                return
            else:
                idle_since = idle_since or time.time()
                if time.time() - idle_since >= LAUNCHER_STALL_S:
                    raise Stuck(f"the launcher isn't going as expected (no PLAY and no sign-in page for the owner in "
                                f"{LAUNCHER_STALL_S} s)")
        if time.time() >= next_alert:
            alerts.record(kind, msg + " (still waiting)")
            next_alert = time.time() + alert_s
        time.sleep(5)
    raise OwnersTurn(f"{why}: no sign-in within {wait_s / 3600:g} h")


def _owner_verifies(account, err, log):
    """Google asked for its own check, or the account's address, on a known exit (sign_in_with_google's or play's
    OwnersTurn, its page left open): the owner alerted, and PLAY waited for as on a new exit, so the game starts the
    moment the owner is through (owner, 2026-11-28). Re-raised for Maintenance, while a full restart is left for it
    (_launch_restarting), or when no sign-in page is open (nothing for the owner to finish)."""
    if isinstance(err, Maintenance) or _email_restart_left(err) or not _signin_page_open():
        raise err
    msg = (f"Google asks {account} for its own check ({err}): verify on the game's display "
           f"{os.environ.get('DISPLAY', '')}; the runner waits, then plays")
    import alerts
    alerts.record("google_verify", msg)
    log(f"ALERT google_verify: {msg}")
    _await_owner(account, log, msg, "google_verify", "after Google's check", "Google's check", OWNER_SIGNIN_WAIT_S,
                 OWNER_SIGNIN_ALERT_S)


def _launch(account, log):
    """The launcher opened, Google's sign-in, PLAY: the new game window; up to LAUNCH_TRIES, the launcher quit and
    opened again each time, then Stuck."""
    ip = new_exit(account)
    if _state.pop("launcher_kept", False) and _launcher_signed_in():
        # (signed in already, run kept it: PLAY, or the game's download, from here; on a new exit too, since this
        #  launcher's sign-in is the owner's own. Anything wrong: the usual way below, the launcher quit first)
        try:
            hwnd = play(log)
            note_signed_in(account, ip)
            return hwnd
        except (OwnersTurn, LauncherPageError):
            raise
        except Stuck as e:
            log(f"  account fix: {e}: the kept launcher quit, signed in again the usual way")
            close_launcher(log)
            end_leftover_game(log)
    if ip:
        wait_for_owner_signin(account, ip, log)
        hwnd = play(log)
        note_signed_in(account, ip)
        return hwnd
    for attempt in range(1, LAUNCH_TRIES + 1):
        try:
            open_launcher(log)
            try:
                sign_in_with_google(account, log)
            except OwnersTurn as e:   # (Google's "Verify it's you", or its address asked again: the owner's, waited for here)
                _owner_verifies(account, e, log)
            try:
                hwnd = play(log)
            except OwnersTurn as e:   # (Google's page seen asking the owner while PLAY was waited for, 2026-11-29)
                _owner_verifies(account, e, log)
                hwnd = play(log)
            note_signed_in(account)   # (signed in by itself on this exit: kept as signed in)
            return hwnd
        except (OwnersTurn, LauncherPageError):   # (LauncherPageError: run restarts everything at once)
            raise
        except Stuck as e:
            if isinstance(e, SigninStalled) and _state.get("stall_restarts_left") is not None:
                raise   # (everything restarted at once, _launch_restarting: not the launcher again)
            if attempt == LAUNCH_TRIES:
                raise Stuck(f"{e} ({LAUNCH_TRIES} tries, the launcher quit and opened again each time)")
            log(f"  account fix: {e}: quitting the launcher and starting again from opening it "
                f"(try {attempt + 1} of {LAUNCH_TRIES})")
            close_launcher(log)
            end_leftover_game(log)   # (a game PLAY started that never showed its window: else the next PLAY only spins)


def _restarts_of(err):
    """(its _state key, its number) for an EmailAsked: CHECK_RESTARTS for Google's own check, else EMAIL_RESTARTS."""
    return ("check_restarts_left", CHECK_RESTARTS) if isinstance(err, CheckAsked) else \
        ("email_restarts_left", EMAIL_RESTARTS)


def _email_restart_left(err):
    """Google's "Email or phone" page or its own check, with a full restart of its kind still to try in this fix (run):
    not the owner's yet."""
    return isinstance(err, EmailAsked) and _state.get(_restarts_of(err)[0], 0) > 0


def _launch_restarting(account, log):
    """_launch; Google's "Email or phone" page answered by everything restarted (the display, the sandbox, a new VPN
    exit) and the launch again, while this fix has EMAIL_RESTARTS left (_state, set by run); after the last, _launch
    hands the page to the owner (alerted and waited for) as before. Google's page that never hands back
    (SigninStalled): everything restarted (the same exit) and the launch again, STALL_RESTARTS times; then given up."""
    while True:
        try:
            return _launch(account, log)
        except SigninStalled as e:
            left = _state.get("stall_restarts_left")
            if left is None:   # (not on a display of its own: _launch's launcher tries were its retries)
                raise
            if left <= 0:
                raise SigninStalled(f"{e}, after {STALL_RESTARTS} full restarts: given up") from e
            _state["stall_restarts_left"] = left - 1
            log(f"  account fix: {e}: everything restarted (the display, the sandbox, Chrome) and the sign-in tried "
                f"again (restart {STALL_RESTARTS - left + 1} of {STALL_RESTARTS})")
            if not restart_everything(log):
                raise
        except EmailAsked as e:
            key, total = _restarts_of(e)
            left = _state.get(key, 0)
            if left <= 0:
                raise
            _state[key] = left - 1
            what = ("a check of its own" if isinstance(e, CheckAsked) else "the account's address again (Email or phone)"
                    if str(e) == EMAIL_ASKED else "an account choice that didn't go through")
            # ("Google asked", not "asks": central_server.SIGNIN_WAIT flags only the hand-over after the last restart)
            log(f"  account fix: Google asked for {what}: everything restarted "
                f"onto a new VPN exit and the sign-in tried again, nothing typed (restart {total - left + 1} "
                f"of {total} before the owner is asked)")
            if not restart_everything(log, new_exit=True):
                raise


def run(log=print, why="the account isn't verified", pause_s=0, fresh=False, new_exit=False, force=False):
    """The whole fix (see account_recover.run). Returns the new game window, or None (alerted; the owner's to
    finish). An open game is restarted at most once per GUARD_S, kept in GUARD_FILE across runner restarts, unless force
    (e.g. login.exit_drift: the VPN exit moved, a known cause, not a restart loop) or its VPN exit is dead
    (DEAD_PAST_GUARD). fresh: everything restarted (the sandbox and the display, restart_everything) after the game and
    launcher are closed, before the launcher opens (e.g. login.drop_in_a_row: the game's connection dropping again and
    again). new_exit: with fresh, the VPN tunnel taken down on the way, so the sandbox's start connects again."""
    account = _account()   # (None: fine while the launcher stays signed in; see sign_in_with_google)
    # (no game open: always started again through the launcher, no guard: it only stops a restart loop on an open game,
    #  and the login loop's rounds already space out the tries; owner, 2026-10-15)
    game_open = gio.find_window(GAME_TITLE) is not None
    dead = False   # (vpn_dead: asked here when the guard would stop the fix, else below)
    if game_open and not force and time.time() - max(_state["last"], _last_restart()) < GUARD_S:
        # (a VPN exit that reaches nothing is a known cause, not a restart loop: nothing else brings the game back, and
        #  the runner would try channel changes on the dead connection till the guard ran out; Mini-1 :5, 2026-12-04)
        now = time.time()
        _state["dead_past_guard"] = [t for t in _state["dead_past_guard"] if now - t < DEAD_PAST_GUARD_S]
        dead = not new_exit and len(_state["dead_past_guard"]) < DEAD_PAST_GUARD and vpn_dead()
        if not dead:
            _alert(f"{why}, but the game was restarted less than {GUARD_S // 60} min ago: stopped for the owner", log)
            return None
        _state["dead_past_guard"].append(now)
        log(f"  account fix: the game was restarted less than {GUARD_S // 60} min ago, but its VPN exit reaches nothing "
            f"(a known cause, not a restart loop): restarted again ({len(_state['dead_past_guard'])} of "
            f"{DEAD_PAST_GUARD} such in {DEAD_PAST_GUARD_S // 60} min)")
    warning = gio.input_permission_warning()
    if warning:
        _alert(f"{why}, but {warning}", log)
        return None
    _state["last"] = time.time()
    try:
        os.makedirs(os.path.dirname(GUARD_FILE), exist_ok=True)
        json.dump({"at": _state["last"], "why": why}, open(GUARD_FILE, "w", encoding="utf-8"))
    except OSError:
        pass
    log(f"=== {why}: the owner's fix (close the game and launcher, sign in with Google as {account or '(no account set)'}, PLAY)")
    # (a fresh restart looks too, unless it takes the tunnel down anyway, new_exit: login's restart of a game that showed
    #  no login screen, 2026-12-04)
    if not new_exit and (dead or vpn_dead()):
        # (its tunnel taken down on the way too, new_vpn_exit: the sandbox's start connects afresh, resuming this exit
        #  only if it answers then. A tunnel left up that came back by then would be kept as it was: Mini-1 :5 got the
        #  same exit 5 times in 25 min, each dead within 5 min, 2026-12-04)
        log("  account fix: the VPN's exit reaches nothing: everything restarted first, its tunnel taken down (the "
            "sandbox's start connects one again, passing over this exit if it dropped young)")
        fresh = new_exit = True
        try:   # (the exit's record; skipping such exits is off: BAD_SKIP, linux/vpn_netns.sh)
            import vpn_quality
            vpn_quality.note_drop(os.environ.get("DISPLAY", ":")[1:], "reached nothing")
        except Exception:   # noqa: BLE001
            pass
    try:
        unclosed = None
        try:
            close_game(log)
        except Stuck as e:
            if not fresh:
                raise
            unclosed = e   # (restart_everything below ends it with the sandbox)
        if not fresh and not game_open and LINUX and gio.linux.NESTED and _launcher_signed_in():
            # (PLAY, or a game to download: kept, not quit and signed in again through Chrome; owner, 2026-12-17)
            log("  account fix: the launcher is open and signed in already: kept (no quit, no sign-in again)")
            _state["launcher_kept"] = True
        else:
            _state["launcher_kept"] = False
            close_launcher(log)
        if fresh and not (restart_everything(log, new_exit=True) if new_exit else restart_everything(log)) \
                and unclosed is not None:
            raise unclosed
        _state["email_restarts_left"] = EMAIL_RESTARTS if _own_display() else 0
        _state["check_restarts_left"] = CHECK_RESTARTS if _own_display() else 0
        _state["stall_restarts_left"] = STALL_RESTARTS if _own_display() else None
        if pause_s:   # (client_refresh's 12-hour restart: owner, 2026-10-15)
            log(f"  waiting {pause_s:g} s before starting the game again")
            time.sleep(pause_s)
        try:
            hwnd = _launch_restarting(account, log)
        except (OwnersTurn, SigninStalled):   # (SigninStalled: its full restarts done, _launch_restarting)
            raise
        except Stuck as e:
            dead = _exit_dead(e)
            if not restart_everything(log, new_exit=dead):
                raise
            log(f"  account fix: {e}: starting again with everything fresh" + (" on a new VPN exit" if dead else ""))
            try:
                hwnd = _launch_restarting(account, log)
            except OwnersTurn:
                raise
            except Stuck as e2:
                raise Stuck(f"{e2}, after restarting everything (the sandbox and the display) too") from e2
    except Stuck as e:
        _alert(str(e), log)
        return None
    sr.GAME_HWND = hwnd
    if LINUX:
        close_signin_browser(log)
    log("  account fix: done; logging in from the game's login screen")
    return hwnd


SIGNIN_TITLES = ("google accounts", "nexon account", "returning to the launcher")   # (Google's and Nexon's pages only)


def close_signin_browser(log):
    """The sign-in's browser closed, once the launcher is signed in or the game is starting (owner, 2026-11-12: ~1.7 GB
    each). On a display of its own (MM_CHROME_DIR): that display's Chrome, all of it (it's only for the sign-in; the next
    one starts it again). On the desktop: only the sign-in's windows (Google's and Nexon's pages), never the owner's own
    browsing."""
    data = os.environ.get("MM_CHROME_DIR")
    if data and gio.linux.NESTED:
        pids = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", "--", f"--user-data-dir={data}"],   # ("--": the
                              # pattern starts with "--"; without it pgrep took it for an option and found nothing)
                              capture_output=True, text=True).stdout.split()
        if pids:
            subprocess.run(["kill", "-TERM"] + pids, capture_output=True)
            log(f"  account fix: the sign-in's Chrome closed ({len(pids)} processes)")
        return
    for w in _windows(_is_browser, lambda t: any(k in _page(t) for k in SIGNIN_TITLES)):
        gio.close_window(w["id"])
        log(f"  account fix: the sign-in page closed ({w['title'][:40]!r})")

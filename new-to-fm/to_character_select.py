"""A display's game from its launcher to character select, by the runner's own steps (owner, 2026-12-03: "save all the
from new rebuilt to launcher logic you have so far as real code so in future it doesn't need you to manually diagnose it
and click the next thing and is automatic"). In turn:
  - the launcher opened (unless the game is up already);
  - Google's sign-in as the config's google_account, when the launcher asks for it (account_recover_mac, the
    runner's: the account picked, "Use another account" backed out of);
  - PLAY: on a display built from nothing, first the games page's MapleStory tab, Classic World, DOWNLOAD (or PLAY NOW),
    the Download window's Download and the game's download (~1.1 GB) waited for;
  - the sign-in Chrome and the launcher closed once the game is up (~1 GB each; the game keeps running);
  - the game's login: Login, the WINDIA tab when another world's channels show (a new account's client opened on
    ZENITH's, work-1 :5 2026-12-03), channel 18 or the first lit one; stopped at character select, where
    new_to_fm.py starts.

From the display's checkout, through linux/own_display.sh (its display, sandbox and Chrome folder):

    cd ~/MapleMarket-N && MM_DISPLAY=:N systemd-run --user --scope --quiet --unit=mmN-tocs-$(date +%H%M%S) \
        linux/own_display.sh .venv/bin/python new-to-fm/to_character_select.py

Ends with AT CHARACTER SELECT (exit 0), or STOPPED and why (exit 1). The owner's part is said, never done: a Google
check, the Nexon account not made yet (linux/NEW_PC_SETUP.md 4.4), a password.
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import account_recover_mac as a  # noqa: E402
import login  # noqa: E402


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def launcher_state():
    """'out' when the launcher's page offers Google's sign-in, 'in' when it shows PLAY or its next step (the games page,
    DOWNLOAD, the download), None when neither shows in LAUNCHER_WAIT_S (Nexon's create-account pages: the owner's)."""
    end = time.time() + a.LAUNCHER_WAIT_S
    while time.time() < end:
        wins = a._launcher_windows()
        if wins:
            a._front(wins[0])
            img, _, _ = a._grab(wins)
            ws = a._words(img)
            a._nudge_if_blank(wins[0], ws, img)
            if any(a.is_google_button(w) for w, _, _ in ws):
                return "out"
            if (any(w.strip().upper() == "PLAY" for w, _, _ in ws) or a._launcher_next(ws, img.shape[1], img.shape[0])
                    or (len(wins) > 1 and a._launcher_shows_play())):
                return "in"
        time.sleep(2)
    return None


def main():
    account = json.load(open(os.path.join(ROOT, "config.local.json"))).get("google_account")
    hwnd = a.gio.find_window(a.GAME_TITLE)
    if not hwnd:
        if not a._launcher_windows():
            a.open_launcher(log)
        state = launcher_state()
        if state is None:
            sys.exit("STOPPED: the launcher shows neither Google's sign-in nor PLAY or the games page: if it shows "
                     "Nexon's \"Create Your New Account\", that's the owner's (linux/NEW_PC_SETUP.md 4.4)")
        if state == "out":
            a.sign_in_with_google(account, log)
        a.close_signin_browser(log)
        hwnd = a.play(log)
    a.close_launcher(log)
    if not login._login_try(hwnd, log, may_restart=False, stop_at="character"):
        sys.exit("STOPPED: not at character select (login.py's screenshot in captures/)")
    log("AT CHARACTER SELECT")


if __name__ == "__main__":
    try:
        main()
    except a.OwnersTurn as e:
        sys.exit(f"STOPPED: the owner's turn on the display: {e}")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"STOPPED: {type(e).__name__}: {e}")

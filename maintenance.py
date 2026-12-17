"""The game's "You cannot access the game" popup, which a maintenance shows first (the Mac, 2026-10-15 09:00; owner: "there is a maplestory popup that shows it is in
maintainence. scan it and log it so you know for future reference").

When the game world goes down for maintenance, the game's own window is replaced by a small window of the game app
(on the Mac: app "MapleStory Classic World", title "MapleStory", 344 x 175 points) saying:

    You cannot access the game for one of the following reasons:
    1)The game world is down for maintenance
    2)You are accessing the game from a banned IP
    3)Your internet connection is not stable
    Please refer to the homepage for more information.
                    [ website ]   [ close ]

Its picture: templates/maintenance_popup_mac.png. What to do (owner, 2026-10-15): close it ("close", never "website",
which opens a browser page) and keep trying to get back in until the game is up again, without waiting for the owner.
The popup alone doesn't say which of its three reasons it is: it's closed and the launcher opened again at once
(login.ensure_in_game; after a PLAY, account_recover_mac._launch). Only the launcher's "The game is currently under
maintenance" counts as one (seen): the login's next round is then at :10 or :40 of the hour (next_try). (Owner,
2026-12-17: "what does white popup do then. retry launcher?".) Every sighting: logged, its picture saved
(captures/<day>/maintenance/), an alert ("game_popup").

The Mac and Linux only for now (find() returns None on Windows); the Windows PCs may see the same box in a window of
their own.
"""
import os
import sys
import time

import cv2

WORDS = ("downformaintenance", "cannotaccessthegame")   # (as OCR reads it: the spaces dropped)
MAX_W, MAX_H = 600, 400   # the popup is far smaller than the game's 1366 x 768 window
LAST_SEEN = [0.0]   # when the launcher last said the game is under maintenance: login.ensure_in_game waits
#                     for TRY_AT only after it, 5 min otherwise (owner, 2026-11-28)
TRY_AT = (10, 40)   # the minutes of every hour it tries to get back in at while the maintenance lasts (owner, 2026-12-17: "it
#                     should try to log in again at the :10 and :40 time rather than just a random 30min interval from
#                     last try"; it was 30 min after each round)


def seen():
    """Maintenance seen now (its popup closed, or the launcher's "under maintenance")."""
    LAST_SEEN[0] = time.time()


def seen_since(t):
    return LAST_SEEN[0] >= t


def next_try(now=None):
    """When to try to get back in next: the first TRY_AT minute after now (epoch seconds)."""
    now = time.time() if now is None else now
    minute = (int(now // 60) + 1) * 60
    while time.localtime(minute).tm_min not in TRY_AT:
        minute += 60
    return float(minute)


def _letters(text):
    return "".join(c for c in (text or "").lower() if c.isalnum())


def says_maintenance(text):
    t = _letters(text)
    return any(w in t for w in WORDS)


def find():
    """(window, words, picture) of the maintenance popup if it's up, else None."""
    if sys.platform == "win32":
        return None
    import account_recover_mac as arm
    import game_io as gio
    for w in gio.list_windows(True):
        title_ok = w["title"] == "MapleStory" or (not w["title"] and "maplestory" in w["owner"].lower())
        if not title_ok or "launcher" in w["owner"].lower():   # (no title: macOS hides them without its permission)
            continue
        if not (100 < w["w"] < MAX_W and 60 < w["h"] < MAX_H):
            continue
        img, _, _ = arm._grab([w])
        ws = arm._words(img)
        if says_maintenance(" ".join(t for t, _, _ in ws)):
            return w, ws, img
    return None


def close(log=print):
    """If the popup is up: logged, its picture saved, alerted, closed by its "close" button. True if it was up (no game
    any more: the caller opens the launcher, which says whether it's a maintenance)."""
    hit = find()
    if hit is None:
        return False
    w, ws, img = hit
    import account_recover_mac as arm
    import game_io as gio
    import shop_reader as sr
    folder = os.path.join(sr.CAPTURE_DIR, time.strftime("%Y-%m-%d"), "maintenance")
    os.makedirs(folder, exist_ok=True)
    cv2.imwrite(os.path.join(folder, time.strftime("%H%M%S") + ".png"), img)
    msg = ("the game's popup 'You cannot access the game' (maintenance, a banned IP or an unstable connection): closed; "
           "the launcher next, to see which")
    log(f"=== {msg}")
    try:
        import alerts
        alerts.record("game_popup", msg)
    except Exception:   # noqa: BLE001
        pass
    btn = next(((x, y) for t, x, y in ws if _letters(t) == "close"), None)
    for _ in range(3):
        if btn is not None:
            arm._front(w)
            arm._click(w["x"] + btn[0], w["y"] + btn[1])
        end = time.time() + 5
        while time.time() < end:
            if gio.window_info(w["id"]) is None:
                return True
            time.sleep(0.3)
    log("  the popup didn't close by its button: left as it is")
    return True


if __name__ == "__main__":   # python maintenance.py: is the popup up now? (reads only, clicks nothing)
    hit = find()
    print("no popup" if hit is None else f"the popup is up: {' / '.join(t for t, _, _ in hit[1])}")

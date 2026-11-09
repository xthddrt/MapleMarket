"""client_refresh.py: the game client closed and started again every REFRESH_H hours of play (owner, 2026-10-15: "for all 3
accounts desk1 desk2 and mac. in our normal script, every 12 hours of play they should close the game client then wait
for 2 minutes then start it again and resume right where they left off. or resume exactly what the runner script would
want them to at that time").

The 12 hours count from the game client's own start (its process; owner: any restart, this one, a stuck-recovery or one
by hand, starts them again). Done only at a safe point: a scraper between rooms (room_mover.sweep, after any buy orders),
a shop at its hourly check when it keeps its store another hour (money_swap.shop_loop: the store closed first, then the
restart; owner: "at its next hourly check"), never in a swap or an order trip. The restart is login.restart_or_stop
(account_recover / account_recover_mac: close the game and the launcher, sign in with Google, PLAY, log in) with a
PAUSE_S wait after closing; then login.GameRestarted and the runner's next turn does what it would do now (a shop
opens its store again).
"""
import subprocess
import sys
import time

REFRESH_H = 12.0
PAUSE_S = 120          # between closing the client and starting it again (owner: "wait for 2 minutes")
RETRY_AFTER_S = 3600   # a restart that couldn't be done (alerted): not tried again before this
_state = {"failed_at": 0.0}


def client_started_at():
    """When the game client's process started (epoch seconds), or None (no game, or it can't be told)."""
    try:
        if sys.platform != "win32":   # (the Mac, Linux: the game window's process by ps)
            return _started_mac()
        return _started_windows()
    except Exception:   # noqa: BLE001  (not known: no restart decided on it)
        return None


def _started_windows():
    import win32api
    import win32con
    import win32process
    import shop_reader as sr
    hwnd = sr.find_game_window()
    if not hwnd:
        return None
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    h = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    try:
        created = win32process.GetProcessTimes(h)["CreationTime"]   # (a timezone-aware datetime)
    finally:
        win32api.CloseHandle(h)
    return created.timestamp()


def _started_mac():
    """The game window's own process (the MapleStory Classic World app), its elapsed time from ps (etime:
    [[dd-]hh:]mm:ss). Not by process name: the launcher's Wine processes (wineserver, winewrapper, ...) have
    'maplestory' in their path and outlive the game by days (the Mac, 2026-10-15: a 35 h wineserver read as the
    client's age, which was 12.4 h)."""
    import game_io as gio
    import shop_reader as sr
    hwnd = gio.find_window(sr.WINDOW_TITLE)
    info = gio.window_info(hwnd) if hwnd else None
    if not info or not info.get("pid"):
        return None
    out = subprocess.run(["ps", "-o", "etime=", "-p", str(info["pid"])], capture_output=True, text=True,
                         timeout=10).stdout.strip()
    return time.time() - _etime_s(out) if out else None


def _etime_s(text):
    days, _, rest = text.rpartition("-")
    nums = [int(x) for x in rest.split(":")]
    while len(nums) < 3:
        nums.insert(0, 0)
    h, m, s = nums
    return (int(days) if days else 0) * 86400 + h * 3600 + m * 60 + s


def age_h():
    t = client_started_at()
    return None if t is None else (time.time() - t) / 3600


def due():
    """True when the client has run REFRESH_H hours or more (and no failed restart in the last RETRY_AFTER_S)."""
    if time.time() - _state["failed_at"] < RETRY_AFTER_S:
        return False
    h = age_h()
    return h is not None and h >= REFRESH_H


def refresh(log=print):
    """The restart: login.GameRestarted once the new client is in the game (the runner's next turn). Returns False if
    it couldn't (alerted by account_recover; not tried again for RETRY_AFTER_S)."""
    import login
    h = age_h()
    why = f"the game client has run {h:.1f} h (restarted every {REFRESH_H:g} h, owner 2026-10-15)"
    if not login.restart_or_stop(why, log, pause_s=PAUSE_S):
        _state["failed_at"] = time.time()
        return False
    return True   # (not reached: restart_or_stop raises GameRestarted once back in the game)


if __name__ == "__main__":   # python client_refresh.py: the client's age now
    a = age_h()
    print("no game client found" if a is None else f"the game client has run {a:.2f} h (restart at {REFRESH_H:g} h)")

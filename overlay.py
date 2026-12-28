"""Nexon's in-game overlay closed once the game is in, to save memory (owner, 2026-12-10).

The overlay is NxOverlay\\DwarfAxe.exe in the game's own folder (C:\\Nexon\\Library\\maplestorycw\\appdata): a Chromium
browser (CEF) each MapleStory.exe starts beside it, which shows Nexon's web pages and YouTube videos over the game when
the game asks. Nothing of ours uses it, it holds ~0.57 GB a game (RAM and swap), and the game goes on without it. It
comes back only with the next game start, so the login closes it again: login.ensure_in_game calls close() each time it
finds the game in, at most once a CHECK_S, and login._restarted right after a game start. An orders-only runner that
starts with its game already in never asks the login (it knows the game is in by the game server's messages), so its loop
also calls close(when=in the game) each pass (Brahma's overlay ran on 9.7 h without it, 2026-12-10).

Linux only (each display's Wine prefix: another display's overlay is that runner's). Off: CLOSE = False."""
import os
import signal
import subprocess
import time

CLOSE = True
CHECK_S = 60            # at most one look a minute (close is called at every pass and each turn of an orders-only loop)
EXE = "\\nxoverlay\\dwarfaxe.exe"   # (its path in the prefix, lower case; its helper processes carry it too)
WAIT_S = 3              # after SIGTERM, then SIGKILL for whatever is left
_LAST = [0.0]


def _pids():
    import account_recover_mac as arm
    if not arm.LINUX:
        return []
    out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
    return [int(line.split(None, 1)[0]) for line in out.splitlines()
            if EXE in line.lower() and arm._own_prefix(line.split(None, 1)[0])]


def _mb(pid):
    """Its RAM + swap, MB (0: gone or unreadable)."""
    try:
        with open(f"/proc/{pid}/status") as f:
            kb = sum(int(line.split()[1]) for line in f if line.startswith(("VmRSS:", "VmSwap:")))
    except (OSError, ValueError, IndexError):
        return 0
    return kb // 1024


def _alive(pid):
    """Running (a zombie, ended and not yet reaped, is not)."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def close(log=print, force=False, when=None):
    """This game's overlay ended if it is running; the number of its processes ended (0: none, off, or looked at less
    than CHECK_S ago). when: asked (after the minute's check, so at most once a CHECK_S) whether to look now, e.g.
    whether the game is in; False: not looked at. Never raises: the overlay is not worth a failed login."""
    if not CLOSE or not os.environ.get("MM_DISPLAY") or (not force and time.time() - _LAST[0] < CHECK_S):
        return 0   # (MM_DISPLAY: set for a runner, tool or live test on a display; an offline test starts without it)
    _LAST[0] = time.time()
    try:
        if when is not None and not when():
            return 0
        pids = _pids()
        if not pids:
            return 0
        mb = sum(_mb(p) for p in pids)
        for p in pids:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        end = time.time() + WAIT_S
        while time.time() < end and any(_alive(p) for p in pids):
            time.sleep(0.2)
        left = [p for p in pids if _alive(p)]
        for p in left:
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        log(f"  overlay: Nexon's overlay (DwarfAxe.exe, {len(pids)} processes, ~{mb} MB) closed to save memory"
            + (f" ({len(left)} needed SIGKILL)" if left else ""))
        return len(pids)
    except Exception as e:   # noqa: BLE001
        log(f"  overlay: couldn't close it ({type(e).__name__}: {e})")
        return 0

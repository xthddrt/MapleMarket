"""Nexon's in-game overlay closed once the game is in, to save memory (owner, 2026-12-10: "lets save it in our wayland
logic that we always close the overlay you just did to save memory").

The overlay is NxOverlay\\DwarfAxe.exe in the game's own folder (C:\\Nexon\\Library\\maplestorycw\\appdata): a Chromium
browser (CEF) each MapleStory.exe starts beside it, which shows Nexon's web pages and YouTube videos over the game when
the game asks. Nothing of ours uses it, and in every prefix on linux-home-2 its saved browser data was empty (no page
ever visited). It held ~0.57 GB a game (RAM and swap); closed by hand on :7 :8 :9 2026-12-10 10:22, all three games went
on (scraping, stores standing) and it didn't come back. It comes back with each game start, so the login closes it
again: login.ensure_in_game calls close() each time it finds the game in, at most once a CHECK_S, and login._restarted
right after a game start. An orders-only runner that starts with its game already in never asks the login (it knows
the game is in by the game server's messages), so its loop also calls close(when=in the game) each pass: Brahma's
overlay, from a game started before this file, ran 9.7 h through two runner restarts on 2026-12-10 until closed by hand
at 20:21 (owner: "can you see if we are removing the unneccesary overlay when starting a new wayland maplestory").

Linux only (each display's Wine prefix: another display's overlay is that runner's). Off: CLOSE = False."""
import os
import signal
import subprocess
import time

CLOSE = True
CHECK_S = 60            # at most one look a minute (ensure_in_game is called at every pass and every look at the store)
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
        return 0   # (MM_DISPLAY: only a display's runner, set by its keeper; never a test or a tool run by hand)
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

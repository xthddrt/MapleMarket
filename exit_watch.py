"""The VPN exit as the internet sees it, watched in the background, so a change of address is a restart at once
(owner, 2026-11-29: "why did wayland 5 just go down. and restart. fix it" -> "Keep residential" -> "Yes, build it").

Mysterium's residential exits change their public address under a tunnel that stays up (mystvpn keeps saying the first
one): on linux-home-2 at ~20:19 that day :5's went 70.55.x.x -> 99.240.x.x, the game server dropped the connection, and
the runner spent a minute walking at a room's exit portal before "couldn't get to the Entrance" restarted it (Mini-4
saw the same on 2026-11-29 00:03). Every 20 s a thread asks the address from inside the display's tunnel (mm<N>, as
the sandbox's user, like linux/vpn_netns.sh's status) and compares it with the one the sandbox started under
(~/.config/maple-sandbox-<N>/exit-region.json, written by linux/sandbox_exit.py). room_mover.sweep asks drifted()
before each room and restarts everything (the sandbox too, so its zone and region follow the new exit).

A stall asks too, with a look of its own (check_now; login.exit_drift): the first Up at a room's exit that takes us
nowhere (room_mover.leave_room), and every stuck restart (login.restart_or_stop). A drift is then restarted at once,
past the restart guard, on a new exit: the tunnel taken down so the sandbox's start connects another (Mini-5 :5,
2026-11-29: the exit moved mid-room at ~20:37, the runner walked and pressed Up at room 19's portal for a minute, and
the restart that came was refused, "restarted less than 5 min ago: stopped for the owner"; the same node had moved
4 times that day, 38.135 -> 24.157 -> 70.31 -> 24.68.x.x, the last 4 min after a restart on it. Owner: "is there
something we can build that can watch for these vpn exit change addresses and immediately restart rather than stall").

Only on a game display with its own VPN (Linux, DISPLAY :N, MM_SANDBOX set, config vpn_netns not false): elsewhere
drifted() is always None. An address that can't be read is no change.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

CHECK_S = 20
_state = {"thread": None, "drift": None, "ack": None}


def _display():
    d = os.environ.get("DISPLAY", "")
    return d[1:] if sys.platform.startswith("linux") and d.startswith(":") and d[1:].isdigit() else None


def _vpn_on():
    try:
        import home_line
        import sync_client
        return not home_line.uses_home_line(sync_client.load_config())   # (this PC's own line: a buyer/seller only)
    except (Exception, SystemExit):   # noqa: BLE001  (no config here: not a runner's display)
        return False


def seen_exit(n):
    """The exit's public IPv4 as seen from inside mm<n> (Cloudflare's trace, 4 s), or None."""
    cmd = ["sudo", "-n", "ip", "netns", "exec", f"mm{n}", "setpriv", "--reuid", str(os.getuid()), "--regid",
           str(os.getgid()), "--clear-groups", "curl", "-s", "--max-time", "4", "https://1.1.1.1/cdn-cgi/trace"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"^ip=([0-9.]+)$", out, re.M)
    return m.group(1) if m else None


def start_exit(n):
    """The exit the sandbox started under (linux/sandbox_exit.py's record), or None."""
    try:
        with open(os.path.expanduser(f"~/.config/maple-sandbox-{n}/exit-region.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    return None if rec.get("no_vpn") else rec.get("ip")


def poll_once(n, seen=seen_exit, start=start_exit):
    """One look: (start, seen) in _state["drift"] when they differ (and that seen one isn't acknowledged), else None."""
    base, cur = start(n), seen(n)
    _state["drift"] = (base, cur) if base and cur and cur != base and cur != _state["ack"] else None
    return _state["drift"]


REFRESH_S = 3600   # the server's list of unreliable exits fetched this often (vpn_quality.refresh)


def _quality(n, drift):
    """vpn_quality's record (owner, 2026-12-04: "log quality of vpn by ip address and record the ones that are
    unreliable so we skip them"): the sandbox's exit noted once a start, a move once a move, the server's list hourly."""
    import vpn_quality
    vpn_quality.note_up(n)
    if drift and _state.get("noted") != drift:
        _state["noted"] = drift
        vpn_quality.note_drop(n, "moved", ip=drift[0])
    if time.time() - _state.get("refreshed", 0) >= REFRESH_S:
        _state["refreshed"] = time.time()
        vpn_quality.refresh()


def _loop(n):
    while True:
        try:
            poll_once(n)
        except Exception:   # noqa: BLE001  (a look that failed is no change)
            _state["drift"] = None
        try:
            _quality(n, _state["drift"])
        except Exception:   # noqa: BLE001  (the record never stops the watch)
            pass
        time.sleep(CHECK_S)


def _start():
    n = _display()
    if _state["thread"] is not None or n is None or not os.environ.get("MM_SANDBOX") or not _vpn_on():
        return
    _state["thread"] = threading.Thread(target=_loop, args=(n,), name="exit-watch", daemon=True)
    _state["thread"].start()


def drifted():
    """(the exit the sandbox started under, the one seen now) when they differ, else None. Starts the watch the first
    time it's asked (a display without its own VPN: never)."""
    _start()
    return _state["drift"]


def check_now():
    """drifted(), from a look made now rather than the watch's last one (up to CHECK_S old): for a runner that is
    stuck, where a moved exit is the likely cause (login.exit_drift). None where there's no watch."""
    _start()
    n = _display()
    if _state["thread"] is None or n is None:
        return None
    try:
        drift = poll_once(n, seen_exit, start_exit)
    except Exception:   # noqa: BLE001  (a look that failed is no change)
        return None
    try:
        _quality(n, drift)
    except Exception:   # noqa: BLE001
        pass
    return drift


def acknowledge(ip):
    """This seen exit is being handled (the restart): not reported again, even if the restart can't rewrite the record."""
    _state["ack"], _state["drift"] = ip, None


def masked(ip):
    return ".".join(ip.split(".")[:2] + ["x", "x"]) if ip and ip.count(".") == 3 else ip

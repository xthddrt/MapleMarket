"""Urgent problems flagged at once (owner, 2026-10-12: a double-counted sale stopped the pricing feed for 1.5 hours and
nothing was bought: "top level most urgent category of issues ... flagged ... ASAP").

    record(kind, message)   append it to logs/alerts.jsonl, and show a desktop notification (Windows: a toast, which
                            doesn't take the focus from the game; macOS: a notification) at most once per kind every
                            REPEAT_MIN minutes. Never raises: an alert can't stop what it reports on.

Kinds in use: feed_failed (refresh_scalp.py: a feed run failed), feed_stale (buyer.py: the feed is too old to buy
with, on any PC), double_count (the feed dropped a sale counted twice and carried on: sales.py needs a fix),
events_end_early (the fair events end before the snapshot's last scan: the feed carried on),
patch_check (a game update needs new packet numbers and the PC's Claude session couldn't be told: patch_check.py).
"""
import collections
import json
import os
import subprocess
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(ROOT, "logs", "alerts.jsonl")
REPEAT_MIN = 30
_last = {}   # kind -> when this process last showed it

_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
    "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$x = $t.GetElementsByTagName('text');"
    "$x.Item(0).AppendChild($t.CreateTextNode($env:MM_ALERT_TITLE)) > $null;"
    "$x.Item(1).AppendChild($t.CreateTextNode($env:MM_ALERT_TEXT)) > $null;"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe')"
    ".Show([Windows.UI.Notifications.ToastNotification]::new($t))")


def _notify(title, text):
    env = dict(os.environ, MM_ALERT_TITLE=title, MM_ALERT_TEXT=text[:250])
    if sys.platform == "win32":
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS], env=env, timeout=20,
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    elif sys.platform == "darwin":
        subprocess.run(["osascript", "-e", "display notification (system attribute \"MM_ALERT_TEXT\") with title "
                        "(system attribute \"MM_ALERT_TITLE\")"], env=env, timeout=20, capture_output=True)
    else:   # Linux: the desktop's notifications (libnotify's notify-send); a cron job has no session bus address
        env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus")
        subprocess.run(["notify-send", "-a", "Maple Market", title, text[:250]], env=env, timeout=20,
                       capture_output=True, check=True)   # (not shown: raised, so the log says shown false)


def _shown_recently(kind):
    """True if this kind was shown in the last REPEAT_MIN minutes (by this process, or by any on this PC: the log)."""
    now = time.time()
    if now - _last.get(kind, 0) < REPEAT_MIN * 60:
        return True
    try:
        with open(LOG, encoding="utf-8") as f:
            tail = collections.deque(f, 200)
    except OSError:
        return False
    for line in tail:
        try:
            r = json.loads(line)
        except ValueError:   # (a line cut short by a kill)
            continue
        if r.get("kind") == kind and r.get("shown") and now - r.get("ts", 0) < REPEAT_MIN * 60:
            return True
    return False


def record(kind, message):
    """Log the alert and show it (see the module doc). Returns True if it was shown now."""
    try:
        shown = not _shown_recently(kind)
        if shown:
            _last[kind] = time.time()
            try:
                _notify(f"MAPLE MARKET: {kind.replace('_', ' ')}", message)
            except Exception:   # noqa: BLE001  (no desktop to show it on: the log still has it)
                shown = False
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "ts": time.time(),
                                "kind": kind, "message": message, "shown": shown}) + "\n")
        print(f"ALERT {kind}: {message}", file=sys.stderr, flush=True)
        return shown
    except Exception:   # noqa: BLE001
        return False


if __name__ == "__main__":   # python alerts.py: a test notification
    print(record("test", " ".join(sys.argv[1:]) or "a test alert (alerts.py)"))

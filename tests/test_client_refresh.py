"""The client restart (client_refresh, owner 2026-10-15; every 16 h since 2026-12-28): due once the client has run REFRESH_H hours; the restart
goes through login.restart_or_stop with the 2-minute pause; a restart that couldn't be done isn't tried again for an
hour. Offline: the client's start time and the restart stubbed."""
import os
import sys
import time
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client_refresh as cr  # noqa: E402
import login  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


cr.client_started_at = lambda: time.time() - 15.9 * 3600
check("15.9 h, a Mini's whole shift: not due", cr.due(), False)
cr.client_started_at = lambda: time.time() - 16.1 * 3600
check("16.1 h: due", cr.due(), True)
cr.client_started_at = lambda: None
check("no game client found: not due", cr.due(), False)

calls = []


def restarted(why, log=print, pause_s=0):
    calls.append(pause_s)
    raise login.GameRestarted(why)


cr.client_started_at = lambda: time.time() - 16.5 * 3600
login.restart_or_stop = restarted
try:
    cr.refresh(log=lambda *a: None)
    got = "returned"
except login.GameRestarted:
    got = "GameRestarted"
check("refresh: the restart with a 120 s pause, then GameRestarted (the runner's next turn)", (got, calls), ("GameRestarted", [120]))

login.restart_or_stop = lambda why, log=print, pause_s=0: False
check("a restart that couldn't be done: False", cr.refresh(log=lambda *a: None), False)
check("...then not due again for an hour", cr.due(), False)
cr._state["failed_at"] = time.time() - 3601
check("...an hour later: due again", cr.due(), True)
check("ps etime parsed: 2-03:04:05", cr._etime_s("2-03:04:05"), 2 * 86400 + 3 * 3600 + 4 * 60 + 5)

conclude(checks)

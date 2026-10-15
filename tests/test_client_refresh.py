"""The 12-hour client restart (client_refresh, owner 2026-10-15): due once the client has run REFRESH_H hours; the restart
goes through login.restart_or_stop with the 2-minute pause; a restart that couldn't be done isn't tried again for an
hour. Offline: the client's start time and the restart stubbed."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client_refresh as cr  # noqa: E402
import login  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


saved = (cr.client_started_at, login.restart_or_stop, dict(cr._state))
cr.client_started_at = lambda: time.time() - 11.9 * 3600
check("11.9 h: not due", cr.due(), False)
cr.client_started_at = lambda: time.time() - 12.1 * 3600
check("12.1 h: due", cr.due(), True)
cr.client_started_at = lambda: None
check("no game client found: not due", cr.due(), False)

calls = []


def restarted(why, log=print, pause_s=0):
    calls.append(pause_s)
    raise login.GameRestarted(why)


cr.client_started_at = lambda: time.time() - 12.5 * 3600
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

cr.client_started_at, login.restart_or_stop = saved[0], saved[1]
cr._state.clear()
cr._state.update(saved[2])
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

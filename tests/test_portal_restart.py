"""Three consecutive room-entry failures restart the whole client; a success resets the count. Offline, no game input."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client_refresh  # noqa: E402
import login  # noqa: E402
import orders  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402


def run(outcomes):
    outcomes = list(outcomes)
    entered, restarts = [], []
    saved = (rm.back_to_entrance, rm.enter_room, rm.leave_room, sr.release_keys,
             orders.is_money, client_refresh.due, login.restart_or_stop)
    rm.back_to_entrance = lambda hwnd, log=print: True
    rm.enter_room = lambda hwnd, room, log=print, **kw: entered.append(room) or outcomes.pop(0)
    rm.leave_room = lambda *a, **kw: True
    sr.release_keys = lambda: None
    orders.is_money = lambda: False
    client_refresh.due = lambda: False

    def restart(why, log=print, pause_s=0):
        restarts.append(why)
        raise login.GameRestarted(why)

    login.restart_or_stop = restart
    try:
        try:
            skipped = rm.sweep(None, [1, 2, 3, 4], log=lambda *a: None)
        except login.GameRestarted:
            skipped = "restarted"
    finally:
        (rm.back_to_entrance, rm.enter_room, rm.leave_room, sr.release_keys,
         orders.is_money, client_refresh.due, login.restart_or_stop) = saved
    return skipped, entered, restarts


got = run([False, False, False])
assert got == ("restarted", [1, 2, 3], ["couldn't enter 3 rooms in a row"]), got
print("ok  three consecutive portal failures restart the client")

got = run([False, False, True, False])
assert got == ([1, 2, 4], [1, 2, 3, 4], []), got
print("ok  a successful entry resets the failure count")

saved = (rm.portal_dots, rm.walk_to_dot, rm.record_portal, login.restart_or_stop)
tries, restarts = [], []
rm.portal_dots = lambda key: [61.5, 62.5, 63.5]
rm.walk_to_dot = lambda hwnd, dot, log=print: True
rm.record_portal = lambda key, dot, entered: None

def restart(why, log=print, pause_s=0):
    restarts.append(why)
    raise login.GameRestarted(why)

login.restart_or_stop = restart
try:
    try:
        rm.go_through_portal(None, 1, lambda: tries.append(1) or False, log=lambda *a: None)
    except login.GameRestarted:
        pass
finally:
    rm.portal_dots, rm.walk_to_dot, rm.record_portal, login.restart_or_stop = saved
assert (len(tries), restarts) == (3, ["couldn't use portal 1 after 3 tries"]), (tries, restarts)
print("ok  three failed tries at one portal restart the client")

saved = (rm.to_entrance, rm.time.sleep, login.restart_or_stop)
tries, restarts = [], []
rm.to_entrance = lambda hwnd, log=print: tries.append(1) and True
rm.time.sleep = lambda seconds: None
login.restart_or_stop = restart
try:
    try:
        rm.back_to_entrance(None, log=lambda *a: None)
    except login.GameRestarted:
        pass
finally:
    rm.to_entrance, rm.time.sleep, login.restart_or_stop = saved
assert (len(tries), restarts) == (2, ["couldn't get to the Entrance after repeated portal tries"]), (tries, restarts)
print("ok  repeated failures leaving a room restart the client")
print("FAILURES: 0")

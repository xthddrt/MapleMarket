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

import packet_shop  # noqa: E402


def through_portal(unanswered, key=1):
    """go_through_portal with every Up failing; unanswered: what packet_shop.portal_unanswered says on each call.
    Returns (Ups pressed, spots recorded, restarts)."""
    unanswered = list(unanswered)
    saved = (rm.portal_dots, rm.walk_to_dot, rm.record_portal, rm.server_location, rm.back_into_market,
             packet_shop.portal_unanswered, login.restart_or_stop)
    tries, recorded, restarts = [], [], []
    rm.portal_dots = lambda key: [61.5, 62.5, 63.5]
    rm.walk_to_dot = lambda hwnd, dot, log=print: True
    rm.record_portal = lambda key, dot, entered: recorded.append(dot)
    rm.server_location = lambda: None
    rm.back_into_market = lambda hwnd, log=print: False
    packet_shop.portal_unanswered = lambda wait_s=0.0: unanswered.pop(0) if unanswered else None

    def restart(why, log=print, pause_s=0):
        restarts.append(why)
        raise login.GameRestarted(why)

    login.restart_or_stop = restart
    try:
        try:
            rm.go_through_portal(None, key, lambda: tries.append(1) or False, log=lambda *a: None)
        except login.GameRestarted:
            pass
    finally:
        (rm.portal_dots, rm.walk_to_dot, rm.record_portal, rm.server_location, rm.back_into_market,
         packet_shop.portal_unanswered, login.restart_or_stop) = saved
    return len(tries), recorded, restarts


got = through_portal([])
assert got == (3, [61.5, 62.5, 63.5], ["couldn't use portal 1 after 3 tries"]), got
print("ok  three failed tries at one portal restart the client")

# 2026-11-29 20:41 on :6: in11 entered, never answered; room 12's Ups did nothing and counted against its spots
got = through_portal(["in11"], key=12)
assert got == (0, [], ["the server never answered portal in11"]), got
print("ok  a portal the server never answered: no Up, no spot counted, restarted at once")

got = through_portal([None, "in12"], key=12)   # (the first Up taken, its answer never came)
assert got == (1, [], ["the server never answered portal in12"]), got
print("ok  an Up taken but never answered isn't counted against the spot")


class Feed:   # (packet_shop's recording: only what portal_unanswered reads)
    def __init__(self, portal_at, room_at):
        self.portal, self.portal_at, self.room_at = "in11", portal_at, room_at

    def fresh(self):
        return True

    def poll(self):
        pass


saved_feed, now = packet_shop.FEED, rm.time.time() * 1e9
try:
    packet_shop.FEED = Feed(now - 20e9, now - 22e9)
    assert packet_shop.portal_unanswered(15.0) == "in11"
    packet_shop.FEED = Feed(now - 20e9, now - 19e9)   # (its map came)
    assert packet_shop.portal_unanswered(15.0) is None
    packet_shop.FEED = Feed(None, now - 19e9)
    assert packet_shop.portal_unanswered(15.0) is None
    packet_shop.FEED = Feed(rm.time.time() * 1e9 - 0.1e9, now - 19e9)   # (just sent: awaited, then unanswered)
    assert packet_shop.portal_unanswered(0.3) == "in11"
finally:
    packet_shop.FEED = saved_feed
print("ok  portal_unanswered: a request with no set field since, after its wait")

saved = (rm.to_entrance, rm.time.sleep, login.restart_or_stop)
tries, restarts = [], []


def restart(why, log=print, pause_s=0):
    restarts.append(why)
    raise login.GameRestarted(why)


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


def ups(outcomes, unanswered=None):
    """up_into_new_map once per outcome (_up_into_new_map's answers); unanswered: what portal_unanswered says.
    Returns (results, restarts) up to the first restart."""
    saved = (rm._up_into_new_map, packet_shop.portal_unanswered, login.restart_or_stop)
    outcomes, results, restarts = list(outcomes), [], []
    rm.UP_FAILS[:] = [0, 0.0]
    rm._up_into_new_map = lambda *a, **kw: outcomes.pop(0)
    packet_shop.portal_unanswered = lambda wait_s=0.0: unanswered

    def restart(why, log=print, pause_s=0):
        restarts.append(why)
        raise login.GameRestarted(why)

    login.restart_or_stop = restart
    try:
        while outcomes:
            results.append(rm.up_into_new_map(None, log=lambda *a: None))
    except login.GameRestarted:
        pass
    finally:
        rm._up_into_new_map, packet_shop.portal_unanswered, login.restart_or_stop = saved
    return results, restarts


# (owner, 2026-12-04: "portal stuck if not working after 3 tries ... is a restart"; :5 Zrie, room 19: ~70 s, 6 Ups)
assert ups([False, False, False, False]) == ([False, False], ["Up took us nowhere 3 times in a row"])
print("ok  three Ups in a row that take us nowhere restart the game")
assert ups([False, False, True, False, False]) == ([False, False, True, False, False], [])
print("ok  a map change between them starts the count again")
assert ups([False, False], unanswered="out00") == ([], ["the server never answered portal 'out00'"])
print("ok  an Up the server never answered restarts the game at once")

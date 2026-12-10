"""room_mover.packet_dot: the Entrance dot from our own move messages when a crowd hides ours on the minimap (order 413,
2026-11-29 03:10, channel 1: 80 players, 4 looks saw no dot and the trip failed). find_dot falls back to it, a room's
rush uses it (packets=True), a floor's rush doesn't, and _up_here presses Up again only by the screen. Offline: the
recording's feed, the screen and the keys are faked. And _up_here on the screen's dot alone: Up where we stand between
the Entrance's stacked floor portals, pressed again while the first is ignored (owner, 2026-11-15: no step left and back
before the next portal), never once on the next floor (an Up there would climb one too many).

    python tests/test_packet_dot.py      ends with FAILURES: n
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login  # noqa: E402
import packet_shop  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
REAL_SLEEP = time.sleep


class Feed:
    moved = None


def at(x, y, fh=0, age=0.0, where="entrance"):
    packet_shop.FEED = Feed()
    packet_shop.FEED.moved = (int((time.time() - age) * 1e9), x, y, fh)
    rm.server_location = lambda: where


packet_shop.position = lambda *a, **k: packet_shop.FEED.moved[1:] if packet_shop.FEED.moved else None
real_server_location = rm.server_location

at(627, -197)   # (a channel change's spawn, in the air: the ground below; the screen read 68.5 there 40 of 40 times)
checks.append(("the spawn point in the air: x 68.5 on the ground floor", rm.packet_dot(), (68.5, 3)))
at(1174, -479, fh=12)
checks.append(("standing on the 2nd floor (y -479)", rm.packet_dot(), (103.0, -477)))
at(1189, 4, fh=6)
checks.append(("on the ground (y 4)", rm.packet_dot(), (103.5, 3)))
at(627, -197, where=16)
checks.append(("not in the Entrance by the server: not known", rm.packet_dot(), None))
at(1000, -237, fh=5, age=0.3)
checks.append(("walking right since before the message 0.3 s ago: 48 map px on",
               rm.packet_dot(("right", time.time() - 1)), (95.0, -237)))
at(1000, -237, fh=5, age=5.0)
checks.append(("an old message, the arrow down 0.3 s ago: walked on from the arrow, at most 0.6 s",
               (rm.packet_dot(("left", time.time() - 0.3)), rm.packet_dot(("left", time.time() - 3))), ((89.0, -237), (86.0, -237))))
packet_shop.FEED = None
checks.append(("no feed: not known", rm.packet_dot(), None))

# find_dot: the screen shows no dot: the packets' one
saved = (sr.grab, rm.my_dot, rm.time.sleep, login.check_connected)
sr.grab, rm.my_dot, rm.time.sleep, login.check_connected = (lambda h: None), (lambda f: None), (lambda s: None), (lambda: None)
at(627, -197)
checks.append(("find_dot without a dot on the screen", rm.find_dot(None, tries=4), (68.5, 3)))


def rush(packets, xs):
    """No dot on the screen; the packets' dot reads xs in turn; Up while it reads 102-103 takes us in."""
    state = {"i": -1, "in": False, "ups": 0}

    def pdot(held=None):
        state["i"] = min(state["i"] + 1, len(xs) - 1)
        return (xs[state["i"]], -477)

    def press(key):
        if key == "up":
            state["ups"] += 1
            state["in"] = state["in"] or 102 <= xs[max(state["i"], 0)] <= 103

    keep = (rm.packet_dot, sr.key_down, sr.key_up, sr.press_key)
    rm.packet_dot, sr.key_down, sr.key_up, sr.press_key = pdot, press, (lambda k: None), press
    try:
        got = rm.rush_through_portal(None, 102.0, lambda f: state["in"], lambda *a: None, floor=-477, packets=packets)
    finally:
        rm.packet_dot, sr.key_down, sr.key_up, sr.press_key = keep
    return got, state["ups"]


checks.append(("a room's rush by the packets' dot gets in", rush(True, [90, 94, 98, 100, 101, 102, 102.5])[0], True))
checks.append(("a floor's rush (packets False) doesn't start without the screen's dot", rush(False, [90, 102]), (False, 0)))


def up_here(floors):
    """No dot on the screen; the packets' floor reads floors in turn; counts the Ups."""
    state = {"i": -1, "ups": 0}

    def pdot(held=None):
        state["i"] = min(state["i"] + 1, len(floors) - 1)
        return (56.0, floors[state["i"]])

    keep = (rm.packet_dot, rm.find_dot, sr.press_key, rm.UP_HERE_S)
    rm.packet_dot, sr.press_key = pdot, (lambda k: state.__setitem__("ups", state["ups"] + (k == "up")))
    rm.find_dot = lambda h, tries=12: pdot()
    rm.time.sleep = lambda s: REAL_SLEEP(0.01)
    rm.UP_HERE_S = 0.8   # (past UP_AGAIN_S: an Up again would show)
    try:
        return rm._up_here(None, -237), state["ups"]
    finally:
        rm.packet_dot, rm.find_dot, sr.press_key, rm.UP_HERE_S = keep
        rm.time.sleep = lambda s: None


checks.append(("_up_here: the climb seen late in the packets: one Up, then True", up_here([3] * 30 + [-237]), (True, 1)))
checks.append(("_up_here: the packets still say the floor we started on: no Up again (stacked portals)",
               up_here([3] * 1000), (False, 1)))
sr.grab, rm.my_dot, rm.time.sleep, login.check_connected = saved
rm.server_location = real_server_location


def up_screen(ignored_ups, takes_s=0.0):
    """No recording; floor 1 -> 2 by the screen's dot: the first `ignored_ups` Ups do nothing; the next one moves the dot
    after takes_s."""
    state = {"floor": 1, "ups": 0, "moved_at": None, "ups_after": 0}
    clock = {"t": 1000.0}

    def press(key):
        assert key == "up"
        state["ups"] += 1
        if state["floor"] == 2:
            state["ups_after"] += 1
        elif state["ups"] > ignored_ups and state["moved_at"] is None:
            state["moved_at"] = clock["t"] + takes_s

    def dot(*_):
        if state["moved_at"] is not None and clock["t"] >= state["moved_at"]:
            state["floor"] = 2
        return (50.0, state["floor"])

    keep = (rm.find_dot, rm.my_dot, sr.grab, sr.press_key, rm.time.time, rm.time.sleep, packet_shop.FEED)
    rm.find_dot, rm.my_dot, sr.grab, sr.press_key, packet_shop.FEED = dot, dot, (lambda h: None), press, None
    rm.time.time = lambda: clock["t"]
    rm.time.sleep = lambda s: clock.__setitem__("t", clock["t"] + s)
    try:
        got = rm._up_here(None, 2)
    finally:
        rm.find_dot, rm.my_dot, sr.grab, sr.press_key, rm.time.time, rm.time.sleep, packet_shop.FEED = keep
    return got, state["ups"], state["ups_after"]


checks.append(("_up_here, the screen's dot: the first Up works: one press", up_screen(0), (True, 1, 0)))
checks.append(("... the first Up ignored: pressed again, up without walking", up_screen(1), (True, 2, 0)))
checks.append(("... the floor comes 0.4 s late: no second press meanwhile", up_screen(0, takes_s=0.4), (True, 1, 0)))
checks.append(("... every Up ignored: gives up after UP_HERE_S (the walk to the spot follows)", up_screen(99)[0], False))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

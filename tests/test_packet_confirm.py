"""Packet confirmations on the buyer's cycle (owner, 2026-11-29: "packet confirmation instead of ocr for as many things
as possible ... ocr as a fallback"): the client's put-in-store message parsed (a real one from :8's recording) and read
by put_since; the wait for the spawn's fall before a rush (room_mover.await_landing); a shop's close taken from the
client's leave without the screen (room_crawler.wait_for_shop's left_after), the screen when the recording has no
client side; a buy trip's reaction to a shop opening starts at the server's item list, while the window draws (owner,
2026-12-04: "buy from shops packet list": room_crawler.shop_answer), off a buy trip nothing changes. Offline.

    python tests/test_packet_confirm.py      ends with FAILURES: n
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
REAL_SLEEP = time.sleep

# 1. The client's put-in-store message (:8, 2026-11-28: use tab 2, slot 1, 2 bundles of 1, 12,099)
f = ps.Feed(tempfile.mkdtemp())
f.numbers = ps.packet_numbers.for_build(0x6B04BC71)   # (0x182: 11-24's number, written at today's time)
T = int(time.time() * 1e9)
f._take({"kind": "message", "direction": "client_to_server", "time_ns": T, "opcode": "0x182",
         "body_hex": "76d10200000002010002000100432f000000000000"})
checks.append(("a put-in-store message parsed: tab, slot, bundles, each, price", (f.puts, f.client_seen),
               ([(T, 2, 1, 2, 1, 12_099)], True)))
f.fresh, f.poll = (lambda: True), (lambda: None)
ps.FEED = f
checks.append(("put_since: the one after a time", ps.put_since(T / 1e9 - 1), (2, 1, 2, 1, 12_099)))
checks.append(("put_since: none after it", ps.put_since(T / 1e9 + 1), None))
checks.append(("client_recorded", ps.client_recorded(), True))
ps.FEED = None
checks.append(("no recording: not known", (ps.put_since(0), ps.client_recorded()), (None, False)))

# 2. The spawn's fall (room 7, 06:56: spawn (525, -340) in the air, floor 1 at -237 below)
slept = []
rm.time.sleep = slept.append
saved_position = ps.position


class Moved:
    moved = None


def landing(age, fh, y=-340):
    slept.clear()
    ps.FEED = Moved()
    ps.FEED.moved = (int((time.time() - age) * 1e9), 525, y, fh)
    ps.position = lambda *a, **k: ps.FEED.moved[1:]
    rm.await_landing()
    return slept[0] if slept else 0.0


w = landing(0.0, 0)
checks.append(("just spawned 103 px over floor 1: waits ~0.42 s (sqrt(2h/g) + 0.1)", 0.38 < w < 0.45, True))
checks.append(("standing (a foothold): no wait", landing(0.0, 23), 0.0))
checks.append(("an airborne move 5 s old: no wait", landing(5.0, 0), 0.0))
checks.append(("half the fall gone already: the rest", 0.15 < landing(0.2, 0) < 0.25, True))
ps.position, ps.FEED = saved_position, None
rm.time.sleep = REAL_SLEEP

# 3. A shop's close by the client's leave
grabs = []


class Leaves:
    visits_seen = True

    def __init__(self, left):
        self.left = left

    def left_since(self, since_ns, wait_s):
        return self.left


saved = (sr.grab, sr.find_anchor, sr.is_blank)
sr.grab = lambda h: grabs.append(1) or "frame"
sr.is_blank = lambda fr: False
sr.find_anchor = lambda fr, local_only=False: None   # (the screen: closed)
ps.FEED = Leaves([1])
checks.append(("the client's leave seen: closed, no screenshot",
               (rc.wait_for_shop(None, open_=False, left_after=time.time()), len(grabs)), (True, 0)))
ps.FEED = Leaves([])
checks.append(("no leave yet: the screen decides as before",
               (rc.wait_for_shop(None, open_=False, left_after=time.time()), len(grabs) > 0), (True, True)))
grabs.clear()
ps.FEED = Leaves([1])
ps.FEED.visits_seen = False
checks.append(("a recording without the client's side: the screen", (rc.wait_for_shop(None, open_=False,
               left_after=time.time()), len(grabs) > 0), (True, True)))
grabs.clear()
ps.FEED = Leaves([1])
rc.popup_ok_button = lambda fr: None
checks.append(("waiting for a shop to open: the leave not looked at", len(grabs) == 0 and
               rc.wait_for_shop(None, open_=True, timeout=0.05) is None and len(grabs) > 0, True))
sr.grab, sr.find_anchor, sr.is_blank = saved
ps.FEED = None

# 4. A buy trip reacts as the server says the shop opened, then waits for the window (room_crawler.shop_answer)
calls = []


class Opened:
    visits_seen = True

    def fresh(self):
        return True

    def visit_since(self, since, wait_s):
        return True

    def opened_since(self, since, wait_s):
        return True


saved = (rc.wait_for_shop, sr.react, sr.RUSH, sr.FAST)
try:
    ps.FEED = Opened()
    rc.wait_for_shop = lambda hwnd, open_=True, timeout=3.0, **k: calls.append("window") or (100, 100)
    sr.react = lambda: calls.append("react")
    sr.RUSH, sr.FAST = True, False
    t0 = time.time()
    rc.REACTED_AT[0] = 0.0
    got = rc.shop_answer(None, t0)
    checks.append(("buy trip, the server says opened: react first, then the window; the visit marked reacted",
                   (got, list(calls), rc.REACTED_AT[0] >= t0), ((100, 100), ["react", "window"], True)))
    calls.clear()
    sr.RUSH = False
    rc.REACTED_AT[0] = 0.0
    got = rc.shop_answer(None, time.time())
    checks.append(("not a buy trip: the window waited for, no reaction there", (got, list(calls), rc.REACTED_AT[0]),
                   ((100, 100), ["window"], 0.0)))
    checks.append(("buy_in_shop reacts only when shop_answer hasn't for this visit",
                   "if REACTED_AT[0] < t0:   # (made already from the server's list" in open(rc.__file__, encoding="utf-8").read(),
                   True))
finally:
    rc.wait_for_shop, sr.react, sr.RUSH, sr.FAST = saved
    ps.FEED = None

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

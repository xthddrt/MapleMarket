"""A buy order comes first (owner, 2026-11-25: "regardless of what the buy order trigger runner is doing when a buy order
comes it drops everything and gets that buy order done"): a channel change being retried is given up for one
(room_mover.change_channel_persistently's stop), and the lone buyer makes no trip back to the channel it stood in
after a trip (serve_orders' stay), where the next order would wait for that change.
Run: python tests/test_order_first.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import channel  # noqa: E402
import money_swap  # noqa: E402
import orders  # noqa: E402
import packet_shop as ps  # noqa: E402
import room_mover  # noqa: E402

checks, tried, changes = [], [], []
quiet = lambda *a, **k: None   # noqa: E731
saved = (room_mover.to_entrance, channel.change_channel, orders.claim, orders.report, buyer.order_units, money_swap.dual,
         ps.mesos_now, room_mover.order_trip, room_mover.back_to_entrance, channel.STATE.get("channel"), buyer.LAST_MESOS[0],
         buyer._MESOS_OK[0], room_mover.change_channel_persistently)
room_mover.to_entrance = lambda hwnd, log=print: tried.append("entrance") or True
channel.change_channel = lambda hwnd, ch, confirm=True, **kw: tried.append(ch) or True
try:
    checks.append(("a buy order waits: the channel change isn't tried",
                   (room_mover.change_channel_persistently(None, 7, quiet, stop=lambda: True), list(tried)), (False, [])))
    checks.append(("no order: changed as before",
                   (room_mover.change_channel_persistently(None, 7, quiet, stop=lambda: False), list(tried)),
                   (True, ["entrance", 7])))
    # a buy order's channel refused every time: tried 15 times, then given up (owner, 2026-11-26), a mismatch of the
    # crawls' labels doesn't end it early
    refused = []
    channel.change_channel = lambda hwnd, ch, confirm=True, **kw: refused.append(ch) and False
    saved_sleep, room_mover.time.sleep = room_mover.time.sleep, lambda s: None
    channel.MISMATCHES.append(("since", 1, 2, 0))
    try:
        checks.append(("a refused channel for a buy order: 15 tries, then given up",
                       (room_mover.change_channel_persistently(None, 9, quiet, tries_max=room_mover.ORDER_CHANNEL_TRIES),
                        len(refused)), (False, 15)))
        refused.clear()
        checks.append(("... the store search's change still stops at a label mismatch", 
                       (room_mover.change_channel_persistently(None, 9, quiet), len(refused)), (False, 1)))
    finally:
        channel.MISMATCHES.pop()
        room_mover.time.sleep = saved_sleep
        channel.change_channel = lambda hwnd, ch, confirm=True, **kw: tried.append(ch) or True

    O = {"id": 9, "machine": "pc", "seen_at": "2026-11-25T00:00:00-06:00", "channel": 5, "room": 2, "seller": "Bo",
         "slot": 1, "item_id": 4000001, "item_name": "Item", "price": 90, "bundle_size": 1, "units": 1, "sign_x": 1, "sign_y": 2}
    orders.report = lambda batch, results, **k: {}
    buyer.order_units = lambda o: (None, "")
    money_swap.dual = lambda: False
    ps.mesos_now = lambda: None

    def trip(hwnd, batch, log, db):   # (the trip leaves us in the order's channel)
        channel.STATE["channel"] = batch[0]["channel"]
        return {o["id"]: "bought" for o in batch}
    room_mover.order_trip = trip
    room_mover.back_to_entrance = lambda hwnd, log=print: True
    room_mover.change_channel_persistently = lambda hwnd, ch, log=print, **k: changes.append(ch) or True
    for stay in (True, False):
        channel.STATE["channel"], claims = 3, [[O], []]
        orders.claim = lambda: claims.pop(0) if claims else []
        room_mover._serve_orders(None, log=quiet, stay=stay)
    checks.append(("the lone buyer stays where the order was; a pass goes back to its channel", changes, [3]))

    # before_trip (the lone buyer's store, owner 2026-11-25: "the fastest shortest reaction possible"): the order claimed
    # and checked first, the store closed only for a trip; declined or not affordable: no close, no walk
    def run(units, mesos):
        events, claims = [], [[O], []]
        buyer.order_units = lambda o: units
        buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = mesos, mesos is not None
        orders.claim = lambda: events.append("claim") or (claims.pop(0) if claims else [])
        room_mover.order_trip = lambda hwnd, batch, log, db: events.append("trip") or {o["id"]: "bought" for o in batch}
        room_mover.back_to_entrance = lambda hwnd, log=print: events.append("walk") or True
        room_mover._serve_orders(None, log=quiet, stay=True, before_trip=lambda: events.append("close"))
        return events
    checks.append(("an order to buy: claimed, then the store closed, then the trip",
                   run((None, ""), 1000), ["claim", "close", "trip", "claim", "walk"]))
    checks.append(("declined by the rule: the store stays up, no walk", run((0, "declined"), 1000), ["claim", "claim"]))
    checks.append(("not affordable (our tracked mesos): the store stays up, no walk", run((None, ""), 50),
                   ["claim", "claim"]))

    # the idle loop's pause ends the moment the poll sees an order (orders.wait), and isn't a busy loop otherwise
    import time
    saved_pending = orders.pending
    try:
        orders.WAKE.clear()
        t = time.time()
        orders.wait(0.2)
        quiet_wait = time.time() - t
        orders.WAKE.set()
        orders.pending = lambda: True
        t = time.time()
        orders.wait(5)
        woke = time.time() - t
        orders.pending = lambda: False
        t = time.time()
        orders.wait(0.2)
        not_ours = time.time() - t
    finally:
        orders.pending = saved_pending
        orders.WAKE.clear()
    checks.append(("orders.wait: the whole pause with none, at once with one, the whole pause if not ours",
                   (quiet_wait >= 0.19, woke < 0.05, not_ours >= 0.19), (True, True, True)))
finally:
    (room_mover.to_entrance, channel.change_channel, orders.claim, orders.report, buyer.order_units, money_swap.dual,
     ps.mesos_now, room_mover.order_trip, room_mover.back_to_entrance, channel.STATE["channel"], buyer.LAST_MESOS[0],
     buyer._MESOS_OK[0], room_mover.change_channel_persistently) = saved

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

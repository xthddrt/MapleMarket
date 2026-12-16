"""A buy order's shop closing while the scraper is still in its room (owner, 2026-12-13, order 4845, a 1-mesos shop shut
0.5 s after mini-1.2 opened it: "can we track like the time of shop being close after we visit if we are in the room at
time of scrape ... so in the buyers tab you can say shop not there. and if you have the info like closed in .5 s"):
packet_shop.Feed.gone_since, orders.watch_close / report_closes, central_server.order_closes and the Buyers tab's
order rows. One that closes within a second cancels its orders (owner, 2026-12-15, order 5482): told at once
(orders.tell_quick_close), cancelled by the server, the buyer's trip turned back (orders.watch_cancel,
room_mover.order_trip). Offline: a recording written here, the server's post stubbed, an ops.db in a temporary folder.

    python tests/test_shop_closed.py      ends with FAILURES: n
"""
import json
import os
import sqlite3
import struct
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import orders  # noqa: E402
import sync_client  # noqa: E402

checks = []
folder = tempfile.mkdtemp()
path = os.path.join(folder, "proxy-20261213-142500.jsonl")
t = time.time_ns() - 5_000_000_000   # (5 s ago: the shop was open before "now", as in a room)
N = ps.packet_numbers.for_time(t)["server"]


def add(op, body, at):
    with open(path, "a") as f:
        f.write(json.dumps({"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": at,
                            "opcode": hex(op), "body_hex": body.hex()}) + "\n")


def s(text):
    return struct.pack("<H", len(text)) + text.encode()


def sign(char, kind, state, title="shop"):
    body = struct.pack("<HIIII", N["shop_in_field"], char, kind, 0x14F8 if kind else 0, state if kind else 0)
    return body + (s(title) + struct.pack("<I", 5140000) if kind else bytes(6))


def player(account, title):
    """A shop owner entering: account at 2, character id account + 1000 at 6 (test_shop_signs_packet's layout)."""
    body = struct.pack("<HII", N["user_enter_field"], account, account + 1000) + bytes(56)
    return body + struct.pack("<III", 3, 0x14F8, 2) + s(title) + b" " + b"nN\x00" + bytes(39)


me = struct.pack("<H", N["set_field"]) + bytes(156) + struct.pack("<III", 777, 777, 80) + b"Me".ljust(13, b"\0")
me += bytes(1100 - len(me))
MS = 1_000_000
add(N["set_field"], me, t)
add(N["user_enter_field"], player(23951504, "1"), t + 1 * MS)    # Zain's shop "1"
add(N["user_enter_field"], player(4492299, "noobs r us"), t + 2 * MS)
add(N["user_enter_field"], player(75925420, "claw"), t + 3 * MS)
ps.FEED = ps.Feed(folder)
ps.FEED.poll()
checks.append(("three shops in the room", sorted(ps.FEED.signs), [4492299, 23951504, 75925420]))
checks.append(("nothing gone yet", ps.FEED.gone_since(23951504, t), None))
add(N["shop_in_field"], sign(23951504 + 1000, 0, 0), t + 600 * MS)   # its sign gone, 0.6 s in
add(N["user_leave_field"], struct.pack("<HI", N["user_leave_field"], 4492299 + 1000), t + 900 * MS)   # owner left
ps.FEED.poll()
checks.append(("a sign gone from the room: when", ps.FEED.gone_since(23951504, t), t + 600 * MS))
checks.append(("...a shop's owner leaving the map: gone too", ps.FEED.gone_since(4492299, t), t + 900 * MS))
checks.append(("...asked from after it went: not again", ps.FEED.gone_since(23951504, t + 700 * MS), None))
checks.append(("a shop still there: none", ps.FEED.gone_since(75925420, t), None))
checks.append(("...the room's signs: only it left", sorted(ps.FEED.signs), [75925420]))

# orders: an order sent is kept with when we were in its shop; after the room, the closed ones go to the server
posted = []
saved = (sync_client.post, sync_client.load_config, orders._log)
sync_client.post = lambda cfg, p, body, timeout=None: posted.append((p, body)) or {"updated": 1}
sync_client.load_config = lambda: {"machine": "mini-1-7"}
orders._log = lambda rec: None
ps.FEED.entered = (t + 100 * MS, 0)   # (we were in Zain's shop from 0.1 s)
orders._SENT_HERE.clear()
orders.watch_close({"seen_at": "2026-12-13T14:25:58.020-06:00", "seller_id": 23951504, "channel": 31, "room": 15})
orders.watch_close({"seen_at": "2026-12-13T14:25:58.400-06:00", "seller_id": 75925420, "channel": 31, "room": 15})
orders.watch_close({"seen_at": "2026-12-13T14:25:58.500-06:00"})   # (no seller's account: not kept)
checks.append(("orders sent: kept with the time we were in the shop (its open, not the sending)",
               [(a, b, c - t, d, e) for a, b, c, d, e in orders._SENT_HERE],
               [("2026-12-13T14:25:58.020-06:00", 23951504, 100 * MS, 31, 15),
                ("2026-12-13T14:25:58.400-06:00", 75925420, 100 * MS, 31, 15)]))
said = []
got = orders.report_closes(said.append)
for _ in range(50):
    if posted:
        break
    time.sleep(0.05)
checks.append(("after the room: Zain's shop closed 0.5 s after we were in it; the other still there, nothing for it",
               got, [{"seen_at": "2026-12-13T14:25:58.020-06:00", "seller_id": 23951504, "channel": 31, "room": 15,
                      "closed_s": 0.5}]))
checks.append(("...sent to the server", list(posted), [("/api/orders/closed", {"machine": "mini-1-7", "closes": got})]))
checks.append(("...said in the log", any("closed 0.50 s after we were in it" in m for m in said), True))
checks.append(("...and forgotten: the next room starts empty", (orders._SENT_HERE, orders.report_closes(said.append)), ([], [])))

# a close within a second of our being in the shop: told at once, once the order itself is with the server (2026-12-15)
quick = {"seen_at": "2026-12-13T14:25:58.020-06:00", "seller_id": 23951504, "channel": 31, "room": 15, "seller": "Zain"}
del posted[:]
checks.append(("a shop gone 0.5 s after we were in it: told at once, not after the room",
               (orders.tell_quick_close(quick, t + 100 * MS), list(posted)),
               (got[0], [("/api/orders/closed", {"machine": "mini-1-7", "closes": got})])))
del posted[:]
checks.append(("...gone 1.1 s after, or still there: nothing told, the order stands",
               (orders.tell_quick_close(dict(quick), t - 500 * MS), orders.tell_quick_close(dict(quick, seller_id=75925420), t),
                list(posted)), (None, None, [])))


def sent(order):   # (what orders.send posts for it, in turn)
    del posted[:]
    orders.send(order)
    for _ in range(40):
        time.sleep(0.02)
    return [p for p, _ in posted]


checks.append(("orders.send: the order first, then its shop's close; a buy sent after the fact or a no-order: no close",
               (sent(quick), sent(dict(quick, bought="bought 1 at 5")), sent(dict(quick, no_order="not a buy"))),
               (["/api/orders", "/api/orders/closed"], ["/api/orders"], ["/api/orders"])))
orders._SENT_HERE.clear()
posted[:] = [None]
ps.FEED = None
orders.watch_close({"seen_at": "x", "seller_id": 1})
checks.append(("no packets: nothing sent", (orders.report_closes(said.append), len(posted)), ([], 1)))
sync_client.post, sync_client.load_config, orders._log = saved

# the server: kept beside every recent order of that shop (owner's account, channel, room), whoever sent it; once
os.environ["MARKET_ROOT"] = folder
os.environ["MARKET_DB"] = os.path.join(folder, "central.db")
os.environ["MARKET_OPS_DB"] = os.path.join(folder, "ops.db")
import central_server as cs  # noqa: E402
cs.OPS = cs.open_ops_db()
NOW = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"
for machine, room, slot, made in (("mini-1-7", 15, 1, NOW),                 # the order it sent
                                  ("mini-3-7", 15, 2, NOW),                 # another item of that shop, another scraper's
                                  ("mini-1-7", 16, 1, NOW),                 # the same seller in another room: not it
                                  ("mini-1-7", 15, 3, "'2026-12-13T18:00:00Z'")):   # that shop hours ago: not it
    cs.OPS.execute("INSERT INTO buy_orders (created_at, machine, seen_at, channel, room, seller, seller_id, slot, item_id, "
                   f"item_name, price, bundle_size, units, status) VALUES ({made}, ?, '2026-12-13T14:25:58.020-06:00', "
                   "31, ?, 'Zain', 23951504, ?, 1032012, 'Pansy Earrings', 1, 1, 1, 'open')", (machine, room, slot))
cs.OPS.commit()
checks.append(("order_closes: every recent order of that shop, whoever sent it; not another room, not hours ago",
               (cs.order_closes({"machine": "mini-1-7", "closes": got}),
                cs.OPS.execute("SELECT machine, room, shop_closed_s FROM buy_orders ORDER BY id").fetchall()),
               ({"updated": 2, "cancelled": [1, 2, 4]}, [("mini-1-7", 15, 0.5), ("mini-3-7", 15, 0.5), ("mini-1-7", 16, None),
                                 ("mini-1-7", 15, None)])))
checks.append(("...a second report: the first kept",
               cs.order_closes({"machine": "mini-1-7", "closes": [dict(got[0], closed_s=9.0)]}), {"updated": 0, "cancelled": []}))
state = lambda: cs.OPS.execute("SELECT id, status, result FROM buy_orders ORDER BY id").fetchall()   # noqa: E731
WHY = "skipped: its shop closed 0.50 s after the scraper was in it"
checks.append(("...closed within a second: its open orders cancelled, done with why; the same seller's in another room stands",
               state(), [(1, "done", WHY), (2, "done", WHY), (3, "open", None), (4, "done", WHY)]))


def put(i, status, seen="2026-12-13T14:26:00.000-06:00", result=None):
    cs.OPS.execute("INSERT INTO buy_orders (id, created_at, machine, seen_at, channel, room, seller, seller_id, slot, item_id, "
                   f"item_name, price, bundle_size, units, status, claimed_by, result) VALUES (?, {NOW}, 'mini-1-7', ?, 5, 5, "
                   "'S', 77, ?, 1, 'x', 1, 1, 1, ?, 'linux-D', ?)", (i, seen, i, status, result))
    cs.OPS.commit()


def close(after, seen="2026-12-13T14:26:00.000-06:00"):
    return cs.order_closes({"machine": "m", "closes": [{"seen_at": seen, "seller_id": 77, "channel": 5, "room": 5,
                                                        "closed_s": after}]})["cancelled"]


put(10, "claimed")
put(11, "done", result="bought 1 at 1")
put(12, "open", seen="2026-12-13T20:26:30Z")   # (seen again 30 s after that look: the shop is open again)
checks.append(("1.01 s after: nothing cancelled", close(1.01), []))
checks.append(("a look without its time: nothing cancelled", close(0.2, seen=None), []))
checks.append(("exactly 1 s: the one a buyer is on its way to is cancelled; one bought isn't touched, nor one seen since",
               (close(1.0), [r for r in state() if r[0] >= 10]),
               ([10], [(10, "done", "skipped: its shop closed 1.00 s after the scraper was in it"),
                       (11, "done", "bought 1 at 1"), (12, "open", None)])))
checks.append(("a \"bought\" from the buyer after all counts",
               (cs.order_results({"machine": "linux-D", "results": [{"id": 10, "result": "bought 1 at 1"}]}),
                state()[4][2])[1], "bought 1 at 1"))

# the buyer hears of it: the server holds the answer until one of its orders is cancelled (over HTTP, as it runs)
from http.server import ThreadingHTTPServer  # noqa: E402
import threading  # noqa: E402
import urllib.error  # noqa: E402
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cfg = {"server": f"http://127.0.0.1:{srv.server_address[1]}", "token": "t0ken", "machine": "linux-D"}
ask = lambda ids, wait=0, c=cfg: sync_client.get(c, f"/api/orders/cancelled?ids={ids}&wait={wait}", timeout=10)["cancelled"]   # noqa: E731
put(20, "claimed")
put(21, "claimed")
cs.OPS.execute("UPDATE buy_orders SET room = 6 WHERE id = 21")
cs.OPS.commit()
t0 = time.time()
checks.append(("not cancelled: no, after the wait asked for", (ask("20,21", 0.4), 0.4 <= time.time() - t0 < 3), ({}, True)))
checks.append(("an order cancelled before the buyer asked: at once", ask("1,20", 5), {"1": WHY}))
try:
    ask("20", c=dict(cfg, token="x"))
    code = 200
except urllib.error.HTTPError as e:
    code = e.code
checks.append(("without the PCs' token: refused", code, 401))
saved = (sync_client.load_config, orders._log)
sync_client.load_config, orders._log = (lambda: cfg), (lambda rec: None)
orders.CANCELLED.clear()
orders.watch_cancel([{"id": 20}, {"id": 21}])
time.sleep(0.5)
before = dict(orders.CANCELLED)
t0 = time.time()
close(0.12)
while not orders.CANCELLED and time.time() - t0 < 5:
    time.sleep(0.01)
checks.append(("a buyer on its way hears of it at once (under 0.5 s), of that order only",
               (before, dict(orders.CANCELLED), time.time() - t0 < 0.5, orders.cancelled({"id": 20}), orders.cancelled({"id": 21})),
               ({}, {20: WHY.replace("0.50", "0.12")}, True, WHY.replace("0.50", "0.12"), None)))
sync_client.load_config, orders._log = saved

# the buyer's trip: turns back where the cancel finds it; the others of the trip still gone for
import room_mover as rm  # noqa: E402
import room_crawler as rc  # noqa: E402
import buyer  # noqa: E402
import channel  # noqa: E402
import numpy as np  # noqa: E402
did = []
at = [None, ()]   # (the step the cancel comes at, the orders it's for)


def step(name, result=True):
    def f(*a, **k):
        did.append(name)
        if at[0] == name:
            orders.CANCELLED.update({i: WHY for i in at[1]})
        return result(*a, **k) if callable(result) else result
    return f


rm.back_to_entrance = step("entrance")
rm.change_channel_persistently = step("channel")
rm.set_minimap = lambda *a, **k: True
rm.entrance_floor, rm.find_dot, rm.portal_dots = (lambda room: 2), (lambda *a, **k: (50, 3)), (lambda room: [(50, 2)])
rm.change_floor = step("floor")
rm.rush_through_portal = step("portal")
rm._new_map_after_rush = lambda *a, **k: True
rm.set_location = rm._pre_aim = lambda *a, **k: None
rm.minimap_state = lambda *a, **k: "collapsed"
rm.map_name_now = lambda *a, **k: 4
rm.leave_room = step("out")
rm.sr.grab = lambda hwnd: np.zeros((720, 1280, 3), np.uint8)
rm.sr.press_key = rm.sr.react = lambda *a, **k: None
rc.fast_order_visit = step("shop", lambda hwnd, room, go, trip=None: did.append([o["id"] for o in go]) or list(go))
rc.crawl_room = step("room read")
rc.dismiss_popup = rc.leave_shop = lambda *a, **k: True
buyer.after_buy_pause = lambda: None
orders.outcomes = lambda batch, since: {o["id"]: "not seen: the shop or the offer wasn't there" if o["id"] < 8 else
                                        "bought 1 at 200000" for o in batch}
# (a shop not there: the room pictured before the trip leaves it, ringed at the order's sign point; owner, 2026-12-16)
buyer.miss_shot = lambda hwnd, i, why, frames=(), spot=None: did.append(("shot", i, why[:8], spot))
order = lambda i: {"id": i, "channel": 18, "room": 4, "item_name": "Mushmom Spore", "units": 1, "price": 200000,   # noqa: E731
                   "seller": "PDaddy", "slot": 3, "machine": "mini-5-13", "seen_at": None, "sign_x": 300, "sign_y": 400}


def trip(when, dead=(1,), batch=(1,)):
    did.clear()
    orders.CANCELLED.clear()
    at[:] = [when, dead]
    channel.STATE["channel"] = 23
    return rm.order_trip(None, [order(i) for i in batch], lambda *a: None, db=object()), list(did)


GONE, NOT = {1: WHY}, "not seen: the shop or the offer wasn't there"
checks.append(("cancelled before the trip is off: no channel change", trip("entrance"), (GONE, ["entrance"])))
checks.append(("... during the channel change: not toward the room", trip("channel"), (GONE, ["entrance", "channel"])))
checks.append(("... on the way to the room's floor: not through its portal", trip("floor"),
               (GONE, ["entrance", "channel", "floor"])))
checks.append(("... at the portal: in the room, out again at once, no shop clicked", trip("portal"),
               (GONE, ["entrance", "channel", "floor", "portal", "out"])))
checks.append(("... as it clicked the shop: the room isn't read for it", trip("shop"),
               (GONE, ["entrance", "channel", "floor", "portal", "shop", [1], "out"])))
checks.append(("one of two cancelled: the trip goes on for the other", trip("channel", batch=(1, 2)),
               ({1: WHY, 2: NOT}, ["entrance", "channel", "floor", "portal", "shop", [2], "room read",
                                   ("shot", 2, "not seen", (300, 400)), "out"])))
checks.append(("none cancelled: as before; not there: the room pictured with the shop's place, then out", trip(None),
               ({1: NOT}, ["entrance", "channel", "floor", "portal", "shop", [1], "room read",
                           ("shot", 1, "not seen", (300, 400)), "out"])))
checks.append(("one bought, one not there: the room's picture for the second only", trip(None, batch=(8, 1))[1][-3:],
               ["room read", ("shot", 1, "not seen", (300, 400)), "out"]))
rc.crawl_room = step("room read", lambda *a, **k: 1 / 0)
checks.append(("the visit failed before it could look (open again, another trip): no picture", trip(None)[1][-2:],
               ["room read", "out"]))
rc.crawl_room = step("room read")
checks.append(("a cancelled order isn't opened again for another account", orders.still_open(WHY), False))
try:
    cs.order_closes({"closes": got})
    refused = False
except ValueError:
    refused = True
checks.append(("...no machine: refused", refused, True))

# the Buyers tab's rows: the order with its shop's close
import buyers  # noqa: E402
rows = cs.OPS.execute("SELECT o.id, o.shop_closed_s FROM buy_orders o").fetchall()
checks.append(("ops.db has the column; the Buyers tab reads it", rows[:4], [(1, 0.5), (2, 0.5), (3, None), (4, None)]))
checks.append(("the Buyers tab's verdict for a 'not seen': shop not there (no_shop)",
               buyers.from_result({"status": "done", "result": "not seen: the shop or the offer wasn't there"}), "no_shop"))
page = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "review", "buyers.html")).read()
checks.append(("...for a cancelled one: its own word, not a missed buy; by the buyer's report too, no trip recorded",
               (buyers.from_result({"status": "done", "result": WHY}), "shut_at_once" in buyers.MISSED,
                __import__("buyer_report").judge({"id": 1, "created_at": "2026-12-02T00:00:00Z", "done_at":
                                                  "2026-12-02T00:00:30Z", "seller": "S", "result": WHY}, [])["verdict"],
                'shut_at_once: ["cancelled' in page), ("shut_at_once", False, "shut_at_once", True)))
checks.append(("the page: 'shop not there', and 'closed N s after seen' beside it",
               ('no_shop: ["shop not there"' in page, "s after seen</span>" in page), (True, True)))

bad = 0
for name, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want}")
print("FAILURES:", bad)

"""A buy order's shop closing while the scraper is still in its room (owner, 2026-12-13, order 4845, a 1-mesos shop shut
0.5 s after mini-1.2 opened it: "can we track like the time of shop being close after we visit if we are in the room at
time of scrape ... so in the buyers tab you can say shop not there. and if you have the info like closed in .5 s"):
packet_shop.Feed.gone_since, orders.watch_close / report_closes, central_server.order_closes and the Buyers tab's
order rows. Offline: a recording written here, the server's post stubbed, an ops.db in a temporary folder.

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
checks.append(("...sent to the server", posted, [("/api/orders/closed", {"machine": "mini-1-7", "closes": got})]))
checks.append(("...said in the log", any("closed 0.50 s after we were in it" in m for m in said), True))
checks.append(("...and forgotten: the next room starts empty", (orders._SENT_HERE, orders.report_closes(said.append)), ([], [])))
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
               ({"updated": 2}, [("mini-1-7", 15, 0.5), ("mini-3-7", 15, 0.5), ("mini-1-7", 16, None),
                                 ("mini-1-7", 15, None)])))
checks.append(("...a second report: the first kept",
               cs.order_closes({"machine": "mini-1-7", "closes": [dict(got[0], closed_s=9.0)]}), {"updated": 0}))
try:
    cs.order_closes({"closes": got})
    refused = False
except ValueError:
    refused = True
checks.append(("...no machine: refused", refused, True))

# the Buyers tab's rows: the order with its shop's close
import buyers  # noqa: E402
rows = cs.OPS.execute("SELECT o.id, o.shop_closed_s FROM buy_orders o").fetchall()
checks.append(("ops.db has the column; the Buyers tab reads it", rows, [(1, 0.5), (2, 0.5), (3, None), (4, None)]))
checks.append(("the Buyers tab's verdict for a 'not seen': shop not there (no_shop)",
               buyers.from_result({"status": "done", "result": "not seen: the shop or the offer wasn't there"}), "no_shop"))
page = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "review", "buyers.html")).read()
checks.append(("the page: 'shop not there', and 'closed N s after seen' beside it",
               ('no_shop: ["shop not there"' in page, "s after seen</span>" in page), (True, True)))

bad = 0
for name, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want}")
print("FAILURES:", bad)

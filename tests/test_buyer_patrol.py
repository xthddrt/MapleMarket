"""The buyer's patrol (owner, 2026-12-07: "choose 1.5min to 2min as time where if theres atleast 2 (maybe 3? what do you
think) shops an account goes patrol it ... the buyer account who normally doesn't do anything in FM goes do it";
OWNER_DECISIONS 99): the server hands the buyer of two live accounts a channel with 3+ shops first seen being set up 1.5
to 2 min ago (central_server.buyer_patrol, buyer_patrol_pick; the scrapers' setup_shops table), the buyer's runner
walks its rooms reading every shop (buyer_patrol.run: room_mover.sweep), what's worth buying goes out as orders
(orders.PATROL) and a buy order for it ends the walk (room_mover.ORDER_ENDS_SWEEP). Temp folder, no game, no network.
Run: python tests/test_buyer_patrol.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_buyer_patrol_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import buyer_patrol   # noqa: E402
import orders   # noqa: E402
import room_crawler   # noqa: E402
import room_mover   # noqa: E402
import sync_client   # noqa: E402

checks = []
cs.DB = cs.open_db()
pick = cs.buyer_patrol_pick

# ---- the pick: 3+ shops first seen 1.5 to 2 min ago in one channel
checks.append(("two shops in the window aren't a stop", pick([(5, 3, 100), (5, 8, 110), (5, 9, 30)]), None))
checks.append(("three are: their rooms, and a room with a younger shop too (room 9, 30 s), not one past 2 min (room 1)",
               pick([(5, 3, 100), (5, 8, 110), (5, 8, 95), (5, 9, 30), (5, 1, 150)]), (5, [3, 8, 9])))
checks.append(("shops past 2 min or under 1.5 min don't count toward the three",
               pick([(5, 3, 100), (5, 8, 110), (5, 8, 130), (5, 9, 80)]), None))
checks.append(("of two stops, the most shops per second of the trip: 4 in one room a channel change away beat 3 in "
               "three rooms here (4 / 14.5 s vs 3 / 19.5 s)",
               pick([(5, 1, 100), (5, 2, 100), (5, 3, 100), (7, 4, 100), (7, 4, 100), (7, 4, 100), (7, 4, 100)], here=5),
               (7, [4])))

# ---- the endpoint: the buyer of two live accounts only; one look per shop; never a channel a scraper is in
db = cs.ops()
for acct, m in (("Brahma", "pc-b"), ("Illusionists", "pc-i")):
    cs.trader_beat({"account": acct, "machine": m, "mesos": 50_000_000, "available": True, "in_game": True, "slots": 18})
db.execute("UPDATE traders SET chosen_at = CASE account WHEN 'Brahma' THEN '2026-12-08T01:00:00.000Z' "
           "ELSE '2026-12-08T00:00:00.000Z' END")
db.execute("DELETE FROM setup_shops")
db.commit()
cs.put_room_spots({"machine": "scraper1", "rooms": [{"channel": 12, "room": 4, "free": 1, "shops": 9, "setup": [[1, 11], [2, 12]]},
                                                    {"channel": 12, "room": 17, "setup": [[3, 13]]},
                                                    {"channel": 20, "room": 6, "free": 1, "shops": 9, "setup": [[4, 14], [5, 15], [6, 16]]}]})
db.execute("UPDATE setup_shops SET first_seen = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-100 seconds')")
db.commit()
cs.put_room_spots({"machine": "scraper1", "rooms": [{"channel": 12, "room": 9, "free": 1, "shops": 9, "setup": [[7, 17]]}]})
db.execute("INSERT INTO channel_claims (machine, channel, claimed_at, first_at) VALUES ('scraper2', 20, "
           "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))")
db.commit()
ask = lambda acct, here=None: cs.buyer_patrol({"machine": "pc", "account": acct, "here": here})
checks.append(("the seller asks: nothing", ask("Illusionists").get("channel"), None))
r = ask("Brahma")
checks.append(("the buyer: channel 12 (3 due), with room 9's young shop; channel 20 has a scraper in it now",
               (r["channel"], r["rooms"], r["shops"]), (12, [4, 9, 17], 4)))
looked = dict(db.execute("SELECT owner_id, looked_at IS NOT NULL FROM setup_shops WHERE channel = 12"))
checks.append(("its shops have had their look", looked, {1: 1, 2: 1, 3: 1, 7: 1}))
checks.append(("asked again: nothing left due", ask("Brahma").get("channel"), None))
db.execute("DELETE FROM channel_claims")
db.commit()
checks.append(("channel 20's scraper gone: channel 20 now", ask("Brahma", here=12)["channel"], 20))
db.execute("UPDATE traders SET at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-5 minutes') WHERE account = 'Illusionists'")
db.execute("UPDATE setup_shops SET looked_at = NULL")
db.commit()
checks.append(("one live account (buyer and seller, its store up): nothing", ask("Brahma").get("channel"), None))
try:
    ask("")
    checks.append(("no account: refused", False, True))
except ValueError:
    checks.append(("no account: refused", True, True))

# ---- the runner: orders while patrolling, the ask, the walk
saved_cfg = orders._cfg
orders._cfg = lambda: {"money_account": True, "buy_live": True}
checks.append(("a money account sends no orders ...", orders.sends_orders(), False))
orders.PATROL[0] = True
checks.append(("... except on its patrol", orders.sends_orders(), True))
orders.PATROL[0] = False
orders._cfg = saved_cfg

checks.append(("the route's order", buyer_patrol.route_rooms()[:6], [17, 18, 19, 20, 16, 15]))

sent = []
saved = sync_client.load_config, sync_client.post
import traders   # noqa: E402
saved_account = traders.account
traders.account = lambda: "Brahma"
sync_client.load_config = lambda: {"machine": "pc-b", "server": "http://127.0.0.1:9", "token": "t"}
try:
    sync_client.post = lambda cfg, path, data, **kw: sent.append((path, data)) or {"channel": 12, "rooms": [4, 17], "shops": 3}
    got = buyer_patrol.ask(5, log=lambda *a: None)
    checks.append(("the ask: its account, machine and channel; the stop back",
                   (sent[0], got), (("/api/patrol/buyer", {"machine": "pc-b", "account": "Brahma", "here": 5}),
                                    {"channel": 12, "rooms": [4, 17], "shops": 3})))
    sync_client.post = lambda cfg, path, data, **kw: {"channel": None, "why": "none due"}
    checks.append(("none due: None", buyer_patrol.ask(5, log=lambda *a: None), None))

    def down(*a, **k):
        raise OSError("refused")
    sync_client.post = down
    said = []
    buyer_patrol.ask(5, log=said.append)
    buyer_patrol.ask(5, log=said.append)
    checks.append(("a server out of reach: None, said once", len(said), 1))
finally:
    sync_client.load_config, sync_client.post = saved
    traders.account = saved_account

import channel   # noqa: E402
import shop_reader as sr   # noqa: E402
seen = {}
saved_rm = (room_mover.back_to_entrance, room_mover.change_channel_persistently, room_mover.sweep, sr.open_db)
room_mover.back_to_entrance = lambda hwnd, log=print: True
changed = []


def change(hwnd, ch, log=print, **kw):
    changed.append(ch)
    channel.STATE["channel"] = ch
    return True


def sweep(hwnd, rooms, crawl=None, log=print):
    seen.update(rooms=rooms, patrol=orders.PATROL[0], ends=room_mover.ORDER_ENDS_SWEEP[0], crawl=crawl is not None)
    return []


room_mover.change_channel_persistently, room_mover.sweep = change, sweep
sr.open_db = lambda: None
room_crawler.INTERRUPT = None
channel.STATE["channel"] = 3
try:
    ok = buyer_patrol.run(None, {"channel": 12, "rooms": [4, 17, 9], "shops": 3}, log=lambda *a: None)
    checks.append(("the walk: to channel 12, its rooms in the route's order, orders sent and an order ending it while on",
                   (ok, changed, seen), (True, [12], {"rooms": [17, 9, 4], "patrol": True, "ends": True, "crawl": True})))
    checks.append(("... and both off after, the crawl's order check as it was",
                   (orders.PATROL[0], room_mover.ORDER_ENDS_SWEEP[0], room_crawler.INTERRUPT), (False, False, None)))
    room_mover.change_channel_persistently = lambda *a, **k: False
    channel.STATE["channel"] = 3
    checks.append(("a channel it can't get into: given up", buyer_patrol.run(None, {"channel": 12, "rooms": [4]},
                                                                           log=lambda *a: None), False))
finally:
    room_mover.back_to_entrance, room_mover.change_channel_persistently, room_mover.sweep, sr.open_db = saved_rm

# ---- the sweep: a buy order waiting ends it before the next room when the patrol walks it
saved_sw = (sr.release_keys, room_mover.back_to_entrance, orders.is_money, orders.start_polling, orders.pending,
            orders.noticed_note, room_crawler.login.restart_on_drift, room_crawler.login.check_connected,
            room_mover.enter_room)
entered = []
sr.release_keys = lambda: None
room_mover.back_to_entrance = lambda hwnd, log=print: True
orders.is_money, orders.start_polling, orders.pending, orders.noticed_note = (lambda: True, lambda: None, lambda: True,
                                                                              lambda: "")
room_crawler.login.restart_on_drift = lambda log, look=False: None
room_crawler.login.check_connected = lambda: None
room_mover.enter_room = lambda hwnd, room, log=print, **kw: entered.append(room) or False
try:
    room_mover.ORDER_ENDS_SWEEP[0] = True
    got = room_mover.sweep(None, [17, 9], crawl=lambda room, **kw: None, log=lambda *a: None)
    checks.append(("an order waiting: the sweep ends at once, no room entered", (got, entered), ([], [])))
finally:
    room_mover.ORDER_ENDS_SWEEP[0] = False
    (sr.release_keys, room_mover.back_to_entrance, orders.is_money, orders.start_polling, orders.pending,
     orders.noticed_note, room_crawler.login.restart_on_drift, room_crawler.login.check_connected,
     room_mover.enter_room) = saved_sw
    room_crawler.INTERRUPT = None

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

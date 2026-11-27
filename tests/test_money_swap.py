"""The two money accounts' shop swap (money_swap.py, central_server.py /api/money*): the server's state (heartbeats, the
shop, one swap at a time, steps, done -> the shop moves, failed), who takes the buy orders, asking for a swap (low
mesos; an order we can't afford; no partner running -> stop), and two whole swaps run by two processes (the giver and
the receiver, each its own account) against a server on 127.0.0.1 with the game faked: the steps in order, every item
handed over and written to the receiver's buy log at its cost; an item that won't go in (once more, then failed, both
stop); a wrong trade partner (the same). No game. Prints each check and ends with "FAILURES: n"."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import client_refresh  # noqa: E402
client_refresh.due = lambda: False   # (the real game client's age must not restart anything from a test: desk1's was 12.8 h)
ITEMS =[{"tab": "use" if i < 9 else ("deco" if i < 11 else "cash"), "slot": i, "name": f"Item {i}", "item_id": 2040001 + i, "units": i + 1}
         for i in range(12)]
# (the receiver's own stock in the "plan" scenario: 10 cheap scrolls; with the giver's 12, 22 candidates for 18 slots)
RECV_ITEMS = [{"tab": "use", "slot": 20 + i, "name": f"Cheap {i}", "item_id": 2040100 + i, "units": 1} for i in range(10)]
# (the "notrade" / "handover" scenarios: the receiver already holds 20 of the most valuable: no trade, owner 2026-10-16)
RICH_ITEMS = [{"tab": "use", "slot": 40 + i, "name": f"Rich {i}", "item_id": 2040200 + i, "units": 1} for i in range(20)]
SPOT = {"channel": 7, "room": 9, "sign_y": 548, "dot": [60.5, 78.5], "at": 0}


def side(account, role, base, scenario, tmp):
    """One side of a swap, in its own process: the real money_swap.give / receive, the game faked."""
    cfgp = os.path.join(tmp, f"cfg_{account}.json")
    json.dump({"machine": f"pc-{account}", "server": base, "token": "t0ken"}, open(cfgp, "w"))
    import sync_client
    sync_client.CONFIG = cfgp
    import money_swap as ms
    import store
    import store_watch
    import trade
    import room_crawler as rc
    import orders
    import room_mover
    ms._cfg = lambda: {"account": account, "money_account": True, "buy_live": True}
    ms.LEDGER = os.path.join(tmp, f"buys_{account}.jsonl")
    store.LAST_SPOT = os.path.join(tmp, f"store_last_spot_{account}.json")   # (never the real logs/: it sent Brahma to
    #   ch7 r9, 2026-10-16)
    ms.WAIT_AT_SPOT_S, ms.WAIT_REQUEST_S, ms.WAIT_PLACED_S, ms.WAIT_SUCCESS_S, ms.WAIT_CONFIRM_S = 60, 30, 30, 10, 15
    ms.SETTLE_S = 0
    ms.PLAN_WAIT_S = 0.5   # (the test server makes no plan: the old one-way swap)
    alerts_file = os.path.join(tmp, f"alerts_{account}.txt")
    ms._alert = lambda msg, kind="swap_failed": open(alerts_file, "a").write(msg + "\n")
    ms.meet = lambda hwnd, log=print: True
    ms.read_stock = lambda hwnd, log=print: ([dict(it) for it in ITEMS] if role == "giver" else
                                             [dict(it) for it in RECV_ITEMS] if scenario == "plan" else
                                             [dict(it) for it in RICH_ITEMS] if scenario in ("notrade", "handover") else
                                             [], [])
    store.store_all_rows = lambda hwnd: ([], None)   # (the giver's store: nothing listed in it)
    store.STORE_ROWS_LOG = os.path.join(tmp, f"store_rows_{account}.jsonl")   # (the sales tracker's records: never this
    #   PC's real logs/store_rows.jsonl; 2026-10-18 the swap close's record wrote 12 test lines into it)
    store.LAST_SPOT = os.path.join(tmp, f"store_last_spot_{account}.json")   # (a handover saves the old shop's spot as
    #   ours: never this PC's real logs/store_last_spot.json; 2026-10-16 it overwrote AMWF's open store's ch15 r9)
    ms._my_spot = lambda: dict(SPOT) if scenario == "handover" else None
    store.go_to_spot = lambda hwnd, spot, ch, log=print: (open(os.path.join(tmp, "went.txt"), "w").write(
        json.dumps(spot)) and True, spot["channel"])
    ms._open_here = lambda hwnd, log, tries=3, **k: open(os.path.join(tmp, "opened_here.txt"), "w").write("1") and True
    ms._batch_gone = lambda hwnd, batch, log: scenario in ("missed_success", "both_missed")
    ms.free_slots = lambda hwnd: {"use": 30, "deco": 30, "cash": 29}
    ms._record = lambda hwnd, reason, log, tag=None: None
    ms._costs = lambda: {2040001 + i: 1000.0 * (i + 1) for i in range(12)}
    store_watch.own_store_open = lambda: role == "giver"
    store.close_store = lambda hwnd: True
    store.ensure_open = lambda hwnd: (10, 40)
    store.close_inventory = lambda hwnd: None
    rc.close_character_info = lambda hwnd: None
    orders.report = lambda batch, results: open(os.path.join(tmp, "reported.txt"), "a").write(json.dumps(results) + "\n")
    room_mover.order_trip = lambda hwnd, batch, log=print, db=None: {o["id"]: "bought 1 at 1" for o in batch}
    A = (516, 243)
    put = {"n": 0, "accepted": 0, "done": 0}

    # (the game, faked as it really goes: a request reaches the giver only once the receiver sent it; a trade is
    # successful for the giver only once the receiver pressed TRADE too; counters in files the two sides share)
    def count(name):
        try:
            return int(open(os.path.join(tmp, f"{scenario}_{name}.txt")).read() or 0)
        except (OSError, ValueError):
            return 0

    def bump(name):
        n = count(name) + 1   # (before opening it for writing: that empties it)
        with open(os.path.join(tmp, f"{scenario}_{name}.txt"), "w") as fh:
            fh.write(str(n))

    def wait_until(test, timeout):
        end = time.time() + timeout
        while not test():
            if time.time() > end:
                return False
            time.sleep(0.1)
        return True

    def once(name):   # (True the first time only: a glitch that happens once)
        if count(name):
            return False
        bump(name)
        return True

    def request(hwnd, partner, me, hint, timeout=30.0, log=print):
        if scenario == "flaky_request" and once("request_glitch"):
            raise trade.TradeError("no trade window with the giver after 3 requests")
        bump("requests")
        put["n"] = 0
        return A

    def accept(hwnd, partner, me, timeout, log=print, abort=None):
        if not wait_until(lambda: count("requests") > put["accepted"], timeout):
            raise trade.TradeError("no request")
        put["accepted"] = count("requests")
        if scenario == "wrong_party":
            raise trade.TradeError(f"the trade partner isn't {partner}")
        put["n"] = 0
        return A

    def press(hwnd, partner, me, log=print):
        if role == "receiver":
            bump("presses")

    def success(hwnd, timeout, log=print, abort=None):
        if role == "receiver":
            return not (scenario in ("missed_success_receiver", "both_missed") and once("receiver_missed"))
        ok = wait_until(lambda: count("presses") > put["done"] or (abort is not None and abort()), timeout)
        if ok and count("presses") > put["done"]:
            put["done"] = count("presses")
            return not (scenario in ("missed_success", "both_missed") and once("giver_missed"))
        return False

    def put_item(hwnd, inv, tab, slot, a, k, log=print):
        if scenario == "put_fails" or (scenario == "round2_fails" and slot >= 9):
            return False
        if scenario == "flaky_put" and once("put_glitch"):
            return False
        put["n"] += 1
        return True

    def filled(f, a, s):
        if s == "R":   # (our side: what we put in; the receiver only puts in with a plan)
            return list(range(put["n"]))
        other = "receiver" if role == "giver" else "giver"
        cur = (ms.state(max_age_s=0).get("swap") or {})
        side, step = (cur.get("info") or {}).get(other, {}), cur.get(f"{other}_step") or ""
        return list(range(len(side.get("placed") or []))) if step.startswith(("placed", "given")) else []

    trade.request_trade = request
    trade.accept_request = accept
    trade.verify_window = lambda hwnd, partner, me, my_side_empty=False, partner_side_empty=False: (A, None)
    trade.filled = filled
    trade.put_item = put_item
    trade.press_trade = press
    trade.wait_success = success
    trade.cancel = lambda hwnd, log=print: True
    sw = ms.state(max_age_s=0)["swap"]
    try:
        if role == "giver":
            ms.give(None, sw, print)
        else:
            ms.receive(None, sw, print)
        print("RESULT ok", flush=True)
    except ms.SwapFailed as e:
        print("RESULT failed:", e, flush=True)


if sys.argv[1:2] == ["--side"]:
    side(*sys.argv[2:7])
    sys.exit(0)

TMP = tempfile.mkdtemp(prefix="mm_swap_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


cs.DB = cs.open_db()
# (the money tables in their own database; the first time, what the main one holds of them is copied in)
cs.DB.execute("INSERT INTO money_shop (account, at, why) VALUES ('AMWF', '2026-10-12T00:00:00Z', 'from before')")
cs.DB.commit()
cs.MONEY_DB_PATH = os.path.join(TMP, "money.db")
cs.MONEY = cs.open_money_db(cs.DB)
moved = cs.money_state(cs.MONEY)["shop_why"]
cs.MONEY.execute("DELETE FROM money_shop")
cs.MONEY.commit()
cs.TOKEN = "t0ken"
cs.SWAP_COOLDOWN_S = 0   # (the swaps below one after another; the hour is checked on its own at the end)
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"

check("the money database made beside the main one, what the main one held copied in", moved, "from before")

# ---- the server's state
st = cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "shop", "mesos": 300000})
check("a heartbeat: the account listed with its role and mesos", (st["accounts"]["AMWF"]["role"],
                                                                   st["accounts"]["AMWF"]["mesos"]), ("shop", 300000))
check("no shop yet", st["shop"], None)
st = cs.money_shop({"account": "AMWF", "why": "test"})
check("the shop set by hand", st["shop"], "AMWF")
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 20000})
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "Thrifty has 20,000 mesos"})
check("a swap asked for", (got["created"], got["swap"]["receiver"], got["swap"]["giver"], got["swap"]["status"]),
      (True, "Thrifty", "AMWF", "open"))
again = cs.money_swap({"account": "AMWF", "giver": "Thrifty", "reason": "x"})
check("one swap at a time: the open one comes back", (again["created"], again["swap"]["id"]), (False, got["swap"]["id"]))
try:
    cs.money_shop({"account": "Thrifty"})
    refused = False
except ValueError:
    refused = True
check("the shop can't be set by hand while a swap is open", refused, True)
try:
    cs.money_step({"swap_id": got["swap"]["id"], "account": "Mac", "step": "x"})
    refused = False
except ValueError:
    refused = True
check("a step from an account that isn't in the swap is refused", refused, True)
cs.money_step({"swap_id": got["swap"]["id"], "account": "AMWF", "step": "at the spot", "info": {"manifest": [1, 2]}})
s1 = cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "window 1"})["swap"]
check("each side's step and info kept", (s1["giver_step"], s1["receiver_step"], s1["info"]["giver"]["manifest"]),
      ("at the spot", "window 1", [1, 2]))
s2 = cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "received all", "status": "done"})["swap"]
st = cs.money_state(cs.MONEY)
check("done: the swap closed and the receiver is the shop", (s2["status"], st["shop"], st["swap"]), ("done", "Thrifty", None))
s3 = cs.money_step({"swap_id": got["swap"]["id"], "account": "AMWF", "step": "late"})["swap"]
check("a step on a closed swap changes nothing", s3["giver_step"], "at the spot")

# ---- money_swap in this process (as Thrifty)
cfgp = os.path.join(TMP, "cfg_main.json")
json.dump({"machine": "desk1", "server": BASE, "token": "t0ken"}, open(cfgp, "w"))
import sync_client  # noqa: E402
sync_client.CONFIG = cfgp
import money_swap as ms  # noqa: E402
import store as _store  # noqa: E402
_store.LAST_SPOT = os.path.join(TMP, "store_last_spot.json")   # (never the real logs/: a test's spot sent Brahma to
#   ch7 r9, 2026-10-16)
ms.ACCOUNTS = ("AMWF", "Thrifty")   # (these are the two-account rules; three: tests/test_three_accounts.py)
ms.SHOP_HOLD_S = 0   # (the store's first hour held: off for the older checks; its own checks at the end)
import buyer  # noqa: E402
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 20000, True   # (a low value counts only once confirmed: buyer.set_mesos)
alerts, alert_kinds = [], []
ms._alert = lambda msg, kind="swap_failed": (alerts.append(msg), alert_kinds.append(kind))
ms._cfg = lambda: {"account": "Thrifty"}
ms._last["state"], ms._last["at"] = {"shop": "AMWF", "accounts": {}}, time.time()
check("Thrifty the buyer while AMWF is the shop: takes the orders", ms.serves_orders(), True)
ms._last["state"] = {"shop": "Thrifty", "accounts": {}}
check("Thrifty the shop: doesn't take orders", ms.serves_orders(), False)
ms._last["state"] = {"shop": None, "accounts": {}}
check("no shop: Thrifty takes orders too, racing AMWF (owner, 2026-10-13)", (ms.serves_orders(), ms.races_orders()),
      (True, True))
ms._cfg = lambda: {"account": "AMWF"}
check("no shop: AMWF takes them, racing", (ms.serves_orders(), ms.races_orders()), (True, True))
ms._last["state"] = {"shop": "Thrifty", "accounts": {}}
check("a shop: the buyer takes them alone, no race", (ms.serves_orders(), ms.races_orders()), (True, False))
ms._last["state"] = {"shop": None, "accounts": {}}
ms._last["at"] = time.time() - 600
check("no fresh state: nobody takes orders", ms.serves_orders(), False)
ms._cfg = lambda: {}
check("not in the two-account setup: as before (orders.py decides)", ms.serves_orders(), True)

# asking for a swap: the partner must be running
ms._cfg = lambda: {"account": "AMWF"}
cs.MONEY.execute("UPDATE money_accounts SET at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-20 minutes') WHERE account = 'Thrifty'")
cs.MONEY.commit()
got = ms.request("AMWF has 10,000 mesos", log=lambda *a: None)
check("no heartbeat from the partner: no swap now (asked again later), an alert of its own kind",
      (got, len(alerts), alert_kinds[-1:]), (None, 1, ["partner_not_running"]))
# The shop policy (owner, 2026-10-15): one shop under 600k together, the account with fewer mesos; none at 600k or more
cs.scraping_now = lambda: ["desk1", "mac"]   # (the Mac scraping: two shops allowed)
cs.money_shop({"account": None, "why": "test: no shop"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 300000})
ms._last["beat"] = 0
sw = ms.between_rooms(100000, log=lambda *a: None)
check("no shop, 400,000 together (400,000 to 800,000): a swap, AMWF (fewer mesos) the receiver, Thrifty the giver",
      (sw is not None and sw["receiver"], sw and sw["giver"], sw and sw["both_shops"]), ("AMWF", "Thrifty", False))
check("between rooms with a swap open: that swap again", ms.between_rooms(500000, log=lambda *a: None)["id"], sw["id"])
cs.money_step({"swap_id": sw["id"], "account": "AMWF", "step": "test over", "status": "failed"})
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-2 hours') WHERE id = ?", (sw["id"],))
cs.MONEY.commit()
ms._last["beat"] = 0
check("no shop, 800,000 together (800,000 or more, owner 2026-10-16): no swap, both scrape",
      (ms.between_rooms(500000, log=lambda *a: None), cs.money_state(cs.MONEY)["swap"]), (None, None))
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "shop", "mesos": 900000})
cs.money_shop({"account": "Thrifty", "why": "test"})
ms._last["beat"] = 0
check("one shop (Thrifty), AMWF at 20,000: no swap from the scraper (the shop hands over at its hour mark)",
      ms.between_rooms(20000, log=lambda *a: None), None)

# the giver that has given everything scrapes on (no store reopened, no swap done twice) until the receiver closes it
cs.money_shop({"account": "AMWF", "why": "test"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 10000})
sw2 = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test gave all"})["swap"]
cs.money_step({"swap_id": sw2["id"], "account": "AMWF", "step": "given 2 all"})
ms._cfg = lambda: {"account": "AMWF"}
ms._last["beat"], ms._last["state"] = 0, None
try:
    got = ms.between_rooms(400000, log=lambda *a: None)
    what = got
except ms.ShopTime:
    what = "back to the store"
check("given all, the swap still open (AMWF still the shop on the server): scrape on", what, None)
cs.money_step({"swap_id": sw2["id"], "account": "Thrifty", "step": "test over", "status": "failed"})
# both low: no swap back and forth
cs.money_shop({"account": "AMWF", "why": "test"})
cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "shop", "mesos": 15000})
ms._cfg = lambda: {"account": "Thrifty"}
ms._last["beat"], ms._last["state"] = 0, None
try:
    ms.between_rooms(20000, log=lambda *a: None)
    got = "no ShopTime"
except ms.ShopTime:
    got = "ShopTime"
check("35,000 together (under 50,000), AMWF the shop: Thrifty opens its store too (two shops)",
      (got, sorted(cs.money_state(cs.MONEY)["shops"])), ("ShopTime", ["AMWF", "Thrifty"]))
cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "shop", "mesos": 900000})

# an order we can't afford: the swap asked for with it (room_mover._serve_orders), as AMWF the buyer, Thrifty the shop
cs.money_shop({"account": "Thrifty", "why": "test"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "shop", "mesos": 900000})
ms._cfg = lambda: {"account": "AMWF"}
ms._last["beat"], ms._last["state"] = 0, None
import buyer  # noqa: E402
import orders  # noqa: E402
import room_mover  # noqa: E402
order = {"id": 77, "machine": "mac", "seen_at": "2026-10-12T20:00:00-06:00", "channel": 5, "room": 2, "seller": "Bo",
         "slot": 1, "item_id": 1002186, "item_name": "Dollish Pink", "price": 400000, "bundle_size": 1, "units": 1,
         "sign_x": 1, "sign_y": 2}
claims = [[order], []]
real_claim = orders.claim
orders.claim = lambda: claims.pop(0) if claims else []
reported, handed = [], []
orders.report = lambda batch, results, passing=False, to_account=None: (reported.append(results), handed.append(
    (passing, to_account)), {})[-1]
buyer.order_units = lambda o: (None, "the rule can't be applied here")
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 120000, True
room_mover.back_to_entrance = lambda hwnd, log=print: True
room_mover.order_trip = lambda *a, **k: (_ for _ in ()).throw(AssertionError("no trip for an order we can't afford"))
try:
    room_mover._serve_orders(None, log=lambda *a: None)
    raised = None
except ms.SwapTime as e:
    raised = e.swap
check("an order costing more than our mesos, Thrifty the shop (owner 2026-10-15): no trip, no swap, handed to Thrifty",
      (raised, handed[:1], list(reported[0])), (None, [(True, "Thrifty")], [77]))
# Partial buys (owner, 2026-10-15): whole bundles only, the rest handed on (desk1's cases, #306)
O = lambda i, units, bundle, price: {"id": i, "item_name": "X", "units": units, "bundle_size": bundle, "price": price}
go, cant, rest = room_mover.split_affordable([O(1, 30, 10, 50_000)], 120_000)
check("partial: bundle 10, 3 bundles at 50k, 120k mesos -> 2 bundles (20 units) go, 10 units handed on",
      ([o["units"] for o in go], cant, rest), ([20], [], {1: 10}))
go, cant, rest = room_mover.split_affordable([O(2, 10, 10, 50_000)], 40_000)
check("partial: bundle 10 at 50k, 40k mesos -> not one bundle: handed on whole", ([o["id"] for o in cant], go, rest),
      ([2], [], {}))
go, cant, rest = room_mover.split_affordable([O(3, 3, 1, 40_000), O(4, 1, 1, 10_000)], 100_000)
check("partial: 3 units at 40k, 100k -> 2 go, 1 handed on; the next order paid from what's left (20k: its 10k unit)",
      ([(o["id"], o["units"]) for o in go], rest), ([(3, 2), (4, 1)], {3: 1}))
go, cant, rest = room_mover.split_affordable([dict(O(5, 1, 1, 428_000), seller="Situation", slot=4),
                                              dict(O(6, 1, 1, 427_000), seller="Situation", slot=4)], 795_401)
check("one listing ordered twice (repriced: orders 427/428, 2026-10-15): one budget, both go, nothing handed on",
      ([o["id"] for o in go], cant), ([5, 6], []))
reported.clear(); handed.clear()
claims[:] = [[dict(order, id=78, units=3, bundle_size=1, price=40_000)], []]
room_mover.order_trip = lambda hwnd, batch, log=print, db=None: {o["id"]: f"bought {o['units']} at 40000" for o in batch}
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 100_000, True
units_sent = []
orders.report = lambda batch, results, passing=False, to_account=None, units=None: (
    reported.append(results), handed.append((passing, to_account)), units_sent.append(units), {})[-1]
room_mover._serve_orders(None, log=lambda *a: None)
check("partial trip: 3 x 40k with 100k: 'bought 2 ...', the other 1 handed to Thrifty on the same order (units 1)",
      (list(reported[0].values())[0][:30], handed[0], units_sent[0]), ("bought 2 at 40000; 1 more hand", (True, "Thrifty"),
                                                                       {78: 1}))


# ---- whole swaps, two processes: AMWF (the shop) gives everything to Thrifty
def run_swap(scenario, giver="AMWF", receiver="Thrifty"):
    for a, r in ((giver, "shop"), (receiver, "buyer")):
        cs.money_beat({"account": a, "machine": a, "role": r, "mesos": 10000})
    sw = cs.money_swap({"account": receiver, "giver": giver, "reason": f"test {scenario}"})["swap"]
    procs = {r: subprocess.Popen([sys.executable, os.path.abspath(__file__), "--side", a, r, BASE, scenario, TMP],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT,
                                 env=dict(os.environ, PYTHONUNBUFFERED="1"))
             for a, r in ((giver, "giver"), (receiver, "receiver"))}
    outs = {r: p.communicate(timeout=180)[0] for r, p in procs.items()}
    res = {r: next((l for l in o.splitlines() if l.startswith("RESULT")), "no result:\n" + o[-1500:]) for r, o in outs.items()}
    return sw["id"], res, outs


sid, res, outs = run_swap("ok")
st = cs.money_state(cs.MONEY)
last = st["last_swap"]
check("a whole swap: both sides done", (res["giver"], res["receiver"]), ("RESULT ok", "RESULT ok"))
check("the swap closed done, Thrifty the shop", (last["id"], last["status"], st["shop"]), (sid, "done", "Thrifty"))
check("the steps at the end", (last["giver_step"], last["receiver_step"]), ("given 2 all", "received all"))
check("the giver's AMWF given list: all 12 items", len(last["info"]["giver"]["given"]), 12)
lp = os.path.join(TMP, "buys_Thrifty.jsonl")
ledger = [json.loads(l) for l in open(lp)] if os.path.exists(lp) else []
check("the receiver's buy log: the 12 items as bought (via swap) at the giver's cost",
      (len(ledger), {r["via"] for r in ledger}, sum(r["units"] for r in ledger), ledger[3]["cost"] if ledger else None),
      (12, {"swap"}, sum(range(1, 13)), 4 * 4000))
if res["giver"] != "RESULT ok" or res["receiver"] != "RESULT ok":
    print(outs["giver"][-3000:], "\n-----\n", outs["receiver"][-3000:])

# The swap plan (owner, 2026-10-14): both stocks posted at the spot, the server's plan, one two-way trade per round
saved_root = cs.ROOT
os.makedirs(os.path.join(TMP, "feed_web"), exist_ok=True)
json.dump({"items": [{"item_id": it["item_id"], "fair": 1000.0 * (i + 1), "kind": "stackable"} for i, it in enumerate(ITEMS)]
           + [{"item_id": it["item_id"], "fair": 50.0, "kind": "stackable"} for it in RECV_ITEMS]},
          open(os.path.join(TMP, "feed_web", "items.json"), "w"))
cs.ROOT = TMP
cs.money_shop({"account": "AMWF", "why": "test"})
lp_t = os.path.join(TMP, "buys_Thrifty.jsonl")
lp_a = os.path.join(TMP, "buys_AMWF.jsonl")
n_t = len(open(lp_t).readlines()) if os.path.exists(lp_t) else 0
n_a = len(open(lp_a).readlines()) if os.path.exists(lp_a) else 0
sid, res, outs = run_swap("plan")
cs.ROOT = saved_root
os.remove(os.path.join(TMP, "feed_web", "items.json"))   # (the later swaps: no plan, the old one-way way)
last = cs.money_state(cs.MONEY)["last_swap"]
plan = (last["info"] or {}).get("plan") or {}
check("the plan (one store, owner 2026-10-16): the shop holds 10 of the top 22; the giver gives its 8 best, no more",
      (len(plan.get("listings") or []), len(plan.get("giver_gives") or []), len(plan.get("receiver_gives") or []),
       plan.get("trade")), (18, 8, 0, True))
check("two-way rounds: both sides done, the swap done, Thrifty the shop",
      (res["giver"], res["receiver"], last["status"], cs.money_state(cs.MONEY)["shop"]),
      ("RESULT ok", "RESULT ok", "done", "Thrifty"))
new_t = [json.loads(x) for x in open(lp_t).readlines()[n_t:]]
new_a = [json.loads(x) for x in open(lp_a).readlines()[n_a:]] if os.path.exists(lp_a) else []
check("each buy log has what it got: the receiver the giver's 8 items, the giver nothing",
      (len(new_t), len(new_a)), (8, 0))
check("...in one round", ("round 1: gave" in outs["giver"], "round 2: gave" in outs["giver"]), (True, False))
if res["giver"] != "RESULT ok" or res["receiver"] != "RESULT ok":
    print(outs["giver"][-3000:], "-----", outs["receiver"][-3000:])

# No trade (owner, 2026-10-16: the new shop already holds 18 of the top 36): no meeting; a handover when the old
# store's spot isn't on the top floor
json.dump({"items": [{"item_id": it["item_id"], "fair": 1000.0 * (i + 1), "kind": "stackable"} for i, it in enumerate(ITEMS)]
           + [{"item_id": it["item_id"], "fair": 100_000.0, "kind": "stackable"} for it in RICH_ITEMS]},
          open(os.path.join(TMP, "feed_web", "items.json"), "w"))
cs.ROOT = TMP
for scenario in ("notrade", "handover"):
    for f in ("went.txt", "opened_here.txt"):
        if os.path.exists(os.path.join(TMP, f)):
            os.remove(os.path.join(TMP, f))
    n_t = len(open(lp_t).readlines()) if os.path.exists(lp_t) else 0
    sid, res, outs = run_swap(scenario)
    last = cs.money_state(cs.MONEY)["last_swap"]
    went = os.path.exists(os.path.join(TMP, "went.txt"))
    check(f"{scenario}: both done, no trade, nothing received, Thrifty the shop",
          (res["giver"], res["receiver"], last["status"], (last["info"].get("plan") or {}).get("trade"),
           last["giver_step"], last["receiver_step"], len(open(lp_t).readlines()) - n_t if os.path.exists(lp_t) else 0,
           cs.money_state(cs.MONEY)["shop"]),
          ("RESULT ok", "RESULT ok", "done", False, "given 0 all", "no trade", 0, "Thrifty"))
    check(f"{scenario}: " + ("to the old store's spot, opened there" if scenario == "handover" else "no handover"),
          (went, os.path.exists(os.path.join(TMP, "opened_here.txt")), "took the store spot" in (last["result"] or "")),
          (True, True, True) if scenario == "handover" else (False, False, False))
    if res["giver"] != "RESULT ok" or res["receiver"] != "RESULT ok":
        print(outs["giver"][-3000:], "-----", outs["receiver"][-3000:])
cs.ROOT = saved_root
os.remove(os.path.join(TMP, "feed_web", "items.json"))

sid, res, outs = run_swap("put_fails", giver="Thrifty", receiver="AMWF")
last = cs.money_state(cs.MONEY)["last_swap"]
check("an item that won't go in (twice): both sides stop", (res["giver"].startswith("RESULT failed"),
                                                             res["receiver"].startswith("RESULT failed")), (True, True))
check("the swap failed, the shop unchanged", (last["id"], last["status"], cs.money_state(cs.MONEY)["shop"]),
      (sid, "failed", "Thrifty"))
check("the round tried 3 times in all (two retries) first", ("attempt 2" in outs["giver"], "(3 attempts)" in outs["giver"],
                                                                "attempt 3 on our side" in outs["giver"]), (True, True, False))
check("an alert shown", os.path.exists(os.path.join(TMP, "alerts_Thrifty.txt")), True)

for scenario, what in (("flaky_put", "an item that didn't go in once"), ("flaky_request", "a request that didn't go out once"),
                       ("missed_success", "the giver missed \"Trade successful\" once (its batch gone)"),
                       ("missed_success_receiver", "the receiver missed \"Trade successful\" once"),
                       ("both_missed", "both missed \"Trade successful\" once (it went through)")):
    cs.money_shop({"account": "AMWF", "why": "test"})
    lp = os.path.join(TMP, "buys_Thrifty.jsonl")
    n0 = len(open(lp).readlines()) if os.path.exists(lp) else 0
    sid, res, outs = run_swap(scenario)
    last = cs.money_state(cs.MONEY)["last_swap"]
    n1 = len(open(lp).readlines()) if os.path.exists(lp) else 0
    check(f"{what}: tried again, the swap done, all 12 in the buy log", (res["giver"], res["receiver"], last["status"],
                                                                        n1 - n0), ("RESULT ok", "RESULT ok", "done", 12))
    if res["giver"] != "RESULT ok" or res["receiver"] != "RESULT ok":
        print(outs["giver"][-2500:], "-----", outs["receiver"][-2500:])

cs.money_shop({"account": "AMWF", "why": "test"})
lp = os.path.join(TMP, "buys_Thrifty.jsonl")
n0 = len(open(lp).readlines())
sid, res, outs = run_swap("round2_fails")
last, st = cs.money_state(cs.MONEY)["last_swap"], cs.money_state(cs.MONEY)
check("round 2 failing for good: failed; round 1's 9 items in the receiver's buy log; the giver still the shop",
      (res["giver"].startswith("RESULT failed"), last["status"], len(open(lp).readlines()) - n0, st["shop"]),
      (True, "failed", 9, "AMWF"))

sid, res, outs = run_swap("wrong_party", giver="Thrifty", receiver="AMWF")
last = cs.money_state(cs.MONEY)["last_swap"]
check("a wrong trade partner (twice): failed, nothing given", (res["giver"].startswith("RESULT failed"), last["status"],
                                                                (last["info"].get("giver") or {}).get("given")),
      (True, "failed", None))

# ---- the server's rules: the hour between switches, a stale swap expired, the shop following the stock
cs.SWAP_COOLDOWN_S = 3600
cs.money_shop({"account": "AMWF", "why": "test"})
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "Thrifty has 20,000 mesos"})
check("within the hour after the last swap closed: no new swap, the minutes left", (got["swap"], got["created"],
      3000 < got["cooldown_s"] <= 3600, 3000 < cs.money_state(cs.MONEY)["cooldown_s"] <= 3600), (None, False, True, True))
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "live test"})
check("a live test isn't held by the hour", got["created"], True)
cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "test over", "status": "failed"})
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "owner's order", "owner": True})
check("an owner-ordered swap isn't held by the hour either (owner, 2026-10-14)", got["created"], True)
cs.money_step({"swap_id": got["swap"]["id"], "account": "Thrifty", "step": "test over", "status": "failed"})
check("...but it counts for the next hour", 3000 < cs.money_state(cs.MONEY)["cooldown_s"] <= 3600, True)
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes') "
              "WHERE COALESCE(reason, '') != 'live test'")
cs.MONEY.commit()
check("...nor does a live test start the hour", cs.money_state(cs.MONEY)["cooldown_s"], 0)
got = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "Thrifty has 20,000 mesos"})
check("an hour after: a swap again", got["created"], True)
sid = got["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "given 1", "info": {"manifest": [1, 2], "given": [1]}})
cs.MONEY.execute("UPDATE swaps SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-40 minutes'), "
              "receiver_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-35 minutes'), "
              "giver_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-31 minutes') WHERE id = ?", (sid,))
cs.MONEY.commit()
st = cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "shop", "mesos": 1})
last = st["last_swap"]
check("no step from either side for 30 min: the swap failed (expired), the hour started, half given: the giver still "
      "the shop", (st["swap"], last["id"], last["status"], last["result"][:7], st["shop"], st["cooldown_s"] > 3000),
      (None, sid, "failed", "expired", "AMWF", True))
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')")
cs.MONEY.commit()
sid = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "x"})["swap"]["id"]
cs.money_step({"swap_id": sid, "account": "AMWF", "step": "given 2 all", "info": {"manifest": [1, 2], "given": [1, 2]}})
cs.money_step({"swap_id": sid, "account": "Thrifty", "step": "failed: round 2", "status": "failed"})
check("failed after the giver gave everything: the receiver is the shop (it holds the stock)",
      cs.money_state(cs.MONEY)["shop"], "Thrifty")

# The store rules (owner, 2026-10-13): 12 listings or fewer -> no store, both scrape and buy; at the hourly check more
# than 4 rows sold out -> relisted; an account made the shop takes all the stock first
import login  # noqa: E402
import runpy  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402
import store_watch  # noqa: E402
import chat_box  # noqa: E402
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')")
cs.MONEY.commit()
saved = (sr.grab, sr.find_anchor, store_watch.own_store_state, store.count_listable, login.ensure_in_game, runpy.run_path,
         store.close_store, store_watch.still_own_store, store_watch.read_cash, chat_box.keep_minimized, ms.sold_out_rows,
         ms._mark_reprice, ms.STORE_LOOK_S, ms.RELIST_EVERY_S)
sr.grab, sr.find_anchor = (lambda hwnd: None), (lambda f: None)
login.ensure_in_game = lambda hwnd, log=print: True
ms._cfg = lambda: {"account": "Thrifty"}
cs.money_shop({"account": "Thrifty", "why": "test"})
ms._last["beat"], ms._last["state"] = 0, None
store_watch.own_store_state = lambda: None
store.count_listable = lambda hwnd: 12
n_alerts, lines = len(alerts), []
got = ms.shop_loop(None, log=lines.append)
check("12 listings or fewer (counted before any search): no store, the server's shop none, alerted, back to buying",
      (got, cs.money_state(cs.MONEY)["shop"], alert_kinds[-1], len(alerts) == n_alerts + 1), (None, None, "store_too_few", True))
store.count_listable = lambda hwnd: 13
runs = []
runpy.run_path = lambda path, run_name=None: runs.append(store.MIN_LISTINGS) or {"opened": True}
lines = []
ms.open_store(None, log=lines.append)
check("13 listings: the spot looked for, the store opening told the rule (12), the rule off after",
      (runs, store.MIN_LISTINGS, any("13 listings" in x for x in lines)), ([12], None, True))


def _too_few(path, run_name=None):
    raise SystemExit("STOPPED: too few to list: 9 listings (12 or fewer); the store closed again: True")


runpy.run_path = _too_few
try:
    ms.open_store(None, log=lambda *a: None)
    got = "opened"
except ms.TooFew as e:
    got = str(e)[:22]
check("the opening's own plan makes 12 or fewer: TooFew", got, "too few to list: 9 lis")

# the hourly check: a store open with 5 rows sold out is relisted, with 3 it's kept; then a swap ends the loop
cs.money_shop({"account": "Thrifty", "why": "test"})
store_watch.own_store_state = lambda: "opened"
store_watch.still_own_store = lambda hwnd, a, looks=4: True
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 1000
chat_box.keep_minimized = lambda hwnd, log=print, **k: "minimized"
ms.STORE_LOOK_S, ms.RELIST_EVERY_S = 0, 0
sold_seq, relists, marks = [3, 5], [], []
ms.sold_out_rows = lambda hwnd, log=print: sold_seq.pop(0)
ms._mark_reprice = lambda: marks.append(1)


def _relist(path, run_name=None):
    relists.append(1)
    cs.money_swap({"account": "AMWF", "giver": "Thrifty", "reason": "test: the loop ends", "owner": True})   # (the next
    return {"opened": True}                                                                          #  beat sees it)


runpy.run_path = _relist
store.count_listable = lambda hwnd: 99
lines = []
cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "buyer", "mesos": 300000})   # (301,000 together, Thrifty
ms._last["beat"], ms._last["state"] = 0, None                                               #  fewer: it stays the shop)
saved_cool = cs.SWAP_COOLDOWN_S
cs.SWAP_COOLDOWN_S = 10 ** 9   # (no refresh swap possible now: the usual relist check instead)
sw = ms.shop_loop(None, log=lines.append)
cs.SWAP_COOLDOWN_S = saved_cool
check("hourly check, no refresh swap possible: 3 sold out kept, then 5 sold out relisted, then the swap",
      (any("3 rows sold out" in x for x in lines), len(marks), len(relists), sw is not None and sw["giver"]),
      (True, 1, 1, "Thrifty"))
cs.money_step({"swap_id": sw["id"], "account": "Thrifty", "step": "test over", "status": "failed"})
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')")
cs.MONEY.commit()
cs.money_shop({"account": "Thrifty", "why": "test"})
cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "buyer", "mesos": 300000})
lines.clear()
ms._last["beat"], ms._last["state"] = 0, None
sw = ms.shop_loop(None, log=lines.append)
check("hourly check, we still have fewer (owner 2026-10-15): a refresh swap, we take the top 18 again (then relist)",
      (any("refresh swap" in x for x in lines), sw is not None and sw["receiver"], sw is not None and sw["giver"]),
      (True, "Thrifty", "AMWF"))
cs.money_step({"swap_id": sw["id"], "account": "Thrifty", "step": "test over", "status": "failed"})

# made the shop by hand with no store: all the stock taken from the other account first (a swap, us the receiver)
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')")
cs.MONEY.commit()
cs.money_shop({"account": "AMWF", "why": "set by hand"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 500000})
ms._cfg = lambda: {"account": "AMWF"}
store_watch.own_store_state = lambda: None
handled = []
saved_handle = ms.handle
ms.handle = lambda sw, hwnd, log=print: handled.append((sw["receiver"], sw["giver"]))
ms._last["beat"], ms._last["state"] = 0, None
ms.run_turn(None, log=lambda *a: None)
check("made the shop by hand, no store: a swap taking Thrifty's stock first", handled, [("AMWF", "Thrifty")])
ms.handle = saved_handle

# The owner's three rules (2026-10-13): (1) two buyers: an order one can't afford goes to the other; both fail -> the one
# with fewer mesos is the shop; (2) the shop's hourly check with 400k or more -> back to scraping and buying; (3) both
# low -> the one with fewer mesos is the shop, listed even with 12 or fewer for at least an hour.
o9 = cs.post_orders({"orders": [dict(order, id=None, machine="mac", seen_at=None)]})["ids"][0]
cs.claim_orders({"machine": "desk2", "race": True, "max_age_s": 1800})
r1 = cs.order_results({"machine": "desk2", "results": [{"id": o9, "result": "not bought: can't afford", "pass": True}]})
row = lambda: cs.ops().execute("SELECT status, passed_by FROM buy_orders WHERE id = ?", (o9,)).fetchone()
check("(1) server: a pass keeps the order open for the other buyer, the passer listed", (r1["passed"], row()[0]),
      ({str(o9): ["desk2"]}, "claimed"))
got = cs.claim_orders({"machine": "desk1", "race": True, "max_age_s": 1800})["orders"]
check("...the other buyer can take it", [x["id"] for x in got], [o9])
r2 = cs.order_results({"machine": "desk1", "results": [{"id": o9, "result": "not bought: can't afford", "pass": True}]})
check("...its pass too: both listed (both failed)", r2["passed"], {str(o9): ["desk2", "desk1"]})
cs.order_results({"machine": "desk1", "results": [{"id": o9, "result": "not bought: neither buyer can afford it"}]})
check("...then reported done", row()[0], "done")

cs.MONEY.execute("UPDATE swaps SET status = 'failed' WHERE status = 'open'")   # (the run_turn test's swap)
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')")
cs.MONEY.commit()
cs.money_shop({"account": None, "why": "test: no shop"})
ms._cfg = lambda: {"account": "AMWF"}
saved_cfg, saved_report = orders._cfg, orders.report
orders._cfg = lambda: {"machine": "desk2"}
answers, reported = [], []


def _report(batch, results, passing=False, to_account=None):
    reported.append((passing, sorted(results)))
    return answers.pop(0) if passing else {}


orders.report = _report
buyer.LAST_MESOS[0] = 120000
cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "buyer", "mesos": 120000})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 500000})
ms._last["beat"], ms._last["state"] = 0, None
ms.state(max_age_s=0)
answers.append({"77": ["desk2"]})
room_mover.pass_on(None, [order], log=lambda *a: None)
check("(1) two buyers, AMWF can't afford it: passed to Thrifty, no shop picked",
      (list(reported), cs.money_state(cs.MONEY)["shop"]), ([(True, [77])], None))
answers.append({"77": ["desk1", "desk2"]})
reported.clear()
try:
    room_mover.pass_on(None, [order], log=lambda *a: None)
    got = "no ShopTime"
except ms.ShopTime:
    got = "ShopTime"
st = cs.money_state(cs.MONEY)
check("(1) Thrifty passed it already (both failed): reported done; 620,000 together (600k+, owner 2026-10-15): no shop made",
      (list(reported), got, st["shop"]), ([(True, [77]), (False, [77])], "no ShopTime", None))
cs.money_shop({"account": None, "why": "test: no shop"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 50000})
ms._last["state"] = None
answers.append({"77": ["desk1", "desk2"]})
room_mover.pass_on(None, [order], log=lambda *a: None)
check("(1) ...Thrifty with fewer (50,000): no shop made (designate_lower turned off, owner 2026-10-15 rule cleanup)",
      cs.money_state(cs.MONEY)["shop"], None)
orders._cfg, orders.report = saved_cfg, saved_report

# (3) under 50,000 together, no shop: two shops at once, the one with more mesos takes the top 18 (owner, 2026-10-15)
cs.money_shop({"account": None, "why": "test: no shop"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 15000})
ms._last["beat"], ms._last["state"] = 0, None
sw = ms.between_rooms(20000, log=lambda *a: None)
check("(3) 35,000 together, no shop: the both_shops swap, AMWF (more mesos) takes the top 18, Thrifty opens with the next",
      (sw and sw["receiver"], sw and sw["giver"], sw and sw["both_shops"]), ("AMWF", "Thrifty", True))
cs.money_step({"swap_id": sw["id"], "account": "AMWF", "step": "test over", "status": "failed"})
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-2 hours')")
cs.MONEY.commit()
# (a shop made because both were low (room_mover.pass_on -> designate_lower): any number of listings its first hour)
cs.money_shop({"account": "AMWF", "why": f"test: both low {ms.BOTH_LOW}"})
st = cs.money_state(cs.MONEY)
check("(3) both low: the any-listings first hour is TURNED OFF (owner, 2026-10-15 rule cleanup)",
      ms._both_low_first_hour(st), False)
store_watch.own_store_state = lambda: None
store.count_listable = lambda hwnd: 5
runs = []


def _open_few(path, run_name=None):
    runs.append(store.MIN_LISTINGS)
    cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test: the loop ends"})
    return {"opened": True}


runpy.run_path = _open_few
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 1000
ms._last["beat"], ms._last["state"] = 0, None
got = ms.shop_loop(None, log=lambda *a: None)
check("(3) ...5 listings: no store (the 12-listing rule, as for any shop), shop none",
      (got, runs, cs.money_state(cs.MONEY)["shop"]), (None, [], None))

# (2) the shop's hour mark (owner, 2026-10-15): the partner has fewer mesos -> it's the shop next (we give); we have
# fewer -> another hour (then the relist check); 600,000 or more together -> no shop
uncool = lambda: (cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')"),
                  cs.MONEY.commit())
uncool()
cs.money_shop({"account": "AMWF", "why": "test"})
store_watch.own_store_state = lambda: "opened"
ms.STORE_LOOK_S, ms.RELIST_EVERY_S = 0, 0
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 250000
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 15000})
ms.sold_out_rows = lambda hwnd, log=print: (_ for _ in ()).throw(AssertionError("no relist check"))
ms._last["beat"], ms._last["state"] = 0, None
got = ms.shop_loop(None, log=lambda *a: None)
check("(2) hour mark, 265,000 together, Thrifty fewer (15,000 vs 250,000): a swap, Thrifty the shop next, we give",
      (got and got["receiver"], got and got["giver"], got and got["reason"][:12]), ("Thrifty", "AMWF", "hourly check"))
cs.money_step({"swap_id": got["id"], "account": "AMWF", "step": "test over", "status": "failed"})
uncool()
cs.money_shop({"account": "AMWF", "why": "test"})
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 300000})


def _kept(hwnd, log=print):   # (the hourly check went on to the relist check: the store kept; the loop ends on a swap)
    cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test: the loop ends"})
    return 0


ms.sold_out_rows = _kept
ms._last["beat"], ms._last["state"] = 0, None
got = ms.shop_loop(None, log=lambda *a: None)
check("(2) ...we have fewer (250,000 vs 300,000): kept another hour with a refresh swap (we take the top 18 again)",
      (got is not None and got["receiver"], got is not None and got["giver"], got is not None and got["reason"][:12],
       cs.money_state(cs.MONEY)["shop"]), ("AMWF", "Thrifty", "hourly check", "AMWF"))
cs.money_step({"swap_id": got["id"], "account": "AMWF", "step": "test over", "status": "failed"})
uncool()
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 510000
ms.sold_out_rows = lambda hwnd, log=print: (_ for _ in ()).throw(AssertionError("no relist check"))
ms._last["beat"], ms._last["state"] = 0, None
got = ms.shop_loop(None, log=lambda *a: None)
check("(2) ...810,000 together (800,000 or more): no shop, back to buying, alerted",
      (got, cs.money_state(cs.MONEY)["shop"], alert_kinds[-1]), (None, None, "shop_policy"))
# A deal the buyer can't pay for -> a buy order for the shop only (owner, 2026-10-14): the shop closes its store and buys
# it if its mesos cover it.
cs.MONEY.execute("UPDATE swaps SET status = 'failed' WHERE status = 'open'")
cs.MONEY.commit()
oid = cs.post_orders({"orders": [dict(order, id=None, machine="desk1", seen_at=None, slot=3, price=200000,
                                      for_account="AMWF")]})["ids"][0]
got = cs.claim_orders({"machine": "desk1", "race": True, "max_age_s": 1800, "account": "Thrifty"})["orders"]
check("for-shop order: the other account's claim doesn't take it", [x["id"] for x in got if x["id"] == oid], [])
got = cs.claim_orders({"machine": "mac", "max_age_s": 1800})["orders"]
check("...nor a claim naming no account (an older PC)", [x["id"] for x in got if x["id"] == oid], [])
import sync_client as _sc  # noqa: E402
listed = _sc.get(_sc.load_config(), "/api/orders/pending?for=AMWF&max_age_s=1800")["orders"]
n_thrifty = _sc.get(_sc.load_config(), "/api/orders/pending?max_age_s=1800&account=Thrifty")["open"]
n_amwf = _sc.get(_sc.load_config(), "/api/orders/pending?max_age_s=1800&account=AMWF")["open"]
check("...listed for AMWF; counted for AMWF, not for Thrifty", ([x["id"] for x in listed], n_amwf - n_thrifty), ([oid], 1))

cs.money_shop({"account": "AMWF", "why": "test"})
ms._cfg = lambda: {"account": "AMWF"}
store_watch.own_store_state = lambda: "opened"
store_watch.still_own_store = lambda hwnd, a, looks=4: True
ms.STORE_LOOK_S, ms.RELIST_EVERY_S, ms.ORDER_LOOK_S = 10 ** 6, 10 ** 6, 0
ms._opened_at = lambda: None
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 150000
reported.clear()
saved_report2 = orders.report


def _report_ends(batch, results, passing=False, to_account=None):
    reported.append(results)
    cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test: the loop ends"})
    return {}


orders.report = _report_ends
orders.claim = real_claim   # (the shop claims through the server, before its store closes)
cs.MONEY.execute("UPDATE swaps SET status = 'failed' WHERE status = 'open'")
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')"); cs.MONEY.commit()
cs.ops().execute("UPDATE buy_orders SET status = 'done' WHERE id != ?", (oid,)); cs.ops().commit()   # (only this order)
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 300000})   # (Thrifty running)
saved_close, saved_open2 = store.close_store, ms.open_store
closed = []
store.close_store = lambda hwnd: closed.append(1) or True
ms._last["beat"], ms._last["state"] = 0, None
lines = []
sw = ms.shop_loop(None, log=lines.append)
check("for-shop order costing 200,000, the shop has 150,000 (owner 2026-10-15): handed back, the store NOT closed, "
      "AMWF still the shop",
      (list(reported[0].values())[0][:30] if reported else None, list(closed), sw is not None, cs.money_state(cs.MONEY)["shop"]),
      ("not bought: AMWF can't afford ", [], True, "AMWF"))
cs.money_step({"swap_id": sw["id"], "account": "AMWF", "step": "test over", "status": "failed"})
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')"); cs.MONEY.commit()
orders.report = saved_report2
oid2 = cs.post_orders({"orders": [dict(order, id=None, machine="desk1", seen_at=None, slot=4, price=200000,
                                       for_account="AMWF")]})["ids"][0]
cs.ops().execute("UPDATE buy_orders SET status = 'done' WHERE id != ?", (oid2,)); cs.ops().commit()
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "buyer", "mesos": 300000})
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 300000
state_now = ["opened"]
store.close_store = lambda hwnd: closed.append(1) or state_now.__setitem__(0, None) or True
store_watch.own_store_state = lambda: state_now[0]
sr.bring_to_front = lambda hwnd: None
served_batches, reopened2 = [], []
import room_mover as _rm  # noqa: E402
saved_serve2 = _rm.serve_orders
_rm.serve_orders = lambda hwnd, log=print, first=None: served_batches.append([o["id"] for o in first or []]) or True


def _reopen(hwnd, log=print, min_listings=None, listable=None):
    reopened2.append(1)
    state_now[0] = "opened"
    cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "test: the loop ends"})


ms.open_store = _reopen
saved_count2 = store.count_listable
store.count_listable = lambda hwnd: 18
ms._last["beat"], ms._last["state"] = 0, None
got = ms.shop_loop(None, log=lambda *a: None)
store.count_listable = saved_count2
st = cs.money_state(cs.MONEY)
check("...the shop has 300,000: claimed first, store closed, the order bought, the store open again, AMWF still the shop",
      (list(served_batches), len(closed) - 0, list(reopened2), got is not None, st["shop"]), ([[oid2]], 1, [1], True, "AMWF"))
cs.money_step({"swap_id": got["id"], "account": "AMWF", "step": "test over", "status": "failed"})
cs.MONEY.execute("UPDATE swaps SET done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-61 minutes')"); cs.MONEY.commit()
store.close_store, ms.open_store, _rm.serve_orders = saved_close, saved_open2, saved_serve2
store_watch.own_store_state = lambda: "opened"

saved_opened = ms._opened_at
ms._opened_at = lambda: time.time() - 2 * 3600
ms.STORE_LOOK_S, ms.RELIST_EVERY_S = 0, 3600
store_watch.read_cash = lambda hwnd, a, last_ok, log=print: 550000
cs.money_shop({"account": "AMWF", "why": "test"})
ms._last["beat"], ms._last["state"] = 0, None
got = ms.shop_loop(None, log=lambda *a: None)
check("a restart with the store open 2 h: the hour mark at once (850,000 together: no shop, back to buying)",
      (got, cs.money_state(cs.MONEY)["shop"]), (None, None))
ms._opened_at = saved_opened
W = lambda am, tm, stock=10_000_000: {"accounts": {"AMWF": {"mesos": am, "mesos_known": True},
                                                   "Thrifty": {"mesos": tm, "mesos_known": True}},
                                      "mesos": am + tm, "stock_value": stock, "net_worth": am + tm + stock}
ms._cfg = lambda: {"account": "AMWF"}
check("worth: an account's mesos unknown -> not decided on", ms.worth({"worth": dict(W(1, 2), accounts={
    "AMWF": {"mesos": 0, "mesos_known": False}, "Thrifty": {"mesos": 2, "mesos_known": True}})}), None)
# The shop policy (owner, 2026-10-15): shops by total mesos; the hour mark; the scraper's side
posted = []
saved_post = ms._post
ms._post = lambda path, body, retry=True: posted.append((path, body)) or {"swap": {"id": 99, "receiver": body.get(
    "account"), "giver": body.get("giver"), "both_shops": body.get("both_shops")}}
S = lambda am, tm, shops=(), listings=None, age=5, scraping=("mac",): {
    "shops": list(shops), "accounts": {"Thrifty": {"age_s": age}}, "worth": dict(W(am, tm), listings=listings),
    "cooldown_s": 0, "scraping": list(scraping)}
check("target (owner 2026-10-16): 800k+ none; 400k-800k one; under 400k two (36+ listings); few listings: two only under 100k",
      [ms.target_shops(S(a, t, listings=n))[0] for a, t, n in ((500_000, 300_000, 99), (799_999, 0, 99), (200_000, 200_000, 99),
                                                               (200_000, 199_999, 99), (200_000, 199_999, 35),
                                                               (60_000, 39_999, 10), (100_000, 99_999, None))],
      [0, 1, 1, 2, 1, 2, 1])
check("target, the Mac not scraping (or not known, owner 2026-10-16): two shops under 200k, else one",
      [ms.target_shops(S(100_000, 99_999, listings=99, scraping=sc))[0] for sc in (("desk1",), ())]
      + [ms.target_shops(S(10_000, 9_999, listings=0, scraping=()))[0], ms.target_shops(dict(S(1, 1), scraping=None))[0]]
      + [ms.target_shops(S(100_000, 100_000, listings=99, scraping=()))[0],
         ms.target_shops(S(200_000, 150_000, listings=99, scraping=()))[0]],
      [2, 2, 2, 2, 1, 1])
check("target: an account's mesos unknown -> not decided", ms.target_shops({"worth": dict(W(1, 2), accounts={
    "AMWF": {"mesos": 0, "mesos_known": False}, "Thrifty": {"mesos": 2, "mesos_known": True}})})[0], None)
check("hour mark, lone shop AMWF: Thrifty fewer -> swap; AMWF fewer -> refresh; 800k+ -> close; Thrifty not running -> stay",
      [ms._hour_decision(x)[0] for x in (S(300_000, 100_000, ["AMWF"]), S(100_000, 300_000, ["AMWF"]),
                                          S(600_000, 200_000, ["AMWF"]), S(300_000, 100_000, ["AMWF"], age=900))],
      ["swap", "refresh", "close", None])
check("hour mark, two shops: still under 400k -> stay; one wanted: the one with more mesos closes, the other stays",
      [ms._hour_decision(x)[0] for x in (S(100_000, 50_000, ["AMWF", "Thrifty"], 40), S(300_000, 100_000, ["AMWF", "Thrifty"]),
                                          S(100_000, 300_000, ["AMWF", "Thrifty"]))], [None, "close", None])
posted.clear()
check("scraper, no shop, 400k together: swap, AMWF (fewer) the receiver, not both_shops",
      (ms._policy_buyer(S(100_000, 300_000), lambda *a: None)["id"], posted[-1][1]["account"], posted[-1][1]["giver"],
       posted[-1][1]["both_shops"]), (99, "AMWF", "Thrifty", False))
posted.clear()
check("scraper, no shop, under 400k with 40 listings: the both_shops swap, Thrifty (more) takes the top 18",
      (ms._policy_buyer(S(50_000, 100_000, listings=40), lambda *a: None)["id"], posted[-1][1]["account"],
       posted[-1][1]["giver"], posted[-1][1]["both_shops"]), (99, "Thrifty", "AMWF", True))
posted.clear()
ms._last.pop("too_few_at", None)   # (an earlier test's too-few store)
try:
    ms._policy_buyer(S(50_000, 100_000, ["Thrifty"], listings=40), lambda *a: None)
    got = "no ShopTime"
except ms.ShopTime:
    got = "ShopTime"
check("scraper, Thrifty the shop, two wanted: AMWF added as a shop (no swap), to its store",
      (got, posted[-1][0], posted[-1][1].get("op")), ("ShopTime", "/api/money/shop", "add"))
posted.clear()
ms._last["too_few_at"] = time.time() - 600   # (our store given up for too few listings 10 min ago)
check("...but not within the hour after our store was given up for too few listings (no add/remove loop)",
      (ms._policy_buyer(S(50_000, 100_000, ["Thrifty"], listings=40), lambda *a: None), posted), (None, []))
ms._last["too_few_at"] = time.time() - ms.TOO_FEW_WAIT_S - 1
try:
    ms._policy_buyer(S(50_000, 100_000, ["Thrifty"], listings=40), lambda *a: None)
    got = "no ShopTime"
except ms.ShopTime:
    got = "ShopTime"
check("...and again after it", got, "ShopTime")
ms._last.pop("too_few_at", None)
posted.clear()
check("scraper: 800k+ together, or one shop wanted and one open, or a swap open: nothing",
      (ms._policy_buyer(S(500_000, 300_000), lambda *a: None), ms._policy_buyer(S(100_000, 300_000, ["Thrifty"]),
       lambda *a: None), ms._policy_buyer(dict(S(100_000, 300_000), swap={"id": 5}), lambda *a: None), posted),
      (None, None, None, []))
ms._post = saved_post
ms.SHOP_HOLD_S = 0
# The partner's store (its heartbeat note); the one with more mesos serves the buy orders (owner, 2026-10-14)
check("the partner's store from its heartbeat note; not a shop: none",
      (ms.partner_store({"shops": ["Thrifty", "AMWF"], "accounts": {"Thrifty": {"note": "store open: channel 10 room 7"}}}),
       ms.partner_store({"shops": ["AMWF"], "accounts": {"Thrifty": {"note": "store open: channel 10 room 7"}}})),
      ((10, 7), None))
import room_mover as rm2  # noqa: E402
import sync_client as sc2  # noqa: E402
saved_get, saved_serve, saved_close = sc2.get, rm2.serve_orders, store.close_store
served, reopened = [], []
sc2.get = lambda cfg, path, timeout=10: {"open": 2}
rm2.serve_orders = lambda hwnd, log=print, first=None: served.append(1) or True
store.close_store = lambda hwnd: True
saved_claim2 = orders.claim   # (the shop claims before closing its store: one affordable order each time)
orders.claim = lambda: [{"id": 501, "item_name": "Test Scroll", "price": 10_000, "bundle_size": 1, "units": 1,
                         "channel": 1, "room": 1}]
saved_front, saved_state = sr.bring_to_front, store_watch.own_store_state
sr.bring_to_front = lambda hwnd: None
store_watch.own_store_state = lambda: None
saved_open, saved_count = ms.open_store, store.count_listable
ms.open_store = lambda hwnd, log=print, min_listings=None, listable=None: reopened.append(1)
store.count_listable = lambda hwnd: 18
two = {"shops": ["Thrifty", "AMWF"], "accounts": {"Thrifty": {"mesos": 100_000}}}
saved_beat, beats = ms.beat, []
ms.beat = lambda role, mesos=None, note=None, force=False, retry=True: beats.append(note) or {}
ms._orders_looked2[0] = 0
check("both shops, orders waiting, we have more mesos: our store closed, the orders bought, the store open again",
      (ms._serve_as_shop(None, two, 200_000, lambda *a: None), len(served), len(reopened)), (True, 1, 1))
check("...the heartbeat note during the trip: the store closed (not its old channel and room; owner 2026-10-14)",
      (beats[:1], ms.partner_store({"shops": ["Thrifty", "AMWF"], "accounts": {"Thrifty": {"note": beats[0]}}})),
      (["store closed: buying a buy order"], None))
ms._orders_looked2[0] = 0
two["accounts"]["Thrifty"]["age_s"] = 5
store_watch.own_store_state = lambda: "opened"   # (2026-10-14 22:19: close_store said yes, the store was still open)
served.clear()
check("...the close said done but our store is still open (the game covered): no trip, the orders left to wait",
      (ms._serve_as_shop(None, two, 200_000, lambda *a: None), len(served)), (False, 0))
store_watch.own_store_state = lambda: None
ms._orders_looked2[0] = 0
check("...we have fewer (50,000 vs 100,000; owner 2026-10-15: fewer mesos first): we serve them",
      ms._serve_as_shop(None, two, 50_000, lambda *a: None), True)
raced = []
rm2.serve_orders = lambda hwnd, log=print, first=None: raced.append(ms.RACE[0]) or True
ms._backup["since"] = None
ms._orders_looked2[0] = 0
first = ms._serve_as_shop(None, two, 200_000, lambda *a: None)
ms._backup["since"] = time.time() - 16
ms._orders_looked2[0] = 0
check("...the partner has fewer but hasn't moved for 15 s (owner 2026-10-14): we go for the orders too, racing it",
      (first, ms._serve_as_shop(None, two, 200_000, lambda *a: None), raced, ms.RACE[0]), (False, True, [True], False))
moving = {"shops": ["Thrifty", "AMWF"], "accounts": {"Thrifty": {"mesos": 10_000, "age_s": 5,
                                                                  "note": "store closed: buying a buy order"}}}
ms._backup["since"] = time.time() - 60
ms._orders_looked2[0] = 0
check("...the partner has fewer and has moved (its note: store closed, buying): we don't",
      ms._serve_as_shop(None, moving, 50_000, lambda *a: None), False)
rm2.serve_orders = lambda hwnd, log=print, first=None: served.append(1) or True
ms._orders_looked2[0] = 0
check("...the partner has more but isn't running (no heartbeat for 10 min): we serve",
      ms._serve_as_shop(None, {"shops": ["Thrifty", "AMWF"], "accounts": {"Thrifty": {"mesos": 900_000, "age_s": 600}}},
                        50_000, lambda *a: None), True)
ms._orders_looked2[0] = 0
check("...the partner's mesos not read yet (the meso tracker, owner 2026-10-14): not decided on a guess, we don't serve",
      ms._serve_as_shop(None, {"shops": ["Thrifty", "AMWF"], "accounts": {"Thrifty": {"mesos": None, "age_s": 5}}}, 200_000,
                        lambda *a: None), False)
store.count_listable = lambda hwnd: 17
ms._orders_looked2[0] = 0
saved_give = ms.give_up_shop
gave = []
ms.give_up_shop = lambda hwnd, why, log=print, kind="", alert="", mesos=None: gave.append(why)
try:   # (we have fewer: ours first, owner 2026-10-15)
    ms._serve_as_shop(None, two, 50_000, lambda *a: None)
    got = "opened again"
except ms.TooFew:
    got = "TooFew"
check("...17 listings left after them (under 18): no store, back to buying", (got, len(gave)), ("TooFew", 1))
sc2.get, rm2.serve_orders, store.close_store = saved_get, saved_serve, saved_close
sr.bring_to_front, store_watch.own_store_state = saved_front, saved_state
orders.claim = saved_claim2
ms.open_store, store.count_listable, ms.give_up_shop = saved_open, saved_count, saved_give
ms.beat = saved_beat
(sr.grab, sr.find_anchor, store_watch.own_store_state, store.count_listable, login.ensure_in_game, runpy.run_path,
 store.close_store, store_watch.still_own_store, store_watch.read_cash, chat_box.keep_minimized, ms.sold_out_rows,
 ms._mark_reprice, ms.STORE_LOOK_S, ms.RELIST_EVERY_S) = saved

# The meeting spot is on the ground floor (swap 20, 2026-10-14: AMWF stood on the Entrance's upper floor at the same
# minimap x, counted itself there, and its double-click on Thrifty missed): from the upper floor down first; still up
# there at the end: not at the spot
import channel  # noqa: E402
import room_mover as rmv  # noqa: E402
saved_meet = (ms.meet, login.ensure_in_game, rmv.back_to_entrance, rmv.set_location, rmv.set_minimap, rmv.find_dot,
              rmv.change_floor, rmv.walk_to_dot, rmv.my_dot, ms._ledge, sr.grab, ms._shot, channel.STATE.get("channel"))
login.ensure_in_game = lambda hwnd, log=print: True
rmv.back_to_entrance = lambda hwnd, log=print: True
rmv.set_location = lambda where: None
rmv.set_minimap = lambda hwnd, mode: True
rmv.walk_to_dot = lambda hwnd, x, log=print: None
ms._ledge = lambda hwnd, looks=5: "ledge"
sr.grab = lambda hwnd: None
ms._shot = lambda hwnd, what: "(shot)"
channel.STATE["channel"] = ms.MEET_CHANNEL
ms._cfg = lambda: {"account": "AMWF"}
floors = []
rmv.find_dot = lambda hwnd, tries=12: (120.5, rmv.UPPER_Y)
rmv.change_floor = lambda hwnd, to_floor, log=print: floors.append(to_floor) or True
rmv.my_dot = lambda f: (120.5, rmv.GROUND_Y)
got = ms.meet(None, log=lambda *a: None)
check("meet from the Entrance's upper floor: down to the ground floor first, then at the spot",
      (list(floors), got), ([rmv.GROUND_Y], True))
rmv.my_dot = lambda f: (120.5, rmv.UPPER_Y)
check("meet: still on the upper floor at the spot's x: not at the spot", ms.meet(None, log=lambda *a: None), False)
(ms.meet, login.ensure_in_game, rmv.back_to_entrance, rmv.set_location, rmv.set_minimap, rmv.find_dot,
 rmv.change_floor, rmv.walk_to_dot, rmv.my_dot, ms._ledge, sr.grab, ms._shot, channel.STATE["channel"]) = saved_meet
srv.shutdown()

# Closing our store hands the store window's mesos to the buyer (2026-10-15 04:39: Thrifty closed with 644,339 but the
# buyer kept its 158,736 from before it was the shop; the next policy check made a swap on a total of 245,001)
import buyer  # noqa: E402
saved_gu = (sr.grab, sr.find_anchor, ms._post, ms._alert, buyer.LAST_MESOS[0], buyer._MESOS_OK[0])
sr.grab = lambda hwnd: None
sr.find_anchor = lambda img: None   # (no store window up: nothing to close)
ms._post = lambda path, body: {}
ms._alert = lambda *a, **k: None
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 158_736, True
ms.give_up_shop(None, "hourly check: test", log=lambda *a: None, kind="shop_policy", mesos=644_339)
check("store closed with the store's reading: the buyer's mesos are it, confirmed",
      (buyer.LAST_MESOS[0], buyer.mesos_confirmed()), (644_339, True))
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 158_736, True
ms.give_up_shop(None, "too few: test", log=lambda *a: None)
check("store closed without a reading: the buyer's mesos not known (not the old 158,736)",
      (buyer.LAST_MESOS[0], buyer.mesos_confirmed()), (None, False))
(sr.grab, sr.find_anchor, ms._post, ms._alert, buyer.LAST_MESOS[0], buyer._MESOS_OK[0]) = saved_gu

bad = 0
# no swap plan in time (the partner never posted its stock): the swap failed then, before any store is closed
saved_wp, saved_fail = ms.wait_partner, ms.fail
def _late(*a, **k):
    raise ms.Late("no plan")
failed = []
def _fail(sw, why, log=print):
    failed.append(why)
    raise ms.SwapFailed(why)
ms.wait_partner, ms.fail = _late, _fail
try:
    ms.wait_plan({"id": 7, "giver": "AMWF", "receiver": ms.account() or "Thrifty"}, lambda *a: None, 900)
    got = "returned"
except ms.SwapFailed:
    got = "SwapFailed"
ms.wait_partner, ms.fail = saved_wp, saved_fail
check("no swap plan in 15 min: the swap failed (the partner posted no stock), not the old way",
      (got, bool(failed) and "posted no stock in 15 min" in failed[0]), ("SwapFailed", True))

for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

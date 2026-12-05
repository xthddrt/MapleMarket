"""Shop sell only mode (owner, 2026-12-02: "leave it in shop for 30 minutes to sell some items and then after that turn
off the account. so still log and track everything but no more executing buy orders and server should consider this not
an active buyer", "add this as a mode ... call it shop sell only mode"): config "shop_sell_only" and
"shop_sell_only_until" read (traders.py), the beat saying it can't take orders, no order pending or claimed for it
(orders.py), and the server leaving it out of the live accounts while it keeps its beat (central_server.py, a temp
database). Offline: no game, no network.

    python tests/test_shop_sell_only.py      ends with FAILURES: n
"""
import os
import py_compile
import sys
import tempfile
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_sellonly_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import money_swap  # noqa: E402
import orders  # noqa: E402
import sync_client  # noqa: E402
import traders  # noqa: E402

checks = []
CFG = {"money_account": True, "trade_account": "Counterfeits", "machine": "linux-home-2-D", "top_buyer": True,
       "hold_kinds": ["NX"]}
traders._cfg = orders._cfg = lambda: CFG

# the settings
checks.append(("no shop_sell_only: off, no end", (traders.sell_only(), traders.sell_only_until(), traders.sell_only_over()),
               (False, None, False)))
CFG["shop_sell_only"] = True
checks.append(("shop_sell_only true: on, no end, never over", (traders.sell_only(), traders.sell_only_until(),
                                                               traders.sell_only_over(), traders.sell_only_note()),
               (True, None, False, "shop sell only mode")))
local = datetime(2026, 12, 2, 11, 15)
CFG["shop_sell_only_until"] = "2026-12-02T11:15"
checks.append(("...until a local time with no zone: that time here", traders.sell_only_until(), local.timestamp()))
CFG["shop_sell_only_until"] = "2026-12-02T17:15:00Z"
checks.append(("...until a UTC time ('Z')", traders.sell_only_until(), 1796231700.0))
CFG["shop_sell_only_until"] = 1796231700
checks.append(("...until epoch seconds", traders.sell_only_until(), 1796231700.0))
checks.append(("...over from that second, not before", (traders.sell_only_over(1796231699.9), traders.sell_only_over(1796231700)),
               (False, True)))
checks.append(("...its note names the end", traders.sell_only_note(),
               "shop sell only mode until " + time.strftime("%Y-%m-%d %H:%M", time.localtime(1796231700))))
CFG["shop_sell_only"] = False
checks.append(("...the mode off: never over, even past its end", traders.sell_only_over(1796231700 + 3600), False))
CFG["shop_sell_only"] = True
for bad in ("soon", True, ""):
    CFG["shop_sell_only_until"] = bad
    checks.append((f"...until {bad!r}: not a time, no end", (traders.sell_only_until(), traders.sell_only_over()), (None, False)))
CFG["shop_sell_only_until"] = "soon"
checks.append(("...and its note says so", "isn't a time" in traders.sell_only_note(), True))

# the beat: can't take orders, the mode in its note; the rest as always
sent = []
sync_client.load_config = lambda: {"server": "http://x", "token": "t"}


def post(cfg, path, body, timeout=None, **kw):
    sent.append((path, dict(body)))
    return {"live": ["Brahma"], "you": None}


sync_client.post = post
traders.STATUS.update(store_open=True, in_game=True, available=True, held=7)
CFG["shop_sell_only_until"] = 1796231700
traders.beat(lambda *a: None)
b = sent[-1][1]
checks.append(("beat in the mode: available false, its note, the store and items still told",
               (sent[-1][0], b["available"], b["note"].startswith("shop sell only mode until"), b["store_open"], b["held"],
                b["account"]), ("/api/traders/beat", False, True, True, 7, "Counterfeits")))
checks.append(("...the runner's own STATUS left as it was", traders.STATUS["available"], True))
CFG["shop_sell_only"] = False
traders.beat(lambda *a: None)
checks.append(("beat with the mode off: available as the runner says, no note", (sent[-1][1]["available"], sent[-1][1]["note"]),
               (True, None)))

# no order for it: pending false, claim takes nothing (no claim sent)
money_swap.serves_orders = lambda: True
orders._state["open"] = 3
checks.append(("mode off, 3 orders waiting: pending", orders.pending(), True))
CFG["shop_sell_only"] = True
n = len(sent)
checks.append(("mode on: not pending, nothing claimed, no claim sent to the server",
               (orders.pending(), orders.claim(), len(sent) - n), (False, [], 0)))
orders._state["open"] = 0

# the server: its beat kept (the Buyers and traders tabs show it), but not live: the other account alone
import central_server as cs  # noqa: E402
cs.DB = cs.open_db()
cs.ops()
cs.trader_beat({"account": "Brahma", "machine": "linux4", "mesos": 50_000_000, "available": True, "in_game": True,
                "slots": 18, "held": 3})
st = cs.trader_beat({"account": "Counterfeits", "machine": "linux-home-2-D", "mesos": 90_000_000, "available": False,
                     "in_game": True, "slots": 12, "store_open": True, "held": 7, "note": "shop sell only mode", "top": True})
row = next(t for t in st["traders"] if t["account"] == "Counterfeits")
checks.append(("server: the account in sell only mode kept with its note and store, not live; the other alone, buyer "
               "and seller", (row["note"], row["store_open"], st["live"], st["roles"], st["you"], st["buyer"]),
               ("shop sell only mode", 1, ["Brahma"], {"Brahma": "both"}, None, None)))
o = {"item_id": 2040001, "price": 1_000, "units": 1, "bundle_size": 1}
checks.append(("...an order: anyone's (one live), and this runner's poll says none (orders._serves)",
               (cs.route_order(o, cs._live_traders(cs.ops())), orders.pending()), (None, False)))

# the runner compiles, and the login limit's close is the shared one
py_compile.compile(os.path.join(ROOT, "task_runner.py"), doraise=True)
src = open(os.path.join(ROOT, "task_runner.py"), encoding="utf-8").read()
loop = src[src.index('while not os.path.exists(os.path.join(ROOT, "stop_after_pass.txt")):\n            try:'):]
checks.append(("task_runner: the turn-off checked first in the loop, before any order; it ends the runner by "
               "stop_after_pass.txt; the login limit closes the client the same way",
               (loop.index("traders.sell_only_over()") < loop.index("orders.pending()"),
                'open(os.path.join(ROOT, "stop_after_pass.txt"), "w"' in loop,
                "    close_client()\n    until = online.back_at" in src), (True, True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)

"""Two shops at once and the money accounts' net worth (central_server, owner 2026-10-14: "if total mesos of both accounts
together are less than 10% of total net worth then both accounts are shops"; the server keeps who runs a store and
each account's mesos + stock at fair). Offline: a temp server folder, a feed file, no game."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="two_shops_")
os.environ["MARKET_ROOT"] = TMP
import central_server as cs  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


cs.ROOT = TMP
cs.DB = cs.open_db()
# an older money database: a shop row without the shops column, as before this change
cs.MONEY_DB_PATH = os.path.join(TMP, "money.db")
old = __import__("sqlite3").connect(cs.MONEY_DB_PATH)
old.executescript("CREATE TABLE money_shop (id INTEGER PRIMARY KEY, account TEXT, at TEXT NOT NULL, why TEXT);"
                  "INSERT INTO money_shop (account, at, why) VALUES ('AMWF', '2026-10-14T00:00:00Z', 'from before');")
old.commit()
old.close()
cs.MONEY = cs.open_money_db(cs.DB)
cs.SWAP_COOLDOWN_S = 0
st = cs.money_state(cs.MONEY)
check("an older shop row (no shops column): read as that account alone", (st["shop"], st["shops"]), ("AMWF", ["AMWF"]))

st = cs.money_shop({"account": "Thrifty", "op": "add", "why": "test"})
check("add: both are shops; 'shop' (older clients) the first of them", (st["shops"], st["shop"]), (["AMWF", "Thrifty"], "AMWF"))
check("shops_at: when each became a shop", sorted(st["shops_at"]), ["AMWF", "Thrifty"])
st = cs.money_shop({"account": "AMWF", "op": "remove", "why": "test"})
check("remove: Thrifty alone", (st["shops"], st["shop"]), (["Thrifty"], "Thrifty"))
st = cs.money_shop({"account": None, "why": "test"})
check("set none (as before): no shop", (st["shops"], st["shop"]), ([], None))
try:
    cs.money_shop({"op": "add", "why": "test"})
    got = "accepted"
except ValueError:
    got = "refused"
check("add without an account: refused", got, "refused")

# a both_shops swap: when it's done both accounts are shops (the receiver took the top 18)
sw = cs.money_swap({"account": "AMWF", "giver": "Thrifty", "reason": "both low", "both_shops": True})["swap"]
check("a swap carries both_shops", sw["both_shops"], True)
cs.money_step({"swap_id": sw["id"], "account": "Thrifty", "step": "given 1 all"})
st = cs.money_state(cs.MONEY)
check("...still open: nothing changes", st["shops"], [])
cs.money_step({"swap_id": sw["id"], "account": "AMWF", "step": "received all", "status": "done"})
st = cs.money_state(cs.MONEY)
check("...done: both are shops", sorted(st["shops"]), ["AMWF", "Thrifty"])
sw = cs.money_swap({"account": "Thrifty", "giver": "AMWF", "reason": "normal"})["swap"]
cs.money_step({"swap_id": sw["id"], "account": "Thrifty", "step": "received all", "status": "done"})
check("a normal swap done: the receiver alone, as before", cs.money_state(cs.MONEY)["shops"], ["Thrifty"])

# net worth: mesos from the heartbeats, stock = each machine's latest inventory record x the feed's fair
os.makedirs(os.path.join(TMP, "feed_web"), exist_ok=True)
with open(os.path.join(TMP, "feed_web", "items.json"), "w", encoding="utf-8") as fh:
    json.dump({"meta": {}, "items": [{"item_id": 1, "fair": 10_000}, {"item_id": 2, "fair": 500}]}, fh)
cs.money_beat({"account": "Thrifty", "machine": "desk1", "role": "shop", "mesos": 50_000})
cs.money_beat({"account": "AMWF", "machine": "desk2", "role": "buyer", "mesos": None})
for machine, at, items in (("desk1", "2026-10-14T10:00:00-06:00", [{"where": "use", "item_id": 1, "units": 1}]),
                           ("desk1", "2026-10-14T19:00:00-06:00", [{"where": "use", "item_id": 1, "units": 3},
                                                                    {"where": "store", "item_id": 2, "units": 4},
                                                                    {"where": "use", "item_id": None, "units": 9}]),
                           ("desk2", "2026-10-14T19:00:00-06:00", [{"where": "deco", "item_id": 2, "units": 10}])):
    cs.ops().execute("INSERT INTO inventory (machine, taken_at, reason, mesos, items, received_at) VALUES (?, ?, 't', NULL, ?, ?)",
                  (machine, at, json.dumps(items), at))
cs.ops().commit()   # (the stock records live in ops.db, 2026-10-15)
w = cs.money_state(cs.MONEY)["worth"]
check("Thrifty: 50,000 mesos + its latest record (3 x 10,000 + 4 x 500 in its store; an unknown item 0)",
      {k: w["accounts"]["Thrifty"][k] for k in ("mesos", "stock_value", "net_worth")},
      {"mesos": 50000, "stock_value": 32000, "net_worth": 82000})
check("AMWF: no mesos reading (0, flagged) + 10 x 500",
      (w["accounts"]["AMWF"]["mesos_known"], w["accounts"]["AMWF"]["net_worth"]), (False, 5000))
check("both together", (w["mesos"], w["stock_value"], w["net_worth"]), (50000, 37000, 87000))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

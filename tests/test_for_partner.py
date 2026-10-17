"""A deal a money account can't pay for goes to the other money account as a buy order, shop or not (buyer.for_shop,
owner 2026-10-15: on 10-14 12:56-17:32 Thrifty, at 2,341 mesos, skipped 14 deals while AMWF, a buyer too, had mesos;
the order went only to a shop). Offline: the server state and orders.send stubbed."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import money_swap  # noqa: E402
import orders  # noqa: E402
import shop_reader as sr  # noqa: E402
import sync_client  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


sent = []
saved = (money_swap._cfg, orders.send, sync_client.load_config, sr.CURRENT_SIGN, money_swap._last["state"])
money_swap._cfg = lambda: {"account": "Thrifty"}
orders.send = lambda o: sent.append(dict(o))
sync_client.load_config = lambda: {"machine": "desk1"}
sr.CURRENT_SIGN = (500, 400)
it = {"item_id": 2040001, "item_name": "Test Scroll", "price": 199_999, "bundle_size": 1}
row = {"buy_limit": 216_583, "fair": 295_151, "sell_at": 277_999}
rec = {"slot": 1, "price_each": 199_999}


def state(shops, amwf_mesos=300_000, amwf_age=10):
    return {"shops": shops, "accounts": {"AMWF": {"mesos": amwf_mesos, "age_s": amwf_age},
                                         "Thrifty": {"mesos": 2_341, "age_s": 5}}}


def go(st):
    sent.clear()
    money_swap._last["state"] = st
    ok = buyer.for_shop(rec, it, row, 4, "seller", 1)
    return ok, [o.get("for_account") for o in sent]


check("no shop, AMWF a buyer with the mesos: the order goes to AMWF", go(state([])), (True, ["AMWF"]))
check("AMWF the shop: no order to it (OWNER_DECISIONS 28: the runners send orders only to each other)",
      go(state(["AMWF"])), (False, []))
check("AMWF can't pay either (100k known): none", go(state([], amwf_mesos=100_000)), (False, []))
check("AMWF's mesos unknown: sent (it checks its own when it gets there)", go(state([], amwf_mesos=None)), (True, ["AMWF"]))
check("AMWF not running (heartbeat 10 min old): none", go(state([], amwf_age=600)), (False, []))
check("we're a shop ourselves: none", go(state(["Thrifty"])), (False, []))
check("no server state: none", go(None), (False, []))

money_swap._cfg, orders.send, sync_client.load_config, sr.CURRENT_SIGN, money_swap._last["state"] = saved
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

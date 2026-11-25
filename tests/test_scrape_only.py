"""Scrape-only mode (owner, 2026-10-25: "a just scrape and send buy order mode for an account"): config "scrape_only"
true overrides "money_account", "buy_live" and "account": the PC is never the money account (no order serving, no
store), never buys (buyer.settings live False), is in no swap (money_swap.account None, dual False) and sends its buys
as orders. Without it the old keys behave as before. Offline: a temp config, no game. Prints each case and ends with
"FAILURES: n"."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buyer        # noqa: E402
import money_swap   # noqa: E402
import orders       # noqa: E402
import shop_reader as sr  # noqa: E402

TMP = tempfile.mkdtemp(prefix="scrape_only_")
orders.ROOT = buyer.ROOT = sr.ROOT = TMP   # (each module reads config.local.json from its ROOT)
checks = []


def roles(cfg):
    json.dump(cfg, open(os.path.join(TMP, "config.local.json"), "w"))
    return {"money": orders.is_money(), "sends": orders.sends_orders(), "live": buyer.settings()[0],
            "account": money_swap.account(), "dual": money_swap.dual(), "scrape_only": orders.scrape_only()}


def check(name, cfg, want):
    got = roles(cfg)
    checks.append((name, {k: got[k] for k in want}, want))


money = {"money_account": True, "buy_live": True, "send_buy_orders": True, "account": "Thrifty"}
check("the money account outside a buy-order runner: never live (owner, 2026-11-24)", money,
      {"money": True, "sends": False, "live": False, "account": "Thrifty", "dual": True, "scrape_only": False})
buyer.ORDERS_RUNNER = True
check("the money account in a buy-order runner (--orders-only)", money,
      {"money": True, "sends": False, "live": True, "account": "Thrifty", "dual": True, "scrape_only": False})
check("scrape_only in a buy-order runner: still never live", dict(money, scrape_only=True), {"live": False})
buyer.ORDERS_RUNNER = False
check("scrape_only on the money account's config", dict(money, scrape_only=True),
      {"money": False, "sends": True, "live": False, "account": None, "dual": False, "scrape_only": True})
check("scrape_only alone", {"scrape_only": True},
      {"money": False, "sends": True, "live": False, "account": None, "dual": False})
check("the old sending PC as before", {"send_buy_orders": True},
      {"money": False, "sends": True, "live": False, "account": None, "dual": False})
check("a scraper with no order keys sends orders (the default, owner 2026-11-25)", {},
      {"money": False, "sends": True, "live": False})
check("... unless send_buy_orders is false", {"send_buy_orders": False}, {"sends": False})
check("scrape_only false changes nothing (outside a buy-order runner: not live)", dict(money, scrape_only=False),
      {"money": True, "sends": False, "live": False, "account": "Thrifty", "dual": True})

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)

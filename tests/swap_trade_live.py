"""Live test of the shop swap's trade (money_swap.py, trade.py) between Thrifty (desk1) and AMWF (desk2), the owner
watching. Both PCs run it at the same time (task_args.txt: --script tests/swap_trade_live.py; then schtasks /Run /TN
MapleMarketCrawler). logs/swap_test.json says this PC's part: {"role": "giver" | "receiver", "limit": n} (the giver
hands over the first n items of its stock; 0: all of it; "ledger": true: the receiver writes its buy log and stock
record as a real swap does). Both PCs need config.local.json "account" (Thrifty / AMWF).

The receiver asks the server for a test swap ("live test"), both go to channel 13's Entrance and their spots, and the
giver hands the items over through the real steps: the CHARACTER INFO name, the request accepted only from the
partner, both names on the trade window checked pixel for pixel, the receiver's PC confirming the window through the
server before anything goes in, TRADE, OK, "Trade successful". At the end the swap is closed as "failed: live test
over" so who holds the stock on the server doesn't change, and nothing is written to the buy log. Stores and orders are
left alone (the giver mustn't have its store open). Its log: logs/crawl_<time>.log (the task's)."""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import shop_reader as sr  # noqa: E402
import money_swap as ms  # noqa: E402

opts = json.load(open(os.path.join(ROOT, "logs", "swap_test.json"), encoding="utf-8"))
part, limit = opts["role"], int(opts.get("limit") or 0)
me = ms.account()
if me is None:
    raise SystemExit("config.local.json has no \"account\" (Thrifty / AMWF): not set up for the two-account swap")
other = ms.partner()
print(f"=== swap trade live test: {me} is the {part}, {other} the other" + (f"; {limit} items" if limit else "; all items"),
      flush=True)
hwnd = sr.find_game_window()

# the test: no buy log, no stock records, the swap closed as a test (the shop on the server unchanged)
real_step = ms.step


def test_step(sw, name, info=None, status=None, result=None):
    if status == "done":
        status, result = "failed", f"live test over (not a real swap): {result or name}"
    return real_step(sw, name, info, status, result)


ms.step = test_step
if not opts.get("ledger"):
    ms._ledger = lambda sw, items: print(f"  (live test: {len(items)} items not written to the buy log)", flush=True)
    ms._record = lambda hwnd, reason, log, tag=None: print("  (live test: stock not recorded)", flush=True)
else:   # ("ledger": true: the receiver writes its buy log and records its stock as a real swap does; the owner,
    # 2026-10-13, for the round trip's leg back to Thrifty, so the stock and its costs end up together)
    print("  (live test with the buy log and the stock record written)", flush=True)
if limit:
    real_read = ms.read_stock
    ms.read_stock = lambda hwnd, log=print: (lambda got: (got[0][:limit], got[1]))(real_read(hwnd, log))

# both heartbeats; the receiver asks for the swap once the giver is there
ms.beat(f"test {part}", None, "swap trade live test", force=True)
end = time.time() + 10 * 60
sw = None
while time.time() < end:
    st = ms.beat(f"test {part}", None, "swap trade live test", force=True)
    sw = ms.my_swap(st)
    if sw:
        break
    if part == "receiver" and ms.partner_running(st) and \
            ((st.get("accounts") or {}).get(other) or {}).get("role") == "test giver":
        sw = ms.request("live test", log=print)
        break
    time.sleep(2)
if sw is None:
    raise SystemExit(f"no test swap within 10 min ({other} not running the test as the giver?)")
if (part == "giver") != (sw["giver"] == me):
    raise SystemExit(f"swap {sw['id']} has {sw['giver']} giving, but this PC is set up as the {part}: stopping")
try:
    if part == "giver":
        got = ms.give(hwnd, sw, print)
        print(f"=== LIVE TEST: gave {len(got)} items to {other}", flush=True)
    else:
        got = ms.receive(hwnd, sw, print)
        print(f"=== LIVE TEST: received {len(got)} items from {other}", flush=True)
except ms.SwapFailed as e:
    print(f"=== LIVE TEST FAILED: {e}", flush=True)

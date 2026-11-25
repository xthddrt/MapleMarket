"""Live, the money account: no scraping, only the buy orders the other PCs send (owner, 2026-10-13: "turn on receive buy
order and buy on. so no scrape but act on buy order"). Waits in the Free Market Entrance; each order is served the usual
way (room_mover.serve_orders: the buy rule first, the rush, the fast buy, the result reported) and the character comes
back to the Entrance of the channel it waited in. In the single-account way (money_swap off for this run): an order it
can't afford is reported "not bought", never a swap. Ends when orders_only_stop.txt appears (deleted when seen), between
two orders.

    task_args.txt: --script tests/orders_only_live.py
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import channel  # noqa: E402
import login  # noqa: E402
import money_swap  # noqa: E402
import orders  # noqa: E402
import room_crawler  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402
import buyer  # noqa: E402
buyer.ORDERS_RUNNER = True   # (a buy-order runner: buyer.settings may be live)

STOP = os.path.join(ROOT, "orders_only_stop.txt")
money_swap.dual = lambda: False   # (this run: the single-account way, whatever config.local.json's "account" says)

hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
if not login.ensure_in_game(hwnd):
    raise SystemExit("not in the game (and couldn't log back in)")
room_crawler.close_character_info(hwnd)
room_crawler.dismiss_popup(hwnd)
room_crawler.leave_shop(hwnd)
if not rm.back_to_entrance(hwnd, print):
    raise SystemExit("couldn't get to the Entrance")
ch = channel.current_channel(hwnd)
if ch is None:
    raise SystemExit("couldn't read the channel")
sr.CHANNEL = ch
if not orders.is_money():
    raise SystemExit("this PC isn't the money account (config.local.json money_account)")
orders.start_polling()
print(f"=== orders only: waiting in channel {ch}'s Entrance (stop: {os.path.basename(STOP)})", flush=True)
served, last_note = 0, time.time()
while True:
    if os.path.exists(STOP):
        os.remove(STOP)
        print(f"=== orders only: stop file seen; {served} trips; stopping", flush=True)
        break
    if orders.pending():
        if not rm.serve_orders(hwnd, print):
            print("=== orders only: couldn't get back to the Entrance after the orders; stopping", flush=True)
            break
        served += 1
        sr.CHANNEL = channel.STATE.get("channel") or sr.CHANNEL
    elif time.time() - last_note > 600:
        print(f"  {time.strftime('%H:%M')} waiting for buy orders ({served} trips so far)", flush=True)
        last_note = time.time()
    time.sleep(0.25)

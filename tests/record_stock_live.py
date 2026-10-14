"""Live: our stock (the inventory's Use, Deco and Cash tabs) read item by item and recorded (logs/inventory.json and the
server, POST /api/inventory), the reason from logs/record_stock_reason.txt (default "checked by hand"). Only the
inventory window is used: nothing is moved, traded or listed (2026-10-14: swap 25 left "5 of the batch's 8 items are
still here: check by hand")."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import money_swap
import shop_reader as sr

why = "checked by hand"
p = os.path.join(sr.ROOT, "logs", "record_stock_reason.txt")
if os.path.exists(p):
    why = open(p, encoding="utf-8").read().strip() or why
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
rec = money_swap._record(hwnd, why, print)
for r in rec["items"]:
    print(f"  {r['where']:5} slot {r['slot']:>2}: {r['name']} x{r['units']}", flush=True)
print(f"stock recorded: {sum(r['units'] for r in rec['items'])} units of {len(rec['items'])} items", flush=True)

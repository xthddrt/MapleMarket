"""Live: our open store's list read top to bottom (store.store_all_rows: only the store's scrollbar is used, nothing is
bought, listed or closed) and the mesos in its window; printed and saved to logs/store_read_<time>.json (owner,
2026-10-14: "pause it and read amwf's store list")."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import store
import store_watch

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
rows, a = store.store_all_rows(hwnd)
if a is None:
    raise SystemExit("no store window open")
cash = store_watch.read_cash(hwnd, a, None)
out = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "mesos": cash,
       "rows": [{k: r.get(k) for k in ("item_name", "price", "quantity", "bundle_size", "sold")} for r in rows]}
p = os.path.join(sr.ROOT, "logs", "store_read_" + time.strftime("%Y%m%d_%H%M%S") + ".json")
json.dump(out, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
for r in out["rows"]:
    print(f"  {'SOLD ' if r['sold'] else '     '}{r['item_name']} x{r['quantity']} at {r['price']:,}", flush=True)
print(f"store mesos: {cash}; saved in {p}", flush=True)

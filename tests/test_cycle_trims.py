"""The buyer's cycle trimmed (owner, 2026-11-29: "no excess inputs for no gain"; "there is a wait before doing anything
else ... shorten it"): an item the game won't trade is left out of the store's plan for the rest of the run, and not
tried again in the same fill; the store branch takes "in the game" from the game server's messages before the screen's
OCR check; the equipment table is fetched during an order's trip. Offline (the item names from market.db).

    python tests/test_cycle_trims.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks = []
import tempfile  # noqa: E402
import nx_trade  # noqa: E402
nx_trade.SHARE = False   # (nothing read from or sent to the server; this PC's label files not touched)
nx_trade.FILE = os.path.join(tempfile.mkdtemp(), "nx_trade.json")
nx_trade.RECORD_FILE = os.path.join(tempfile.mkdtemp(), "nx_record.json")
nx_trade._data.clear()
nx_trade._records.clear()
db = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
iid = db.execute("SELECT item_id FROM game_items WHERE name = 'White Bunny'").fetchone()[0]
inv = {t: [] for t in ("equip", "use", "setup", "etc", "cash", "deco")}
inv["cash"] = [{"slot": 4, "item_id": iid, "name": "White Bunny", "count": 1}]
feed = {iid: {"item_id": iid, "fair": 118_000, "name": "White Bunny"}}
checks.append(("a tradable White Bunny is planned", [e["slot"] for e in store.plan(inv, feed, [])[0]], [4]))
store.UNTRADABLE.add((iid, "cash", 4))
checks.append(("once the game refused it: left out", store.plan(inv, feed, [])[0], []))
inv["cash"].append({"slot": 7, "item_id": iid, "name": "White Bunny", "count": 1})
checks.append(("... another copy in another slot still planned", [e["slot"] for e in store.plan(inv, feed, [])[0]], [7]))
store.UNTRADABLE.clear()
# the game's refusal kept as a label (nx_trade.refused, as the fill does): never planned again, after a restart too
nx_trade.refused(iid, "White Bunny", "test")
got, notes = store.plan(inv, feed, [])
checks.append(("an item labelled untradable (the game refused it): no copy planned, a note says why",
               ([e["slot"] for e in got], any("can't be traded" in n for n in notes)), ([], True)))
nx_trade._data.clear()
nx_trade.FILE = os.path.join(tempfile.mkdtemp(), "nx_trade.json")
here = os.path.dirname(os.path.abspath(__file__))
live = open(os.path.join(here, "store_open_live.py"), encoding="utf-8").read()
checks.append(("the fill marks it and doesn't try it again", "store.UNTRADABLE.add(" in live and
               "if store.UNTRADABLE_SAID in why:" in live, True))
runner = open(os.path.join(here, "..", "task_runner.py"), encoding="utf-8").read()
checks.append(("the store branch: in the game by the server's messages first, the OCR check only when not known",
               "in_game = room_mover.server_location() is not None or login.ensure_in_game(hwnd, print)" in runner
               and "if in_game or login.ensure_in_game(hwnd, print):" in runner, True))
opener = open(os.path.join(here, "store_open_live.py"), encoding="utf-8").read()
checks.append(("a relist by hand (store_reprice.txt) while our store stands: the opener run, which closes and reopens on "
               "the same spot and searches only if that fails",
               'elif own_store and not money_swap.dual() and os.path.exists(os.path.join(ROOT, "store_reprice.txt")):'
               in runner and "reopened = store.reopen_here(hwnd)" in opener
               and "store.open_somewhere(hwnd)" in opener, True))
checks.append(("a relist that fails part way (an error out of the opener) leaves no store, tried again at once: not an "
               "empty store window taken for open (2026-12-05 07:31)",
               "own_store, next_store = False, 0.0   # (until it stands again: a relist that fails part way" in runner
               and runner.index("own_store, next_store = False, 0.0   # (until it stands again")
               < runner.index("own_store = store.open_own(hwnd, print)\n                    print(\"=== our store stands: "
                              "waiting for buy orders in it\" if own_store else\n                          \"=== no store "
                              "now: tried again at once\""), True))
checks.append(("the equipment table fetched in the background as the trip starts",
               "_threading.Thread(target=buyer.equip_table, daemon=True).start()" in runner, True))

# the trip's background pull and the store's NPC check at once: the check waits for the pull, never sees None (the race
# that sent every piece of equipment to the NPC trip, 2026-11-29 07:51)
import threading  # noqa: E402
import time  # noqa: E402
import buyer  # noqa: E402
import sync_client  # noqa: E402
table = {"meta": {"snapshot_ms": time.time() * 1000}, "items": {}}
saved = (sync_client.get_new, sync_client.configured, sync_client.load_config)
# (the buyer pulls through get_new since f912da2: (data, Last-Modified), data None on a 304)
sync_client.get_new = lambda cfg, path, since, timeout=0: (time.sleep(0.4) or table, None)
sync_client.configured, sync_client.load_config = (lambda: True), (lambda: {})
buyer._equip.update(table=None, pulled=0.0)
threading.Thread(target=buyer.equip_table, daemon=True).start()
time.sleep(0.05)   # (the pull under way)
checks.append(("a check during the background pull waits for it: the table, not None", buyer.equip_table() is table, True))
sync_client.get_new, sync_client.configured, sync_client.load_config = saved

# Time-limited never bought (owner, 2026-11-29: "make the solution very simple"; OWNER_DECISIONS 34): a pet's life in the
# game data (White Bunny, life 30), and any copy the shop's packet gives an expiry date
import trade_items  # noqa: E402
limited = trade_items.time_limited_ids(db)
buy = trade_items.buy_ids(db)
checks.append(("every pet (a life in the game data) is time-limited, none in the buy list",
               (iid in limited, iid in buy, sum(1 for i in buy if i // 10000 == 500)), (True, False, 0)))
checks.append(("... NX equipment, stat scrolls and stars still bought", all(any(v == k for v in buy.values())
                                                                          for k in ("NX", "stat scroll", "stars")), True))
src = open(os.path.join(here, "..", "buyer.py"), encoding="utf-8").read()
checks.append(("a shop copy with an expiry date (the packet) skipped before any rule, NX too",
               'if it.get("expires_at"):   # (a copy the shop' in src, True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

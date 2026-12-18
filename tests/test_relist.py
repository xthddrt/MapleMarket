"""The full relist (owner, 2026-12-11: "lets do a reslist fully which is like consider everything in inventory and
storage. choose what it needs the relist", then "check same spot first before looking for new fresh spot"):
tools/relist.py writes the file a runner takes (store_relist_full.txt, or store_reprice.txt for the quick one);
task_runner closes the store and goes the after-a-buy-trip way (storage, a new plan); store.keep_last_spot marks the
spot just closed and store.try_last_spot tries it first, once, whatever its age or the door rooms. Temp files, no game,
no network. Prints each check and ends with "FAILURES: n". Run: python tests/test_relist.py"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
TMP = tempfile.mkdtemp(prefix="mm_relist_")
import store   # noqa: E402
import relist   # noqa: E402

checks = []
saved = {k: getattr(store, k) for k in ("LAST_SPOT", "STORE_LOCATION", "claim_room")}
store.LAST_SPOT, store.STORE_LOCATION = os.path.join(TMP, "store_last_spot.json"), os.path.join(TMP, "store_location.json")
claimed = []
store.claim_room = lambda ch, room, log=print: claimed.append((ch, room)) or False   # (stops try_last_spot there)
spot = lambda **kw: json.dump(dict({"channel": 30, "room": 2, "sign_y": 490, "dot": [109.0, 40.0], "door": False,
                                    "at": time.time() - 3600}, **kw), open(store.LAST_SPOT, "w"))
read = lambda: json.load(open(store.LAST_SPOT))
said = []
try:
    # ---- keep_last_spot: only the spot our store stood on
    spot()
    json.dump({"channel": 30, "room": 2, "how": "found a spot"}, open(store.STORE_LOCATION, "w"))
    checks.append(("the store stood on the last spot saved: marked, its time made now",
                   (store.keep_last_spot(said.append), read().get("first"), time.time() - read()["at"] < 5), (True, True, True)))
    spot()
    json.dump({"channel": 16, "room": 5, "how": "found a spot"}, open(store.STORE_LOCATION, "w"))
    checks.append(("the last spot saved isn't where the store stood: not marked (the usual search)",
                   (store.keep_last_spot(said.append), "first" in read(), any("isn't where it stood" in m for m in said)),
                   (False, False, True)))
    os.remove(store.STORE_LOCATION)
    checks.append(("no store location known: not marked", store.keep_last_spot(said.append), False))

    # ---- try_last_spot: the mark tried first, once, whatever the age or the door rooms
    store.DOOR_PICKS.clear()
    store.DOOR_PICKS.update({(2, 5), (1, 4)})
    spot(at=time.time() - 20 * 60, first=True)   # (20 min: past the usual 10, within FIRST_MAX_S)
    claimed.clear()
    store.try_last_spot(None, 30, log=said.append)
    checks.append(("a marked spot not by the door: never gone back to (owner, 2026-12-18: portal spots only, every room)",
                   list(claimed), []))
    spot(at=time.time() - 20 * 60, first=True, door=True)
    claimed.clear()
    store.try_last_spot(None, 30, log=said.append)
    checks.append(("a marked door spot 20 min old, door rooms known: gone back to (its room claimed)",
                   list(claimed), [(30, 2)]))
    checks.append(("... the mark dropped: once", "first" in read(), False))
    claimed.clear()
    said.clear()
    store.try_last_spot(None, 30, log=said.append)
    checks.append(("the next opening: the usual rules (20 min old: not gone back to)", list(claimed), []))
    spot(at=time.time(), first=False, door=True)
    claimed.clear()
    store.try_last_spot(None, 30, log=said.append)
    checks.append(("no mark, a door spot 0 min old: gone back to", list(claimed), [(30, 2)]))
    spot(at=time.time(), first=False)
    claimed.clear()
    said.clear()
    store.try_last_spot(None, 30, log=said.append)
    checks.append(("no mark, not by the door, door rooms known: skipped for them, as before",
                   (list(claimed), any("wasn't by the door" in m for m in said)), ([], True)))
    spot(at=time.time() - store.FIRST_MAX_S - 60, first=True)
    claimed.clear()
    store.try_last_spot(None, 30, log=said.append)
    checks.append(("a mark older than FIRST_MAX_S (the store opened much later): the usual rules, the mark dropped",
                   (list(claimed), "first" in read()), ([], False)))
    store.DOOR_PICKS.clear()

    # ---- _open_somewhere in a trader's runner (ROOMY_ONLY): the marked spot first, after a buy trip the search alone
    # (2026-12-15 06:38: Illusionists' first relist by way of storage left its spot untried, as every one since 12-11 had)
    import channel
    import room_mover
    tried = []
    more = {"crawl_db": lambda central=False: None, "learn_rule": lambda log: 0, "spot_tries": lambda: [],
            "cached_space_chances": lambda: (None, None), "roomy_places": lambda rooms=None: [], "ROOMY_ONLY": True,
            "set_store_location": lambda ch, room, how, log: tried.append((ch, room, how)),
            "try_here": lambda hwnd, ch, log: tried.append("where we stand") or ("skip", None),
            "try_last_spot": lambda hwnd, ch, log: tried.append("the last spot") or ("named", 30, 2)}
    saved.update({k: getattr(store, k) for k in more})
    for k, v in more.items():
        setattr(store, k, v)
    was, channel.STATE["channel"] = channel.STATE.get("channel"), 30
    where, room_mover.where_am_i = room_mover.where_am_i, lambda *a, **k: "entrance"
    got = []
    for mark in ({"at": time.time(), "first": True}, {"at": time.time()}, {"at": time.time() - store.FIRST_MAX_S - 60, "first": True}):
        spot(**mark)
        tried.clear()
        up = store._open_somewhere(None, said.append)
        got.append((bool(up), list(tried)))
    store.ROOMY_ONLY = False
    tried.clear()
    store._open_somewhere(None, said.append)
    got.append(list(tried))
    channel.STATE["channel"], room_mover.where_am_i = was, where
    checks.append(("a trader's search: a full relist's spot first; after a buy trip, or a mark too old, its usual search; "
                   "any other runner: the last spot (not where we stand: portal spots only, 2026-12-18)", got,
                   [(True, ["the last spot", (30, 2, "the last spot")]), (False, []), (False, []),
                    ["the last spot", (30, 2, "the last spot")]]))
finally:
    for k, v in saved.items():
        setattr(store, k, v)

# ---- tools/relist.py: the file the runner takes, in the display's checkout
co = os.path.join(TMP, "MapleMarket-77")
os.makedirs(co)
checks.append(("--full: store_relist_full.txt", os.path.basename(relist.ask(co, True)), "store_relist_full.txt"))
checks.append(("without it: store_reprice.txt (the quick one, same spot, the inventory only)",
               os.path.basename(relist.ask(co, False)), "store_reprice.txt"))
checks.append(("a path is its own checkout; a name that's neither: none", (relist.checkout(co), relist.checkout("x9")),
               (os.path.realpath(co), None)))
checks.append(("no runner in that checkout: exit 1 (the file written all the same)",
               (relist.main([co, "--full"]), os.path.exists(os.path.join(co, "store_relist_full.txt"))), (1, True)))

# ---- task_runner: the branch before the store's set-up (never a store set up, then closed for the file)
src = open(os.path.join(ROOT, "task_runner.py"), encoding="utf-8").read()
full_at = src.find("os.path.exists(os.path.join(ROOT, RELIST_FULL))")
setup_at = src.find("elif not money_swap.dual() and not own_store and time.time() >= next_store:")
checks.append(("task_runner: the full relist's branch comes before the store's set-up", 0 < full_at < setup_at, True))
branch = src[full_at:setup_at]
checks.append(("... it takes the file, closes the store, marks its spot, and sets next_store 0 (storage, then a store)",
               all(x in branch for x in ("os.remove(os.path.join(ROOT, RELIST_FULL))", "store.close_store(hwnd)",
                                         "store.keep_last_spot(print)", "next_store = 0.0")), True))
own = src[src.find("due, sold = store_policy.sell_only_restart(store_since, asked=last_asked)"):]
own = own[:own.find("orders.wait(0.3)")]
checks.append(("a relist the runner does by itself: by way of storage when short of 18 (decision 235), else the quick one",
               all(x in own for x in ("short = storage_policy.short(hwnd)", 'RELIST_FULL if short else "store_reprice.txt"')), True))
checks.append(("relist.py and task_runner name the same file", relist.FILES[True] in src, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got}\n       want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

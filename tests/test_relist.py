"""The relists (owner, 2026-12-11: "lets do a reslist fully which is like consider everything in inventory and storage.
choose what it needs the relist"): tools/relist.py writes the file a runner takes (store_relist_full.txt, or
store_reprice.txt for the quick one); task_runner closes the store and its set-up branch sets up a new one (storage, a
new plan). Every new store goes up in another room than the one before (store.last_room, kept out of the search; owner,
2026-12-18: "every time a shop closes you go to another room to set up new shop. That should be clean simple logic",
OWNER_DECISIONS 299): no same spot, no crowd rule. Temp files, no game, no network. Prints each check and ends with
"FAILURES: n". Run: python tests/test_relist.py"""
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
saved = {k: getattr(store, k) for k in ("STORE_LOCATION", "skip_places", "_open_somewhere", "release_room")}
store.STORE_LOCATION = os.path.join(TMP, "store_location.json")
said = []
try:
    # ---- last_room: where our last store stood (STORE_LOCATION)
    json.dump({"channel": 30, "room": 2, "how": "found a spot"}, open(store.STORE_LOCATION, "w"))
    checks.append(("our last store's channel and room", store.last_room(), (30, 2)))
    json.dump({"channel": None, "room": None, "how": "not known"}, open(store.STORE_LOCATION, "w"))
    checks.append(("not known: none", store.last_room(), None))
    os.remove(store.STORE_LOCATION)
    checks.append(("no file: none", store.last_room(), None))

    # ---- open_somewhere: the last store's room kept out of the search, with the owner's store_skip_rooms
    searched = []
    store.skip_places = lambda: {(38, 4)}
    store._open_somewhere = lambda hwnd, log, skip, later: searched.append(set(skip)) or False
    store.release_room = lambda log=print: None
    json.dump({"channel": 30, "room": 2, "how": "found a spot"}, open(store.STORE_LOCATION, "w"))
    store.open_somewhere(None, said.append, skip=[(16, 5)])
    checks.append(("the search keeps out our last store's room, the owner's rooms and the caller's",
                   (searched[-1], any("ch 30 room 2, kept out" in m for m in said)), ({(30, 2), (38, 4), (16, 5)}, True)))
    os.remove(store.STORE_LOCATION)
    store.open_somewhere(None, said.append)
    checks.append(("no last store known: only the owner's rooms", searched[-1], {(38, 4)}))
    for k in ("skip_places", "_open_somewhere", "release_room"):
        setattr(store, k, saved[k])

    # ---- _open_somewhere in a trader's runner (ROOMY_ONLY): the last store's room never gone into, not "where we
    # stand" and no "last spot" first (they're gone: OWNER_DECISIONS 299)
    import channel
    import room_mover
    tried = []
    more = {"crawl_db": lambda central=False: None, "learn_rule": lambda log: 0, "spot_tries": lambda: [],
            "cached_space_chances": lambda: (None, None), "roomy_places": lambda rooms=None: [(30, 2)], "ROOMY_ONLY": True,
            "set_store_location": lambda ch, room, how, log: tried.append((ch, room, how)),
            "try_here": lambda hwnd, ch, log: tried.append("where we stand") or ("skip", None),
            "claim_room": lambda ch, room, log=print: tried.append(("claimed", ch, room)) or False}
    saved.update({k: getattr(store, k) for k in more})
    for k, v in more.items():
        setattr(store, k, v)
    was, channel.STATE["channel"] = channel.STATE.get("channel"), 30
    where, room_mover.where_am_i = room_mover.where_am_i, lambda *a, **k: 2   # (standing in the last store's room)
    got = []
    for skip in ({(30, 2)}, set()):
        tried.clear()
        up = store._open_somewhere(None, said.append, skip=skip)
        got.append((bool(up), list(tried)))
    channel.STATE["channel"], room_mover.where_am_i = was, where
    checks.append(("a trader standing in its last store's room: kept out, nothing tried; not kept out: claimed as before",
                   got, [(False, []), (False, [("claimed", 30, 2)])]))
    checks.append(("no same-spot or crowd code left in store", [hasattr(store, k) for k in (
        "try_last_spot", "keep_last_spot", "spot_kept", "FIRST_MAX_S", "CROWD_OUT", "crowd_out")], [False] * 6))
finally:
    for k, v in saved.items():
        setattr(store, k, v)

# ---- tools/relist.py: the file the runner takes, in the display's checkout
co = os.path.join(TMP, "MapleMarket-77")
os.makedirs(co)
checks.append(("--full: store_relist_full.txt", os.path.basename(relist.ask(co, True)), "store_relist_full.txt"))
checks.append(("without it: store_reprice.txt (the quick one)",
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
checks.append(("... it takes the file, closes the store and sets next_store 0 (storage, then a store in another room)",
               all(x in branch for x in ("os.remove(os.path.join(ROOT, RELIST_FULL))", "store.close_store(hwnd)",
                                         "next_store = 0.0")) and "keep_last_spot" not in branch, True))
quick = src[src.find('os.path.exists(os.path.join(ROOT, "store_reprice.txt"))'):]
quick = quick[:quick.find("\n                elif ")]
checks.append(("the quick relist: the file taken, the store closed, next_store 0 (the set-up branch, another room); "
               "no reopen there", (all(x in quick for x in ('os.remove(os.path.join(ROOT, "store_reprice.txt"))',
                                                            "store.close_store(hwnd)", "next_store = 0.0")),
                                   "open_own" in quick), (True, False)))
live = open(os.path.join(ROOT, "tests", "store_open_live.py"), encoding="utf-8").read()
live = live[live.find('if os.path.exists(os.path.join(ROOT, "store_reprice.txt"))'):live.find("# Where the store stands")]
checks.append(("store_open_live: store_reprice.txt closes the store and searches (no reopen on the same spot)",
               ("store.close_store(hwnd)" in live, "store.reopen_here(hwnd)" in live), (True, False)))
src_crowd = [x for x in ("store_policy.crowded", "store.crowd_out") if x in src]
checks.append(("task_runner: the crowd rule gone (decision 294 replaced by 299)", src_crowd, []))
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

r"""Live (owner watching): set up and open our store on this PC's account (store.py; owner, 2026-10-11 night).

    task_args.txt: --script tests\store_open_live.py            (the whole thing)
    plan only: create store_plan_only.txt first (then only the inventory is read and the plan printed)

1. reads the inventory (Use, Deco) and plans the listings: only what the buyer bought, at fair - 3% rounded down to
   ...999, the 18 with the most mesos back if sold, NX first; 2. finds a free spot from the crawls' room data (store.open_somewhere; the minimap
   kept open), walks there, the store permit, names it (store.store_name: "Scrolls", "NX" or "NX and Scrolls")
   (space test: create store_space_only.txt: walk to the first free spot and stop; on a spot the owner chose: create
   store_here_only.txt: the permit tried where we stand only, no walking); 3. adds each listing, reading the TO SELL box back before OK and
   the store's row after it; 4. any mismatch: stops WITHOUT opening (the store stays unopened, to check by hand);
   else OPEN STORE and its confirmation."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import store
import sync_client

PREREAD_MAX_S = 10 * 60   # logs/store_preread.json older than this isn't used (the stock may have changed)
LISTING_RETRIES = 2   # a listing that didn't go in is tried again this many times, after the others

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = [time.time(), time.time()]


def lap(what):
    """Timing (owner, 2026-10-12: "time and see how long it takes and steps"): since the start, and this step."""
    now = time.time()
    print(f"[{now - T0[0]:6.1f}s] {what} ({now - T0[1]:.1f}s)", flush=True)
    T0[1] = now
plan_only = os.path.exists(os.path.join(ROOT, "store_plan_only.txt"))
store.SPACE_ONLY = os.path.exists(os.path.join(ROOT, "store_space_only.txt"))   # (walk to a free spot, then stop)
# (the owner put us on a spot: store_here_only.txt, used once: the permit there, nothing else; owner 2026-10-13: "i found
# a spot. put all the items in for sale")
here_only = os.path.exists(os.path.join(ROOT, "store_here_only.txt"))
if here_only:
    os.remove(os.path.join(ROOT, "store_here_only.txt"))
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
_h = getattr(store, "HANDOVER", None) or {}   # (a handover, from money_swap: the room known, the permit found already;
#   getattr: a runner started before 50eb794 has a store module without it, 2026-10-16 Brahma: both tries failed)
time.sleep(0.1 if _h else 0.5)   # (a handover: the runner had the game in front already)
reopened, _prices = False, None
if os.path.exists(os.path.join(ROOT, "store_reprice.txt")):   # (reopen at today's prices: closed and opened at once)
    os.remove(os.path.join(ROOT, "store_reprice.txt"))
    try:   # (the prices first, while our store still stands: 2026-12-05 07:31 and the night of 12-05/06 a relist closed it,
        #  then the server's prices timed out during a deploy, and the store stood empty until they came)
        _prices = {r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
    except Exception as e:   # noqa: BLE001
        print(f"relist put off: the pricing feed couldn't be fetched ({type(e).__name__}: {e}); our store left standing",
              flush=True)
    else:   # (closed, and the usual search below, which keeps out the room it stood in: store.last_room; owner,
        #     2026-12-18: "every time a shop closes you go to another room to set up new shop", OWNER_DECISIONS 299;
        #     it reopened on the same spot, store.reopen_here, until then)
        lap("store closed: a new store in another room" if store.close_store(hwnd) else "the store DIDN'T CLOSE")
# Where the store stands (recorded for the logs and the Buyers tab; it no longer prices anything). store_location.txt ("<channel> <room>",
# used once) says where a store put up by hand is; else the spot code records it when it opens one, a reopen keeps it,
# and a store window found up keeps it only if it was recorded in the last 30 min (a fill stopped part way): older, it
# was another store's, so not known (fair - 6%).
_loc_file, _owner_said = os.path.join(ROOT, "store_location.txt"), False
if os.path.exists(_loc_file):
    with open(_loc_file, encoding="utf-8") as _f:
        _raw = _f.read()
    os.remove(_loc_file)
    try:
        _c, _r = map(int, _raw.split()[:2])
        store.set_store_location(_c, _r, "store_location.txt (the owner)")
        _owner_said = True
    except ValueError:
        print(f"store_location.txt didn't read as '<channel> <room>' ({_raw.strip()!r}): ignored", flush=True)
_f0 = sr.grab(hwnd)
_a0 = sr.find_anchor(_f0)
if _a0 is not None and not store.is_own_store(_f0, _a0):   # (another seller's shop we were reading, not ours: left first;
    import room_crawler                                    #  2026-10-18 AMWF, faeQrow's "NX" taken for our store window)
    print("ANOTHER SELLER'S SHOP UP: leaving it" + ("" if room_crawler.leave_shop(hwnd) else " FAILED"), flush=True)
    time.sleep(0.5)
# (an OPENED store, OPEN STORE greyed: nothing to fill or open; it counts as opened. Review H2/M1, 2026-10-12: a
# "reopen" of a store that was open all along clicked the greyed OPEN STORE, saw no confirmation and stopped the shop.
# By the one look above, its list not scrolled through and read: nothing uses it then; owner, 2026-12-05: "everytime
# you are in a shop and the buyer seller or just seller logic restarts, why do you always scroll up and down ...
# shouldn't you already have all that data from the packets")
already_open = _a0 is not None and store.store_opened(_f0, _a0)
_server_rows = None if already_open or _a0 is None else store.rows_from_server(   # (its list by the game server's
    sr.parse_rows(sr.row_images(_f0, _a0)))   # data, when its first rows are the window's own: not scrolled through)
if _server_rows is not None:                                                        #  data, not scrolled through)
    listed, store_window = _server_rows, _a0
else:
    listed, store_window = ([], _a0) if already_open else store.store_all_rows(hwnd)   # (a store window up, not opened:
if not already_open:                                                               #  filled again after a stop)
    already_open = store_window is not None and store.store_opened(sr.grab(hwnd), store_window)
if already_open:
    import packet_shop
    _got = packet_shop.store_list(0)   # (the game server's last list of a store, when the recording still has it)
    print("STORE ALREADY OPEN: " + (f"{len(_got)} listed (the game server's list)" if _got else f"{len(listed)} listed"
                                    if listed else "its list not read") + "; nothing to do", flush=True)
    opened = True
elif store_window is not None:
    print(f"STORE WINDOW UP: {len(listed)} listed already; carrying on", flush=True)
    try:
        _age = time.time() - os.path.getmtime(store.STORE_LOCATION)
    except OSError:
        _age = None
    if not (reopened or _owner_said) and _age is not None and _age > 30 * 60 and store.store_location() is not None:
        store.set_store_location(None, None, "a store window found up; the location recorded is older than 30 min")
    if store.store_location() is None:   # (a store set up by hand: its channel and room read in the game, by clicks
        import channel                   #  only; owner 2026-10-16: "you need to record that anytime you set up shop so
        import room_mover                #  other shop swap is done automatically without me")
        _room = room_mover.room_by_clicks(hwnd)
        _ch = channel.read_by_clicks(hwnd)
        if isinstance(_room, int) and _ch is not None:
            store.set_store_location(_ch, _room, "read in the game (a store set up by hand)")
        else:
            print(f"the store's location couldn't be read (channel {_ch}, room {_room}): tell me '<channel> <room>' in "
                  "store_location.txt", flush=True)
            try:
                import money_swap
                money_swap._alert(f"{money_swap.account()}: the store's location couldn't be read (channel {_ch}, room "
                                  f"{_room}): it prices at fair - 6% and a handover can't find it",
                                  kind="store_location_unknown")
            except Exception:   # noqa: BLE001  (an alert only)
                pass
    store.store_box(hwnd)                                # (a box or an item on the cursor left from a stopped fill)
    inv_now = store.ensure_open(hwnd)
    if inv_now is not None:
        store.clear_cursor(hwnd, inv_now)
    else:
        # (the inventory closed under a store window: no I is pressed there (it goes into the title field), so nothing
        #  could be listed and the store opened with what was in it: Illusionists 2026-12-10 09:15, 11 of 18 after its
        #  runner was restarted in the middle of its fill; owner: "look into it". Closed and opened again on the same
        #  spot: the permit's double-click leaves the inventory open, and everything, what was in it too, listed anew)
        print("the inventory is closed under the store window (no I can be pressed there): the store closed and "
              "opened again here, everything listed anew", flush=True)
        reopened = store.reopen_here(hwnd)
        lap("store closed and " + ("reopened on the same spot" if reopened else "NOT reopened there"))
        if not reopened:
            raise SystemExit("STOPPED: the store window was up with the inventory closed; closed, and not opened again "
                             "here: tried again later")
        listed = []
    for r in listed:
        print(f"   listed: {r['item_name']} x{r['quantity'] or 1} at "
              f"{'?' if r['price'] is None else format(r['price'], ',')}", flush=True)
elif not plan_only:
    # (owner, 2026-11-25: "make everything that can be packet packet logic": when the stock is the game server's data
    #  (store.server_tab, nothing opened) the plan is made before the walk: the store's name, typed before the items go
    #  in, is the plan's, and nothing to list is known before any walking)
    _pre = {tab: store.server_tab(tab) for tab in store.STOCK_TABS}
    if all(v is not None for v in _pre.values()):
        _pre["equip"] = store.server_tab("equip") or []   # (equipment: by the server's data only, see below)
        import store_policy
        _feed = {r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
        _planned = store.plan(_pre, _feed, store_policy._buys())[0]
        if not _planned:
            raise SystemExit("STOPPED: nothing to list (the game server's data): no store set up")
        store.note_plan(_planned)
        lap(f"planned before the walk, from the game server's data: {len(_planned)} listings, the store's name "
            f"{store.store_name()!r}")
    # The spot first, the items after (owner, 2026-10-12: "you shouldn't even really assess the selling items ... if you
    # already decided to open shop": the inventory read once, with the store window up). No park on the status bar's
    # name first: the cursor went there in the Entrance and straight on to the channel window (owner, 2026-11-29: "reduce
    # useless inputs"); every look on the way parks for itself (room_crawler.park_for_room_shot)
    if here_only:
        print("here only: the store permit tried where we stand (the owner's spot), no rule, no walking", flush=True)
    _here = (lambda: store.open_right_here(hwnd, room=_h["room"], ready=_h.get("ready"), given_at=_h.get("given_at"))
             if _h else store.open_right_here(hwnd))
    _room_only = getattr(store, "ROOM_ONLY", None)   # (the pre-shop's spot seen while scraping: money_swap.space_check)

    # (config.local.json's "store_skip_rooms", store.skip_places, read here too: this file is read afresh at each
    #  opening, store.open_own, so a runner started on older code keeps out of them without a restart)
    try:
        _out = {(int(c), int(r)) for c, r in (sync_client.load_config().get("store_skip_rooms") or ())}
    except (Exception, SystemExit):   # noqa: BLE001
        _out = set()
    if _out and not hasattr(store, "skip_places"):
        print("  kept out of (store_skip_rooms): " + ", ".join(f"ch {c} room {r}" for c, r in sorted(_out)), flush=True)
    if _room_only:
        print(f"room only: the free spots seen in room {_room_only[0]} as we came in", flush=True)
    if not (_here() if here_only else store.open_in_room(hwnd) if _room_only else store.open_somewhere(hwnd, skip=_out)):
        raise SystemExit("STOPPED: no store window (see above)" + (" (space test: done)" if store.SPACE_ONLY else ""))
    lap("store window up (spot, permit, name)")


def stop_for_order(what):
    """The lone buyer's runner (store.STOP_SEARCH: orders.pending): a buy order first; the store, set up but not open,
    closed again at once."""
    closed = store.close_store(hwnd)
    store.close_inventory(hwnd)
    raise SystemExit(f"STOPPED: a buy order came while the store was being {what}; the store closed again: {closed}")


if not already_open and store.stop_now():
    stop_for_order("set up")
if not already_open:
    inventory = {}
    pre = os.path.join(ROOT, "logs", "store_preread.json")   # (read before the store window came up: a handover reads
    try:                                                    #  the stock before the old store closes, owner 2026-10-16:
        with open(pre, encoding="utf-8") as _f:             #  "no inventory re-scan"; fresh only, used once)
            _p = json.load(_f)
        os.remove(pre)
        if time.time() - float(_p["at"]) < PREREAD_MAX_S:
            inventory = {tab: _p["inventory"][tab] for tab in store.STOCK_TABS}
            lap("inventory read before the store opened: used")
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for tab in store.STOCK_TABS:
        if tab in inventory:
            continue
        inventory[tab] = store.read_tab(hwnd, tab)
        lap(f"inventory {tab} tab read ({len(inventory[tab])} items)")
    # (the Equip tab: by the game server's data only (each copy's stats price it, store.equip_fair; a copy read on the
    #  screen has none); owner, 2026-11-25: equipment bought, so listed)
    if "equip" not in inventory and store.server_tab("equip"):
        inventory["equip"] = store.server_tab("equip")
        lap(f"inventory equip tab read ({len(inventory['equip'])} items)")
    feed = _prices if _prices is not None else {
        r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}   # (a relist's: above)
    import store_policy
    buys = store_policy._buys()
    store.record_inventory(inventory, "store opening (before listing)", listed, feed)
    spares = []   # (the plan's next for the slots: one the game refuses for good leaves its slot to them, store.top_up)
    listings, notes = store.plan(inventory, feed, buys, listed, spares=spares)
    store.note_list_rule(listings)   # (logs/list_rule.jsonl, what a copy's price cuts are counted by; no note_plan: the store is named already; a later relist named by this
    #                                         plan listed what it didn't, owner 2026-12-11: "it should just be named items")
    lap("feed fetched, plan made")
    store.close_inventory(hwnd)
    _where = store.store_location()
    print(f"PLAN: {len(listings)} listings at the blended fair, cut once at each set-up after {store.pricing.CUT_EVERY_MIN} "
          f"more minutes in our store, rounded down ("
          + (f"channel {_where[0]} room {_where[1]}" if _where else "where the store stands isn't known") + ")", flush=True)
    for e in listings:
        _q = e.get("rule")
        print(f"   {e['kind']:6} {e['name']:42} x{e['count']:<3} at {e['price']:>9,} (fair {e['fair']:,.0f}, cost {e['cost_each']:,}, "
              f"back {e['proceeds']:,}, profit {e['profit']:,})"
              + (f" | {_q['step']} after {e['listed_h']:g} h in our store" if _q and _q["cuts"] else ""), flush=True)
    for n in notes:
        print("   note:", n, flush=True)
    if plan_only:
        print("plan only: nothing else done", flush=True)
        raise SystemExit(0)
    if not (listings or listed):
        raise SystemExit("STOPPED: nothing to list; the store window is up but NOT opened")
    if store.MIN_LISTINGS is not None and len(listings) + len(listed) <= store.MIN_LISTINGS:
        # (the money accounts' store, owner 2026-10-13: "if you can only list in total 12 items or less, then you should
        # go back to scrape and buy": the set-up store closed again, nothing for sale)
        closed = store.close_store(hwnd)
        store.close_inventory(hwnd)
        raise SystemExit(f"STOPPED: too few to list: {len(listings) + len(listed)} listings ({store.MIN_LISTINGS} or "
                         f"fewer); the store closed again: {closed}")
    store.LAST_TAB[0] = None
    t_fill = time.time()
    added = []
    todo = list(listings)
    tries = {}   # name -> failed tries so far
    while todo:
        if store.stop_now():   # (the lone buyer: a buy order first)
            stop_for_order("filled")
        e = todo.pop(0)
        ok, why = store.add_listing(hwnd, e)
        if not ok and why == store.STOPPED:   # (asked inside the listing too: out in 2-3 s, not after it)
            stop_for_order("filled")
        if not ok and why.startswith(store.MISLISTED):   # (a wrong count or price in the store, not open yet: everything
            lap(f"SKIPPED {e['name']}: {why}")            #  back to the inventory; set up again later with the box read
            closed = store.close_store(hwnd)              #  back before OK: store.PUT_CHECK)
            store.close_inventory(hwnd)
            raise SystemExit(f"STOPPED: {why}; the store closed again: {closed}")
        lap(f"{'ADDED ' if ok else 'SKIPPED'} {e['name']} x{e['count']} at {e['price']:,}: {why}")
        if ok:
            added.append(e)   # (one item that won't go in doesn't keep the store closed: the rest open; 2026-10-12)
        else:
            # (tried again at the end, up to LISTING_RETRIES more times: 2026-10-14 the Gloves Crit. Rate Scroll's TO
            # SELL box didn't open once and it was left out of the store for good; owner: "why did Thrifty miss 1
            # scroll?")
            tries[e["name"]] = tries.get(e["name"], 0) + 1
            if store.NX_CHARGE_SAID in why:   # (the game's wait after this account's first NX charge: no NX listed
                until = store.nx_wait(why)     #  until it ends, here nor in any later store, store.nx_waiting)
                dropped = [r["name"] for r in todo if store.is_nx_listing(r["tab"], r["item_id"])]
                todo = [r for r in todo if not store.is_nx_listing(r["tab"], r["item_id"])]
                print(f"   {e['name']}: the game won't list NX here until {time.strftime('%m-%d %H:%M', time.localtime(until))} "
                      f"(its first NX charge's wait): NX left out" + (f", {', '.join(dropped)} too" if dropped else ""),
                      flush=True)
            elif store.FULL_SAID in why:   # (the store takes no more: the rest left for the next store, none retried)
                print(f"   the store takes no more ({len(listed or []) + len(added)} in it): "
                      f"{len(todo) + 1} left for the next store", flush=True)
                todo = []
            elif store.UNTRADABLE_SAID in why:   # (the game won't take it: not again, nor in a later store this run; and
                store.UNTRADABLE.add((e["item_id"], e["tab"], e["slot"]))   # never bought again, by any PC: nx_trade)
                import nx_trade
                nx_trade.refused(e["item_id"], e["name"], "our store's listing refused")
                print(f"   {e['name']}: the game won't trade it: left out", flush=True)
            elif tries[e["name"]] <= LISTING_RETRIES:
                todo.append(e)
                print(f"   {e['name']}: tried again after the others ({tries[e['name']]} of {LISTING_RETRIES})", flush=True)
            if store.FULL_SAID not in why:
                # (a listing given up for good: its slot to the plan's next, owner 2026-12-13: "why did brahma's last
                #  shop only list 17 items and not 18. fix that"; found again in its tab read now, as after a failure)
                new = store.top_up(todo, spares, len(listings) - len(added) - len(todo),
                                   {e["item_id"]} if store.UNTRADABLE_SAID in why else set(), no_nx=bool(store.nx_waiting()))
                if new:
                    now = {t: store.read_tab(hwnd, t) for t in {r["tab"] for r in new}}
                    store.LAST_TAB[0] = None
                    todo, lost = store.find_again(todo, now)
                    for r in new:
                        print(f"   {r['name']} x{r['count']} at {r['price']:,}: listed in the slot left free"
                              + (" (not found in its tab now: skipped)" if r in lost else ""), flush=True)
                    for r in lost:
                        if r not in new:
                            print(f"   {r['name']}: not found in the {r['tab']} tab any more: skipped", flush=True)
        moved_by_miss = store.MISS_MOVED[0] if not ok else False
        if not ok and todo and moved_by_miss is False:
            lap("the inventory unchanged by the failure: not read again")
        elif not ok and todo and isinstance(moved_by_miss, dict):
            todo = [dict(r, slot=moved_by_miss["slot"]) if r is e else r for r in todo]
            lap(f"{e['name']} was on the cursor: dropped into {e['tab']} slot {moved_by_miss['slot']}, listed from there")
        elif not ok and todo:
            # After a failure the inventory may have moved (2026-10-12 09:58: items swapped, slots "empty"): the failed
            # item's tab read again (the only one its clicks touched; owner 2026-10-16: every tab re-read looked stuck)
            # and the rest in it found again: by name and units, an equipment copy by its stats too (its own price: by name
            # alone two copies of one item could swap prices), each slot once, a listing's own slot first
            now = {e["tab"]: store.read_tab(hwnd, e["tab"])}
            store.LAST_TAB[0] = None
            todo, lost = store.find_again(todo, now)
            for r in lost:
                print(f"   {r['name']}: not found in the {r['tab']} tab any more: skipped", flush=True)
            lap(f"inventory read again after the failure: {len(todo)} still to list")
        if not ok and why != store.STOPPED:
            # (a failed listing's clicks may have taken a listed item back out (store.taken_out: the client's take-out
            #  message, else the game server's list of our store): listed again from where the server now has it)
            for r in store.taken_out(added, t_fill, before=len(listed or [])) or []:
                added.remove(r)
                used = {x["slot"] for x in todo if x["tab"] == r["tab"]}
                hit = next((s for s in store.server_tab(r["tab"]) or [] if s.get("item_id") == r["item_id"]
                            and (s.get("count") or 1) >= r["count"] and s["slot"] not in used
                            and (r["tab"] != "equip" or store._copy_key(s.get("copy")) == r.get("ck"))),
                           None)
                if hit is None:
                    print(f"   {r['name']}: taken back out of the store, not found in the {r['tab']} tab: left out", flush=True)
                    continue
                todo.append(dict(r, slot=hit["slot"]))
                store.LAST_TAB[0] = None
                print(f"   {r['name']}: the failed listing's clicks took it back out of the store: listed again from "
                      f"{r['tab']} slot {hit['slot']}", flush=True)
    if not (added or listed):
        raise SystemExit("STOPPED: nothing went into the store; it's up but NOT opened")
    ok, problems = store.verify_listings(hwnd, added, listed, since=t_fill)
    lap("the store's list checked once: " + ("all right" if ok and not problems else "; ".join(problems)))
    if not ok:
        raise SystemExit("STOPPED before opening: the store window is up but NOT opened; check it by hand")
    print("all listed and checked: opening", flush=True)
    opened = store.open_store(hwnd)
    print("OPENED" if opened else "OPEN STORE: the confirmation wasn't seen; check the store by hand", flush=True)
    if opened:
        import packet_shop
        import store_policy
        # (what its sales are counted against: the game server's own list of our store, else read on the screen; owner,
        #  2026-11-26: "everything that can be packeted be done as a primary")
        got = packet_shop.store_list(t_fill)
        store_policy.save_open_rows([{"item_id": i, "item_name": packet_shop.item_name(i), "price": p, "quantity": u,
                                      "sold": u == 0}
                                     for i, u, p in got] if got else store.store_all_rows(hwnd)[0])
    lap("open")

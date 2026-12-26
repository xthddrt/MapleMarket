"""When to put items into storage and take them out (owner, 2026-12-10), storage.py doing it:

  "any time any character has 26 or more slots used in any tab. other than nx, you put items in to storage until you
   have 15. instead of doing two characters coordination ... its all just one character and their storage and slots
   fullness that matters." (2026-12-09 22:00; the two accounts' line, 51 together, is gone)
  "they should choose the most expensive items to store first. and the only time you take it out is if you are going
   to list a shop and you don't have enough items then you take out until you have 25 of that tab again the cheapest
   first." "you withdraw up to 25 full in all slots if you don't have atleast 18 to list the store."
  "storage first then store second. as long as you have enough items for store after storage is done."
  Asked and answered: items are slots (a stack is one); "most expensive" by the unit's fair; "whichever account is
  trying to list a shop and doesn't have 18 items and theres items in storage, they will withdrawl"; the buyer stores
  while it waits in the Entrance with no order, the seller as it sets its store up (before it), never closing a store
  to do it, "just make sure you can always be interrupted by a buy order"; Equip, Use, Set-up and Etc only.

  The store's slots (owner, 2026-12-26, store.list_order): "equipments and stars first, then it's nx, then it's use and etc"
  (OWNER_DECISIONS 338); from 2026-12-09 (but for 2026-12-23, 314, 317) the NX came last: "1. all the equipments (all 18 if you
  can) pull from storage to get to 18 if you need. AND any non-stackable use tab. so like stars 2. then scrolls, etc 3. then NX"; "we
  try to list the cheapest items first. so we store the most expensive ones": THE OTHER WAY ROUND since 2026-12-24: "we
  should list most expensive first rather than cheapest. This applies to all items catogories" (OWNER_DECISIONS 326): the
  cheapest are stored, the dearest taken out, and the words above about the most expensive stored first are history.

So, for each of those tabs of this character, counted in slots by the game server's data (packet_shop's inventory):
  - store when it holds over OVER (21 or more: under 10 free of a tab's 30): down to DOWN_TO in that tab, the stackables (scrolls, Etc) first, then
    equipment and star and bullet sets, each the lowest unit fair first (an equipment copy at its own stats'); a seller about to list keeps LIST_MIN in the four tabs together for its store, and GEAR_MIN
    of its equipment and star and bullet sets (the cheapest stored, so the dearest stay to be listed);
  - take out only before listing our store: holding under GEAR_MIN equipment and star and bullet sets, those stored,
    the dearest first, up to GEAR_MIN; then what fills the slots these and the NX leave (nx_slots: each NX item our store
    would list takes one; all but trade_items.NX_LIKE are never in storage): the Use tab's, then the Etc, the highest unit
    fair first; and with enough held, a trip to swap when something our store would list before what's held lies in
    storage (best_stored).
A relist the runner does by itself (30 minutes up, or 5 sold) goes this way too when the take-outs above would add
anything to the store (short(); owner, 2026-12-15), else it's closed and opened again on the spot with what the bag holds.
Items the game won't store (storage.refused) are skipped; a fair not known goes last either way. Every step can be cut
short by a buy order (stop()), the window closed first; the plan is made again from the game server's data after each
step.
"""
import os
import time

OVER = 20          # a tab over this (21 or more slots: under 10 free of its 30) is stored down, and nothing taken out
#                    fills it past this (owner, 2026-12-10: "counterfeits has 30 slots in use and storage spaces. so why
#                    didn't it free up some use slots. as if there is a buy order for use it won't be able to get it"; was
#                    25: one order could take a tab from 25 to full, and take-outs filled a tab stored down to 15 again)
TAB_FULL = 30      # a 30-slot tab (Equip, Use, Etc) this full takes no buy order for it (central_server.TAB_SLOTS)
FULL_CLOSE_S = 1800   # our standing store closed for storage at most this often (full_tab)
DOWN_TO = 15
LIST_MIN = 18      # under this many in the four tabs, before listing: take out (and storing leaves a seller this many)
UP_TO = 25
GEAR_MIN = 18      # equipment and star and bullet sets a seller about to list holds: the store's first pick (store.list_order)
TABS = ("equip", "use", "setup", "etc")
DOING = "doing storage"   # the heartbeat's note meanwhile (the Buyers tab's status line)
RETRY_S = 600             # a trip that failed (no window, no walk; not a buy order's cut) isn't tried again for this long
_RETRY_AT = [0.0]
_REPORTED = [False]       # (this runner has sent what's stored once: tick)


def tab_counts(inv):
    return {t: len((inv or {}).get(t) or {}) for t in TABS}


def is_gear(item_id):
    """A piece of equipment or a star or bullet set (trade_items.RECHARGE): the store's first pick, each its own slot."""
    import trade_items
    return item_id is not None and (int(item_id) // 1_000_000 == 1 or int(item_id) // 10000 in trade_items.RECHARGE)


def listable(item_id, record, fair):
    """True for equipment or a star or bullet set our store would list (owner, 2026-12-10, decision 172: "counterfeits
    ... not listing just the 18 equipments but also scrolls"): its fair known and not on the owner's hold list (no NPC
    line any more: decision 177, only NPC buys go to an NPC, and one without a fair isn't listable). The ones that
    aren't take a store slot's place in the 18 nowhere: GEAR_MIN counts only these, and the others are stored first."""
    import store
    if not is_gear(item_id) or store.on_hold(item_id, record):
        return False
    return fair(item_id, record) is not None


def gear_count(inv, fair=None):
    """The equipment and star and bullet sets held; with fair, only the ones our store would list (listable)."""
    return sum(1 for t in TABS for v in ((inv or {}).get(t) or {}).values()
               if is_gear(v[0]) and (fair is None or listable(v[0], v[2] if len(v) > 2 else None, fair)))


def nx_slots(inv, fair, nx=()):
    """The NX items (a set of their ids) that get our store's slots after the equipment and stars, before the Use tab's and
    the Etc (store.list_order; OWNER_DECISIONS 338), one slot each however many copies are held (store.plan): the bag's Deco and
    Cash tabs' and trade_items.NX_LIKE's, and nx, our standing store's NX rows. Not what store.plan leaves out: no price,
    held, can't be traded, not traded, or any of them during the game's first-NX-charge wait."""
    import nx_trade
    import store
    import trade_items
    if store.nx_waiting():
        return set()
    ids = {int(i) for i in nx} | {int(v[0]) for tab, rows in (inv or {}).items() for v in (rows or {}).values()
                                  if v[0] is not None and store.is_nx_listing(tab, v[0]) and take_kind(v[0], tab) == "NX"}
    return {i for i in ids if not store.on_hold(i) and not trade_items.not_traded(i) and fair(i) is not None
            and nx_trade.untradable(i) is not True}


_TAB_OF = {1: "equip", 2: "use", 3: "setup", 4: "etc"}   # an item id's millions: its inventory tab (NX: none here)


def standing(hwnd):
    """The item ids of the rows our store stands with now, unsold, when our own store's window is up (a runner started
    while its store stood: the walk to storage closes it, room_mover.clear_leftovers, and they come back to the inventory);
    None when no store of ours stands. "?": it stands but its rows aren't known. The rows it opened with (store_policy.
    OPEN_ROWS), less the units sold since (STORE_SALES), row by row. to_take counts them as held, so a restart doesn't walk
    to storage for nothing (owner, 2026-12-10: "it shouldn't go to storage if it doesn't need to do a storage
    transaction": Counterfeits at 19:30 planned "take 12" holding 6 pieces with 15 more in its standing store, closed it at
    the storage, and took 0 out; Brahma the same, "take 2", 0). shortcut: sales made while no runner recorded them aren't
    subtracted (a store counted fuller than it is: a take put off to the store's next setup)."""
    import json
    from datetime import datetime
    import shop_reader as sr
    import store
    import store_policy
    try:
        f = sr.grab(hwnd)
        a = sr.find_anchor(f)
        if a is None or not store.is_own_store(f, a):
            return None
    except Exception:   # noqa: BLE001  (no look at the screen: as before, no store counted)
        return None
    try:
        d = json.load(open(store_policy.OPEN_ROWS, encoding="utf-8"))
        rows = [[r["item_id"], int(r.get("quantity") or 1)] for r in d["rows"] if not r.get("sold")]
        since = float(d["opened_at"])
    except (OSError, ValueError, TypeError, KeyError):
        return "?"
    sold = {}
    try:
        with open(store_policy.STORE_SALES, encoding="utf-8") as fh:
            for line in fh:
                try:
                    x = json.loads(line)
                    if datetime.fromisoformat(x["at"]).timestamp() >= since - 1:
                        sold[x["item_id"]] = sold.get(x["item_id"], 0) + int(x.get("units") or 1)
                except (ValueError, TypeError, KeyError):
                    continue
    except OSError:
        pass
    out = []
    for r in rows:
        n = min(sold.get(r[0], 0), r[1])
        sold[r[0]] = sold.get(r[0], 0) - n
        if r[1] - n > 0:
            out.append(r[0])
    return out


def nx_ids(feed=None):
    """The NX items' ids by the feed (pricing.kind_of: its group NX or Pet): an NX piece's id looks like equipment's (1xxxxxx), so a standing
    store's NX rows are left out of to_take's listed, never counted as equipment our store lists (owner, 2026-12-11: "i
    feel like we never check the storage and take out all the scrolls there or equip? ... how come we are just directly
    selling nx": Brahma's standing store of 13 NX pieces counted as 13 equipment, and it planned 6 of its 23 stored
    scroll stacks out, not 16)."""
    if feed is None:
        try:
            import buyer
            feed = buyer.feed() or {}
        except Exception:   # noqa: BLE001
            feed = {}
    import pricing
    return {int(i) for i, r in feed.items() if isinstance(r, dict) and pricing.kind_of(r) == "NX"}


def fair_of(feed=None):
    """unit fair(item_id, record=None): what our store would list one at (the order its slots are given in, store.list_order):
    an equipment copy by its stats (store.equip_fair), else the item's by the feed (pricing.store_fair); None: not known."""
    import pricing
    if feed is None:
        try:
            import buyer
            feed = buyer.feed() or {}
        except Exception:   # noqa: BLE001
            feed = {}

    def fair(item_id, record=None):
        if record is not None and item_id // 1_000_000 == 1:
            try:
                import store
                p = store.equip_fair(item_id, record)   # (the record itself: equip_fair reads its stats; given them
                                                        #  read already it priced every copy None, so the item's fair)
                if p:
                    return float(p)
            except Exception:   # noqa: BLE001
                pass
        row = feed.get(item_id) or {}
        f = pricing.store_fair(row) if isinstance(row, dict) else None
        return float(f) if f else None

    return fair


def _priciest(f):
    return (f is None, -(f or 0))


def _cheapest(f):
    return (f is None, f or 0)


def _store_first(item_id, f, ok=True):
    """The order things are stored in: the stackables (scrolls, Etc) before equipment and star and bullet sets, the store's
    first pick (owner, 2026-12-09 23:30: "just store the scrolls before stars. as again you are looking to list stars and
    equips before scrolls"; Brahma's first trip stored its Steely, Kumbi and Wooden Top sets); of those, the ones our store
    wouldn't list (ok False: not listable, decision 172) before the rest; each the lowest unit fair first, as our store lists
    the dearest (OWNER_DECISIONS 326; the highest first until 2026-12-24). An NX item in these tabs (trade_items.NX_LIKE) after
    the other stackables: listed before them (338)."""
    return ({"gear": 2, "NX": 1}.get(take_kind(item_id), 0), bool(ok) or not is_gear(item_id)) + _cheapest(f)


def _rank(fair, item_id, record=None):
    """_store_first of an item as held or stored (record: an equipment copy's, priced and judged by its stats)."""
    return _store_first(item_id, fair(item_id, record), listable(item_id, record, fair))


def _held(item_id, record=None):
    """On the owner's hold list, or waiting for the owner's OK to be sold (store.on_hold): always stored, whatever the tab holds, and never taken out (owner,
    2026-12-17: "you always put them in the storage box after purchase or if they are just in inventory. you never take
    them out of the storage box"). The Deco tab's (the IN ring, the CS scepter) stay in the bag: the Storage Keeper's window
    has no Deco tab (TABS; looked at on Counterfeits 2026-12-17 06:47; owner: "storage can't store deco items")."""
    import store
    return store.on_hold(item_id, record)


def to_store(inv, fair, skip=(), free=None, started=(), keep=0, keep_gear=0):
    """[(tab, slot, item_id, units, fair)] to put in, in order: every held one (_held) first, then every tab over OVER
    (or in `started`: being stored down already) down to DOWN_TO, the stackables first, then equipment and star and
    bullet sets, each its lowest unit fair first (_store_first); free: the storage's free slots (None: not known); keep: the
    four tabs together keep this many (a seller about to list: LIST_MIN), the cheapest stored first; keep_gear: the
    equipment and star and bullet sets kept (a seller about to list: GEAR_MIN), the cheapest of them stored, a tab short
    of DOWN_TO then. keep_gear counts only what our store would list (listable): the rest is stored before any of it."""
    held = [(tab, pos, v[0], v[1], fair(v[0], v[2] if len(v) > 2 else None)) for tab in TABS
            for pos, v in ((inv or {}).get(tab) or {}).items()
            if v[0] is not None and v[0] not in skip and _held(v[0], v[2] if len(v) > 2 else None)]
    if free is not None:
        held = held[:max(0, free)]
        free -= len(held)
    put = {(x[0], x[1]) for x in held}
    mine, out, rank = tab_counts(inv), [], {}
    for tab, _, _, _, _ in held:   # (the rules below go by what's left in the tab)
        mine[tab] -= 1
    gear_left = gear_count(inv, fair)
    for tab in TABS:
        n = mine[tab]
        if not (n > OVER or tab in started) or n <= DOWN_TO:
            continue
        rows = [(pos, v, v[2] if len(v) > 2 else None) for pos, v in (inv.get(tab) or {}).items()
                if v[0] not in skip and (tab, pos) not in put]
        for pos, v, rec in rows:
            rank[tab, pos] = _rank(fair, v[0], rec)
        rows.sort(key=lambda r: rank[tab, r[0]] + (r[0],))
        took = 0
        for pos, v, rec in rows:
            if took >= n - DOWN_TO:
                break
            if is_gear(v[0]) and listable(v[0], rec, fair):
                if gear_left <= keep_gear:
                    continue
                gear_left -= 1
            out.append((tab, pos, v[0], v[1], fair(v[0], rec)))
            took += 1
    room = len(out) if free is None else max(0, free)
    room = min(room, max(0, sum(mine.values()) - keep))
    if len(out) > room:
        top = sorted(out, key=lambda x: rank[x[0], x[1]])[:room]
        out = [x for x in out if x in top]
    return held + out


TAKE_ORDER = ("NX", "use", "other")   # after equipment and star sets, what fills the store, in turn: the NX, the Use tab's
#                                       items (the scrolls and the rest), then Etc and Set-up (store.list_order)


def take_kind(item_id, tab=None):
    """"gear" (equipment, star and bullet sets), "NX" (trade_items.NX_LIKE; with its tab given, the Deco and Cash tabs' too,
    whose ids look like equipment's), "use" (the Use tab's other items: the scrolls and the rest) or "other" (Etc and
    Set-up): the store's kinds and to_take's."""
    import trade_items
    if int(item_id) // 10000 in trade_items.RECHARGE:
        return "gear"
    if tab in ("deco", "cash") or item_id in trade_items.NX_LIKE:
        return "NX"
    if is_gear(item_id):
        return "gear"
    return "use" if int(item_id) // 1_000_000 == 2 else "other"


def to_take(inv, stored_tabs, fair, started=False, free=None, skip=(), listed=(), nx=()):
    """[(tab, index, item_id, units, fair, why)] to take out before listing, in order (index: in that tab's stored list as
    it stands; why: "rest", "gear" or "tabs", the rule; "room": not a take but a put, index the held slot): holding under
    GEAR_MIN equipment and star and bullet sets our store would list (listable: no NPC copy, no copy without a price, none
    on the hold list; decision 172), the stored listable ones, the dearest first, up to it (owner, 2026-12-09: "all the
    equipments (all 18 if you can) pull from storage to get to 18 if you need"), and where the tab is at OVER already, a
    held one our store wouldn't list stored first to make room ("room"; free: storage's free slots, None: not known;
    skip: what the game won't store); then a stored NX item (trade_items.NX_LIKE), the NX held or in our standing store
    taking a slot each (nx_slots; owner, 2026-12-26: "then it's nx, then it's use and etc"; OWNER_DECISIONS 338), then the Use
    tab's items (the scrolls and the rest), then the Etc and Set-up items, each the dearest first (326), a kind while what's held of it and of the kinds before it is under LIST_MIN (owner, 2026-12-10: "if all equipments is sold out then you take out scrolls until
    you have enough or even a full scrolls 18. then etc then nx"; 2026-12-11: "if theres any items in the higher priority
    tab you should list them first. so brahma i see is listing etc items while it can list scrolls": until then a kind was
    taken while the four tabs held under LIST_MIN of anything, so Brahma's 8 equipment, 7 scrolls and 4 Etc items kept its
    42 stored Use stacks in storage and listed 3 Etc items; before 2026-12-10: each tab back to UP_TO). started: kept for the callers (no longer changes anything).
    listed: the item ids of our standing store's rows (standing), its NX rows apart (nx): held for these rules, they come
    back to their tabs when the store closes."""
    mine = tab_counts(inv)
    for iid in listed:
        if _TAB_OF.get(int(iid) // 1_000_000) in mine:
            mine[_TAB_OF[int(iid) // 1_000_000]] += 1
    out, picked = [], set()
    # (first, every stored stack of a stackable we hold and list next, so the store lists all of it, not half; owner,
    #  2026-12-10: "when an account decides to list an item, it makes sure it gets all stacks of that item from the storage so it
    #  doesn't just half list". It joins the held stack: no new slot, so it doesn't count toward the rules below. One whose turn
    #  doesn't come (equipment, stars and NX fill the store) stays stored: owner, 2026-12-26, "not withdrawal use or etc item if
    #  your not going to list them"; OWNER_DECISIONS 338)
    held_ids = listed_next(inv, stored_tabs, fair, listed, nx)[0]
    for tab in TABS:
        for i, it in enumerate(stored_tabs.get(tab) or []):
            if it["item_id"] in held_ids and fair(it["item_id"], it.get("record")) is not None \
                    and not _held(it["item_id"], it.get("record")):   # (the hold list's never come out; gear: listable)
                out.append((tab, i, it["item_id"], it.get("units") or 1, fair(it["item_id"], it.get("record")), "rest"))
                picked.add((tab, i))
    need = GEAR_MIN - gear_count(inv, fair) - sum(1 for iid in listed if is_gear(iid))   # (our store listed them)
    if need > 0:
        rows = [(tab, i, it) for tab in TABS for i, it in enumerate(stored_tabs.get(tab) or [])
                if is_gear(it["item_id"]) and listable(it["item_id"], it.get("record"), fair)]
        rows.sort(key=lambda x: _priciest(fair(x[2]["item_id"], x[2].get("record"))) + (x[1],))
        # (the held ones our store wouldn't list, by tab, the first to store when a tab has no room: Counterfeits 2026-12-10
        #  19:00 held 4 NPC Blue Sauna Robes and 2 copies without a price among its 17 "equipment", so took 1 out, and
        #  listed 6 scrolls while an 830,000 Sai and a 325,000 Pan Lid stayed stored)
        dead = {tab: sorted(((pos, v) for pos, v in ((inv or {}).get(tab) or {}).items()
                             if is_gear(v[0]) and v[0] not in skip
                             and not listable(v[0], v[2] if len(v) > 2 else None, fair)),
                            key=lambda pv: _rank(fair, pv[1][0], pv[1][2] if len(pv[1]) > 2 else None) + (pv[0],))
                for tab in TABS}
        for tab, i, it in rows:
            if need <= 0:
                break
            if mine[tab] >= OVER:
                if not dead[tab] or (free is not None and free <= 0):
                    continue
                pos, v = dead[tab].pop(0)
                out.append((tab, pos, v[0], v[1], fair(v[0], v[2] if len(v) > 2 else None), "room"))
                mine[tab] -= 1
            out.append((tab, i, it["item_id"], it.get("units") or 1, fair(it["item_id"], it.get("record")), "gear"))
            picked.add((tab, i))
            mine[tab] += 1
            need -= 1
    # (ahead: the store's slots the kinds so far fill: what's held of them (any slot, as before) and what's taken out)
    ahead = gear_count(inv, fair) + sum(1 for iid in listed if is_gear(iid)) + sum(1 for x in out if x[5] == "gear")
    held_kind = dict.fromkeys(TAKE_ORDER, 0)
    for tab in TABS:
        for v in ((inv or {}).get(tab) or {}).values():
            if v[0] is not None and take_kind(v[0]) in held_kind:
                held_kind[take_kind(v[0])] += 1
    for iid in listed:
        if take_kind(int(iid)) in held_kind:
            held_kind[take_kind(int(iid))] += 1
    first = nx_slots(inv, fair, nx)   # (the NX: a slot an item, not a slot a stack)
    held_kind["NX"] = len(first)
    for kind in TAKE_ORDER:
        ahead += held_kind[kind]
        if ahead >= LIST_MIN:
            break
        rows = [(tab, i, it) for tab in TABS for i, it in enumerate(stored_tabs.get(tab) or [])
                if (tab, i) not in picked and take_kind(it["item_id"]) == kind and not _held(it["item_id"], it.get("record"))]
        # (the summoning sacks ahead of the scrolls, as in store.list_order: owner, 2026-12-11, decision 197)
        import trade_items
        rows.sort(key=lambda x: (not trade_items.is_sack(x[2]["item_id"]),) + _priciest(fair(x[2]["item_id"], x[2].get("record")))
                  + (TABS.index(x[0]), x[1]))
        for tab, i, it in rows:
            if ahead >= LIST_MIN:
                break
            if mine[tab] >= OVER or kind == "NX" and (it["item_id"] in first or not nx_slots({}, fair, [it["item_id"]])):
                continue
            if kind == "NX":
                first.add(it["item_id"])
            out.append((tab, i, it["item_id"], it.get("units") or 1, fair(it["item_id"], it.get("record")), "tabs"))
            mine[tab] += 1
            ahead += 1
    return out


def listed_next(inv, stored_tabs, fair, listed=(), nx=()):
    """What our store would list next, its LIST_MIN slots by store.list_order (equipment and stars, NX, the Use tab's, Etc; in
    each the dearest first) out of all that's held, in our standing store (listed, nx: to_take's) and stored: (the item ids of the
    held stackables among them, {(tab, index)} of the stored ones). The NX held take a slot an item (nx_slots); a stored stack
    of a stackable we hold joins it: no slot of its own."""
    import trade_items
    held_nx = nx_slots(inv, fair, nx)
    place = lambda iid, f: ((("gear",) + TAKE_ORDER).index(take_kind(iid)), not trade_items.is_sack(iid), -(f or 0))   # noqa: E731
    rows = [((1 + TAKE_ORDER.index("NX"), True, -fair(i)), 0, i) for i in held_nx]
    rows += [(place(int(i), fair(int(i))), 0, int(i)) for i in listed if take_kind(int(i)) != "NX"]
    held = set(held_nx)
    for tab in TABS:
        for v in ((inv or {}).get(tab) or {}).values():
            rec = v[2] if len(v) > 2 else None
            if v[0] is None or take_kind(v[0]) == "NX" or _held(v[0], rec) or fair(v[0], rec) is None:
                continue
            rows.append((place(v[0], fair(v[0], rec)), 0, v[0]))
            if not is_gear(v[0]):
                held.add(v[0])
    for tab in TABS:
        for i, it in enumerate(stored_tabs.get(tab) or []):
            iid, rec = it["item_id"], it.get("record")
            if iid in held or _held(iid, rec) or fair(iid, rec) is None or take_kind(iid) == "NX" and not nx_slots({}, fair, [iid]):
                continue
            rows.append((place(iid, fair(iid, rec)), 1, (tab, i)))
    top = sorted(rows, key=lambda r: r[:2])[:LIST_MIN]
    return {r[2] for r in top if r[1] == 0 and r[2] in held}, {r[2] for r in top if r[1] == 1}


SWAP_MAX = 30   # swaps in one trip at most (each a put and a take, ~8 s)


def to_swap(inv, stored_tabs, fair, skip=()):
    """[(tab, slot, item_id, fair, index, stored_item_id, stored_fair)]: storage reorganized, the counts kept: in each
    tab, what belongs in storage the most (_store_first: the cheapest stackables, then equipment and star and bullet sets)
    put in for what belongs there the least, taken out, while the one held belongs there more (owner, 2026-12-09 23:31:
    "when you are at storage, you don't just put in but you reorganize to get to the 15 slots. so you can withdrawl what
    doesn't belong there the most. so in brahma situation he should withdrawl steelies and stars and put in expensive
    scrolls as a priority"). A stackable comes out only when our store would list it next (listed_next; owner, 2026-12-26: "not
    withdrawal use or etc item if your not going to list them"). index: in that tab's stored list as it stands."""
    out, next_ = [], listed_next(inv, stored_tabs, fair)[1]
    for tab in TABS:   # (equipment our store wouldn't list belongs there before any it would: _rank, decision 172)
        # (the hold list's: never taken out, and stored by to_store, not swapped in)
        held = sorted(((_rank(fair, v[0], v[2] if len(v) > 2 else None), pos, v)
                       for pos, v in (inv.get(tab) or {}).items()
                       if v[0] not in skip and not _held(v[0], v[2] if len(v) > 2 else None)), key=lambda x: x[0] + (x[1],))
        kept = sorted(((_rank(fair, it["item_id"], it.get("record")), i, it)
                       for i, it in enumerate(stored_tabs.get(tab) or [])
                       if not _held(it["item_id"], it.get("record")) and (is_gear(it["item_id"]) or (tab, i) in next_)),
                      key=lambda x: x[0] + (-x[1],), reverse=True)
        for (kh, pos, v), (ks, i, it) in zip(held, kept):
            if not kh < ks:
                break
            out.append((tab, pos, v[0], fair(v[0], v[2] if len(v) > 2 else None), i, it["item_id"],
                        fair(it["item_id"], it.get("record"))))
    return out


def full_tab():
    """A 30-slot tab full now, our open store's rows counted (traders.note_held: they come back to it when the store
    closes), while storage has a free slot (or its size isn't known): our standing store is closed for storage then
    (task_runner), since storage runs only with no store up and a full tab gets no buy order for it; else None.
    shortcut: closes even when everything there is equipment and stars kept for the store (nothing stored then), at most
    every FULL_CLOSE_S; look at the inventory first if that happens."""
    import storage
    import traders
    full = [t for t, n in (traders.STATUS.get("tabs") or {}).items() if n >= TAB_FULL]
    if not full:
        return None
    d = storage.contents()
    if d.get("slots") and storage.used(d) >= d["slots"]:
        return None
    return full[0]


def misplaced(inv, stored_tabs, skip=()):
    """The tabs with equipment or a star or bullet set in storage while a stackable we may store is held there: a trip
    of its own to swap them (to_swap); other swaps only when at storage anyway."""
    return [t for t in TABS if any(is_gear(it["item_id"]) for it in stored_tabs.get(t) or [])
            and any(not is_gear(v[0]) and v[0] not in skip for v in (inv.get(t) or {}).values())]


def best_stored(inv, stored_tabs, fair):
    """How many of the LIST_MIN things our store would list next lie in storage (listed_next; OWNER_DECISIONS 326)."""
    return len(listed_next(inv, stored_tabs, fair)[1])


def plan(listing, inv=None, fair=None, d=None, listed=(), nx=()):
    """("store" | "take" | "swap", [steps]) for now, or (None, []): see to_store / to_take / to_swap (listing: our store
    is set up next; listed, nx: our standing store's rows, standing, the NX ones apart). A swap is a trip of its own when stars lie stored while
    stackables are held (misplaced), or, before our store is set up, when what it would list first lies there (best_stored)."""
    import storage
    inv = storage._inventory() if inv is None else inv
    if inv is None:
        return None, []
    fair = fair or fair_of()
    d = d or storage.contents()
    free = None if not d.get("slots") else d["slots"] - storage.used(d)
    puts = to_store(inv, fair, storage.refused(), free, keep=LIST_MIN if listing else 0,
                    keep_gear=GEAR_MIN if listing else 0)
    if puts:
        return "store", puts
    if listing and storage.used(d):
        takes = to_take(inv, d["tabs"], fair, free=free, skip=storage.refused(), listed=listed, nx=nx)
        if takes:
            return "take", takes
    if storage.used(d) and (misplaced(inv, d["tabs"], storage.refused()) or (listing and best_stored(inv, d["tabs"], fair))):
        swaps = to_swap(inv, d["tabs"], fair, storage.refused())
        if swaps:
            return "swap", swaps
    return None, []


def short(hwnd):
    """How many items the storage step would take out to fill our standing store's next listing: to_take's "gear" and
    "tabs" steps, the store's unsold rows counted as held (standing). Over 0, a relist the runner does by itself goes by
    way of storage (task_runner), not closed and opened again with the inventory alone (owner, 2026-12-15: "have relists go
    to storage anytime it's short of 18"; OWNER_DECISIONS 235). Only the rest of a stack we hold stored ("rest"): not
    short. 0 too when it can't be told, or while a failed trip is waited out (RETRY_S): the quick relist then."""
    import storage
    try:
        d, inv = storage.contents(), storage._inventory()
        if inv is None or not storage.used(d) or time.time() < _RETRY_AT[0]:
            return 0
        listed = standing(hwnd)
        if listed is None or listed == "?":
            return 0
        nx = nx_ids()   # (its NX rows no equipment: counted apart)
        free = None if not d.get("slots") else d["slots"] - storage.used(d)
        steps = to_take(inv, d["tabs"], fair_of(), free=free, skip=storage.refused(),
                        listed=[i for i in listed if int(i) not in nx], nx=[i for i in listed if int(i) in nx])
        return sum(1 for st in steps if st[5] in ("gear", "tabs"))
    except Exception:   # noqa: BLE001  (never in the way of a relist)
        return 0


def _swap_one(hwnd, d, inv, fair, log):
    """The first of to_swap's swaps: the one held put in and the stored one taken out (the take first when storage is
    full). False: none left."""
    import storage
    pairs = to_swap(inv, d["tabs"], fair, storage.refused())
    if not pairs:
        return False
    tab, pos, _, _, i, sid, _ = pairs[0]
    if d.get("slots") and storage.used(d) >= d["slots"]:
        storage.take_at(hwnd, tab, i, log)
        storage.put_slot(hwnd, tab, pos, log)
        return True
    if not storage.put_slot(hwnd, tab, pos, log):
        return True   # (the game won't store it: remembered, skipped from now; the next pair)
    # (the stored one again by its item and the least place in storage of its copies: the list moved with the put)
    rows = storage.contents()["tabs"].get(tab) or []
    cands = [(_rank(fair, sid, it.get("record")), k) for k, it in enumerate(rows) if it["item_id"] == sid]
    if cands:
        storage.take_at(hwnd, tab, max(cands)[1], log)
    return True


def _note(on):
    """The heartbeat's note (the Buyers tab: "doing storage") on or off, told at once."""
    try:
        import traders
        if traders.account() is None:
            return
        if on:
            traders.STATUS["note"] = DOING
        elif traders.STATUS.get("note") == DOING:
            traders.STATUS["note"] = None
        traders.beat_now()
    except Exception:   # noqa: BLE001
        pass


def tick(hwnd, log=print, listing=False, stop=None):
    """Store or take out now if the rules say so (listing: our store is about to be set up). stop(): a buy order waits:
    the window closed and back at once. Returns (kind, steps done) or None (nothing to do)."""
    import storage
    if not _REPORTED[0]:   # (once a runner start, trip or not: what's stored, the hold list's marked by record_items; owner,
        #                    2026-12-17: "illusionist has WG 1 in storage. why isn't that recorded": only trips reported)
        _REPORTED[0] = True
        storage.report(log)
    if time.time() < _RETRY_AT[0]:
        return None
    kind, steps = plan(listing)
    listed, nx = (), ()
    if kind == "take":   # (our store standing from before this runner: its rows counted, no trip for nothing)
        listed = standing(hwnd)
        if listed == "?":
            log("=== storage: a take planned, but our store stands and its rows aren't known: left till it closes")
            return None   # (the runner takes the standing store over next, store.open_own; no tick while it stands)
        listed = listed or ()
        if listed:
            nx = nx_ids()   # (its NX rows no equipment: nx_ids; counted apart)
            nx = [i for i in listed if int(i) in nx]
            listed = [i for i in listed if int(i) not in nx]
            kind, steps = plan(listing, listed=listed, nx=nx)
    if not kind:
        return None
    if kind == "swap" and listing and standing(hwnd) is not None:   # (our store stands from before this runner, its rows not
        return None   #  in the bag: taken over next as for a take above, the swap before its next set-up)
    inv0 = storage._inventory()
    fair = fair_of()
    mine, gear = tab_counts(inv0), gear_count(inv0, fair) + sum(1 for iid in listed if is_gear(iid))
    room = sum(1 for st in steps if st[5] == "room") if kind == "take" else 0
    fill = kind == "take" and any(st[5] == "tabs" for st in steps)   # (the four tabs' rule, each back to UP_TO)
    why = ("; ".join([f"{t}: equipment or star sets stored while stackables are held"
                      for t in misplaced(inv0, storage.contents()["tabs"], storage.refused())]
                     + [f"{n} of the {LIST_MIN} our store would list first are stored"
                        for n in [best_stored(inv0, storage.contents()["tabs"], fair) if listing else 0] if n])
           + ": swapped") if kind == "swap" else \
        ", ".join(f"{t} {mine[t]}" for t in TABS) + f" ({OVER + 1} or more: down to {DOWN_TO}" \
        + (f", {LIST_MIN} and {GEAR_MIN} equipment and stars kept for our store" if listing else "") + ")" \
        if kind == "store" else \
        "; ".join(([f"the rest of {len([st for st in steps if st[5] == 'rest'])} stacks we list"]
                   if any(st[5] == "rest" for st in steps) else [])
                  + ([f"{gear} equipment and stars held that our store would list"
                      + (f" ({sum(1 for iid in listed if is_gear(iid))} in our standing store)" if listed else "")
                      + f" (under {GEAR_MIN}): the dearest stored out" + (f", {room} it wouldn't (NPC, no price) stored for room" if room else "")]
                   if any(st[5] == "gear" for st in steps) else [])
                  + ([f"{sum(mine.values())} items in the four tabs and {len(nx_slots(inv0, fair, nx))} NX to list, {storage.used()} stored: "
                      f"the Use tab, then Etc out, each while it and the kinds before it (the NX too; held and in our store) are "
                      f"short of {LIST_MIN}, the dearest first"] if fill else []))
    log(f"=== storage: {kind} {len(steps)} ({why})")
    if stop and stop():
        log("  a buy order waits: storage later")
        return None
    _note(True)
    done, started, swapped, cut, down, took = 0, set(), 0, False, 0, 0
    try:
        storage.open_window(hwnd, log, stop=stop)
        while kind != "swap":
            if stop and stop():
                log("  a buy order waits: storage left for now")
                cut = True
                break
            d = storage.contents()
            inv = storage._inventory()
            if inv is None:
                break
            if kind == "store":
                free = None if not d.get("slots") else d["slots"] - storage.used(d)
                started |= {s[0] for s in steps}
                steps = to_store(inv, fair, storage.refused(), free, started, keep=LIST_MIN if listing else 0,
                                 keep_gear=GEAR_MIN if listing else 0)
                if not steps:
                    if free == 0:
                        log(f"  storage full ({d['slots']} slots): no more stored")
                    break
                tab, pos = steps[0][:2]
                done += bool(storage.put_slot(hwnd, tab, pos, log))
            else:
                free = None if not d.get("slots") else d["slots"] - storage.used(d)
                steps = to_take(inv, d["tabs"], fair, started=fill, free=free, skip=storage.refused())
                if not steps:
                    break
                tab, i = steps[0][:2]
                if steps[0][5] == "room":   # (a held one our store wouldn't list, stored to make room: decision 172)
                    storage.put_slot(hwnd, tab, i, log)
                    continue
                storage.take_at(hwnd, tab, i, log)
                done += 1
        # (at storage anyway, not about to list and not taking out: every tab over DOWN_TO stored down to it, the cheapest
        # first, rather than swapped one for one: a buyer's swap at 25 came straight back at its next buy, 5 scrolls out and
        # in again within 2 minutes (owner, 2026-12-10: "Yes, fix both": "while at storage, if a tab holds more than 15,
        # store it down to 15 instead of trading one for one; take things out only when the tab is at 15 or fewer"))
        for _ in range(4 * DOWN_TO):
            if cut or listing or kind == "take":
                break
            if stop and stop():
                log("  a buy order waits: storage left for now")
                cut = True
                break
            d, inv = storage.contents(), storage._inventory()
            if inv is None:
                break
            free = None if not d.get("slots") else d["slots"] - storage.used(d)
            more = to_store(inv, fair, storage.refused(), free, started=TABS)
            if not more:
                break
            put = bool(storage.put_slot(hwnd, *more[0][:2], log))
            done += put if kind == "store" else 0
            down += put
        # (a seller about to list that came to store: what it holds short of GEAR_MIN equipment and star sets taken out
        # in the same trip, so its store opens with them (owner, 2026-12-10: "if you are going to list a shop and you can
        # have 18 equipment items but some are in your storage, you are going to the storage then getting them right to
        # list"); a trip of its own did only this before, the next time the store was set up)
        for _ in range(GEAR_MIN + len(TABS) * UP_TO):
            if cut or not listing or kind != "store":
                break
            if stop and stop():
                log("  a buy order waits: storage left for now")
                cut = True
                break
            d, inv = storage.contents(), storage._inventory()
            if inv is None:
                break
            free = None if not d.get("slots") else d["slots"] - storage.used(d)
            more = to_take(inv, d["tabs"], fair, free=free, skip=storage.refused())
            if not more:
                break
            if more[0][5] == "room":
                storage.put_slot(hwnd, *more[0][:2], log)
                continue
            storage.take_at(hwnd, *more[0][:2], log)
            took += 1
        # (at storage: reorganized, what belongs there the most in for what belongs there the least, to_swap; after the
        # above, a buyer's tabs are at DOWN_TO or under, so what's taken out stays out)
        while not cut and swapped < SWAP_MAX:
            if stop and stop():
                log("  a buy order waits: storage left for now")
                break
            d, inv = storage.contents(), storage._inventory()
            if inv is None or not _swap_one(hwnd, d, inv, fair, log):
                break
            swapped += 1
    except storage.Failed as e:
        cut = bool(stop and stop())
        if not cut:
            _RETRY_AT[0] = time.time() + RETRY_S
        log(f"  storage: {e}" + ("" if cut else f" (tried again in {RETRY_S // 60} min)"))
    except Exception as e:   # noqa: BLE001  (storage never stops the runner)
        log(f"  storage: {type(e).__name__}: {e}")
    finally:
        try:
            storage.close_window(hwnd, log)
        except Exception as e:   # noqa: BLE001
            log(f"  storage: closing: {type(e).__name__}: {e}")
        _note(False)
        storage.report(log)
        try:   # (a stock read from before is out of date now: store.count_listable reads it again)
            os.remove(os.path.join(storage.sr.ROOT, "logs", "store_preread.json"))
        except OSError:
            pass
    log(f"=== storage: {done} {'stored' if kind == 'store' else 'taken out'}"
        + (f", {down} stored to bring a tab down to {DOWN_TO} while there" if down and kind != "store" else "")
        + (f", {took} taken out (equipment and star sets for our store, up to {GEAR_MIN})" if took else "")
        + (f", {swapped} swapped (stackables and the cheapest in, equipment, stars and the dearest out)" if swapped else "")
        + f"; {storage.used()} of {storage.contents().get('slots') or '?'} slots used")
    time.sleep(0.2)
    return kind, done + swapped + took

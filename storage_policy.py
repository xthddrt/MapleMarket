"""When to put items into storage and take them out, storage.py doing it (owner, 2026-12-09 and later; OWNER_DECISIONS 141,
142, 171, 326, 338). Each character goes by its own slots and storage alone. The buyer stores while it waits with no order,
the seller before it sets its store up (storage first, then the store); a standing store is closed for it when a tab is
full (full_tab) or at a relist (below).

For each of the Equip, Use, Set-up and Etc tabs, counted in slots (a stack is one) by the game server's data
(packet_shop's inventory):
  - what is on the owner's hold list or waits for the owner's OK to be sold (_held) is stored whatever the tab holds, and
    never taken out;
  - store when it holds over OVER, down to DOWN_TO (to_store: in what order, and what a seller about to list keeps);
  - take out only before listing our store: what it is short of (to_take); and swap, one in for one out (to_swap), when at
    storage anyway, or in a trip of its own (misplaced; before listing also best_stored).
A relist goes this way too: our store closed, these steps, then a new store in another room (OWNER_DECISIONS 299).
Items the game won't store (storage.refused) are skipped; a stackable with no known fair goes last of its kind either way.
Every step can be cut short by a buy order (stop()), the window closed first; the plan is made again from the game
server's data after each step.
"""
import os
import time
from collections import Counter

OVER = 20          # a tab over this (21 or more slots: under 10 free of its 30) is stored down, and nothing taken out
#                    fills it past this: a tab nearly full has no room for buy orders (owner, 2026-12-10; OWNER_DECISIONS 171)
TAB_FULL = 30      # a 30-slot tab (Equip, Use, Etc) this full takes no buy order for it (central_server.TAB_SLOTS)
FULL_CLOSE_S = 1800   # our standing store closed for storage at most this often (full_tab)
DOWN_TO = 15
LIST_MIN = 18      # before listing, a kind is taken out while what's held of it and the kinds before it is under this
#                    (to_take); storing leaves a seller this many in the four tabs
UP_TO = 25         # (only bounds the take-outs of a store trip: tick)
GEAR_MIN = 18      # equipment and star and bullet sets a seller about to list holds: the store's first pick (store.list_order)
TABS = ("equip", "use", "setup", "etc")
DOING = "doing storage"   # the heartbeat's note meanwhile (the Buyers tab's status line)
RETRY_S = 600             # a trip that failed (no window, no walk; not a buy order's cut) isn't tried again for this long
_RETRY_AT = [0.0]
_REPORTED = [False]       # (this runner has sent what's stored once: tick)


def tab_counts(inv):
    return {t: len((inv or {}).get(t) or {}) for t in TABS}


def _rec(v):
    """An inventory slot's equipment record (its third value), or None."""
    return v[2] if len(v) > 2 else None


def _free(d):
    """The free slots of the storage d (storage.contents), or None: its size isn't known."""
    import storage
    return None if not d.get("slots") else d["slots"] - storage.used(d)


def is_gear(item_id):
    """A piece of equipment or a star or bullet set (trade_items.RECHARGE): the store's first pick, each its own slot."""
    import trade_items
    return item_id is not None and (int(item_id) // 1_000_000 == 1 or int(item_id) // 10000 in trade_items.RECHARGE)


def listable(item_id, record, fair):
    """True for equipment or a star or bullet set our store would list: its fair known and not on the owner's hold list
    (no NPC line since OWNER_DECISIONS 177). GEAR_MIN counts only these, and the others are stored first (172: Counterfeits
    2026-12-10 held 17, 6 of them not listable, so it took 1 out and listed scrolls with dear pieces stored)."""
    import store
    if not is_gear(item_id) or store.on_hold(item_id, record):
        return False
    return fair(item_id, record) is not None


def gear_count(inv, fair=None):
    """The equipment and star and bullet sets held; with fair, only the ones our store would list (listable)."""
    return sum(1 for t in TABS for v in ((inv or {}).get(t) or {}).values()
               if is_gear(v[0]) and (fair is None or listable(v[0], _rec(v), fair)))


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
    while its store stood); None when no store of ours stands. "?": it stands but its rows aren't known. The rows it opened
    with (store_policy.OPEN_ROWS), less the units sold since (STORE_SALES), row by row. to_take counts them as held: the walk
    to storage closes the store (room_mover.clear_leftovers) and they come back to the inventory, so without them a restart
    walked there for nothing (Counterfeits 2026-12-10: "take 12" planned, 0 taken; OWNER_DECISIONS 175). shortcut: sales made
    while no runner recorded them aren't subtracted (a store counted fuller than it is: a take put off to the store's next
    setup)."""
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
    except Exception:   # noqa: BLE001  (no look at the screen: no store counted)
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


def _feed():
    """The server's feed by item id, {} when it can't be had."""
    try:
        import buyer
        return buyer.feed() or {}
    except Exception:   # noqa: BLE001
        return {}


def nx_ids(feed=None):
    """The NX items' ids by the feed (pricing.kind_of: its group NX or Pet): an NX piece's id looks like equipment's (1xxxxxx),
    so a standing store's NX rows are left out of to_take's listed, else they count as equipment our store lists and too
    little comes out of storage (Brahma 2026-12-11; OWNER_DECISIONS 196)."""
    if feed is None:
        feed = _feed()
    import pricing
    return {int(i) for i, r in feed.items() if isinstance(r, dict) and pricing.kind_of(r) == "NX"}


def fair_of(feed=None):
    """unit fair(item_id, record=None): what our store would list one at (the order its slots are given in, store.list_order):
    an equipment copy by its stats (store.equip_fair), else the item's by the feed (pricing.store_fair); None: not known."""
    import pricing
    if feed is None:
        feed = _feed()

    def fair(item_id, record=None):
        if record is not None and item_id // 1_000_000 == 1:
            try:
                import store
                p = store.equip_fair(item_id, record)   # (the record itself: given its stats, equip_fair gives None)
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
    first pick (owner, 2026-12-09; OWNER_DECISIONS 144); of those, the ones our store wouldn't list (ok False: not listable)
    before the rest; each the lowest unit fair first, as our store lists the dearest (326). An NX item in these tabs
    (trade_items.NX_LIKE) after the other stackables: listed before them (338)."""
    return ({"gear": 2, "NX": 1}.get(take_kind(item_id), 0), bool(ok) or not is_gear(item_id)) + _cheapest(f)


def _rank(fair, item_id, record=None):
    """_store_first of an item as held or stored (record: an equipment copy's, priced and judged by its stats)."""
    return _store_first(item_id, fair(item_id, record), listable(item_id, record, fair))


def _held(item_id, record=None):
    """On the owner's hold list, or waiting for the owner's OK to be sold (store.on_hold): always stored, whatever the tab
    holds, and never taken out (owner, 2026-12-17; OWNER_DECISIONS 268). The Deco tab's (the IN ring, the CS scepter) stay in
    the bag: the Storage Keeper's window has no Deco tab."""
    import store
    return store.on_hold(item_id, record)


def to_store(inv, fair, skip=(), free=None, started=(), keep=0, keep_gear=0):
    """[(tab, slot, item_id, units, fair)] to put in, in order: every held one (_held) first, then every tab over OVER
    (or in `started`: being stored down already) down to DOWN_TO, the stackables first, then equipment and star and
    bullet sets, each its lowest unit fair first (_store_first); free: the storage's free slots (None: not known); keep: the
    four tabs together keep this many (a seller about to list: LIST_MIN); keep_gear: the equipment and star and bullet
    sets kept (a seller about to list: GEAR_MIN), even if the tab stays over DOWN_TO then, counting only what our store
    would list (listable)."""
    held = [(tab, pos, v[0], v[1], fair(v[0], _rec(v))) for tab in TABS
            for pos, v in ((inv or {}).get(tab) or {}).items()
            if v[0] is not None and v[0] not in skip and _held(v[0], _rec(v))]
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
        rows = [(pos, v, _rec(v)) for pos, v in (inv.get(tab) or {}).items()
                if v[0] not in skip and (tab, pos) not in put]
        for pos, v, rec in rows:
            rank[tab, pos] = _rank(fair, v[0], rec)
        rows.sort(key=lambda r: rank[tab, r[0]] + (r[0],))
        took = 0
        for pos, v, rec in rows:
            if took >= n - DOWN_TO:
                break
            if listable(v[0], rec, fair):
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
    """"gear" (equipment, star and bullet sets), "NX" (trade_items.NX_LIKE; with its tab given, the Deco and Cash tabs' too:
    a Deco id looks like equipment's), "use" (the Use tab's other items: the scrolls and the rest) or "other" (Etc and
    Set-up): the store's kinds and to_take's."""
    import trade_items
    if int(item_id) // 10000 in trade_items.RECHARGE:
        return "gear"
    if tab in ("deco", "cash") or item_id in trade_items.NX_LIKE:
        return "NX"
    if is_gear(item_id):
        return "gear"
    return "use" if int(item_id) // 1_000_000 == 2 else "other"


def to_take(inv, stored_tabs, fair, free=None, skip=(), listed=(), nx=()):
    """[(tab, index, item_id, units, fair, why)] to take out before listing, in order (index: in that tab's stored list as
    it stands). why, the rule, in turn:
      - "rest": the stored stacks of what we hold and list next;
      - "gear": holding under GEAR_MIN equipment and star and bullet sets our store would list (listable), the stored
        listable ones, the dearest first, up to it (OWNER_DECISIONS 142, 172, 326). Where the tab is at OVER already, a held one
        our store wouldn't list is stored first: "room", not a take but a put, index the held slot;
      - "tabs": a stored NX item (only trade_items.NX_LIKE can be), then the Use tab's items, then the Etc and
        Set-up items (338), each the dearest first (326), a kind only while what's held of it and of the kinds before it is
        under LIST_MIN (189); the NX held or in our standing store take a slot an item (nx_slots).
    free: storage's free slots (None: not known); skip: what the game won't store; listed: the item ids of our standing
    store's rows (standing), its NX rows apart (nx): held for these rules, they come back to their tabs when the store
    closes."""
    mine = tab_counts(inv)
    for iid in listed:
        tab = _TAB_OF.get(int(iid) // 1_000_000)
        if tab in mine:
            mine[tab] += 1
    out, picked = [], set()
    # (every stored stack of a stackable we hold and list next, so the store lists all of it, not half (owner, 2026-12-10). It
    #  joins the held stack: no new slot, so it doesn't count toward the rules below. One whose turn doesn't come stays
    #  stored; OWNER_DECISIONS 338)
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
                if listable(it["item_id"], it.get("record"), fair)]
        rows.sort(key=lambda x: _priciest(fair(x[2]["item_id"], x[2].get("record"))) + (x[1],))
        # (the held ones our store wouldn't list, by tab, the first to store when a tab has no room)
        dead = {tab: sorted(((pos, v) for pos, v in ((inv or {}).get(tab) or {}).items()
                             if is_gear(v[0]) and v[0] not in skip and not listable(v[0], _rec(v), fair)),
                            key=lambda pv: _rank(fair, pv[1][0], _rec(pv[1])) + (pv[0],))
                for tab in TABS}
        for tab, i, it in rows:
            if need <= 0:
                break
            if mine[tab] >= OVER:
                if not dead[tab] or (free is not None and free <= 0):
                    continue
                pos, v = dead[tab].pop(0)
                out.append((tab, pos, v[0], v[1], fair(v[0], _rec(v)), "room"))
                mine[tab] -= 1
            out.append((tab, i, it["item_id"], it.get("units") or 1, fair(it["item_id"], it.get("record")), "gear"))
            picked.add((tab, i))
            mine[tab] += 1
            need -= 1
    # (ahead: the store's slots the kinds so far fill: what's held of them and what's taken out)
    ahead = gear_count(inv, fair) + sum(1 for iid in listed if is_gear(iid)) + sum(1 for x in out if x[5] == "gear")
    held_kind = Counter(take_kind(v[0]) for tab in TABS for v in ((inv or {}).get(tab) or {}).values() if v[0] is not None)
    held_kind.update(take_kind(int(iid)) for iid in listed)
    first = nx_slots(inv, fair, nx)   # (the NX: a slot an item, not a slot a stack)
    held_kind["NX"] = len(first)
    for kind in TAKE_ORDER:
        ahead += held_kind[kind]
        if ahead >= LIST_MIN:
            break
        rows = [(tab, i, it) for tab in TABS for i, it in enumerate(stored_tabs.get(tab) or [])
                if (tab, i) not in picked and take_kind(it["item_id"]) == kind and not _held(it["item_id"], it.get("record"))]
        # (the summoning sacks ahead of the scrolls, as in store.list_order; OWNER_DECISIONS 197)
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
    held = nx_slots(inv, fair, nx)
    place = lambda iid, f: ((("gear",) + TAKE_ORDER).index(take_kind(iid)), not trade_items.is_sack(iid), -(f or 0))   # noqa: E731
    rows = [((1 + TAKE_ORDER.index("NX"), True, -fair(i)), 0, i) for i in held]
    rows += [(place(int(i), fair(int(i))), 0, int(i)) for i in listed if take_kind(int(i)) != "NX"]
    for tab in TABS:
        for v in ((inv or {}).get(tab) or {}).values():
            rec = _rec(v)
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
    put in for what belongs there the least, taken out, while the one held belongs there more (owner, 2026-12-09;
    OWNER_DECISIONS 145). A stackable comes out only when our store would list it next (listed_next; 338). index: in that tab's
    stored list as it stands."""
    out, next_ = [], listed_next(inv, stored_tabs, fair)[1]
    for tab in TABS:   # (equipment our store wouldn't list belongs there before any it would: _rank)
        # (the hold list's: never taken out, and stored by to_store, not swapped in)
        held = sorted(((_rank(fair, v[0], _rec(v)), pos, v)
                       for pos, v in (inv.get(tab) or {}).items()
                       if v[0] not in skip and not _held(v[0], _rec(v))), key=lambda x: x[0] + (x[1],))
        kept = sorted(((_rank(fair, it["item_id"], it.get("record")), i, it)
                       for i, it in enumerate(stored_tabs.get(tab) or [])
                       if not _held(it["item_id"], it.get("record")) and (is_gear(it["item_id"]) or (tab, i) in next_)),
                      key=lambda x: x[0] + (-x[1],), reverse=True)
        for (kh, pos, v), (ks, i, it) in zip(held, kept):
            if not kh < ks:
                break
            out.append((tab, pos, v[0], fair(v[0], _rec(v)), i, it["item_id"],
                        fair(it["item_id"], it.get("record"))))
    return out


def full_tab():
    """A 30-slot tab full now, our open store's rows counted (traders.note_held: they come back to it when the store
    closes), while storage has a free slot (or its size isn't known): our standing store is closed for storage then
    (task_runner), since storage runs only with no store up and a full tab gets no buy order for it; else None.
    shortcut: closes even when nothing there would be stored (storage.refused), at most every FULL_CLOSE_S; look at the
    inventory first if that happens."""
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
    of its own to swap them (to_swap); other swaps when at storage anyway, or before our store is set up (best_stored)."""
    return [t for t in TABS if any(is_gear(it["item_id"]) for it in stored_tabs.get(t) or [])
            and any(not is_gear(v[0]) and v[0] not in skip for v in (inv.get(t) or {}).values())]


def best_stored(inv, stored_tabs, fair):
    """How many of the LIST_MIN things our store would list next lie in storage (listed_next; OWNER_DECISIONS 326)."""
    return len(listed_next(inv, stored_tabs, fair)[1])


def plan(listing, inv=None, fair=None, d=None, listed=(), nx=()):
    """("store" | "take" | "swap", [steps]) for now, or (None, []): see to_store / to_take / to_swap (listing: our store
    is set up next; listed, nx: our standing store's rows, standing, the NX ones apart). A swap is a trip of its own when
    equipment or stars lie stored while stackables are held (misplaced), or, before our store is set up, when what it would
    list first lies there (best_stored)."""
    import storage
    inv = storage._inventory() if inv is None else inv
    if inv is None:
        return None, []
    fair = fair or fair_of()
    d = d or storage.contents()
    free = _free(d)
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
    "tabs" steps, the store's unsold rows counted as held (standing). Over 0, a relist the runner does by itself is the
    full one, not the quick one (task_runner; OWNER_DECISIONS 235); the storage step runs after either (299).
    Only the rest of a stack we hold stored ("rest"): not short. 0 too when it can't be told, or while a failed trip is
    waited out (RETRY_S): the quick relist then."""
    import storage
    try:
        d, inv = storage.contents(), storage._inventory()
        if inv is None or not storage.used(d) or time.time() < _RETRY_AT[0]:
            return 0
        listed = standing(hwnd)
        if listed is None or listed == "?":
            return 0
        nx = nx_ids()   # (its NX rows no equipment: counted apart)
        steps = to_take(inv, d["tabs"], fair_of(), free=_free(d), skip=storage.refused(),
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
    the window closed and back at once. Returns (kind, steps done) or None (no trip)."""
    import storage
    if not _REPORTED[0]:   # (once a runner start: else only trips report what's stored)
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
    fill = kind == "take" and any(st[5] == "tabs" for st in steps)   # (the kinds after the equipment)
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
                free = _free(d)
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
                steps = to_take(inv, d["tabs"], fair, free=_free(d), skip=storage.refused())
                if not steps:
                    break
                tab, i = steps[0][:2]
                if steps[0][5] == "room":   # (a held one our store wouldn't list, stored to make room)
                    storage.put_slot(hwnd, tab, i, log)
                    continue
                storage.take_at(hwnd, tab, i, log)
                done += 1
        # (at storage anyway, not about to list and not taking out: every tab over DOWN_TO stored down to it, the cheapest
        # first, rather than swapped one for one: Counterfeits 2026-12-10, one buy after a swap, stored again
        # all 5 scrolls it had taken out (OWNER_DECISIONS 151))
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
            more = to_store(inv, fair, storage.refused(), _free(d), started=TABS)
            if not more:
                break
            put = bool(storage.put_slot(hwnd, *more[0][:2], log))
            done += put if kind == "store" else 0
            down += put
        # (a seller about to list that came to store: what its store is short of taken out in the same trip, equipment and
        # star sets first (owner, 2026-12-10; OWNER_DECISIONS 152))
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
            more = to_take(inv, d["tabs"], fair, free=_free(d), skip=storage.refused())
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

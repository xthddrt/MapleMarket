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

So, for each of those tabs of this character, counted in slots by the game server's data (packet_shop's inventory):
  - store when it holds over OVER (26 or more): down to DOWN_TO in that tab, the highest unit fair first (an equipment
    copy at its own stats'); a seller about to list keeps LIST_MIN in the four tabs together for its store;
  - take out only before listing our store, holding under LIST_MIN in the four tabs together with something stored:
    each tab back up to UP_TO, the lowest unit fair first.
Items the game won't store (storage.refused) are skipped; a fair not known goes last either way. Every step can be cut
short by a buy order (stop()), the window closed first; the plan is made again from the game server's data after each
step.
"""
import os
import time

OVER = 25          # a tab over this (26 or more slots) is stored down
DOWN_TO = 15
LIST_MIN = 18      # under this many in the four tabs, before listing: take out (and storing leaves a seller this many)
UP_TO = 25
TABS = ("equip", "use", "setup", "etc")
DOING = "doing storage"   # the heartbeat's note meanwhile (the Buyers tab's status line)
RETRY_S = 600             # a trip that failed (no window, no walk; not a buy order's cut) isn't tried again for this long
_RETRY_AT = [0.0]


def tab_counts(inv):
    return {t: len((inv or {}).get(t) or {}) for t in TABS}


def fair_of(feed=None):
    """unit fair(item_id, record=None): an equipment copy at its stats' fair (store.equip_fair), else the item's fair by
    the feed; None: not known."""
    if feed is None:
        try:
            import buyer
            feed = buyer.feed() or {}
        except Exception:   # noqa: BLE001
            feed = {}

    def fair(item_id, record=None):
        if record is not None and item_id // 1_000_000 == 1:
            try:
                import packet_shop
                import store
                p = store.equip_fair(item_id, packet_shop.copy_stats(record))
                if p:
                    return float(p)
            except Exception:   # noqa: BLE001
                pass
        row = feed.get(item_id) or {}
        f = row.get("fair") if isinstance(row, dict) else None
        return float(f) if f else None
    return fair


def _priciest(f):
    return (f is None, -(f or 0))


def _cheapest(f):
    return (f is None, f or 0)


def to_store(inv, fair, skip=(), free=None, started=(), keep=0):
    """[(tab, slot, item_id, units, fair)] to put in, in order: every tab over OVER (or in `started`: being stored down
    already) down to DOWN_TO, its highest unit fair first; free: the storage's free slots (None: not known); keep: the
    four tabs together keep this many (a seller about to list: LIST_MIN), the dearest stored first."""
    mine, out = tab_counts(inv), []
    for tab in TABS:
        n = mine[tab]
        if not (n > OVER or tab in started) or n <= DOWN_TO:
            continue
        rows = [(pos, v) for pos, v in (inv.get(tab) or {}).items() if v[0] not in skip]
        rows.sort(key=lambda pv: _priciest(fair(pv[1][0], pv[1][2] if len(pv[1]) > 2 else None)) + (pv[0],))
        out += [(tab, pos, v[0], v[1], fair(v[0], v[2] if len(v) > 2 else None)) for pos, v in rows[:n - DOWN_TO]]
    room = len(out) if free is None else max(0, free)
    room = min(room, max(0, sum(mine.values()) - keep))
    if len(out) > room:
        top = sorted(out, key=lambda x: _priciest(x[4]))[:room]
        out = [x for x in out if x in top]
    return out


def to_take(inv, stored_tabs, fair, started=False):
    """[(tab, index, item_id, units, fair)] to take out before listing, in order: when we hold under LIST_MIN in the
    four tabs (or `started`: taking out already) and something is stored, each tab back up to UP_TO, its lowest unit
    fair first (index: in that tab's stored list as it stands)."""
    mine = tab_counts(inv)
    if not started and sum(mine.values()) >= LIST_MIN:
        return []
    out = []
    for tab in TABS:
        room = UP_TO - mine[tab]
        rows = list(enumerate(stored_tabs.get(tab) or []))
        rows.sort(key=lambda x: _cheapest(fair(x[1]["item_id"], x[1].get("record"))) + (x[0],))
        out += [(tab, i, it["item_id"], it.get("units") or 1, fair(it["item_id"], it.get("record")))
                for i, it in rows[:max(0, room)]]
    return out


def plan(listing, inv=None, fair=None, d=None):
    """("store" | "take", [steps]) for now, or (None, []): see to_store / to_take (listing: our store is set up next)."""
    import storage
    inv = storage._inventory() if inv is None else inv
    if inv is None:
        return None, []
    fair = fair or fair_of()
    d = d or storage.contents()
    free = None if not d.get("slots") else d["slots"] - storage.used(d)
    puts = to_store(inv, fair, storage.refused(), free, keep=LIST_MIN if listing else 0)
    if puts:
        return "store", puts
    if listing and storage.used(d):
        takes = to_take(inv, d["tabs"], fair)
        if takes:
            return "take", takes
    return None, []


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
    if time.time() < _RETRY_AT[0]:
        return None
    kind, steps = plan(listing)
    if not kind:
        return None
    mine = tab_counts(storage._inventory())
    why = ", ".join(f"{t} {mine[t]}" for t in TABS) + f" (26 or more: down to {DOWN_TO}"\
        + (f", {LIST_MIN} kept for our store" if listing else "") + ")" if kind == "store" else \
        f"{sum(mine.values())} items in the four tabs (under {LIST_MIN}), {storage.used()} stored: each tab back to {UP_TO}"
    log(f"=== storage: {kind} {len(steps)} ({why})")
    if stop and stop():
        log("  a buy order waits: storage later")
        return None
    _note(True)
    done, started = 0, set()
    fair = fair_of()
    try:
        storage.open_window(hwnd, log, stop=stop)
        while True:
            if stop and stop():
                log("  a buy order waits: storage left for now")
                break
            d = storage.contents()
            inv = storage._inventory()
            if inv is None:
                break
            if kind == "store":
                free = None if not d.get("slots") else d["slots"] - storage.used(d)
                started |= {s[0] for s in steps}
                steps = to_store(inv, fair, storage.refused(), free, started, keep=LIST_MIN if listing else 0)
                if not steps:
                    if free == 0:
                        log(f"  storage full ({d['slots']} slots): no more stored")
                    break
                tab, pos = steps[0][:2]
                done += bool(storage.put_slot(hwnd, tab, pos, log))
            else:
                steps = to_take(inv, d["tabs"], fair, started=True)
                if not steps:
                    break
                tab, i = steps[0][:2]
                storage.take_at(hwnd, tab, i, log)
                done += 1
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
    log(f"=== storage: {done} {'stored' if kind == 'store' else 'taken out'}; "
        f"{storage.used()} of {storage.contents().get('slots') or '?'} slots used")
    time.sleep(0.2)
    return kind, done

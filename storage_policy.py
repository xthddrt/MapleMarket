"""When to put items into storage and take them out (owner, 2026-12-10), storage.py doing it:

  "for any tabs we have if the two accounts that are active have >= 50 items added together, they both have to store
   until they have 15 items in that tab. they should choose the most expensive items to store first. and the only time
   you take it out is if you are going to list a shop and you don't have enough items then you take out until you have
   25 of that tab again the cheapest first."
  "if you have just 1 account and they are both buyer and seller, you always store if you have >25 slots to 15 slots.
   This again is not relevant to NX as they have unlimited slots. and you withdraw up to 25 full in all slots if you
   don't have atleast 18 to list the store."
  Asked and answered: items are slots (a stack is one); two accounts: over 50 together, "so 51 or more. to keep it
  consistent with the one account over 25"; a buyer-only account alone (Illusionists) is one account; "most expensive"
  by the unit's fair; "whichever account is trying to list a shop and doesn't have 18 items and theres items in
  storage, they will withdrawl"; the buyer stores only while it waits in the Entrance with no order, the seller as it
  sets its store up, never closing a store to do it, "just make sure you can always be interrupted by a buy order";
  Equip, Use, Set-up and Etc only.

So, for each of those tabs, counted in slots by the game server's data (packet_shop's inventory; the other live
account's by its heartbeat, traders.state):
  - store when this account alone holds over ALONE_OVER, or, with another live buyer/seller account, the two together
    over BOTH_OVER: down to DOWN_TO in that tab, the highest unit fair first (an equipment copy at its own stats');
  - take out only before listing our store, holding under LIST_MIN in the four tabs together with something stored:
    each tab back up to UP_TO, the lowest unit fair first.
Items the game won't store (storage.refused) are skipped; a fair not known goes last either way. Every step can be cut
short by a buy order (stop()), the window closed first; the plan is made again from the game server's data after each
step.
"""
import os
import time

ALONE_OVER = 25    # one live buyer/seller account: a tab over this is stored down
BOTH_OVER = 50     # two: their tab together over this, each stores down
DOWN_TO = 15
LIST_MIN = 18      # under this many in the four tabs, before listing: take out
UP_TO = 25
TABS = ("equip", "use", "setup", "etc")
DOING = "doing storage"   # the heartbeat's note meanwhile (the Buyers tab's status line)
RETRY_S = 600             # a trip that failed (no window, no walk; not a buy order's cut) isn't tried again for this long
_RETRY_AT = [0.0]


def tab_counts(inv):
    return {t: len((inv or {}).get(t) or {}) for t in TABS}


def _others_of(st, me):
    """The tab counts of the live accounts other than me in the server's answer st."""
    import json
    live, out = set(st.get("live") or []), []
    for r in st.get("traders") or []:
        if r.get("account") in live and r.get("account") != me and r.get("tabs"):
            tabs = r["tabs"] if isinstance(r["tabs"], dict) else json.loads(r["tabs"])
            out.append({t: int(tabs.get(t) or 0) for t in TABS})
    return out


def live_others():
    """The tab counts of the other live buyer/seller accounts (their heartbeats; traders.state), [] alone."""
    try:
        import traders
        return _others_of(traders.state() or {}, traders.account())
    except Exception:   # noqa: BLE001  (an older server, or out of reach: this account alone)
        return []


TRIGGER_KEEP_S = 900   # a tab seen over BOTH_OVER together is stored down to DOWN_TO for this long after (seen)
_SEEN = {}             # tab -> when the live accounts held it over BOTH_OVER together, by a beat's answer
SEEN_FILE = os.path.join("logs", "storage_seen.json")   # ... kept across a restart of the runner (its folder's)


def _load_seen():
    if _SEEN.get("_loaded"):
        return
    _SEEN["_loaded"] = True
    try:
        import json
        with open(SEEN_FILE, encoding="utf-8") as f:
            _SEEN.update({t: float(v) for t, v in json.load(f).items() if t in TABS})
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def _save_seen():
    try:
        import json
        tmp = SEEN_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({t: v for t, v in _SEEN.items() if t in TABS}, f)
        os.replace(tmp, SEEN_FILE)
    except OSError:
        pass


def seen(st, mine, me=None):
    """Every beat's answer (traders.beat): a tab the live accounts hold over BOTH_OVER together, with mine (our beat's
    slots used by tab), is remembered for TRIGGER_KEEP_S: both store it down to DOWN_TO, though the other stored first
    and the two are no longer over (owner, 2026-12-10: "they both have to store until they have 15 items in that tab";
    21:43 Illusionists stored first and Counterfeits' own look saw 38)."""
    try:
        import traders
        me = me or traders.account()
    except Exception:   # noqa: BLE001
        pass
    others = _others_of(st or {}, me)
    if not others or not mine:
        return
    _load_seen()
    over = [t for t in TABS if int(mine.get(t) or 0) + sum(o.get(t, 0) for o in others) > BOTH_OVER]
    for t in over:
        _SEEN[t] = time.time()
    if over:
        _save_seen()


def triggered(inv=None):
    """The tabs seen over the two accounts' line in the last TRIGGER_KEEP_S (seen); one we hold DOWN_TO or fewer of is
    done (forgotten: a later buy doesn't store again until the line is crossed again)."""
    _load_seen()
    now, mine = time.time(), tab_counts(inv) if inv is not None else {}
    gone = [t for t in TABS if t in _SEEN and (now - _SEEN[t] >= TRIGGER_KEEP_S or (t in mine and mine[t] <= DOWN_TO))]
    for t in gone:
        del _SEEN[t]
    if gone:
        _save_seen()
    return {t for t in TABS if t in _SEEN}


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


def to_store(inv, others, fair, skip=(), free=None, started=()):
    """[(tab, slot, item_id, units, fair)] to put in, in order: every tab over its line (or in `started`: being stored
    down already) down to DOWN_TO, its highest unit fair first; free: the storage's free slots (None: not known)."""
    mine, out = tab_counts(inv), []
    for tab in TABS:
        n = mine[tab]
        over = (n + sum(o.get(tab, 0) for o in others) > BOTH_OVER) if others else n > ALONE_OVER
        if not (over or tab in started) or n <= DOWN_TO:
            continue
        rows = [(pos, v) for pos, v in (inv.get(tab) or {}).items() if v[0] not in skip]
        rows.sort(key=lambda pv: _priciest(fair(pv[1][0], pv[1][2] if len(pv[1]) > 2 else None)) + (pv[0],))
        out += [(tab, pos, v[0], v[1], fair(v[0], v[2] if len(v) > 2 else None)) for pos, v in rows[:n - DOWN_TO]]
    if free is not None and len(out) > free:
        keep = sorted(out, key=lambda x: _priciest(x[4]))[:max(0, free)]
        out = [x for x in out if x in keep]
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


def plan(listing, inv=None, others=None, fair=None, d=None):
    """("store" | "take", [steps]) for now, or (None, []): see to_store / to_take."""
    import storage
    inv = storage._inventory() if inv is None else inv
    if inv is None:
        return None, []
    others = live_others() if others is None else others
    fair = fair or fair_of()
    d = d or storage.contents()
    free = None if not d.get("slots") else d["slots"] - storage.used(d)
    puts = to_store(inv, others, fair, storage.refused(), free, started=triggered(inv) if others else set())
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
    others = live_others()
    mine = tab_counts(storage._inventory())
    why = ("with " + ", ".join(f"{t} {mine[t]}+{sum(o.get(t, 0) for o in others)}" for t in TABS) + f" (over {BOTH_OVER})"
           if others else ", ".join(f"{t} {mine[t]}" for t in TABS) + f" (over {ALONE_OVER})") if kind == "store" else \
        f"{sum(mine.values())} items in the four tabs (under {LIST_MIN}), {storage.used()} stored: each tab back to {UP_TO}"
    trig = triggered() if kind == "store" and others else set()
    if trig:
        why += f"; {', '.join(sorted(trig))} seen over {BOTH_OVER} together in the last {TRIGGER_KEEP_S // 60} min"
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
                steps = to_store(inv, others, fair, storage.refused(), free, started)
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

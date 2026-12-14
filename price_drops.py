"""Price drops asked for by hand (owner, 2026-12-14: "make it so i can manually request a price drop at any time for any
items by fair price grouping. so in future you can easily implement it"; OWNER_DECISIONS 210). ONE-OFFS, AND ONLY THE
OWNER'S (owner, 2026-12-14: "its not automatic. its a one off thing. and its something only i can decide"): a drop is
written only when the owner asks for it, and it takes only the stock held when asked (bought at or before its
"before"): what is bought after it lists as usual.

A runner checkout's store_drops.json (written by tools/price_drop.py, never by hand) holds the drops asked. Each is a
group of our store's listings and how far they come down:

    {"id": 3, "made": "2026-12-14 07:40", "why": "the owner's words",
     "kind": "equip" | "NX" | "stars" | "use" | "etc" | "any",   (kind_of: the listing's)
     "fair_min": 0, "fair_max": 250000,      (the listing's fair, both ends in; equipment: the copy's own; None: open)
     "cost_min": None, "cost_max": None,     (what a unit cost us, both ends in; None: open; a cost not known: no match
                                              when either end is set)
     "down": true,                           (equipment: its 3 h price-down's price at once, store.equip_fair at UNSOLD_H)
     "pct": 10,                              (any listing: its price at most its fair that much lower, rounded as ours)
     "before": 1797250000,                   (epoch s, when asked: only an item bought then or earlier; equipment: the
                                              copy's own buy, else its item's latest; a stackable bought again after
                                              it lists as usual, all its units)
     "until": 1797300000}                    (epoch s; None: until cleared)

store.plan reads them at every plan (a relist, a store set up): a listing in several groups takes the lowest price they
give. A drop file that can't be read is no drop: a store is never held up by it.
"""
import json
import os
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "store_drops.json")
KINDS = ("equip", "NX", "stars", "use", "etc", "any")


def read(path=PATH):
    """Every drop in the file, expired ones too ([] with no file or one that can't be read)."""
    try:
        with open(path, encoding="utf-8") as f:
            drops = json.load(f).get("drops") or []
        return [d for d in drops if isinstance(d, dict)]
    except (OSError, ValueError, AttributeError):
        return []


def active(path=PATH, now=None):
    """The drops in force now."""
    now = time.time() if now is None else now
    return [d for d in read(path) if d.get("until") is None or d["until"] > now]


def write(drops, path=PATH):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"drops": drops}, f, indent=1)
    os.replace(tmp, path)


def add(drop, path=PATH):
    """drop added with the next id (expired ones left out of the file): its id."""
    drops = active(path)
    drop = dict(drop, id=max([d.get("id") or 0 for d in read(path)] + [0]) + 1)
    write(drops + [drop], path)
    return drop["id"]


def clear(ids=None, path=PATH):
    """The drops of these ids out of the file (None: all): how many went."""
    drops = read(path)
    keep = [] if ids is None else [d for d in drops if d.get("id") not in set(ids)]
    write(keep, path)
    return len(drops) - len(keep)


def kind_of(tab, item_id, kind):
    """A listing's kind for the drops: "equip" (the Equip tab), "stars" (throwing stars and bullets), "NX" (the store
    plan's NX: the Deco and Cash tabs, NX-like items), "use" (the Use tab's other items: the stat scrolls, sacks), else
    "etc" (the Etc and Set-up tabs)."""
    import trade_items
    if tab == "equip":
        return "equip"
    if item_id is not None and int(item_id) // 10000 in trade_items.RECHARGE:
        return "stars"
    if kind == "NX":
        return "NX"
    if tab == "use" or (item_id is not None and int(item_id) // 1_000_000 == 2):
        return "use"
    return "etc"


def _between(v, lo, hi):
    if lo is None and hi is None:
        return True
    if v is None:
        return False
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def matches(d, kind, fair, cost, bought=None):
    """True when a listing of this kind, fair and cost (a unit's; None: not known), bought at `bought` (epoch s; None:
    no buy known, held all along), is in drop d's group: held when it was asked (its "before")."""
    if d.get("before") is not None and bought is not None and bought > d["before"]:
        return False
    return (d.get("kind") in (None, "any", kind) and _between(fair, d.get("fair_min"), d.get("fair_max"))
            and _between(cost, d.get("cost_min"), d.get("cost_max")))


def down(drops, kind, fair, cost, bought=None):
    """The first drop asking a listing of these for its price-down at once (equipment), or None."""
    return next((d for d in drops if d.get("down") and matches(d, kind, fair, cost, bought)), None)


def pct(drops, kind, fair, cost, bought=None):
    """(the deepest percent a drop takes a listing of these down, that drop), or (0, None)."""
    best = (0, None)
    for d in drops:
        p = d.get("pct") or 0
        if p > best[0] and matches(d, kind, fair, cost, bought):
            best = (p, d)
    return best


def describe(d):
    """One line for a drop."""
    rng = lambda lo, hi: (f"{lo or 0:,.0f}-{hi:,.0f}" if hi is not None else f"{lo:,.0f}+" if lo else "any")
    parts = [f"#{d.get('id')}", d.get("kind") or "any", f"fair {rng(d.get('fair_min'), d.get('fair_max'))}"]
    if d.get("cost_min") is not None or d.get("cost_max") is not None:
        parts.append(f"cost {rng(d.get('cost_min'), d.get('cost_max'))}")
    how = (["the 3 h price-down at once"] if d.get("down") else []) + ([f"{d['pct']:g}% under fair"] if d.get("pct") else [])
    parts.append(" and ".join(how) or "no drop")
    if d.get("before") is not None:
        parts.append(f"stock held at {time.strftime('%m-%d %H:%M', time.localtime(d['before']))}")
    parts.append("until cleared" if d.get("until") is None else f"until {time.strftime('%m-%d %H:%M', time.localtime(d['until']))}")
    return ", ".join(parts) + (f" ({d['why']})" if d.get("why") else "")

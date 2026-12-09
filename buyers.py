"""The website's Buyers tab (owner, 2026-12-02: "some sort of running update on Buy Orders, and Inventory"): the buyer and
seller accounts (status, mesos, holdings, hours online and with real input), every buy order with its packet verdict
(buyer_report.py on each buyer PC), our flips' realized profit, and the market's edge against ours. Served by
central_server.py (/buyers, /api/buyers, /api/buyers/chart, POST /api/buyers/report, /api/buyers/todo). Standard library
plus buy_rule, equip_feed, trade_items and fair_item.

Market edge (owner: "every single shop and offer and sale we saw, if it was something that we would have bought, it is
recorded ... with profits assuming it sold at what we would have listed it for"): every listing and sale the scrapers
record is judged once, as it comes in, by the buy rule and the fairs of that moment (edge_update, every 10 minutes);
the ones it would buy are kept in edge.db's offers. Profit = what our store would net at its list price less the price
(buy_rule.list_profit). Ours: our bought orders; the market's: the offers seen sold that weren't ours; left: the rest
(still up, or taken down unsold). A listing that came and sold between two scraper visits is never seen.

    python buyers.py --selfcheck
"""
import json
import os
import sqlite3
import time
from datetime import datetime, timezone

SCHEMA = """
    CREATE TABLE IF NOT EXISTS order_verdicts (order_id INTEGER PRIMARY KEY, machine TEXT, verdict TEXT, detail TEXT,
        entered_at TEXT, bought_at TEXT, others TEXT, sold_after_s REAL, at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS buyer_reports (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, body TEXT NOT NULL);
"""
EDGE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS offers (key TEXT PRIMARY KEY, item_id INTEGER, name TEXT, kind TEXT, seller TEXT,
        each REAL, units INTEGER, fair REAL, channel INTEGER, room INTEGER, first_seen TEXT, last_seen TEXT,
        sold_at TEXT, sold_units INTEGER);
    CREATE INDEX IF NOT EXISTS offers_seen ON offers(last_seen);
    CREATE INDEX IF NOT EXISTS offers_sold ON offers(sold_at);
    CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v);
"""
TS = "%Y-%m-%dT%H:%M:%SZ"
LIVE_S = 120          # an account beating this recently is up
ON_ORDER_S = 600      # a claimed order this recent is the trip it's on
EDGE_CHUNK = 1500     # scans judged per read
EDGE_START_H = 24     # the first run judges the scans of this many hours back
MISSED = ("sold_before", "sold_inside", "relisted", "gone", "no_shop", "full", "not_bought_inside", "no_packets")


def utc(ts):
    """A stored time (with or without an offset, or 'Z') as unix seconds; None for none."""
    if not ts:
        return None
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime(TS) if t is not None else None


def no_trip(result):
    """The verdict of an order its result says we never went for (buyer_report.py's too), else None."""
    r = (result or "").lower()
    if "can't afford" in r or "cannot afford" in r:
        return "no_mesos"
    if r.startswith("skipped: seen"):
        return "too_old"
    if r.startswith("skipped: over the line"):   # (the server's low-offer line: central_server._judge_order)
        return "over_line"
    if r.startswith("skipped") or "passed" in r or "login" in r or "declined" in r:
        return "not_tried"
    return None


def from_result(o):
    """An order's verdict before its buyer PC has judged it: from its status and result text."""
    r = o.get("result") or ""
    seen = utc(o.get("seen_at") or o.get("created_at"))
    if o.get("status") == "open" and seen and time.time() - seen > 3600:
        return "too_old"   # (nobody could take it within its hour: it stays open, not counted, and is never gone for)
    if o.get("status") in ("open", "claimed"):
        return "waiting" if o.get("status") == "open" else "on_trip"
    if r.startswith("bought"):
        return "bought"
    # (at once from the buyer's own result, the packet verdict replacing it ~5 min later: owner, 2026-12-06, order 1650:
    #  "can we have a faster evaluation ... either stores not there or items not there when you open store or item sold
    #  while you were in the shop or you never went for it and it expired 1h later")
    if "sold before the click" in r or "sold before we got there" in r:
        return "sold_before"   # (the packets found 41 of 45 "sold before the click" sold before we entered; they tell the rest)
    if r.startswith("not seen"):
        return "no_shop"
    return no_trip(r) or "not_judged"


# ---------- intake ----------

def report(db, body):
    """POST /api/buyers/report (buyer_report.py): {machine, account, verdicts: [...], online, active, buys, sales, listed,
    listed_since, listed_units} (listed: the holdings' listed hours, buyer_report.listed_spans; listed_units: each
    span's units in the store as it opened)."""
    machine, account = str(body.get("machine") or ""), str(body.get("account") or "")
    if not machine or not account:
        raise ValueError("a report needs its machine and account")
    now = time.strftime(TS, time.gmtime())
    n = 0
    for v in body.get("verdicts") or []:
        db.execute("INSERT OR REPLACE INTO order_verdicts (order_id, machine, verdict, detail, entered_at, bought_at, "
                   "others, sold_after_s, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (int(v["id"]), machine, str(v.get("verdict") or "")[:30] or None, (v.get("detail") or None) and
                    str(v["detail"])[:300], v.get("entered_at"), v.get("bought_at"),
                    json.dumps(v["others"][:10]) if v.get("others") else None, v.get("sold_after_s"), now))
        n += 1
    keep = {k: body.get(k) for k in ("since", "online", "active", "buys", "sales", "listed", "listed_since",
                                     "listed_units")}
    db.execute("INSERT OR REPLACE INTO buyer_reports (account, machine, at, body) VALUES (?, ?, ?, ?)",
               (account, machine, now, json.dumps(keep, separators=(",", ":"))))
    db.commit()
    return {"verdicts": n}


TODO_COLS = ("id", "created_at", "claimed_at", "done_at", "channel", "room", "seller", "item_id", "price", "units",
             "result", "serial")


def todo(db, machine, hours, every=False):
    """GET /api/buyers/todo: the orders `machine` finished in the last `hours`, without a verdict yet (every: all)."""
    rows = db.execute(f"SELECT {', '.join('o.' + c for c in TODO_COLS)} FROM buy_orders o LEFT JOIN order_verdicts v "
                      "ON v.order_id = o.id WHERE o.status = 'done' AND o.claimed_by = ? AND julianday(o.done_at) >= "
                      "julianday('now') - ? / 24.0 AND (? OR v.order_id IS NULL) ORDER BY o.id",
                      (machine, float(hours), int(bool(every)))).fetchall()
    return {"orders": [dict(zip(TODO_COLS, r)) for r in rows]}


# ---------- the tab ----------

def _clip(spans, lo, hi):
    return sum(max(0.0, min(b, hi) - max(a, lo)) for a, b in spans or [])


def opens_of(rep):
    """{item_id: [(from, to, units or None), ...]} of a report's listed spans (buyer_report.listed_spans: one an item an
    opening, "listed_units" its units in the store as it opened, None from a buyer_report before them): a row read
    without its id by the id its name has in the report's buys and sales, else left out; an item's spans of one opening
    one span."""
    names = {}
    for r in (rep.get("buys") or []) + (rep.get("sales") or []):
        if r.get("name") and r.get("item_id") is not None:
            names.setdefault(r["name"], r["item_id"])
    spans = rep.get("listed") or []
    units = rep.get("listed_units") or []
    if len(units) != len(spans):
        units = [None] * len(spans)
    by = {}
    for (iid, name, a, b), n in zip((sp[:4] for sp in spans), units):
        iid = iid if iid is not None else names.get(name)
        if iid is None or a is None or b is None or b <= a:
            continue
        o = by.setdefault((iid, a), [a, b, 0])
        o[1] = max(o[1], b)
        o[2] = None if n is None or o[2] is None else o[2] + int(n)
    out = {}
    for (iid, _), o in sorted(by.items(), key=lambda kv: kv[0][1]):
        out.setdefault(iid, []).append(tuple(o))
    return out


def lots_of(buys, sales, outs=(), opens=None):
    """Every unit bought followed to its sale: each store sale unit matched to the oldest unsold unit bought of its item
    (one in the store before one in the tabs). -> (flips [{item_id, name, bought_at, sold_at, units, paid, sold_each, net,
    profit, held_h, listed_s}], held lots {item_id: [[bought_at, units, paid each, fair, listed s, in the store since or
    None], ...]}, oldest first).
    outs: units handed to another of our accounts (TRANSFERS): they leave the oldest lots as a sale would (the tabs'
    first), no flip.
    opens (opens_of): the item's store openings. A unit's listed seconds are its own (owner, 2026-12-09: "listing time
    and price paid should reflect the number of units and per unit what it was", "listing time shouldn't just be total
    listing time for all of those while you have one"): from each opening that began after it was bought (one bought
    while the store stands open waits in the tabs for the next) to its sale or the opening's end, and only when it was
    among the opening's units, the oldest held first (units None: every unit held). Without opens: listed_s 0."""
    ev = ([(utc(b["at"]), 1, "buy", b) for b in buys] + [(utc(s["at"]), 3, "sale", s) for s in sales] +
          [(utc(o["at"]), 3, "out", o) for o in outs])
    for iid, spans in (opens or {}).items():
        for a, b, n in spans:
            ev += [(a, 2, "open", (iid, n)), (b, 0, "shut", (iid, None))]
    ev.sort(key=lambda e: e[:2])   # (at one time: an opening's end, a buy, an opening, a sale)
    lots, flips = {}, []

    def shut(q, t):
        for x in q:
            if x[5] is not None:
                x[4] += max(0.0, t - x[5])
                x[5] = None
        i = 0
        while i + 1 < len(q):   # (one buy's units an opening split: one lot again when they stood as long)
            if q[i][0] == q[i + 1][0] and q[i][2:] == q[i + 1][2:]:
                q[i][1] += q.pop(i + 1)[1]
            else:
                i += 1
    for t, _, what, r in ev:
        if what == "buy":
            lots.setdefault(r["item_id"], []).append(
                [t, int(r.get("units") or 1), float(r.get("price_each") or 0), r.get("fair"), 0.0, None])
            continue
        if what in ("open", "shut"):
            q = lots.get(r[0]) or []
            shut(q, t)
            left, i = r[1], 0
            while what == "open" and i < len(q) and (left is None or left > 0):
                x = q[i]
                if left is not None and x[1] > left:   # (more held than listed: the rest of this buy's stays in the tabs)
                    q.insert(i + 1, [x[0], x[1] - left, x[2], x[3], x[4], None])
                    x[1] = left
                x[5] = t
                left = None if left is None else left - x[1]
                i += 1
            continue
        iid, units, sale = r["item_id"], int(r.get("units") or 1), what == "sale"
        net_each = float(r.get("net") or r.get("paid") or 0) / max(units, 1)
        sold_each = float(r["paid"]) / max(units, 1) if r.get("paid") else None   # (the store's price, before the fee)
        q = lots.get(iid) or []
        while units and q:
            i = next((k for k, x in enumerate(q) if (x[5] is not None) == sale), 0)
            x = q[i]
            take = min(units, x[1])
            if sale:
                flips.append({"item_id": iid, "name": r.get("name"), "bought_at": iso(x[0]), "sold_at": iso(t),
                              "units": take, "paid": x[2], "sold_each": sold_each, "net": net_each,
                              "profit": round((net_each - x[2]) * take), "held_h": round((t - x[0]) / 3600, 1),
                              "listed_s": x[4] + (max(0.0, t - x[5]) if x[5] is not None else 0.0)})
            x[1] -= take
            units -= take
            if not x[1]:
                q.pop(i)
    return flips, {k: v for k, v in lots.items() if v}


def fifo(buys, sales, outs=()):
    """Our flips: each store sale unit matched to the oldest unsold unit bought of its item. -> (flips [{item_id, name,
    bought_at, sold_at, paid, net, profit, held_h}], held lots {item_id: [[bought_at, units, paid each, fair], ...]}).
    outs: units handed to another of our accounts (TRANSFERS): they leave the oldest lots as a sale would, no flip.
    (lots_of without the store's openings.)"""
    flips, lots = lots_of(buys, sales, outs)
    return ([{k: v for k, v in f.items() if k != "listed_s"} for f in flips],
            {k: [x[:4] for x in v] for k, v in lots.items()})


# Items handed in the game from one of our accounts to another (owner, 2026-12-04: "list the shop with all the items i
# traded from counterfeits buyer seller account to this one. and record it that its been transfered"): at (by then),
# from, to, [(item_id, units, name)]. The giver's oldest unsold units of each leave its lots and its holdings (no
# flip); the taker gets them at what the giver paid, each lot's own buy time and fair, so its store's sales count its
# real profit. Units the giver has no buy on record for come over at no known price (none added).
TRANSFERS = [
    # Counterfeits (linux-home-2-D :8) to Illusionists (mini-6 :6, mini-6.1-buyer): traded in the game by the owner
    # after :6 was built (16:26Z); "at" is Illusionists' first stock record, every unit of these in it (its first store
    # opening, before listing; the trade itself from Counterfeits' packet recording, ended 16:49:16Z): 14 units of 8
    # items, channel 35 room 5 (owner: "its not 10 items its just 8, the non-nx ones"). Counterfeits kept its 2 Armor
    # Crafting Catalysts, One-Handed Weapon Crafting Catalyst, Slime Stick, White High Top, The Green Relaxer and Snail
    # (Illusionists holds its own Green Relaxer and Snail).
    {"at": "2026-12-04T16:49:46Z", "from": "Counterfeits", "to": "Illusionists",
     "items": [(2048000, 7, "Pet Equip Speed Scroll: Lesser"), (1332015, 1, "Shinkita"),
               (2044501, 1, "Bow Attack Scroll: Intermediate"), (1032007, 1, "Emerald Earrings"),
               (1072128, 1, "Squishy Shoes"), (1051023, 1, "Blue Calaf"), (2040902, 1, "Shield DEF Scroll: Greater"),
               (2043103, 1, "One-Handed Axe Attack Scroll: Chaos")]},
]


def apply_transfers(reports, transfers=None):
    """reports {account: (machine, at, body)} (the buyer_reports rows) with TRANSFERS moved, oldest first: the giver's
    body gets "outs" (fifo's and holdings' units gone), the taker's "buys" the units moved at what the giver paid. An
    account without a report yet gets one with no machine or time. The rows given aren't changed."""
    out = {a: (m, at, dict(b)) for a, (m, at, b) in reports.items()}
    for tr in sorted(TRANSFERS if transfers is None else transfers, key=lambda tr: utc(tr["at"])):
        t, giver = utc(tr["at"]), out.get(tr["from"], (None, None, {}))[2]
        before = lambda rows: [r for r in rows or [] if (utc(r["at"]) or 0) <= t]   # noqa: E731
        _, lots = fifo(before(giver.get("buys")), before(giver.get("sales")), before(giver.get("outs")))
        moved = []
        for iid, units, name in tr["items"]:
            for lot in lots.get(iid) or []:
                take = min(units, lot[1])
                if take:
                    moved.append({"at": iso(lot[0]), "item_id": iid, "units": take, "price_each": lot[2], "fair": lot[3],
                                  "name": name, "moved_from": tr["from"]})
                    units -= take
        if tr["from"] in out:
            giver["outs"] = list(giver.get("outs") or []) + [{"at": tr["at"], "item_id": iid, "units": n, "name": name,
                                                               "to": tr["to"]} for iid, n, name in tr["items"]]
        taker = out.setdefault(tr["to"], (None, None, {}))[2]
        taker["buys"] = list(taker.get("buys") or []) + moved
    return out


SLOT_LIMIT = {"equip": 30, "use": 30, "etc": 30}   # (owner, 2026-12-02: "currently there is a 30 slot limit in equip,
                                                   #  use, etc, but not decorations")
TAB_OF_ID = {1: "equip", 2: "use", 3: "setup", 4: "etc", 5: "cash"}   # (an item id's millions: its inventory tab)
STACKS = ("use", "setup", "etc")   # (the tabs whose items stack: a bought one joins its stack; stars and bullets don't)


def _tab(iid, group_of=None):
    """The inventory tab an item goes to: an NX look the Deco tab, else by its id."""
    if iid // 1_000_000 == 1 and group_of is not None and group_of(iid) == "NX":
        return "deco"
    return TAB_OF_ID.get(iid // 1_000_000)


def listed_in(rep):
    """-> secs(item_id, name, lo, hi): the seconds an item stood in our store between lo and hi (unix s), from the
    report's listed spans (buyer_report.listed_spans; a row read without an id by its name)."""
    by_id, by_name = {}, {}
    for iid, name, a, b in (rep or {}).get("listed") or []:
        (by_id.setdefault(iid, []) if iid is not None else by_name.setdefault(name, [])).append((a, b))
    return lambda iid, name, lo, hi: sum(max(0, min(b, hi) - max(a, lo))
                                         for a, b in by_id.get(iid, []) + by_name.get(name, []))


def holdings(inv, rep, fair_of, now, group_of=None, copy_fair=None):
    """What an account holds, by inventory slot (owner, 2026-12-02: "instead of units, it should first say slots. so
    stackables that are all in one stack is a slot"): its latest inventory record (taken as its store opens, before
    listing: everything back in its tabs) less its store's sales since and plus its buys since. Each item's slots,
    units, worth at fair, how long its oldest unsold unit has been held; each tab's slots used (an item not identified
    still takes one) against SLOT_LIMIT."""
    if not inv:
        return None
    taken = utc(inv["taken_at"])
    items, other = {}, {}
    for it in json.loads(inv["items"] or "[]"):
        where = it.get("where") or "?"
        if it.get("item_id") is None:
            other[where] = other.get(where, 0) + 1
            continue
        r = items.setdefault(it["item_id"], {"item_id": it["item_id"], "name": it.get("name"), "units": 0,
                                             "where": where, "stacks": []})
        r["stacks"].append([where, int(it.get("units") or 1)])
        r["units"] += int(it.get("units") or 1)
        if r["where"] == "store" and where != "store":
            r["where"] = where
    for s in (rep or {}).get("sales") or []:
        if (utc(s["at"]) or 0) > taken and s["item_id"] in items:
            r, n = items[s["item_id"]], int(s.get("units") or 1)
            r["units"] -= n
            for st in sorted(r["stacks"], key=lambda st: st[0] != "store"):   # (sold from the store first, then the last)
                take = min(n, st[1])
                st[1] -= take
                n -= take
    for o in (rep or {}).get("outs") or []:   # (handed to another of our accounts since: TRANSFERS, from the tabs first)
        if (utc(o["at"]) or 0) > taken and o["item_id"] in items:
            r, n = items[o["item_id"]], int(o.get("units") or 1)
            r["units"] -= n
            for st in sorted(r["stacks"], key=lambda st: st[0] == "store"):
                take = min(n, st[1])
                st[1] -= take
                n -= take
    for b in (rep or {}).get("buys") or []:
        if (utc(b["at"]) or 0) > taken:
            iid, n = b["item_id"], int(b.get("units") or 1)
            r = items.setdefault(iid, {"item_id": iid, "name": b.get("name"), "units": 0,
                                       "where": _tab(iid, group_of) or "?", "stacks": []})
            r["units"] += n
            whole = [st for st in r["stacks"] if st[0] == r["where"] and st[1] > 0]
            if r["where"] in STACKS and iid // 10000 not in (207, 233) and whole:
                whole[0][1] += n
            else:
                r["stacks"] += [[r["where"], 1] for _ in range(n)] if r["where"] not in STACKS else [[r["where"], n]]
    listed_since = (rep or {}).get("listed_since")
    _, lots = lots_of((rep or {}).get("buys") or [], (rep or {}).get("sales") or [], (rep or {}).get("outs") or [],
                      opens_of(rep) if listed_since is not None else None)
    # (a lot's order, by its buy's item and time as fifo keeps them: copy_fair prices its copy from it)
    order_at = {(b.get("item_id"), utc(b.get("at"))): b.get("order_id") for b in (rep or {}).get("buys") or []}
    listed_secs = listed_in(rep)
    out, tabs, store = [], dict(other), 0
    for r in items.values():
        stacks = [st for st in r.pop("stacks") if st[1] > 0]
        r["slots"] = len(stacks)
        for where, _ in stacks:
            if where == "store":
                store += 1
            else:
                tabs[where] = tabs.get(where, 0) + 1
        if r["units"] <= 0:
            continue
        lot = lots.get(r["item_id"])
        fair = fair_of(r["item_id"]) or (lot[-1][3] if lot else None)
        worth = round(fair * r["units"]) if fair else None
        r["fair_of"] = "item"
        # the units held, each by its own buy: the newest lots (the oldest are sold first), as many as are held
        kept, left = [], r["units"]
        for x in reversed(lot or []):
            take = min(left, x[1])
            if take:
                kept.insert(0, (take, x))
                left -= take
        if group_of is not None and group_of(r["item_id"]) == "equipment" and lot:
            # (each copy at its own stats' value: the equipment rule's fair for them now, copy_fair on its order's copy
            #  (owner, 2026-12-07, after the switch to the one-formula fair: "everything should go from new fair,
            #  including all tabs and values"), else the one logged at its buy. Owner, 2026-12-02: the tab had Serpent's
            #  Tongue at 125,229, the item's fair over every stat version, paid 150,000: "why did we buy a over priced
            #  equipment", "it must not be correctly listed then"; that copy, WATK 71 with 7 slots, was valued 482,744 by
            #  20 identical sales, 350k-600k. Units held beyond the lots: the item's fair)
            have = [(n, (copy_fair(order_at.get((r["item_id"], x[0]))) if copy_fair else None) or x[3]) for n, x in kept]
            if all(f for _, f in have):
                worth = round(sum(n * f for n, f in have) + (left * fair if left and fair else 0))
                if not left or fair:
                    fair, r["fair_of"] = worth / r["units"], "copy" if not left else "copies and item"
        # Paid each and Listed: each unit's own, the row their average over the units held (owner, 2026-12-09: "listing
        # time and price paid should reflect the number of units and per unit what it was ... while grouping the items
        # by one item group"; it was the oldest unit's price and the item's hours in the store since that unit's buy,
        # other units' hours with them). "lots": each buy's [units, paid each, bought at, listed h], for the row's hover.
        n_rec = sum(n for n, _ in kept)
        avg = lambda k: sum(n * x[k] for n, x in kept) / n_rec   # noqa: E731
        held = kept[0][1][0] if kept else None
        paid = avg(2) if kept else None
        r.update(fair=fair, worth=worth, paid=paid if paid is None else round(paid, 1) if paid < 1000 else round(paid),
                 held_h=round((now - held) / 3600, 1) if held else None)
        # (owner, 2026-12-02: "not just oldest held but also a metric of listed hours. so it logs the length of time the
        #  item is actually listed for": buyer_report's listed spans, lots_of. A unit held from before the first opening
        #  logged: from that opening; units without a buy on record: the item's hours in the store since it: listed_partial)
        if listed_since is None:
            r.update(listed_h=None, listed_partial=False)
        elif not kept:
            secs = listed_secs(r["item_id"], r["name"], listed_since, now)
            r.update(listed_h=round(secs / 3600, 1), listed_partial=True)
        else:
            r.update(listed_h=round(avg(4) / 3600, 1), listed_partial=left > 0 or held < listed_since)
        r["lots"] = [[n, x[2], iso(x[0]), None if listed_since is None else round(x[4] / 3600, 1)] for n, x in kept]
        out.append(r)
    out.sort(key=lambda r: -(r["worth"] or 0))
    return {"taken_at": iso(taken), "items": out, "worth": sum(r["worth"] or 0 for r in out),
            "units": sum(r["units"] for r in out), "slots": sum(tabs.values()), "tabs": tabs, "limits": SLOT_LIMIT,
            "store_slots": store, "listed_since": iso(listed_since) if listed_since else None}


ORDER_COLS = ("id", "created_at", "seen_at", "claimed_at", "done_at", "machine", "channel", "room", "seller",
              "item_id", "item_name", "price", "bundle_size", "units", "fair", "expected_profit", "status",
              "claimed_by", "result", "serial", "lows")
# lows: the lowest other offers beside the order when it came, {"30" / "60": [price each, offers read] or null, "at",
# "scans_30", "each", "over": the low-offer line's verdict, "on": whether the line refused then} (central_server._judge_order)


def store_listed(rep, rep_at):
    """How many listings stood in our store at the account's last report (owner, 2026-12-02: "if in store, what the total
    items listed is. so i know out of 18 or 12 how many slots are used"): its listed spans (buyer_report.listed_spans)
    still up then, the ones ending at the report. None: no store openings logged on that account yet."""
    if (rep or {}).get("listed_since") is None or not rep_at:
        return None
    t = utc(rep_at)
    up = [s for s in rep.get("listed") or [] if s[3] is not None and s[3] >= t - 120]
    # (the latest opening's rows only: a store closed and opened again within those 2 min had the earlier opening's
    #  rows end then too, and both were counted: Illusionists 2026-12-06 23:28 and 23:30 UTC, "22/12 listed")
    last = max((s[2] for s in up), default=None)
    return sum(1 for s in up if s[2] == last)


def view(ops, hours, fair_of, group_of, now=None, copy_fair=None):
    """GET /api/buyers?hours=: {now, hours, accounts, orders, missed, flips} (the edge: edge_view)."""
    now = now or time.time()
    lo = now - hours * 3600
    traders = [dict(zip(("account", "machine", "at", "mesos", "in_game", "store_open", "slots", "held", "note",
                         "available"), r))
               for r in ops.execute("SELECT account, machine, at, mesos, in_game, store_open, slots, held, note, available "
                                    "FROM traders WHERE julianday(at) >= julianday('now') - 7 ORDER BY account")]
    reports = {a: (m, at, json.loads(b)) for a, m, at, b in ops.execute("SELECT account, machine, at, body FROM buyer_reports")}
    acct = {t["machine"]: t["account"] for t in traders}
    acct.update({m: a for a, (m, _, _) in reports.items() if m not in acct})
    reports = apply_transfers(reports)   # (items handed between our accounts: TRANSFERS)
    rows = ops.execute(f"SELECT {', '.join('o.' + c for c in ORDER_COLS)}, v.verdict, v.detail, v.entered_at, "
                       "v.bought_at, v.others, v.sold_after_s FROM buy_orders o LEFT JOIN order_verdicts v ON "
                       "v.order_id = o.id WHERE julianday(o.created_at) >= julianday('now') - ? / 24.0 ORDER BY o.id DESC",
                       (hours,)).fetchall()
    orders = []
    for r in rows:
        o = dict(zip(ORDER_COLS + ("verdict", "detail", "entered_at", "bought_at", "others", "sold_after_s"), r))
        o["verdict"] = o["verdict"] or from_result(o)
        o["account"] = acct.get(o["claimed_by"], o["claimed_by"])
        o["kind"] = group_of(o["item_id"])
        made = utc(o["created_at"])
        gap = lambda t: round(utc(t) - made, 1) if t and made else None
        o.update(to_shop_s=gap(o["entered_at"]), to_bought_s=gap(o["bought_at"]), claim_s=gap(o["claimed_at"]),
                 done_s=gap(o["done_at"]), delay_s=round(made - utc(o["seen_at"]), 1) if o["seen_at"] and made else None,
                 others=json.loads(o["others"]) if o["others"] else None, lows=json.loads(o["lows"]) if o["lows"] else None)
        orders.append(o)
    missed = {}
    for o in orders:
        if o["verdict"] in MISSED:
            m = missed.setdefault(o["verdict"], [0, 0])
            m[0] += 1
            m[1] += round(o["expected_profit"] or 0)
    accounts, flips = [], []
    for t in traders:
        m, rep_at, rep = reports.get(t["account"], (t["machine"], None, {}))
        beat = utc(t["at"])
        trip = ops.execute("SELECT item_name FROM buy_orders WHERE status = 'claimed' AND claimed_by = ? AND "
                           "julianday(claimed_at) >= julianday('now') - ? / 86400.0 ORDER BY id DESC LIMIT 1",
                           (t["machine"], ON_ORDER_S)).fetchone()
        up = now - beat <= LIVE_S
        status = ("down" if not up else f"on a buy order: {trip[0]}" if trip else
                  "logged out" if not t["in_game"] else "in its store" if t["store_open"] else "waiting in the FM")
        # (shop sell only mode, traders.sell_only; owner, 2026-12-02: "yes show on buyers tab if a shop is on sell only
        #  mode": beating, but not taking orders, so the server routes it none and doesn't count it live; another
        #  reason not to take them, e.g. the login limit near: "not taking buy orders")
        sell_only = up and str(t.get("note") or "").startswith("shop sell only mode")
        takes = up and t.get("available") is not None and bool(t["available"])
        if up and not takes:
            status += f" · {t['note']}: no buy orders" if sell_only else " · not taking buy orders"
        inv = ops.execute("SELECT taken_at, items FROM inventory WHERE machine = ? ORDER BY id DESC LIMIT 1",
                          (t["machine"],)).fetchone()
        hold = holdings({"taken_at": inv[0], "items": inv[1]} if inv else None, rep, fair_of, now, group_of, copy_fair)
        # (each sale's hours in our store from its buy to its sale, owner 2026-12-06: "i want listed hour not held hour";
        #  the unit's own, lots_of; None: no store opening logged on the account; from the first logged when bought before it)
        since = rep.get("listed_since")
        f, _ = lots_of(rep.get("buys") or [], rep.get("sales") or [], rep.get("outs") or [],
                       opens_of(rep) if since is not None else None)
        f = [dict({k: v for k, v in x.items() if k != "listed_s"}, account=t["account"],
                  listed_h=None if since is None else round(x["listed_s"] / 3600, 1))
             for x in f if (utc(x["sold_at"]) or 0) >= lo]
        flips += f
        mine = [o for o in orders if o["account"] == t["account"]]
        accounts.append(dict(t, status=status, live=takes, up=up, sell_only=sell_only, report_at=rep_at,
                             online_h=round(_clip(rep.get("online"), lo, now) / 3600, 2),
                             online_24h=round(_clip(rep.get("online"), now - 86400, now) / 3600, 2),
                             active_h=round(_clip(rep.get("active"), lo, now) / 3600, 2),
                             holdings=hold, taken=len(mine), store_listed=store_listed(rep, rep_at),
                             bought=sum(o["verdict"] in ("bought", "bought_part") for o in mine),
                             missed=sum(o["verdict"] in MISSED for o in mine),
                             realized=sum(x["profit"] for x in f), flips=len(f)))
    flips.sort(key=lambda x: x["sold_at"], reverse=True)
    return {"now": iso(now), "hours": hours, "accounts": accounts, "orders": orders, "missed": missed, "flips": flips}


# ---------- the market's edge ----------

class Judge:
    """The buy rule as the buyer runs it, on the server's feed and equipment table (market_edge.judge)."""

    def __init__(self, central, feed, table):
        import trade_items
        self.feed, self.table = feed, table
        self.groups = trade_items.buy_ids(central)
        self.equip = {i for i, cat, cash in central.execute("SELECT item_id, category, is_cash FROM game_items")
                      if cat == "Equip" and not cash}
        try:
            self.untradable = {int(i) for i, u in central.execute(
                "SELECT item_id, MAX(untradable) FROM nx_trade_reads GROUP BY item_id") if u}
        except sqlite3.OperationalError:
            self.untradable = set()

    def __call__(self, iid, each, seller, stats, serial, t_ms, units=None):
        """(kind, fair) when the buy rule takes this offer at `each` a unit, else None. units: the offer's (an offer of any
        kind brings buy_rule.MIN_PROFIT or more at our list, buy_rule.lot_pays; None: one unit's check only)."""
        import buy_rule
        import equip_feed
        if iid in self.equip:
            if not stats or not self.table:
                return None
            try:
                ok, _, p = equip_feed.decide(self.table, iid, json.loads(stats), each, seller, serial, now_ms=t_ms)
            except (ValueError, TypeError, KeyError):
                return None
            return ("equipment", p["sell"]) if ok and buy_rule.lot_pays(False, p["sell"], each) else None
        kind = self.groups.get(iid)
        row = self.feed.get(iid)
        if kind is None or iid in self.untradable or row is None or row.get("kind") == "equip piece":
            return None
        stackable = row.get("kind") == "stackable"
        if not row.get("fair") or (not stackable and row["fair"] < buy_rule.PIECE_MIN_FAIR):
            return None
        fair = buy_rule.trigger_fair(row, t_ms)
        ok = buy_rule.is_buy(None, stackable, fair, each, 0, item_id=iid) and (
            (units is None and stackable) or buy_rule.lot_pays(stackable, fair, each, units or 1, iid))
        return (kind, row["fair"]) if ok else None


def offer_key(seller, iid, each, serial):
    return f"{(seller or '').lower()}|{iid}|{serial or round(each, 2)}"


def _meta(edge, k, default=None):
    r = edge.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return r[0] if r else default


def edge_update(edge, central, judge, budget_s=120, ours=()):
    """Judge the listings and sales the central database got since the last call (the first: EDGE_START_H back) into
    edge.offers. ours: our accounts' names (their own store's listings skipped). -> (scans, sales) read."""
    ours = {a.lower() for a in ours}
    t_end = time.time() + budget_s
    scan = _meta(edge, "scan_id")
    if scan is None:
        scan = (central.execute("SELECT MIN(id) FROM scans WHERE julianday(scanned_at) >= julianday('now') - ? / 24.0",
                                (EDGE_START_H,)).fetchone()[0] or 1) - 1
    top = central.execute("SELECT MAX(id) FROM scans").fetchone()[0] or 0
    n_scans = 0
    while scan < top and time.time() < t_end:
        hi = min(scan + EDGE_CHUNK, top)
        for sid, at, seller, ch, room, iid, name, price, bundle, qty, stats, serial in central.execute(
                "SELECT s.id, s.scanned_at, s.seller, s.channel, s.room, l.item_id, l.item_name, l.price, l.bundle_size, "
                "l.quantity, l.stats, l.serial FROM scans s JOIN listings l ON l.scan_id = s.id WHERE s.id > ? AND "
                "s.id <= ? AND s.excluded IS NULL AND l.sold = 0 AND l.item_id IS NOT NULL AND l.price > 0",
                (scan, hi)):
            if (seller or "").lower() in ours:
                continue
            t = utc(at)
            each = price / max(bundle or 1, 1)
            got = t and judge(iid, each, seller, stats, serial, t * 1000, units=qty or bundle or 1)
            if got:
                _offer(edge, offer_key(seller, iid, each, serial), iid, name, got, seller, each, qty, ch, room, iso(t))
        n_scans += hi - scan
        scan = hi
        edge.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('scan_id', ?)", (scan,))
        edge.commit()
    sale = _meta(edge, "sale_id")
    if sale is None:
        top_s = central.execute("SELECT MAX(id) FROM sales").fetchone()[0] or 0
        sale = (central.execute("SELECT MIN(id) FROM sales WHERE id > ? AND julianday(seen_at) >= julianday('now') - ? "
                                "/ 24.0", (top_s - 200_000, EDGE_START_H)).fetchone()[0] or top_s + 1) - 1
    n_sales = 0
    for sid, at, seller, ch, room, iid, name, price, bundle, qty, stats, serial in central.execute(
            "SELECT id, seen_at, seller, channel, room, item_id, item_name, unit_price, bundle_size, quantity, stats, "
            "serial FROM sales WHERE id > ? AND item_id IS NOT NULL AND unit_price > 0 ORDER BY id", (sale,)).fetchall():
        sale, n_sales = sid, n_sales + 1
        if (seller or "").lower() in ours:
            continue
        t = utc(at)
        each = price / max(bundle or 1, 1)
        key = offer_key(seller, iid, each, serial)
        if edge.execute("SELECT 1 FROM offers WHERE key = ?", (key,)).fetchone() is None:
            got = t and judge(iid, each, seller, stats, serial, t * 1000, units=qty or bundle or 1)
            if not got:
                continue
            _offer(edge, key, iid, name, got, seller, each, qty, ch, room, iso(t))
        edge.execute("UPDATE offers SET sold_at = COALESCE(sold_at, ?), sold_units = COALESCE(sold_units, 0) + ? "
                     "WHERE key = ?", (iso(t), int(qty or 1), key))
    edge.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('sale_id', ?)", (sale,))
    edge.execute("DELETE FROM offers WHERE last_seen < ?", (iso(time.time() - 8 * 86400),))
    edge.commit()
    return n_scans, n_sales


def _offer(edge, key, iid, name, got, seller, each, qty, ch, room, at):
    edge.execute("INSERT INTO offers (key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, "
                 "last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(key) DO UPDATE SET last_seen = "
                 "MAX(last_seen, excluded.last_seen), units = MAX(units, excluded.units)",
                 (key, iid, name, got[0], seller, each, int(qty or 1), got[1], ch, room, at, at))


def edge_view(edge, ops, hours, group_of, now=None):
    """{unordered: every listing the buy rule would take, first seen in the window, that had no buy order of ours, sold or
    not, newest first, at its whole listing's profit; since}. The market is everything we would buy (owner, 2026-12-05:
    "the market edge should be based on everything that we would buy"): the page adds these to our orders."""
    import buy_rule
    import trade_items
    now = now or time.time()
    lo = iso(now - hours * 3600)
    ordered = {offer_key(seller, iid, price / max(bundle or 1, 1), serial) for seller, iid, price, bundle, serial in ops.execute(
        "SELECT seller, item_id, price, bundle_size, serial FROM buy_orders WHERE julianday(created_at) >= julianday(?) - 1",
        (lo,))}   # (an order made up to a day before the window, for a listing first seen in it)
    unordered = []
    for key, iid, name, kind, seller, each, units, fair, ch, room, first, sold_at in edge.execute(
            "SELECT key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, sold_at FROM offers "
            "WHERE last_seen >= ? AND first_seen >= ?", (lo, lo)):
        if key in ordered or trade_items.not_traded(iid):   # (on the not-traded list: owner, 2026-12-06)
            continue
        u = units or 1
        unordered.append({"key": key, "first_seen": first, "sold_at": sold_at, "item_id": iid, "name": name, "kind": kind,
                          "seller": seller, "each": each, "units": u, "fair": fair, "channel": ch, "room": room,
                          "profit": round(buy_rule.list_profit(fair, each, u)) if fair else 0})
    unordered.sort(key=lambda r: r["first_seen"], reverse=True)
    return {"unordered": unordered, "since": _meta(edge, "since")}


# ---------- an order's chart ----------

def copy_now(central, table, item_id, serial, seller):
    """An equipment copy's identical-copies key and its list fair now (equip_feed.price's sell on the buyers' table),
    by its stats as last read under its serial: (key, sell); None for what isn't known.
    shortcut: our other held copies count as other sellers' offers here (store.equip_fair leaves them out); pass them
    if the tab's worth and our store's price ever need to agree to the meso."""
    import equip_feed
    stats = central.execute("SELECT stats FROM listings WHERE serial = ? AND stats IS NOT NULL ORDER BY id DESC "
                            "LIMIT 1", (serial,)).fetchone() if serial else None
    key = equip_feed.copy_key(json.loads(stats[0])) if stats else None
    group = (((table or {}).get("items") or {}).get(str(item_id)) or {}).get(key) if key else None
    p = equip_feed.price(group, seller, serial) if group else None
    return key, (p["sell"] if p else None)


def order_copy_fair(ops, central, table, order_id):
    """An order's equipment copy's list fair now (copy_now), None without the order or what it needs."""
    if not order_id:
        return None
    try:
        o = ops.execute("SELECT item_id, serial, seller FROM buy_orders WHERE id = ?", (int(order_id),)).fetchone()
        return copy_now(central, table, *o)[1] if o else None
    except Exception:   # noqa: BLE001  (the tab shows the copy at its buy's fair instead of failing whole)
        return None


def chart(ops, central, fair_dir, table, order_id, is_equip, edge=None, offer=None):
    """GET /api/buyers/chart?order= (or ?offer=, a listing with no order: the trades table's "no order" rows): the last 7
    days of its item: the fair line and its sales (no quote points; equipment: only the copies with the same stats, and
    their fair now). {name, fair: [[t ms, fair]], sales: [[t ms, each, units]], order: {at, price, fair}, note}."""
    import equip_feed
    import fair_item
    if offer is not None:
        r = edge.execute("SELECT item_id, name, each, fair, first_seen, seller, key FROM offers WHERE key = ?",
                         (offer,)).fetchone()
        o = r and (r[0], r[1], r[2], 1, r[3], r[4], r[6].rsplit("|", 1)[1], r[5])   # (its serial: the key's last part)
    else:
        o = ops.execute("SELECT item_id, item_name, price, bundle_size, fair, created_at, serial, seller FROM buy_orders "
                        "WHERE id = ?", (int(order_id),)).fetchone()
    if o is None:
        return None
    iid, name, price, bundle, fair, at, serial, seller = o
    now_ms = time.time() * 1000
    lo_ms = now_ms - 7 * 86_400_000
    out = {"name": name, "order": {"at": utc(at) * 1000, "price": price / max(bundle or 1, 1), "fair": fair},
           "fair": [], "sales": [], "note": None}
    if is_equip(iid):
        key, sell = copy_now(central, table, iid, serial, seller)
        if key is None:
            out["note"] = "its copy's stats aren't known: no identical copies to show"
            return out
        for seen, each, b, qty, st in central.execute(
                "SELECT seen_at, unit_price, bundle_size, quantity, stats FROM sales WHERE item_name = ? AND "
                "julianday(seen_at) >= julianday('now') - 7", (name,)):
            try:
                same = st and equip_feed.copy_key(json.loads(st)) == key
            except (ValueError, TypeError):
                same = False
            if same:
                out["sales"].append([utc(seen) * 1000, each / max(b or 1, 1), qty or 1])
        if sell:
            out["fair"] = [[lo_ms, sell], [now_ms, sell]]
        out["note"] = f"{len(out['sales'])} sales of copies with the same stats in 7 days; the line: their fair now"
        return out
    d = fair_item.assemble(fair_dir, str(iid))
    if d is None:
        out["note"] = "no fair history for this item"
        return out
    fair_item.trim(d, lo_ms)
    out["fair"] = [[p[0], p[1]] for p in d["fair"] if p[1] is not None]
    out["sales"] = [[r[0], r[3], r[4]] for r in d["sales"] if r[3] is not None]
    return out


def selfcheck():
    flips, lots = fifo([{"at": "2026-12-01T00:00:00Z", "item_id": 1, "units": 2, "price_each": 100, "fair": 300},
                        {"at": "2026-12-01T01:00:00Z", "item_id": 1, "units": 1, "price_each": 150, "fair": 300}],
                       [{"at": "2026-12-01T02:00:00Z", "item_id": 1, "units": 3, "net": 870, "name": "x"},
                        {"at": "2026-12-01T03:00:00Z", "item_id": 2, "units": 1, "net": 50}])
    assert [(f["units"], f["paid"], f["profit"]) for f in flips] == [(2, 100, 380), (1, 150, 140)], flips
    assert lots == {} and flips[0]["held_h"] == 2.0
    _, lots = fifo([{"at": "2026-12-01T00:00:00Z", "item_id": 1, "units": 2, "price_each": 100}],
                   [{"at": "2026-12-01T02:00:00Z", "item_id": 1, "units": 1, "net": 200}])
    assert lots[1][0][1] == 1
    f, _ = fifo([{"at": "2026-12-01T00:00:00Z", "item_id": 1, "units": 1, "price_each": 100}],
                [{"at": "2026-12-01T02:00:00Z", "item_id": 1, "units": 1, "paid": 300, "net": 291}])
    assert f[0]["sold_each"] == 300 and f[0]["net"] == 291, f
    secs = listed_in({"listed": [[1, "x", 0, 50], [1, "x", 100, 200], [None, "y", 0, 99]]})
    assert secs(1, "x", 40, 150) == 60 and secs(2, "y", 0, 10) == 10 and secs(3, "z", 0, 9) == 0
    assert no_trip("not bought: the money account can't afford it") == "no_mesos"
    assert from_result({"status": "done", "result": "bought 1 at 5"}) == "bought"
    assert from_result({"status": "open"}) == "waiting"
    for res, want in (("not bought: sold before the click", "sold_before"), ("not seen: the shop or the offer wasn't there",
                      "no_shop"), ("not bought: sold before we got there (the server's list)", "sold_before")):
        assert from_result({"status": "done", "result": res}) == want, res
    assert from_result({"status": "open", "created_at": "2026-01-01T00:00:00Z"}) == "too_old"
    assert _clip([[0, 10], [20, 30]], 5, 25) == 10
    h = holdings({"taken_at": "2026-12-01T00:00:00Z", "items": json.dumps([{"item_id": 1, "units": 1, "name": "a"},
                                                                             {"item_id": 1, "units": 1}])},
                 {"sales": [{"at": "2026-12-01T01:00:00Z", "item_id": 1, "units": 1}],
                  "buys": [{"at": "2026-11-30T00:00:00Z", "item_id": 1, "units": 2, "price_each": 10}]},
                 lambda i: 100, utc("2026-12-01T02:00:00Z"))
    assert h["items"][0]["units"] == 1 and h["worth"] == 100 and h["items"][0]["held_h"] == 26.0, h
    assert h["items"][0]["slots"] == 1 and h["slots"] == 1, h
    # slots: a stack is one slot; two copies of an NX look two; a sale empties a slot; a bought scroll joins its stack,
    # a bought equipment piece takes its own; an item not identified still takes one
    inv = {"taken_at": "2026-12-01T00:00:00Z", "items": json.dumps([
        {"where": "use", "item_id": 2040001, "units": 5}, {"where": "deco", "item_id": 1002000, "units": 1},
        {"where": "deco", "item_id": 1002000, "units": 1}, {"where": "etc", "item_id": None, "units": 3}])}
    rep = {"sales": [{"at": "2026-12-01T01:00:00Z", "item_id": 1002000, "units": 1}],
           "buys": [{"at": "2026-12-01T01:00:00Z", "item_id": 2040001, "units": 2},
                    {"at": "2026-12-01T01:00:00Z", "item_id": 1302000, "units": 2}]}
    h = holdings(inv, rep, lambda i: None, utc("2026-12-01T02:00:00Z"))
    assert h["tabs"] == {"use": 1, "deco": 1, "etc": 1, "equip": 2} and h["slots"] == 5, h["tabs"]
    assert {r["item_id"]: (r["slots"], r["units"]) for r in h["items"]} == {2040001: (1, 7), 1002000: (1, 1),
                                                                            1302000: (2, 2)}
    inv = {"taken_at": "2026-12-01T00:00:00Z", "items": "[]"}
    rep = {"buys": [{"at": "2026-12-01T01:00:00Z", "item_id": 1302000, "units": 1, "price_each": 50, "fair": 100, "order_id": 7},
                    {"at": "2026-12-01T01:30:00Z", "item_id": 1302000, "units": 1, "price_each": 50, "fair": 120}]}
    eq = lambda i: "equipment"   # noqa: E731
    h = holdings(inv, rep, lambda i: 90, utc("2026-12-01T02:00:00Z"), eq, copy_fair=lambda o: {7: 300}.get(o))
    assert h["items"][0]["worth"] == 420 and h["items"][0]["fair_of"] == "copy", h   # (300 now by its order + 120 at its buy)
    h = holdings(inv, rep, lambda i: 90, utc("2026-12-01T02:00:00Z"), eq)
    assert h["items"][0]["worth"] == 220, h
    assert offer_key("Ab", 5, 10.0, None) == "ab|5|10.0" and offer_key("Ab", 5, 10.0, "ff") == "ab|5|ff"
    t = utc("2026-12-02T18:40:58Z")
    assert store_listed({"listed_since": 1, "listed": [[1, "a", t - 999, t], [2, "b", t - 999, t - 600],
                                                       [3, "c", t - 999, t - 1]]}, "2026-12-02T18:40:58Z") == 2
    # (closed at t - 100 and opened again at t - 5 with the same two items: two up, not four)
    assert store_listed({"listed_since": 1, "listed": [[1, "a", t - 900, t - 100], [2, "b", t - 900, t - 100],
                                                       [1, "a", t - 5, t], [2, "b", t - 5, t]]}, "2026-12-02T18:40:58Z") == 2
    assert store_listed({"listed": []}, "2026-12-02T18:40:58Z") is None
    # transfers: A bought 3 of item 1 (2 at 100, then 1 at 150) and 1 of item 2 at 40, sold 1 of item 1, then handed
    # B 2 of item 1, 1 of item 2 and 1 of item 3 (no buy on record); B sells 2 of item 1 later
    tr = [{"at": "2026-12-01T05:00:00Z", "from": "A", "to": "B",
           "items": [(1, 2, "one"), (2, 1, "two"), (3, 1, "three")]}]
    reps = {"A": ("pcA", "x", {"buys": [{"at": "2026-12-01T00:00:00Z", "item_id": 1, "units": 2, "price_each": 100, "fair": 300},
                                        {"at": "2026-12-01T01:00:00Z", "item_id": 1, "units": 1, "price_each": 150, "fair": 310},
                                        {"at": "2026-12-01T01:00:00Z", "item_id": 2, "units": 1, "price_each": 40}],
                               "sales": [{"at": "2026-12-01T02:00:00Z", "item_id": 1, "units": 1, "net": 290}]}),
            "C": ("pcC", "y", {"buys": []})}
    moved = apply_transfers(reps, tr)
    assert reps["A"][2].get("outs") is None and "B" not in reps   # (the rows given aren't changed)
    b = moved["B"][2]["buys"]
    assert [(x["item_id"], x["units"], x["price_each"], x["fair"], x["at"]) for x in b] == [
        (1, 1, 100, 300, "2026-12-01T00:00:00Z"), (1, 1, 150, 310, "2026-12-01T01:00:00Z"),
        (2, 1, 40, None, "2026-12-01T01:00:00Z")], b
    assert moved["B"][:2] == (None, None) and moved["C"] == reps["C"]
    fa, la = fifo(moved["A"][2]["buys"], moved["A"][2]["sales"], moved["A"][2]["outs"])
    assert len(fa) == 1 and la == {}, (fa, la)   # (A: the one sale's flip, then nothing left: the rest went to B)
    fb, lb = fifo(b, [{"at": "2026-12-01T06:00:00Z", "item_id": 1, "units": 2, "net": 600}])
    assert [(f["paid"], f["profit"], f["held_h"]) for f in fb] == [(100, 200, 6.0), (150, 150, 5.0)] and lb == {2: [
        [utc("2026-12-01T01:00:00Z"), 1, 40.0, None]]}, (fb, lb)
    # A's holdings: its inventory taken before the hand-over less what went; after it, as recorded
    inv = {"taken_at": "2026-12-01T03:00:00Z", "items": json.dumps([{"where": "use", "item_id": 1, "units": 2},
                                                                    {"where": "etc", "item_id": 2, "units": 1},
                                                                    {"where": "setup", "item_id": 3, "units": 1}])}
    h = holdings(inv, moved["A"][2], lambda i: 10, utc("2026-12-01T07:00:00Z"))
    assert h["items"] == [] and h["slots"] == 0, h
    h = holdings(dict(inv, taken_at="2026-12-01T05:30:00Z", items="[]"), moved["A"][2], lambda i: 10,
                 utc("2026-12-01T07:00:00Z"))
    assert h["items"] == [], h
    # B's holdings: its first record (after the hand-over) has them; the moved buys are older, so not added again
    h = holdings({"taken_at": "2026-12-01T05:10:00Z", "items": json.dumps([{"where": "use", "item_id": 1, "units": 2}])},
                 moved["B"][2], lambda i: 300, utc("2026-12-01T05:20:00Z"))
    assert [(r["units"], r["paid"]) for r in h["items"]] == [(2, 125.0)], h   # (1 at 100 and 1 at 150: their average)
    assert all(set(x) >= {"at", "from", "to", "items"} and all(len(i) == 3 for i in x["items"]) for x in TRANSFERS)
    print("selfcheck: ok")


if __name__ == "__main__":
    selfcheck()

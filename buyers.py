"""The website's Buyers tab (owner, 2026-12-02: "some sort of running update on Buy Orders, and Inventory"): the buyer and
seller accounts (status, mesos, holdings, hours online and with real input), every buy order with its packet verdict
(buyer_report.py on each buyer PC), our flips' realized profit, and the market's edge against ours. Served by
central_server.py (/buyers, /api/buyers, /api/buyers/chart, POST /api/buyers/report, /api/buyers/todo). Standard library
plus pricing, equip_feed and trade_items.

Market edge (owner: "every single shop and offer and sale we saw, if it was something that we would have bought, it is
recorded ... with profits assuming it sold at what we would have listed it for"): the scraper judges every slot of a
shop it reads, sold ones too, by the buy rule as it reads it: one it takes is a buy order, or a "no order" (sold before
we read it, or skipped on the scraper, with why) sent the same way at the same moment (buyer.no_order; owner,
2026-12-09: "when we scan a shop it should immediately tell us a buy order or no-order and have them share a path";
was: a server pass over the uploaded shops, edge_update, minutes late). The no-orders are kept in edge.db's offers
(no_orders). Profit = what our store would net at its list price less the price (pricing.profit). Ours: our
bought orders; the market's: the offers seen sold that weren't ours; left: the rest (still up, or taken down unsold).
A listing that came and sold between two scraper visits is never seen.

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
    CREATE TABLE IF NOT EXISTS order_tries (order_id INTEGER NOT NULL, machine TEXT NOT NULL, verdict TEXT, detail TEXT,
        entered_at TEXT, bought_at TEXT, others TEXT, sold_after_s REAL, at TEXT NOT NULL, PRIMARY KEY (order_id, machine));
        -- every PC's own judgement of an order it went for, a race's other accounts too (FIRST_TIMES; 2026-12-11)
    CREATE TABLE IF NOT EXISTS buyer_reports (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS storage_state (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, slots INTEGER,
        src TEXT, items TEXT NOT NULL);   -- what each account has in storage, as it last said (storage.py; 2026-12-10)
    CREATE TABLE IF NOT EXISTS storage_events (id INTEGER PRIMARY KEY, account TEXT, machine TEXT, at TEXT NOT NULL,
        step TEXT NOT NULL, item_id INTEGER, name TEXT, units INTEGER, tab TEXT, fee INTEGER, received_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS storage_events_at ON storage_events(account, at);
    CREATE TABLE IF NOT EXISTS last_read (key TEXT PRIMARY KEY, s INTEGER);
        -- a Trades row's Last read once final (room_last_read's cache; "order:<id>" or a no-order's key; 2026-12-11)
    CREATE TABLE IF NOT EXISTS realized_sales (   -- every sale of our stores, for good: keep_realized (2026-12-15)
        account TEXT NOT NULL, sold_at TEXT NOT NULL, item_id INTEGER NOT NULL, n INTEGER NOT NULL, name TEXT,
        variant TEXT, serial TEXT, units INTEGER, sold_each REAL, net_each REAL, blend REAL, full_each REAL, cuts INTEGER,
        cut_pct REAL, listed_h REAL, held_h REAL, bought_at TEXT, paid_each REAL, fair_bought REAL, profit REAL,
        saved_at TEXT NOT NULL, PRIMARY KEY (account, sold_at, item_id, n));
"""
EDGE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS offers (key TEXT PRIMARY KEY, item_id INTEGER, name TEXT, kind TEXT, seller TEXT,
        each REAL, units INTEGER, fair REAL, channel INTEGER, room INTEGER, first_seen TEXT, last_seen TEXT,
        sold_at TEXT, sold_units INTEGER, why TEXT, lows TEXT);
    CREATE INDEX IF NOT EXISTS offers_seen ON offers(last_seen);
    CREATE INDEX IF NOT EXISTS offers_sold ON offers(sold_at);
    CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v);
"""
TS = "%Y-%m-%dT%H:%M:%SZ"
LIVE_S = 120          # an account beating this recently is up
ON_ORDER_S = 600      # a claimed order this recent is the trip it's on
REFUSED = ("over_line", "list_cut", "refused")   # the server's own no to an order: the tab's Refused table, no trade of ours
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


# The buyer's own "no" before any trip (buyer.order_units, room_mover's declined; and the texts of older code): not
# tried. Was judged "no_packets" (no recording of a trip there was never meant to be) and counted a missed buy: 298 orders
# 12-07..12-14, 271 of them star sets under the old 60% rule (owner, 2026-12-14, order 5103: "do your proposed fix").
TURNED_DOWN = ("not worth a trip", "not an item we buy", "not a buy to sell to an npc", "equipment buying is off",
               "never bought", "too little traded", "stars are bought only at", "declined by the buy rule")


def no_trip(result):
    """The verdict of an order its result says we never went for (buyer_report.py's too), else None."""
    r = (result or "").lower()
    if any(t in r for t in TURNED_DOWN):
        return "not_tried"
    if "can't afford" in r or "cannot afford" in r:
        return "no_mesos"
    if r.startswith("skipped: seen"):
        return "too_old"
    if r.startswith("skipped: its shop closed"):   # (within a second of the scraper being in it: cancelled, not a missed
        return "shut_at_once"                      #  buy; central_server.order_closes; owner, 2026-12-15, order 5482)
    if r.startswith("skipped: over the line"):   # (the server's low-offer line: central_server._judge_order)
        return "over_line"
    if r.startswith("skipped: over the bid at our cut list") or (
            r.startswith("skipped: not a buy at our list price") and "before the cut" in r):
        return "list_cut"   # (the server's own ask of the buy rule refused it at a list price another seller's offer of
        #                     the last 60 min cut: central_server._rule; the first wording: before 2026-12-14)
    if r.startswith("skipped: not a buy at our list price"):
        return "refused"    # (the server's buy rule refused what the sending PC took for a buy, no cut in it: a PC on
        #                     older code; owner, 2026-12-15, order 5378 in Low 60m with a 60-min low over its price)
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

def post_storage(db, body):
    """POST /api/storage (storage.report): {account, machine, at, slots, from, items: [{tab, item_id, name, units}],
    events: [{at, step: "put" | "take", item_id, name, units, tab, fee}]} -> {"ok", "events"}. The latest state per
    account; every step kept."""
    account, machine = str(body.get("account") or ""), str(body.get("machine") or "")
    items = body.get("items")
    if not account or not isinstance(items, list) or not body.get("at"):
        raise ValueError("a storage report needs its account, at and items")
    db.execute("INSERT INTO storage_state (account, machine, at, slots, src, items) VALUES (?, ?, ?, ?, ?, ?) "
               "ON CONFLICT(account) DO UPDATE SET machine = excluded.machine, at = excluded.at, slots = excluded.slots, "
               "src = excluded.src, items = excluded.items",
               (account, machine, body["at"], body.get("slots"), body.get("from"), json.dumps(items)))
    n = 0
    for e in body.get("events") or []:
        if e.get("step") not in ("put", "take"):
            continue
        db.execute("INSERT INTO storage_events (account, machine, at, step, item_id, name, units, tab, fee, received_at) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
                   (account, machine, e.get("at") or body["at"], e["step"], e.get("item_id"), e.get("name"),
                    e.get("units"), e.get("tab"), e.get("fee")))
        n += 1
    db.commit()
    return {"ok": True, "events": n}


def _units(item_id, units):
    """A stack's units as the holdings count them: a star or bullet set is one item, whatever its charge (the stock
    record's own rule, store.record_inventory; trade_items.RECHARGE). Storage's rows came with the charge: Illusionists'
    three Tobi Throwing Star sets, 3,000 units at 3.41m each, 10,234m held (2026-12-09 21:52)."""
    import trade_items
    if item_id is not None and int(item_id) // 10000 in trade_items.RECHARGE:
        return 1
    return int(units or 1)


def place(rows, stor, group_of=None):
    """Each holdings row's "stored": how many of its units are in storage, as the account last said (storage_of). An item
    of several rows (by_copy): the copies whose serials are stored; from a PC that doesn't send them, the ones held longest."""
    left = {}
    for r in sorted(rows, key=lambda r: -(r.get("held_h") or 0)):
        iid = r["item_id"]
        h = (stor.get("held_units") or {}).get(iid, 0)   # (a held row's own; the rest the item's other rows')
        if r.get("held") and not r.get("others"):
            r["stored"] = min(r["units"], h)
            continue
        sent, mine = (stor.get("serials") or {}).get(iid), r.pop("serials", None)
        if sent and mine:
            r["stored"] = sum(1 for k in mine if k in sent)
        else:
            free = left.setdefault(iid, stor["units"].get(iid, 0) - h)
            r["stored"] = max(0, min(r["units"], free))
            left[iid] = free - r["stored"]
        if r.get("where") == "storage" and r["stored"] < r["units"]:   # (taken out since the stock record: the tab it's in)
            r["where"] = _tab(iid, group_of) or r["where"]


def storage_of(ops, account, group_of=None):
    """An account's storage as it last said: {at, slots, used, tabs: {tab: slots}, units: {item_id: units}, from, held:
    {short name: units} (the hold list's, is_held), held_units: {item_id: units}}, or None: never told. tabs: the Storage
    Keeper's own, as the PC sent it (owner, 2026-12-15: "split out storage by category as well"); never Deco: he takes
    nothing of that tab (owner, 2026-12-17: "storage can't store deco items")."""
    try:
        r = ops.execute("SELECT at, slots, src, items FROM storage_state WHERE account = ?", (account,)).fetchone()
    except Exception:   # noqa: BLE001  (an ops.db from before storage)
        return None
    if not r:
        return None
    import trade_items
    items = json.loads(r[3] or "[]")
    tabs, units, held_units, serials = {}, {}, {}, {}
    held = dict.fromkeys(trade_items.HOLD_SHORT.values(), 0)   # (the hold list's by short name; owner, 2026-12-17)
    for it in items:
        tab = it.get("tab") or (it.get("item_id") is not None and _tab(int(it["item_id"]), group_of)) or "?"
        tabs[tab] = tabs.get(tab, 0) + 1
        if it.get("item_id") is not None:
            iid, n = int(it["item_id"]), _units(it["item_id"], it.get("units"))
            units[iid] = units.get(iid, 0) + n
            if it.get("serial"):
                serials.setdefault(iid, set()).add(_skey(it["serial"]))
            if is_held(it):
                k = trade_items.HOLD_SHORT.get(iid) or it.get("name") or str(iid)
                held[k] = held.get(k, 0) + n
                held_units[iid] = held_units.get(iid, 0) + n
    return {"at": r[0], "slots": r[1], "from": r[2], "used": len(items), "tabs": tabs, "units": units, "held": held,
            "held_units": held_units, "serials": serials}


def is_held(it):
    """A stock or storage row on the owner's hold list: marked so by its PC (storage.record_items: an equipment copy by
    its stats), or held by its id (trade_items.HOLD_IDS)."""
    import trade_items
    return it.get("item_id") is not None and (bool(it.get("held")) or int(it["item_id"]) in trade_items.HOLD_IDS)


def copy_held(b):
    """A buy of a held equipment copy (mark_held_buys), not of a whole held item: kept out of its item's other copies'
    lots and flips (never sold), its held row's paid from it."""
    import trade_items
    return bool(b.get("held")) and b.get("item_id") is not None and int(b["item_id"]) not in trade_items.HOLD_IDS


def mark_held_buys(ops, reports):
    """Each report's buys of a held equipment copy marked "held", by their buy order's copy key (buy_orders.low_key,
    trade_items.held_key): the PCs' buys carry no stats. Owner, 2026-12-18: "on buyers tab, can you add the purchased
    price for the work gloves. I'm not sure why that isn't there" (the held copy's row had no paid: its buy wasn't told
    from the item's other copies')."""
    import trade_items
    want = {int(b["order_id"]) for _, _, rep in reports.values() for b in (rep or {}).get("buys") or []
            if b.get("order_id") and b.get("item_id") in trade_items.HOLD_COPIES}
    if not want:
        return
    try:
        held = {i for i, iid, key in ops.execute(f"SELECT id, item_id, low_key FROM buy_orders WHERE id IN "
                                                 f"({','.join('?' * len(want))})", sorted(want))
                if trade_items.held_key(iid, key)}
    except sqlite3.OperationalError:   # (an ops.db from before low_key)
        return
    for _, _, rep in reports.values():
        for b in (rep or {}).get("buys") or []:
            if b.get("order_id") and int(b["order_id"]) in held:
                b["held"] = True


def held_counts(hold, stor):
    """{short name: units} of the hold list's an account has, wherever they are (owner, 2026-12-17: "storage can't store
    deco items ... automatically have it in held updated correctly. so it still shows how many we have"): the holdings'
    held rows (its tabs and storage), or what it last said is stored when that's more (a Work Gloves copy stored since the
    last stock record). Every short name shown, 0 too. "Others", last: what waits for the owner's OK to be sold (got at a
    fair of trade_items.SELL_OK_FAIR or more; owner, 2026-12-24)."""
    import trade_items
    out = dict.fromkeys(trade_items.HOLD_SHORT.values(), 0)
    out.update((stor or {}).get("held") or {})
    others = 0
    for r in (hold or {}).get("items") or []:
        if r.get("others"):
            others += r["units"]
        elif r.get("held"):
            k = trade_items.HOLD_SHORT.get(r["item_id"]) or r.get("name") or str(r["item_id"])
            out[k] = max(out.get(k, 0), r["units"])
    return dict(out, Others=others)


def report(db, body):
    """POST /api/buyers/report (buyer_report.py): {machine, account, verdicts: [...], online, active, buys, sales, listed,
    listed_since, listed_units, listed_rows, sell_ok: [[item_id, serial key or None, when]]} (listed: the holdings' listed hours, buyer_report.listed_spans;
    listed_units: each span's units in the store as it opened; listed_rows: the store's slots it fills)."""
    machine, account = str(body.get("machine") or ""), str(body.get("account") or "")
    if not machine or not account:
        raise ValueError("a report needs its machine and account")
    now = time.strftime(TS, time.gmtime())
    n = 0
    for v in body.get("verdicts") or []:
        row = (int(v["id"]), machine, str(v.get("verdict") or "")[:30] or None, (v.get("detail") or None) and
               str(v["detail"])[:300], v.get("entered_at"), v.get("bought_at"),
               json.dumps(v["others"][:10]) if v.get("others") else None, v.get("sold_after_s"), now)
        db.execute("INSERT OR REPLACE INTO order_tries (order_id, machine, verdict, detail, entered_at, bought_at, others, "
                   "sold_after_s, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", row)
        n += 1
        claimer = db.execute("SELECT claimed_by FROM buy_orders WHERE id = ?", (row[0],)).fetchone()
        if claimer and claimer[0] not in (None, machine):
            continue   # (a race's other account: its try only; the order's verdict stays its claimer's, its buyer's)
        db.execute("INSERT OR REPLACE INTO order_verdicts (order_id, machine, verdict, detail, entered_at, bought_at, "
                   "others, sold_after_s, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", row)
    keep = {k: body.get(k) for k in ("since", "online", "active", "buys", "sales", "listed", "listed_since",
                                     "listed_units", "listed_rows", "sell_ok")}
    db.execute("INSERT OR REPLACE INTO buyer_reports (account, machine, at, body) VALUES (?, ?, ?, ?)",
               (account, machine, now, json.dumps(keep, separators=(",", ":"))))
    db.commit()
    return {"verdicts": n}


# ---------- every realized sale, kept for good ----------
# Owner, 2026-12-15: "i want to make sure we are saving this realized trades with the item exact variant or item itself and
# number of cuts and total discount %. as this will eventually become valuable data i can use to model selling time and
# real final sale price". A report holds its PC's last 14 days and replaces the one before it; this table only grows. It
# begins with the timed cuts, REALIZED_FROM (owner, the same day: "we can just start it today from all of today's sales that
# had the actual cut and cut% logic. previous sales and the cut method was crude and unreliable for data and analysis").
# variant: the Variants tab's key ("item id|copy key") of a regular equipment copy as we sold it (sold_variant), None when
# it isn't known;
# the item id for everything else. sold_each: the store's price, net_each: after its fee. blend: the blended fair its
# set-up listed it by; full_each: the price at that blend, cut_pct: how far under it the sale was (percent, every cut
# together), cuts: how many timed cuts (None: no set-up on record listed it at that price). listed_h: hours in our store, held_h:
# from its buy to its sale, bought_at, paid_each, fair_bought: its buy's. A stack's sale that took units of several buys:
# their average, its oldest buy's time; profit: the whole sale's, None when a unit's buy isn't known.
REALIZED_FROM = "2026-12-15T07:46:00Z"   # (01:46 CST: OWNER_DECISIONS 227's cuts live; the first set-up by them 01:48:59)
REALIZED = ("account", "sold_at", "item_id", "n", "name", "variant", "serial", "units", "sold_each", "net_each", "blend",
            "full_each", "cuts", "cut_pct", "listed_h", "held_h", "bought_at", "paid_each", "fair_bought", "profit", "saved_at")


def realized_rows(ops, central, account, body, is_equip, again=False):
    """The rows (dicts of REALIZED) of the sales in an account's report body that keep_realized has to write: all of them
    when one isn't in the table yet, or the report now tells another variant, or a blend, price or cut count the table
    lacks, or again is set; [] otherwise (most reports). n tells apart two sales of one item in one second, in the log's order. ops, central:
    read-only connections."""
    sales, count = [], {}
    for s in body.get("sales") or []:
        t = utc(s.get("at"))
        if t is None or s.get("item_id") is None:
            continue
        k = (iso(t), int(s["item_id"]))
        count[k] = count.get(k, -1) + 1
        sales.append((k + (count[k],), dict(s, n=count[k])))
    have = {tuple(r[:3]): r[3:] for r in ops.execute(
        "SELECT sold_at, item_id, n, variant, blend, full_each, cuts FROM realized_sales WHERE account = ?", (account,))}
    news = lambda k, s: (k not in have or (is_equip(k[1]) and s.get("key") not in (None, have[k][0]))   # noqa: E731
                         or any(h is None and s.get(c) is not None for h, c in zip(have[k][1:], ("blend", "full", "cuts"))))
    kept = [(k, s) for k, s in sales if k[0] >= REALIZED_FROM]   # (the earlier ones: only to follow the buys, lots_of)
    if not again and not any(news(k, s) for k, s in kept):
        return []
    reports = {account: (None, None, dict(body, sales=[s for _, s in sales]))}
    if any(account in (tr["from"], tr["to"]) for tr in TRANSFERS):
        for a, b in ops.execute("SELECT account, body FROM buyer_reports WHERE account != ?", (account,)):
            reports[a] = (None, None, json.loads(b))
    moved = apply_transfers(reports)
    mark_held_buys(ops, moved)   # (a held equipment copy's buys: never matched to another copy's sale, as on the tab)
    rep = moved[account][2]
    flips, _ = lots_of([b for b in rep.get("buys") or [] if not copy_held(b)], rep.get("sales") or [],
                       rep.get("outs") or [], opens_of(rep) if rep.get("listed_since") is not None else None)
    of = {}
    for f in flips:
        of.setdefault((f["sold_at"], f["item_id"], f["n"]), []).append(f)
    orders = {}   # (a copy's own buy order: what we paid for it, its fair then, when)
    for iid, serial, price, bundle, fair, at in ops.execute(
            "SELECT item_id, serial, price, bundle_size, fair, done_at FROM buy_orders WHERE serial IS NOT NULL "
            "AND result LIKE 'bought%' AND price > 0 ORDER BY id"):
        orders[iid, _skey(serial)] = (price / max(bundle or 1, 1), fair, at)
    now, out = iso(time.time()), []
    for k, s in kept:
        iid, sk, units = k[1], _skey(s.get("serial")), max(int(s.get("units") or 1), 1)
        sold = float(s["paid"]) / units if s.get("paid") else None
        net = float(s["net"]) / units if s.get("net") else None
        full, mine, order = s.get("full"), of.get(k) or [], orders.get((iid, sk)) if sk else None
        r = dict.fromkeys(REALIZED)
        r.update(account=account, sold_at=k[0], item_id=iid, n=k[2], name=s.get("name"), serial=s.get("serial") or None, units=units,
                 sold_each=sold, net_each=net, blend=s.get("blend"), full_each=full, cuts=s.get("cuts"), saved_at=now,
                 cut_pct=round(100 * (1 - sold / full), 2) if sold and full else None,
                 variant=str(iid) if not is_equip(iid) else s.get("key") or sold_variant(central, iid, sk, k[0]))
        if sk and any(f["serial"] != sk for f in mine):   # (lots_of gave it another copy: its own buy is older than the
            mine = []                                     #  report's 14 days, or had no serial; its order, or nothing)
            if order and utc(order[2]) is not None:
                r.update(paid_each=order[0], fair_bought=order[1], bought_at=iso(utc(order[2])),
                         held_h=round((utc(k[0]) - utc(order[2])) / 3600, 2),
                         profit=round((net - order[0]) * units) if net is not None else None)
        n = sum(f["units"] for f in mine)
        if n:
            mean = lambda c: sum(f[c] * f["units"] for f in mine) / n if all(f.get(c) is not None for f in mine) else None   # noqa: E731
            r.update(paid_each=mean("paid"), fair_bought=mean("fair"), bought_at=min(f["bought_at"] for f in mine),
                     held_h=round(mean("held_h"), 2), listed_h=round(mean("listed_s") / 3600, 2)
                     if rep.get("listed_since") is not None else None,
                     profit=sum(f["profit"] for f in mine) if n == units else None)
        if s.get("listed_h") is not None:   # (the copy's own hours: buyer_report.with_cuts)
            r["listed_h"] = s["listed_h"]
        out.append(r)
    return out


READ_SLACK_S = 30   # a shop read this long after a time still tells the copy as it was then (an order's time is its read's, in whole
#                     seconds; nobody buys a copy, scrolls it and opens a store with it in half a minute)


def copy_read(central, item_id, serial, at=None, key=None):
    """(stats dict, scrolls taken) of an equipment copy as last read in a shop by a time (at: ISO; None: its newest read),
    or None. serial: whole, or its first 10 digits (_skey). key: only a read of these stats (equip_feed.copy_key).
    A row about the past names its time: a buyer scrolls the copy and puts it up again under the same serial (owner,
    2026-12-23, four Black Napoleons sold as LUK 3 with 5 slots left, one of them shown as the LUK 13 with none left its
    buyer had made of it 19 minutes later: "I want this to extend to all items"; 48 of the last 300 copies sold)."""
    import equip_feed
    if not serial:
        return None
    hi = serial if len(serial) > 10 else serial + "g"
    # (CROSS JOIN and the +: always by the serial's own few reads, never the item's million)
    rows = central.execute("SELECT stats, upgrades FROM listings WHERE serial >= ? AND serial <= ? AND +item_id = ? AND stats IS NOT "
                           "NULL ORDER BY +id DESC", (serial, hi, item_id)) if at is None else central.execute(
        "SELECT l.stats, l.upgrades FROM listings l CROSS JOIN scans s ON s.id = l.scan_id WHERE l.serial >= ? AND l.serial <= ? "
        "AND +l.item_id = ? AND l.stats IS NOT NULL AND julianday(s.scanned_at) <= julianday(?) + ? / 86400.0 "
        "ORDER BY julianday(s.scanned_at) DESC, +l.id DESC", (serial, hi, item_id, at, READ_SLACK_S))
    for text, upgrades in rows:
        try:
            st = json.loads(text)
        except (TypeError, ValueError):
            continue
        if isinstance(st, dict) and (key is None or equip_feed.copy_key(st) == key):
            return st, upgrades
    return None


def sold_variant(central, item_id, sk, sold_at):
    """The Variants tab's key of an equipment copy as we sold it: its stats as last read in a shop by then, or None. Not
    the newest read (Arc Staff 1c49c7926a, sold 2026-12-10 with 7 slots left, read at 1 slot and 8 more magic attack
    40 min later; 109 of 546 sales were saved as what the copy became, on the table's first day). Against our own
    set-ups' keys: 22 of 22 the same."""
    import equip_feed
    r = copy_read(central, item_id, sk, sold_at)
    key = equip_feed.copy_key(r[0]) if r else None
    return f"{item_id}|{key}" if key else None


def keep_realized(db, rows):
    """realized_rows put in the table: a sale once, a later report only filling in what the first didn't know (a buy older
    than the report's 14 days leaves the report, not the table). The variant alone is the newest report's: what it is
    worked out from doesn't leave, and the PC's own word or a shop read that came in late is better than none. Nothing from
    before REALIZED_FROM stays (the first day's table had the sales since 12-02)."""
    if rows:
        db.execute("DELETE FROM realized_sales WHERE sold_at < ?", (REALIZED_FROM,))
        cols = [c for c in REALIZED if c not in ("account", "sold_at", "item_id", "n", "saved_at")]
        db.executemany(f"INSERT INTO realized_sales ({', '.join(REALIZED)}) VALUES ({', '.join(':' + c for c in REALIZED)}) "
                       "ON CONFLICT (account, sold_at, item_id, n) DO UPDATE SET "
                       + ", ".join(f"{c} = excluded.{c}" if c == "variant" else f"{c} = COALESCE({c}, excluded.{c})"
                                   for c in cols), rows)
        db.commit()
    return len(rows)


def realized(ops, since=None, until=None):
    """GET /api/realized?since=&until= (ISO, by sale time; none: every sale kept): {"sales": [a dict of REALIZED a sale]},
    the oldest first."""
    lo, hi = (iso(utc(x)) if x else None for x in (since, until))
    return {"sales": [dict(zip(REALIZED, r)) for r in ops.execute(
        f"SELECT {', '.join(REALIZED)} FROM realized_sales WHERE sold_at >= COALESCE(?, '') AND sold_at < COALESCE(?, '9') "
        "ORDER BY sold_at, account, item_id, n", (lo, hi))]}


TODO_COLS = ("id", "created_at", "claimed_at", "done_at", "channel", "room", "seller", "item_id", "price", "units",
             "result", "serial")


def todo(db, machine, hours, every=False):
    """GET /api/buyers/todo: the orders `machine` finished in the last `hours`, without a verdict yet (every: all): the
    ones it claimed (or bought), and the ones it raced another account for without its own try judged yet (FIRST_TIMES:
    the first account's times)."""
    raced = ("o.raced_by IS NOT NULL AND EXISTS (SELECT 1 FROM json_each(o.raced_by) WHERE value = :m)"
             if "raced_by" in {r[1] for r in db.execute("PRAGMA table_info(buy_orders)")} else "0")
    rows = db.execute(f"SELECT {', '.join('o.' + c for c in TODO_COLS)} FROM buy_orders o LEFT JOIN order_verdicts v "
                      "ON v.order_id = o.id LEFT JOIN order_tries t ON t.order_id = o.id AND t.machine = :m "
                      "WHERE o.status = 'done' AND julianday(o.done_at) >= julianday('now') - :h / 24.0 AND "
                      f"((o.claimed_by = :m AND (:all OR v.order_id IS NULL)) OR (o.claimed_by IS NOT :m AND {raced} "
                      "AND (:all OR t.order_id IS NULL))) ORDER BY o.id",
                      {"m": machine, "h": float(hours), "all": int(bool(every))}).fetchall()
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


def _skey(serial):
    """A copy's serial as every reading of it has it (equip_feed.serial_key: its first 10 hex digits)."""
    if not serial:
        return None
    return serial[6:] if serial.startswith("000000") else serial[:10]


def lots_of(buys, sales, outs=(), opens=None):
    """Every unit bought followed to its sale: each store sale unit matched to the oldest unsold unit bought of its item
    (one in the store before one in the tabs). -> (flips [{item_id, name, bought_at, sold_at, units, paid, sold_each, net,
    profit, held_h, listed_s, serial (the copy's key or None), cuts, cut_pct}], held lots {item_id: [[bought_at, units, paid each, fair,
    listed s, in the store since or None, the copy's serial or None], ...]}, oldest first).
    A sale with the copy's serial (equipment: the game server's own word on which copy sold; store_policy) is that
    copy's (owner, 2026-12-09, Counterfeits' Blue Sauna Robe: paid 560,000, "sold" at 112,999: a 12-01 copy gone with
    no sale logged had pushed every later sale one copy back; that sale was a 9,000 copy's, the 560k copy sold at
    1,369,999): its lot by the serial, the store's time on it (the copy in the store was the one that sold). A sale
    without one, or with one no buy has: the oldest unit as before, of those no serial sale takes.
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
    bought = {(b["item_id"], _skey(b.get("serial"))) for b in buys if _skey(b.get("serial"))}
    claimed = {(s["item_id"], _skey(s.get("serial"))) for s in sales if (s["item_id"], _skey(s.get("serial"))) in bought}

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
                [t, int(r.get("units") or 1), float(r.get("price_each") or 0), r.get("fair"), 0.0, None,
                 _skey(r.get("serial"))])
            continue
        if what in ("open", "shut"):
            q = lots.get(r[0]) or []
            shut(q, t)
            left, i = r[1], 0
            while what == "open" and i < len(q) and (left is None or left > 0):
                x = q[i]
                if left is not None and x[1] > left:   # (more held than listed: the rest of this buy's stays in the tabs)
                    q.insert(i + 1, [x[0], x[1] - left, x[2], x[3], x[4], None, x[6]])
                    x[1] = left
                x[5] = t
                left = None if left is None else left - x[1]
                i += 1
            continue
        iid, units, sale = r["item_id"], int(r.get("units") or 1), what == "sale"
        net_each = float(r.get("net") or r.get("paid") or 0) / max(units, 1)
        sold_each = float(r["paid"]) / max(units, 1) if r.get("paid") else None   # (the store's price, before the fee)
        q = lots.get(iid) or []
        sk = _skey(r.get("serial"))
        mine = next((k for k, x in enumerate(q) if sk and x[6] == sk), None)
        if mine is not None and sale and q[mine][5] is None:   # (the store's time on the copy that sold)
            j = next((k for k, x in enumerate(q) if x[5] is not None and x[6] != sk), None)
            if j is not None:
                q[mine][4:6], q[j][4:6] = q[j][4:6], q[mine][4:6]
        while units and q:
            free = [k for k, x in enumerate(q) if (iid, x[6]) not in claimed] or list(range(len(q)))
            i = mine if mine is not None else next((k for k in free if (q[k][5] is not None) == sale), free[0])
            mine = None
            x = q[i]
            take = min(units, x[1])
            if sale:
                flips.append({"item_id": iid, "n": r.get("n"), "fair": x[3], "name": r.get("name"), "bought_at": iso(x[0]), "sold_at": iso(t),
                              "units": take, "paid": x[2], "sold_each": sold_each, "net": net_each,
                              "profit": round((net_each - x[2]) * take), "held_h": round((t - x[0]) / 3600, 1),
                              "listed_s": r["listed_h"] * 3600 if r.get("listed_h") is not None   # (the copy's own:
                              else x[4] + (max(0.0, t - x[5]) if x[5] is not None else 0.0),   # buyer_report.with_cuts)
                              "serial": x[6] or sk,   # (the copy's serial key: its row's chart, the variant's)
                              # (the timed cuts it had had and how far under its full price it sold, percent, in all:
                              #  buyer_report.with_cuts; None: before the cuts, or a report from before this)
                              "cuts": r.get("cuts"), "cut_pct": round(100 * (1 - sold_each / r["full"]), 1)
                              if r.get("cuts") is not None and r.get("full") and sold_each else None})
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


def by_copy(r, kept, left, key_of, waits):
    """An equipment item's row as one for each different copy held (owner, 2026-12-24: "we have two black napolean cap but
    in stock it groups them together even though I think they are a separate variant"): [(row, its buys of kept, its units
    with no buy on record, whether it waits for the owner's OK)]. kept: [(units, lots_of's lot)]; key_of(lot): the copy's key
    of its buy order ("item id|copy key"; None: not known); waits(lot): sell_ok.py's rule. The rows carry "variant" and "left"
    (the Variants tab's words for its stats, its slots left) and "serials". Units with no buy on record: a row of their own
    ("rest")."""
    import variants
    groups = {}
    for n, x in kept:
        groups.setdefault((key_of(x) or f"? {x[6]}", waits(x)), []).append((n, x))
    out = []
    for (key, wait), mine in groups.items():
        n = sum(k for k, _ in mine)
        row = dict(r, units=n, slots=n if len(groups) > 1 or left else r["slots"], serials=[x[6] for _, x in mine])
        if "|" in key:
            vkey = key.split("|", 1)[1]
            row.update(variant=variants.label(vkey), left=json.loads(vkey)[1])
        out.append((row, mine, 0, wait))
    if left:
        out.append((dict(r, units=left, slots=left, rest=True, serials=[]), [], left, False))
    return out


def holdings(inv, rep, fair_of, now, group_of=None, copy_fair=None, sold=None, order_of=None):
    """What an account holds, by inventory slot (owner, 2026-12-02: "instead of units, it should first say slots. so
    stackables that are all in one stack is a slot"): its latest inventory record (taken as its store opens, before
    listing: everything back in its tabs) less its store's sales since and plus its buys since. Each item's slots,
    units, worth at fair, how long its oldest unsold unit has been held; each tab's slots used (an item not identified
    still takes one) against SLOT_LIMIT. order_of(order id): (the copy key it was bought as, the page's fair then):
    equipment then a row for each different copy (by_copy)."""
    if not inv:
        return None
    import trade_items
    taken = utc(inv["taken_at"])
    items, other = {}, {}
    record = json.loads(inv["items"] or "[]")
    # (what the owner OK'd selling at 5M or more, as the account's report has it (sell_ok.py): a copy by its serial key, else
    #  the item's units got by then; owner, 2026-12-24: "when I remove an item from held to stock it shows on the buyer tab")
    oks = [(int(i), sk, at or 0) for i, sk, at in (rep or {}).get("sell_ok") or [] if i is not None]
    okd = lambda iid, x, equip: any(i == iid and (sk == x[6] if equip else not sk and at >= x[0]) for i, sk, at in oks)   # noqa: E731
    for it in record:
        where = it.get("where") or "?"
        if it.get("item_id") is None:
            other[where] = other.get(where, 0) + 1
            continue
        # (the hold list's: a row of their own, never sold, valued at their PC's fair when it sent one; owner, 2026-12-17:
        #  "a split out $m for just those items fair ... split out of inventory for held")
        held = is_held(it)
        r = items.setdefault(("held", it["item_id"]) if held else it["item_id"],
                             {"item_id": it["item_id"], "name": it.get("name"), "units": 0, "where": where, "stacks": [],
                              **({"held": True, "sent": [0, 0]} if held else {})})
        n = _units(it["item_id"], it.get("units"))
        r["stacks"].append([where, n])
        r["units"] += n
        if held and it.get("fair"):
            r["sent"][0] += n
            r["sent"][1] += n * float(it["fair"])
        if r["where"] in ("store", "storage") and where not in ("store", "storage"):
            r["where"] = where   # (the tab it goes back to)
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
            held = is_held(b)   # (a held copy by its stats: with the next stock record, from storage)
            r = items.setdefault(("held", iid) if held else iid,
                                 {"item_id": iid, "name": b.get("name"), "units": 0, "where": _tab(iid, group_of) or "?",
                                  "stacks": [], **({"held": True, "sent": [0, 0]} if held else {})})
            r["units"] += n
            whole = [st for st in r["stacks"] if st[0] == r["where"] and st[1] > 0]
            if r["where"] in STACKS and iid // 10000 not in (207, 233) and whole:
                whole[0][1] += n
            else:
                r["stacks"] += [[r["where"], 1] for _ in range(n)] if r["where"] not in STACKS else [[r["where"], n]]
    listed_since = (rep or {}).get("listed_since")
    buys = (rep or {}).get("buys") or []
    _, lots = sold or lots_of([b for b in buys if not copy_held(b)], (rep or {}).get("sales") or [],
                              (rep or {}).get("outs") or [], opens_of(rep) if listed_since is not None else None)
    _, held_lots = lots_of([b for b in buys if copy_held(b)], [])   # (a held copy's own buys: never sold)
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
            elif where != "storage":   # (storage's slots aren't the tabs': storage_of has them)
                tabs[where] = tabs.get(where, 0) + 1
        if r["units"] <= 0:
            continue
        hsent = r.pop("sent", None)   # (the hold list's: [units, worth] of those its PC sent a fair with)
        # (their buys, what was paid: every buy of a held item; a held equipment copy's, its own buys by their order's
        #  copy key (mark_held_buys; owner, 2026-12-18: "add the purchased price for the work gloves"))
        lot = (held_lots if r.get("held") and r["item_id"] not in trade_items.HOLD_IDS else lots).get(r["item_id"])
        # the units held, each by its own buy: the newest lots (the oldest are sold first), as many as are held
        kept, left = [], r["units"]
        for x in reversed(lot or []):
            take = min(left, x[1])
            if take:
                kept.insert(0, (take, x))
                left -= take
        equip = group_of is not None and group_of(r["item_id"]) == "equipment"
        order = lambda x, i: (order_of and order_of(order_at.get((r["item_id"], x[0]))) or (None, None))[i]   # noqa: E731
        # (got at a fair of 5M a unit or more: sold only with the owner's OK, so under Held, Others, not in Stock, whatever
        #  it's worth now; sell_ok.waits, on the same buys. Owner, 2026-12-24: "once they enter others they stay there")
        waits = lambda x: (max(x[3] or 0, order(x, 1) or 0) >= trade_items.SELL_OK_FAIR   # noqa: E731
                           and (equip or x[0] >= trade_items.SELL_OK_FROM) and not okd(r["item_id"], x, equip))
        parts = by_copy(r, kept, left, lambda x: order(x, 0), waits) \
            if equip and order_of and kept and not r.get("held") else [(r, kept, left, any(waits(x) for _, x in kept))]
        base = fair_of(r["item_id"]) or (lot[-1][3] if lot else None)
        for r, kept, left, wait in parts:   # (equipment: a row for each different copy)
            fair = base
            worth = round(fair * r["units"]) if fair else None
            r["fair_of"] = "item"
            if equip and lot:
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
            if hsent:   # (their PC's fair for the units it sent one with, the item's for the rest; never listed)
                f = fair_of(r["item_id"])
                rest = r["units"] - hsent[0]
                if rest > 0 and r["item_id"] not in trade_items.HOLD_IDS:
                    # (a held equipment copy bought since the stock record, which no PC has sent a fair with yet: at the held
                    #  copy's fair, never the item's: the plain item's ~43k had Illusionists' two Work Gloves at 22.2M each
                    #  (owner, 2026-12-21: "why is fair for work gloves 22mil"). The one copy on the list (HOLD_COPIES): the
                    #  fair its PC sent for the others, else its own order's copy now (copy_fair), else its buy's)
                    each = hsent[1] / hsent[0] if hsent[0] else None
                    newest, left_new = [], rest
                    for n, x in reversed(kept):
                        take = min(n, left_new)
                        if take:
                            newest.append((take, x))
                            left_new -= take
                    vals = [(n, each or (copy_fair(order_at.get((r["item_id"], x[0]))) if copy_fair else None) or x[3] or f)
                            for n, x in newest] + ([(left_new, each or f)] if left_new else [])
                    if all(v for _, v in vals):
                        hsent = [hsent[0] + rest, hsent[1] + sum(n * v for n, v in vals)]
                worth = round(hsent[1] + (r["units"] - hsent[0]) * (f or 0)) if hsent[1] or f else None
                r.update(fair=worth / r["units"] if worth else None, worth=worth, fair_of="held", listed_h=None,
                         listed_partial=False, short=trade_items.HOLD_SHORT.get(r["item_id"]))
            if wait and not r.get("held"):
                r.update(held=True, others=True)
            out.append(r)
    out.sort(key=lambda r: -(r["worth"] or 0))
    return {"taken_at": iso(taken), "items": out, "worth": sum(r["worth"] or 0 for r in out if not r.get("held")),
            "held_worth": sum(r["worth"] or 0 for r in out if r.get("held")),
            "units": sum(r["units"] for r in out), "slots": sum(tabs.values()), "tabs": tabs, "limits": SLOT_LIMIT,
            "store_slots": store, "listed_since": iso(listed_since) if listed_since else None}


ORDER_COLS = ("id", "created_at", "seen_at", "claimed_at", "done_at", "machine", "channel", "room", "seller",
              "item_id", "item_name", "price", "bundle_size", "units", "fair", "expected_profit", "status",
              "claimed_by", "result", "serial", "lows")
# lows: the lowest other offers beside the order when it came, {"30" / "60": [price each, offers read] or null, "at",
# "scans_30", "each", "over": the low-offer line's verdict, "on": whether the line refused then, "list": our list price
# after the stores' 30-min cut when it applied, "cut": whether the bid on it refused the offer} (central_server._judge_order)


def _store_rows(rep, rep_at, per="listed_rows"):
    """[(item_id, slots)] of the listings that stood in our store at the account's last report: its listed spans
    (buyer_report.listed_spans) still up then, the ones ending at the report. None: no store openings logged yet."""
    if (rep or {}).get("listed_since") is None or not rep_at:
        return None
    t = utc(rep_at)
    spans = rep.get("listed") or []
    rows = rep.get(per) if len(rep.get(per) or []) == len(spans) else [1 if per == "listed_rows" else 0] * len(spans)
    up = [(s, n) for s, n in zip(spans, rows) if s[3] is not None and s[3] >= t - 120]
    # (the latest opening's rows only: a store closed and opened again within those 2 min had the earlier opening's
    #  rows end then too, and both were counted: Illusionists 2026-12-06 23:28 and 23:30 UTC, "22/12 listed")
    last = max((s[2] for s, _ in up), default=None)
    # (each span's slots: two copies of an item are one span, two slots; 2026-12-09 Illusionists 18 listed, "16/18";
    #  a report from before listed_rows: a span a slot, as before)
    return [(s[0], int(n or 0)) for s, n in up if s[2] == last]


def mark_in_store(items, rep, rep_at):
    """Each holdings row's units standing in our store now, r["in_store"] (owner, 2026-12-27: "a bold cursive store label as
    well so I know what is listed"): the store's listings at the account's last report by item, their units as it opened
    (per="listed_units") less what sold since, given to the item's rows in turn, none over a row's units not in storage."""
    t = utc(rep_at)
    if t is None:
        return
    left = {}
    for iid, n in _store_rows(rep, rep_at, "listed_units") or []:
        left[iid] = left.get(iid, 0) + n
    opened = max((s[2] for s in rep.get("listed") or [] if s[3] is not None and s[3] >= t - 120), default=None)
    for x in rep.get("sales") or []:   # (the holdings are less these already; the store's opening units aren't)
        if x.get("item_id") in left and opened is not None and (utc(x.get("at")) or 0) >= opened:
            left[x["item_id"]] -= int(x.get("units") or 1)
    for r in items:
        k = min(left.get(r["item_id"], 0), r["units"] - (r.get("stored") or 0))
        if k > 0:
            r["in_store"] = k
            left[r["item_id"]] -= k


def store_listed(rep, rep_at):
    """How many listings stood in our store at the account's last report (owner, 2026-12-02: "if in store, what the total
    items listed is. so i know out of 18 or 12 how many slots are used"). None: no store openings logged yet."""
    rows = _store_rows(rep, rep_at)
    return None if rows is None else sum(n for _, n in rows)


TABS_30 = {1: "equip", 2: "use", 4: "etc"}   # (an item id's millions: the tabs a beat counts, traders.TABS_30)


def live_tabs(t, rep, rep_at):
    """The Equip, Use and Etc slots used now by the account's own beat (traders.note_held: the game server's data, every
    few seconds), less its open store's rows the beat counts with them (they come back when it closes): {tab: n}; None:
    no beat counts. The holdings' record can be an hour old: Counterfeits 2026-12-09 22:10, its 21:43 record made Use
    27/30 with 21 held (8 stored since; owner: "the slots for use is off. we have 21 now but it shows 27")."""
    try:
        tabs = json.loads(t.get("tabs") or "{}") if isinstance(t.get("tabs"), (str, bytes)) else dict(t.get("tabs") or {})
        tabs = {k: int(v) for k, v in tabs.items() if k in TABS_30.values() and v is not None}
    except (TypeError, ValueError):
        return None
    if not tabs:
        return None
    for iid, n in (_store_rows(rep, rep_at) or []) if t.get("store_open") else []:
        tab = TABS_30.get(int(iid) // 1_000_000) if iid is not None else None
        if tab in tabs:
            tabs[tab] = max(0, tabs[tab] - n)
    return tabs


def beat_tabs(t, rep, rep_at, up, taken_at):
    """The Equip, Use and Etc slots the tab shows: the beat's (live_tabs) while the account is up; once it's down, its
    last beat's, its store closed (the rows back in the tabs), if that beat came after its inventory record. None: the
    record's count stands. Owner, 2026-12-10, Brahma down at Use 36/30: its 03:36 record plus its buys since, the 18 Use
    slots it put in storage at 06:25 still in the tab ("that's a bug right"); its last beat at 07:03 had the game's count."""
    if up:
        return live_tabs(t, rep, rep_at)
    beat, taken = utc(t.get("at")), utc(taken_at)
    if not beat or not taken or beat <= taken:
        return None
    return live_tabs(dict(t, store_open=0), rep, rep_at)


def view(ops, hours, fair_of, group_of, now=None, copy_fair=None, skips=None):
    """GET /api/buyers?hours=: {now, hours, accounts, orders, missed, flips} (the edge: edge_view). skips(row): an order
    not bought that the buy rule as it stands wouldn't take (rule_skips) is left out; a bought one stays (a real trade)."""
    now = now or time.time()
    lo = now - hours * 3600
    # (tabs: the beat's slots used by tab, a column central_server added 2026-12-05; an older table has none)
    tabs = "tabs" if "tabs" in {r[1] for r in ops.execute("PRAGMA table_info(traders)")} else "NULL"
    traders = [dict(zip(("account", "machine", "at", "mesos", "in_game", "store_open", "slots", "held", "note",
                         "available", "tabs"), r))
               for r in ops.execute("SELECT account, machine, at, mesos, in_game, store_open, slots, held, note, available, "
                                    f"{tabs} FROM traders WHERE julianday(at) >= julianday('now') - 7 ORDER BY account")]
    reports = {a: (m, at, json.loads(b)) for a, m, at, b in ops.execute("SELECT account, machine, at, body FROM buyer_reports")}
    acct = {t["machine"]: t["account"] for t in traders}
    acct.update({m: a for a, (m, _, _) in reports.items() if m not in acct})
    reports = apply_transfers(reports)   # (items handed between our accounts: TRANSFERS)
    mark_held_buys(ops, reports)   # (a held equipment copy's buys, by their order's copy key: its row's paid)

    def order_of(order_id):   # (which copy of an item an order was for: a Stock row each, by_copy; the page's fair then)
        try:
            row = order_id and ops.execute("SELECT low_key, lows FROM buy_orders WHERE id = ?", (int(order_id),)).fetchone()
        except sqlite3.OperationalError:   # (an ops.db from before low_key)
            return None
        return (row[0], json.loads(row[1] or "{}").get("blend")) if row else None

    # (purpose: "npc" a lot bought to sell to an NPC, "shop" an offer at half the minimum in a shop whose offers bring
    #  a set total together, owner 2026-12-10 decision 165, off since decision 201; an older table has no column)
    have = {r[1] for r in ops.execute("PRAGMA table_info(buy_orders)")}
    purpose = "o.purpose" if "purpose" in have else "NULL"
    # (shop_closed_s: its shop went this long after the scraper was in it, seen from the room (central_server.order_closes;
    #  owner, 2026-12-13: "in the buyers tab you can say shop not there. and if you have the info like closed in .5 s"))
    closed = "o.shop_closed_s" if "shop_closed_s" in have else "NULL"
    rows = ops.execute(f"SELECT {', '.join('o.' + c for c in ORDER_COLS)}, {purpose}, {closed}, v.verdict, v.detail, v.entered_at, "
                       "v.bought_at, v.others, v.sold_after_s FROM buy_orders o LEFT JOIN order_verdicts v ON "
                       "v.order_id = o.id WHERE julianday(o.created_at) >= julianday('now') - ? / 24.0 ORDER BY o.id DESC",
                       (hours,)).fetchall()
    tries = {}   # (every account's own try at an order: the first one in the shop, FIRST_TIMES)
    try:
        for oid, m, t_in in ops.execute(
                "SELECT t.order_id, t.machine, t.entered_at FROM order_tries t JOIN buy_orders o ON o.id = t.order_id "
                "WHERE t.entered_at IS NOT NULL AND julianday(o.created_at) >= julianday('now') - ? / 24.0", (hours,)):
            tries.setdefault(oid, []).append((t_in, m))
    except sqlite3.OperationalError:   # (an ops.db from before order_tries)
        pass
    orders = []
    for r in rows:
        o = dict(zip(ORDER_COLS + ("purpose", "shop_closed_s", "verdict", "detail", "entered_at", "bought_at", "others",
                                   "sold_after_s"), r))
        o["verdict"] = o["verdict"] or from_result(o)
        if o["verdict"] == "no_packets" and no_trip(o["result"]):   # (the buyer's own no, judged by a PC on older
            o["verdict"] = no_trip(o["result"])                       #  code: not a missed buy; TURNED_DOWN)
        o["account"] = acct.get(o["claimed_by"], o["claimed_by"])
        o["kind"] = group_of(o["item_id"])
        # (one the server refused is kept, in the Refused table: owner, 2026-12-16, "so it has all the refused orders there")
        if skips and o["verdict"] not in ("bought", "bought_part", "waiting", "on_trip") + REFUSED and o.get("purpose") != "npc" \
                and o["price"] and skips(dict(o, each=o["price"] / max(o["bundle_size"] or 1, 1))):
            continue   # (an NPC lot goes by its own NPC rule, not this one)
        made = utc(o["created_at"])
        gap = lambda t: round(utc(t) - made, 1) if t and made else None
        # FIRST_TIMES (owner, 2026-12-11: "buyers tab should just show the total time from first account that went for
        # order to when first account see it or buy it"): from the first claim (the first account off; the order's
        # making before any claim) to the first account in the seller's shop, of every account that went (a race's
        # too), and to the buy (the buyer's own; a bought order names its buyer, central_server._credit_buyer)
        first = min([(t, m) for t, m in tries.get(o["id"], []) if utc(t)]
                     + ([(o["entered_at"], o["claimed_by"])] if o["entered_at"] and utc(o["entered_at"]) else []),
                     key=lambda x: utc(x[0]), default=(None, None))
        off = utc(o["claimed_at"]) or made
        since = lambda t: round(utc(t) - off, 1) if t and off else None
        o["first_in"] = acct.get(first[1], first[1])
        o.update(to_shop_s=since(first[0]), to_bought_s=since(o["bought_at"]), claim_s=gap(o["claimed_at"]),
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
                  "logged out" if not t["in_game"] else
                  "doing storage" if str(t.get("note") or "") == "doing storage" else   # (storage_policy.DOING)
                  "in its store" if t["store_open"] else "waiting in the FM")
        # (shop sell only mode, traders.sell_only; owner, 2026-12-02: "yes show on buyers tab if a shop is on sell only
        #  mode": beating, but not taking orders, so the server routes it none and doesn't count it live; another
        #  reason not to take them, e.g. the login limit near: "not taking buy orders")
        sell_only = up and str(t.get("note") or "").startswith("shop sell only mode")
        takes = up and t.get("available") is not None and bool(t["available"])
        if up and not takes:
            status += f" · {t['note']}: no buy orders" if sell_only else " · not taking buy orders"
        inv = ops.execute("SELECT taken_at, items FROM inventory WHERE machine = ? ORDER BY id DESC LIMIT 1",
                          (t["machine"],)).fetchone()
        # (the account's whole history replayed once: holdings and the flips below share it; twice was half the tab's time)
        since = rep.get("listed_since")
        sold = lots_of([b for b in rep.get("buys") or [] if not copy_held(b)], rep.get("sales") or [],
                       rep.get("outs") or [], opens_of(rep) if since is not None else None)
        hold = holdings({"taken_at": inv[0], "items": inv[1]} if inv else None, rep, fair_of, now, group_of, copy_fair,
                        sold=sold, order_of=order_of)
        now_tabs = beat_tabs(t, rep, rep_at, up, inv[0]) if inv else None
        if hold and now_tabs:   # (the slots used now, by its beat; Set-up, Deco and Cash still by the record)
            hold["tabs"].update(now_tabs)
            hold["slots"] = sum(hold["tabs"].values())
            if up and t["store_open"]:
                hold["store_slots"] = store_listed(rep, rep_at) or 0
        stor = storage_of(ops, t["account"], group_of)
        if hold and stor:   # (where each row's units are now: in storage as the account last said, the rest in its tabs)
            place(hold["items"], stor, group_of)
            stor.pop("serials")
        if hold and up and t["store_open"]:
            mark_in_store(hold["items"], rep, rep_at)
        for r in hold["items"] if hold else ():
            r.pop("serials", None)
        # (each sale's hours in our store from its buy to its sale, owner 2026-12-06: "i want listed hour not held hour";
        #  the unit's own, lots_of; None: no store opening logged on the account; from the first logged when bought before it)
        f = [dict({k: v for k, v in x.items() if k not in ("listed_s", "n", "fair")}, account=t["account"],
                  listed_h=None if since is None else round(x["listed_s"] / 3600, 1))
             for x in sold[0] if (utc(x["sold_at"]) or 0) >= lo]
        flips += f
        mine = [o for o in orders if o["account"] == t["account"]]
        accounts.append(dict({k: v for k, v in t.items() if k != "tabs"}, status=status, live=takes, up=up, sell_only=sell_only, report_at=rep_at,
                             online_h=round(_clip(rep.get("online"), lo, now) / 3600, 2),
                             online_24h=round(_clip(rep.get("online"), now - 86400, now) / 3600, 2),
                             active_h=round(_clip(rep.get("active"), lo, now) / 3600, 2),
                             holdings=hold, storage=stor, held_items=held_counts(hold, stor), taken=len(mine), store_listed=store_listed(rep, rep_at),
                             bought=sum(o["verdict"] in ("bought", "bought_part") for o in mine),
                             missed=sum(o["verdict"] in MISSED for o in mine),
                             realized=sum(x["profit"] for x in f), flips=len(f)))
    flips.sort(key=lambda x: x["sold_at"], reverse=True)
    return {"now": iso(now), "hours": hours, "accounts": accounts, "orders": orders, "missed": missed, "flips": flips}


# ---------- the market's edge ----------

def offer_key(seller, iid, each, serial):
    return f"{(seller or '').lower()}|{iid}|{serial or round(each, 2)}"


def _meta(edge, k, default=None):
    r = edge.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return r[0] if r else default


def never_bought(iid, why=None, untradable=()):
    """A no-order row the Buyers tab leaves out, as the server's own pass did until 7ba4a27 (owner, 2026-12-09, AP Reset
    Scroll: "why are we even buy triggering it"): an item on the not-traded list, or an NX item untradable after a trade
    (untradable: the server's tooltip labels; why: a scraper's reason, by the shop packet's record or the tooltip)."""
    import trade_items
    return trade_items.not_traded(iid) or iid in untradable or (why or "").endswith("never bought")


# The tab's item groups (central_server._group_of: trade_items.tradeable_ids' words) as pricing.KINDS' rows
PRICING_KIND = {"equipment": "Equipment", "NX": "NX", "stat scroll": "Scroll", "stars": "Stars"}   # (the rest: "Etc")


def rule_skips(r, central=None, table=None):
    """True for a Trades row the buy rule as it stands would not take (owner, 2026-12-14: "Yes, filter them", after
    OWNER_DECISIONS 208 raised equipment to 3 identical sales and 80,000 a copy while rows judged before it, and orders
    from PCs still on older code, stayed on the tab): one unit at r["each"] brings under its kind's minimum profit at our
    list price r["fair"] (pricing.KINDS), or an equipment copy whose identical copies have under equip_feed.BUY_MIN
    sales by other sellers on the buyers' table (central, table: its stats by its serial; not known: kept): none since
    OWNER_DECISIONS 302 (2026-12-19; 3 before, IDENT_MIN: 1 and 2 are bought at 1/3 and 2/3 of the bid).
    r: kind (group_of's), item_id, fair, each, serial, seller, at (or created_at: when the shop was read; the copy's stats
    are those of then, not what a buyer has made of it since: copy_read).
    shortcut: the table and minimums as of now, not the row's time: a group that reaches BUY_MIN shows its rows again."""
    import equip_feed
    import pricing
    kind = r.get("kind")
    if r.get("fair") and r.get("each") and (pricing.profit(r["fair"], r["each"])
                                            < pricing.KINDS[PRICING_KIND.get(kind, "Etc")]["min_profit"]):
        return True
    if kind != "equipment" or not table or central is None or not r.get("serial"):
        return False
    read = copy_read(central, r["item_id"], r["serial"], r.get("at") or r.get("created_at"))
    key = equip_feed.copy_key(read[0]) if read else None
    if key is None:
        return False
    group = ((table.get("items") or {}).get(str(r["item_id"])) or {}).get(key)
    return group is None or equip_feed.price(group, r.get("seller"), r["serial"]) is None


def no_orders(edge, rows, group_of, untradable=()):
    """The scrapers' "no order" offers (buyer.no_order, sent with the orders: POST /api/orders) into edge.offers, one row
    an offer (offer_key): first seen at its first sending, sold_at once a scraper read it sold, why the first reason
    given, lows the low line's numbers at its first sending (central_server._judge_no_order; JSON, as an order's). Rows
    of an item never bought (never_bought) or with no price or time are left out. Offers last seen 8 days ago go."""
    edge.executescript(EDGE_SCHEMA)
    have = {r[1] for r in edge.execute("PRAGMA table_info(offers)")}
    for col in ("why", "lows"):   # (an edge.db made before 2026-12-09)
        if col not in have:
            edge.execute(f"ALTER TABLE offers ADD COLUMN {col} TEXT")
    for o in rows:
        try:
            iid, t, price = int(o["item_id"]), utc(o.get("seen_at")), float(o["price"])
            each = price / max(int(o.get("bundle_size") or 1), 1)
        except (KeyError, TypeError, ValueError):
            continue
        if t is None or not price > 0 or never_bought(iid, o.get("no_order"), untradable):
            continue
        at = iso(t)
        lows = json.dumps(o["lows"], separators=(",", ":")) if isinstance(o.get("lows"), dict) else None
        edge.execute("INSERT INTO offers (key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, "
                     "last_seen, sold_at, why, lows) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(key) DO "
                     "UPDATE SET last_seen = MAX(last_seen, excluded.last_seen), units = MAX(units, excluded.units), "
                     "sold_at = COALESCE(sold_at, excluded.sold_at), why = COALESCE(why, excluded.why), "
                     "lows = COALESCE(lows, excluded.lows)",
                     (offer_key(o.get("seller"), iid, each, o.get("serial")), iid, o.get("item_name"), group_of(iid),
                      o.get("seller"), each, int(o.get("units") or 1), o.get("fair"), o.get("channel"), o.get("room"), at,
                      at, at if o.get("sold") else None, str(o["no_order"])[:300], lows))
    edge.execute("DELETE FROM offers WHERE last_seen < ?", (iso(time.time() - 8 * 86400),))
    edge.commit()


def edge_view(edge, ops, hours, group_of, now=None, untradable=(), skips=None):
    """{unordered: every listing the buy rule would take, first seen in the window, that had no buy order of ours, sold or
    not, newest first, at its whole listing's profit, with the low line's numbers at its first sighting (lows); since}.
    The market is everything we would buy (owner, 2026-12-05: "the market edge should be based on everything that we
    would buy"): the page adds these to our orders, leaving out the orders and no-orders the low line refuses (owner,
    2026-12-09: "anything that is considered market edge should be things we would trade")."""
    import pricing
    now = now or time.time()
    lo = iso(now - hours * 3600)
    ordered = {offer_key(seller, iid, price / max(bundle or 1, 1), serial) for seller, iid, price, bundle, serial in ops.execute(
        "SELECT seller, item_id, price, bundle_size, serial FROM buy_orders WHERE julianday(created_at) >= julianday(?) - 1",
        (lo,))}   # (an order made up to a day before the window, for a listing first seen in it)
    unordered = []
    have = {r[1] for r in edge.execute("PRAGMA table_info(offers)")}
    col = lambda c: c if c in have else "NULL"   # noqa: E731  (an edge.db made before the column)
    for key, iid, name, kind, seller, each, units, fair, ch, room, first, sold_at, why, lows in edge.execute(
            "SELECT key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, sold_at, "
            f"{col('why')}, {col('lows')} FROM offers WHERE last_seen >= ? AND first_seen >= ?", (lo, lo)):
        if key in ordered or never_bought(iid, why, untradable):   # (the not-traded list: owner, 2026-12-06)
            continue
        serial = key.rsplit("|", 1)[1] if kind == "equipment" else None   # (offer_key's: an equipment copy's serial)
        try:
            lows = json.loads(lows) if lows else None
        except ValueError:
            lows = None
        refused = isinstance(lows, dict) and ((lows.get("over") and lows.get("on")) or lows.get("cut"))
        if refused and why == "sold before we read it":
            continue   # (no real offer to refuse: owner, 2026-12-21, "it should never show trades that was not a real quote")
        if not refused and skips and skips({"kind": kind, "item_id": iid, "fair": fair, "each": each, "serial": serial,
                                            "seller": seller, "at": first}):
            continue   # (one the buy rule as it stands wouldn't take: rule_skips; one refused then: the Refused table's)
        u = units or 1
        if isinstance(lows, dict) and lows.get("list"):   # (the price our store would have listed it at: central_server._rule)
            fair = lows["list"]
        unordered.append({"key": key, "first_seen": first, "sold_at": sold_at, "item_id": iid, "name": name, "kind": kind,
                          "seller": seller, "each": each, "units": u, "fair": fair, "channel": ch, "room": room, "why": why,
                          "lows": lows, "profit": round(pricing.profit(fair, each, u)) if fair else 0})
    unordered.sort(key=lambda r: r["first_seen"], reverse=True)
    return {"unordered": unordered, "since": _meta(edge, "since")}


def room_last_read(central, rows, cache=None, back=6 * 3600, ident=lambda r: r["key"], at=("first_seen",),
                   first_id=None, before=5):
    """Each row's last_read_s (owner, 2026-12-09: "how long ago the room was last scraped"; then "lets just have that
    value for all buy orders and no trades"): seconds from the read that found it (its first of `at` there) back to the
    end of the room's visit before, any PC's, from central's crawls (one row a room visit). A visit counts once it ended
    `before` s or more before the read: the visit that found it ends after its read. Room visits, not shop reads: a
    visit opens only shops it hasn't read before (room_crawler.KNOWN_HOURS), so most open none, and the shop reads put
    7 room 1 at 2,286 s before the Chained Princess Chain (15:37) when a PC had been in it every 2-3 min, last 139 s
    before. None: no visit in the `back` s before. cache: rows over 15 min old (their visits in), by ident(row).
    first_id(julianday): an id at or before the first crawl started then (the crawls have no index by start)."""
    todo = []
    for r in rows:
        if r.get("channel") is None or r.get("room") is None:
            continue
        if cache is not None and ident(r) in cache:
            r["last_read_s"] = cache[ident(r)]
            continue
        when = next((r[k] for k in at if r.get(k)), None)
        t = central.execute("SELECT julianday(?)", (when,)).fetchone()[0] if when else None
        if t is not None:
            todo.append((r, t))
    if not todo:
        return
    lo, hi = min(t for _, t in todo) - back / 86400, max(t for _, t in todo)
    need = {(r["channel"], r["room"]) for r, _ in todo}
    visits = {}
    for ch, room, s, e in central.execute(
            "SELECT channel, room, julianday(started_at), julianday(COALESCE(finished_at, started_at)) FROM crawls "
            "WHERE id >= ? AND julianday(started_at) BETWEEN ? AND ?", (first_id(lo) if first_id else 0, lo, hi)):
        if (ch, room) in need:
            visits.setdefault((ch, room), []).append((s, e))
    for r, t in todo:
        ends = [e for s, e in visits.get((r["channel"], r["room"]), ()) if s >= t - back / 86400 and e <= t - before / 86400]
        r["last_read_s"] = round((t - max(ends)) * 86400) if ends else None
        if cache is not None and time.time() - (t - 2440587.5) * 86400 > 900:
            cache[ident(r)] = r["last_read_s"]


# ---------- an order's chart ----------

def copy_now(central, table, item_id, serial, seller, at=None):
    """An equipment copy's identical-copies key and what our store would list it at to begin with now (equip_feed.price's
    blend on the buyers' table), by its stats as last read under its serial (by at, a time in the past: copy_read; a copy we
    hold: the newest): (key, sell); None for what isn't known.
    shortcut: our other held copies count as other sellers' offers here (store.equip_fair leaves them out); pass them
    if the tab's worth and our store's price ever need to agree to the meso."""
    import equip_feed
    read = copy_read(central, item_id, serial, at)
    key = equip_feed.copy_key(read[0]) if read else None
    groups = ((table or {}).get("items") or {}).get(str(item_id)) if key else None
    p = equip_feed.price_held(groups, key, seller, serial) if groups else None   # (as our store prices it: from 1
    return key, (p["blend"] if p else None)                                     #  sale, else the nearest stats)


# A copy's stats on the Buyers tab's item chart (owner, 2026-12-11: "when i click an item if its an equipment it gives me
# its exact stats. so base (+stats) slots left"): each stat as the game's base and this copy's difference from it, in
# the tooltip's order, and its slots left of the item's own.
COPY_STATS = [("STR", "STR", "str"), ("DEX", "DEX", "dex"), ("INT", "INT", "int"), ("LUK", "LUK", "luk"),
              ("MaxHP", "HP", "max_hp"), ("MaxMP", "MP", "max_mp"), ("Weapon Attack", "WATK", "weapon_attack"),
              ("Magic Attack", "MATK", "magic_attack"), ("Weapon Def.", "WDEF", "weapon_def"),
              ("Magic Def.", "MDEF", "magic_def"), ("Accuracy", "ACC", "accuracy"), ("Evasion", "EVA", "evasion"),
              ("Avoidability", "EVA", "evasion"), ("Speed", "SPD", "speed"), ("Jump", "JMP", "jump"),
              ("Critical Rate", "CR", "critical_rate"), ("Critical Damage", "CD", "critical_damage")]


def copy_detail(central, item_id, serial, at=None, key=None):
    """An equipment copy's stats as last read under its serial by a time (at, key: copy_read's): {"stats": [[short name, value, base]], "left": slots
    left, "slots": the item's own slots, "upgrades": scrolls taken (None: not read)}, or None (no stats read). A stat
    is stored with its "base" only when it differs from the game's (packet_shop.listing, shop_reader); without one the
    base is the game's (0 where the game has none). A stat the game has and the copy doesn't rolled down to 0 (the game
    doesn't show a 0 stat: shop_reader.MISSING_STAT_MAX)."""
    row = copy_read(central, item_id, serial, at, key)
    if row is None:
        return None
    st = row[0]
    cols = sorted({c for _, _, c in COPY_STATS})
    g = central.execute(f"SELECT {', '.join(cols)}, upgrade_slots FROM game_items WHERE item_id = ?", (item_id,)).fetchone()
    game = dict(zip(cols, g[:-1])) if g else {}
    out, seen = [], set()
    for tip, short, col in COPY_STATS:
        v = st.get(tip)
        if isinstance(v, dict) and isinstance(v.get("value"), (int, float)) and short not in seen:
            seen.add(short)
            out.append([short, v["value"], v["base"] if isinstance(v.get("base"), (int, float)) else (game.get(col) or 0)])
    for tip, short, col in COPY_STATS:
        if short not in seen and game.get(col):
            seen.add(short)
            out.append([short, 0, game[col]])
    left = st.get("Remaining Enhancements")
    return {"stats": out, "left": left.get("value") if isinstance(left, dict) else None,
            "slots": g[-1] if g else None, "upgrades": row[1]}


def order_copy_fair(ops, central, table, order_id):
    """An order's equipment copy's list fair now (copy_now), None without the order or what it needs."""
    if not order_id:
        return None
    try:
        o = ops.execute("SELECT item_id, serial, seller FROM buy_orders WHERE id = ?", (int(order_id),)).fetchone()
        return copy_now(central, table, *o)[1] if o else None
    except Exception:   # noqa: BLE001  (the tab shows the copy at its buy's fair instead of failing whole)
        return None


def chart(ops, central, table, order_id, is_equip, edge=None, offer=None, item=None, serial=None, at=None):
    """GET /api/buyers/chart?order= (or ?offer=, a listing with no order: the trades table's "no order" rows; or ?item=
    &serial=&at=, a Realized profit row: its item, the sold copy's serial key and when it sold): the chart a row opens, the Fair tab's 7
    days of its item or the Variants tab's of an equipment copy's variant, drawn by those tabs themselves (owner,
    2026-12-15: "i want it to just be the actual fair plot or variant plot for the 7 days ... you can retire the existing
    visualization"). {name, chart: ["fair", item key] or ["variants", variant key], note}; an equipment copy also
    "copy": its stats, base and slots left (copy_detail; None: not read). An equipment copy is shown as it was at the
    row's own time (the order's, the listing's first read, the sale's), its chart and its stats line always the same copy's
    (copy_read). None: no such order or listing."""
    seller, low_key = None, None   # (low_key: an order's "item|copy key", the copy the server judged the buy on)
    if offer is not None:
        r = edge.execute("SELECT item_id, name, key, seller, first_seen FROM offers WHERE key = ?", (offer,)).fetchone()
        if r is None:
            return None
        iid, name, serial, seller, at = r[0], r[1], r[2].rsplit("|", 1)[1], r[3], r[4]   # (its serial: the key's last part)
    elif item is not None:   # (a copy we sold: its full serial from the order we bought it by, if one was sent: the last
        iid, name = int(item), None   # by the sale; one after it is on what the buyer made of it)
        sk, serial, by = _skey(serial), None, utc(at) if at else None
        for s, nm, lk, made in ops.execute("SELECT serial, item_name, low_key, created_at FROM buy_orders WHERE item_id = ? AND "
                                           "serial IS NOT NULL ORDER BY id", (iid,)):
            if sk and _skey(s) == sk and (by is None or (utc(made) or 0) <= by):
                serial, name, low_key = s, nm, lk
        serial = serial or sk
    else:
        r = ops.execute("SELECT item_id, item_name, serial, seller, low_key, created_at FROM buy_orders WHERE id = ?",
                        (int(order_id),)).fetchone()
        if r is None:
            return None
        iid, name, serial, seller, low_key, at = r
    out = {"name": name, "chart": ["fair", str(iid)], "note": None}
    if is_equip(iid):
        # (the order's own copy key first: the exact copy the buy was judged on (owner, 2026-12-19: "make sure the graph
        #  showing on buyer tab is always the right one for that exact buy"; order 6437, its serial not yet in the
        #  listings, drew every Brown Guiltian's chart for an INT 5 copy); else the stats last read under its serial)
        own = low_key.split("|", 1)[1] if isinstance(low_key, str) and low_key.startswith(f"{iid}|") else None
        key = own or copy_now(central, table, iid, serial, seller, at)[0]
        out["copy"] = copy_detail(central, iid, serial, at, own)
        if own and out["copy"] is None:
            out.pop("copy")   # (its stats are in the key, not read under its serial: no "weren't read" line)
        if key is None:
            out["note"] = "its copy's stats aren't known: the item's own chart, every copy"
        else:
            out["chart"] = ["variants", f"{iid}|{key}"]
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
    # (two copies of item 1 in two slots, one span: 2 + 1; a report from before listed_rows: a span a slot)
    two = [[1, "a", t - 99, t], [2, "b", t - 99, t]]
    assert store_listed({"listed_since": 1, "listed": two, "listed_rows": [2, 1]}, "2026-12-02T18:40:58Z") == 3
    assert store_listed({"listed_since": 1, "listed": two}, "2026-12-02T18:40:58Z") == 2
    # (in our store now: item 1's 3 units as it opened less the 1 sold since (not the one before), over its two rows; item 2's 1)
    sold = [{"at": "2026-12-02T18:40:00Z", "item_id": 1, "units": 1}, {"at": "2026-12-02T18:00:00Z", "item_id": 1, "units": 1}]
    rows = [{"item_id": 1, "units": 1}, {"item_id": 1, "units": 4, "stored": 2}, {"item_id": 2, "units": 1}]
    mark_in_store(rows, {"listed_since": 1, "listed": two, "listed_units": [3, 1], "sales": sold}, "2026-12-02T18:40:58Z")
    assert [r.get("in_store") for r in rows] == [1, 1, 1], rows
    # the slots used now by the beat, less the open store's rows it counts with them (a Use scroll x2, an Etc item)
    rep = {"listed_since": 1, "listed": [[2040000, "s", t - 99, t], [4000000, "e", t - 99, t]], "listed_rows": [2, 1]}
    beat = {"tabs": '{"equip": 19, "use": 17, "etc": 8}', "store_open": 1}
    assert live_tabs(beat, rep, "2026-12-02T18:40:58Z") == {"equip": 19, "use": 15, "etc": 7}
    assert live_tabs(dict(beat, store_open=0), rep, "2026-12-02T18:40:58Z") == {"equip": 19, "use": 17, "etc": 8}
    assert live_tabs({"tabs": None}, rep, None) is None
    # down: its last beat's count, the store's rows back in the tabs, if the beat came after the record; else the record's
    down = dict(beat, at="2026-12-02T18:40:58Z")
    assert beat_tabs(down, rep, "2026-12-02T18:40:58Z", True, "2026-12-02T15:00:00Z") == {"equip": 19, "use": 15, "etc": 7}
    assert beat_tabs(down, rep, "2026-12-02T18:40:58Z", False, "2026-12-02T15:00:00Z") == {"equip": 19, "use": 17, "etc": 8}
    assert beat_tabs(down, rep, "2026-12-02T18:40:58Z", False, "2026-12-02T19:00:00Z") is None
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
    # a copy's stats: base from the stored "base", else the game's (0 where it has none); a game stat the copy lacks
    # rolled to 0; slots left of the item's own; the newest read of its serial
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE listings (id INTEGER PRIMARY KEY, serial TEXT, stats TEXT, upgrades INTEGER, item_id INTEGER DEFAULT 1332016)")
    db.execute("CREATE TABLE game_items (item_id INTEGER, upgrade_slots INTEGER, "
               + ", ".join(f"{c} INTEGER" for c in sorted({c for _, _, c in COPY_STATS})) + ")")
    db.execute("INSERT INTO game_items (item_id, upgrade_slots, weapon_attack, str, luk) VALUES (1332016, 7, 67, 2, 3)")
    db.execute("INSERT INTO listings (serial, stats, upgrades) VALUES ('ab', ?, 0)",
               (json.dumps({"Weapon Attack": {"value": 60}, "Remaining Enhancements": {"value": 5}}),))
    db.execute("INSERT INTO listings (serial, stats, upgrades) VALUES ('ab', ?, 2)", (json.dumps(
        {"Type": "Dagger", "Weapon Attack": {"value": 70, "base": 67}, "STR": {"value": 2}, "DEX": {"value": 1},
         "Remaining Enhancements": {"value": 5}}),))
    d = copy_detail(db, 1332016, "ab")
    assert d == {"stats": [["STR", 2, 2], ["DEX", 1, 0], ["WATK", 70, 67], ["LUK", 0, 3]], "left": 5, "slots": 7,
                 "upgrades": 2}, d
    assert copy_detail(db, 1332016, "zz") is None and copy_detail(db, 1332016, None) is None
    print("selfcheck: ok")


if __name__ == "__main__":
    selfcheck()

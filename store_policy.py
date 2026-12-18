"""When the money account (AMWF) should run its store and when it should scrape and buy (owner, 2026-10-12: "a logic for
automatically deciding when to go open shop and list all items vs continuing to scrape and buy ... as simple a
mathematical model as possible").

AMWF is in one of two modes; each is worth its expected profit per hour of AMWF's time:

    store:  V_store = k_S x sum over the unsold listings of (units sold per hour x margin per unit)
              units per hour: a piece 1 / h_piece, a stack of s units s / H[s] (the buy rule's measured sale speeds,
                              research/optimize/mesos_filter.py; the feed's meta mesos_filter)
              margin per unit: 0.97 x our price - what we paid (buy log average)
              k_S: our store's real sales / the predicted, learned from each store session (store_sessions.jsonl)
    buy:    V_buy = r x min(1, cash / c)
              r: the margin bought per hour of buying (at our store's price), every PC's deals included (the orders
                 from the other scraping PCs are served only while AMWF buys), measured over the last 24 h of buying
              c: the mesos spent per hour of buying (same window): with less cash than an hour of deals costs, only
                 part of them can be bought

    Switch when the other mode earns back the round trip (open ~0.3 h + close ~0.05 h) over its stay:
        to buy:    V_buy x T_buy > V_store x (T_buy + trip),  T_buy = cash / c (until the mesos run out)
        to store:  V_store x T_store > V_buy x (T_store + trip),  T_store = 1 h

Buying -> store: V_store is what the store would make if opened now (the best SLOTS listings from the stock: the last
stock record + what was bought since). Store -> buying: checked every CHECK_MIN minutes on the store's unsold rows and
the mesos in its window. Every decision is logged to DECISIONS with its numbers.
"""
import json
import os
import time
from datetime import datetime, timedelta

import pricing

ROOT = os.path.dirname(os.path.abspath(__file__))
DECISIONS = os.path.join(ROOT, "logs", "store_policy.jsonl")
SESSIONS = os.path.join(ROOT, "logs", "store_sessions.jsonl")
BUY_LOG = os.path.join(ROOT, "logs", "buys.jsonl")
T_OPEN_H = 0.3        # opening a store: spot search + permit + listing (2026-10-12 runs: 2-6 min, longer when full)
T_CLOSE_H = 0.05      # closing it: CLOSE STORE + the stock count
CHECK_MIN = 60        # how often the store is looked at while open (owner, 2026-10-12: "very AFK ... once an hour"; was 10)
SLOTS = 18
WINDOW_H = 24         # the buy rates over this many hours of buying
DEFAULT_R, DEFAULT_C = 16_000, 39_000   # buy rates before any are measured (2026-10-11/12: desk2, traded items)


def sale_rate(item_id, units, mf):
    """Units per hour a listing sells (the buy rule's measured speeds, already 1.2x slower than measured)."""
    if 2040000 <= item_id < 2050000:   # a stat scroll stack
        u = max(1, min(int(units), len(mf["H"]) - 1))
        return u / mf["H"][u]
    return 1.0 / mf["h_piece"]


def store_value(listings, mf, k_s=1.0):
    """Profit per hour of these listings: [{item_id, units, price, cost_each}] (unsold ones)."""
    return k_s * sum(sale_rate(l["item_id"], l["units"], mf) * (0.97 * l["price"] - l["cost_each"]) for l in listings)


def _buys():
    """Every record in the buy log; a line that doesn't parse (cut short by a kill) skipped."""
    out = []
    try:
        with open(BUY_LOG, encoding="utf-8") as f:
            for line in f:
                try:
                    if line.strip():
                        out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def costs():
    """{item_id: average cost per unit} of everything bought."""
    tot = {}
    for b in _buys():
        if b.get("outcome") == "bought":
            t = tot.setdefault(b["item_id"], [0, 0.0])
            t[0] += b["units"]
            t[1] += b["cost"]
    return {i: c / u for i, (u, c) in tot.items() if u}


def lot_costs(held, buys=None):
    """{item_id: average cost per unit of the units we hold}: held = {item_id: units held}. Each item's newest bought
    units, as many as we hold (the oldest sold first: our store sells them and nothing records which units), each at
    what its own buy cost (owner, 2026-10-14: "some scrolls have been bought at multiple different shops with different
    unit price points. is that properly factored in": costs() averages every unit ever bought, sold ones too).
    An item with fewer units in the log than held: the average of those it has."""
    return {iid: sum(n * each for _, n, each in lots) / sum(n for _, n, _ in lots)
            for iid, lots in _held_lots(held, buys).items()}


def held_since(held, buys=None):
    """{item_id: when the oldest of the units we hold was bought (epoch s)}, by lot_costs' lots: where the clock of a
    listing's price cuts starts (store.plan; pricing.cuts_due), unless one of it sold since (last_sales): more of it bought
    doesn't start it again, the older units sold out does. An item with fewer units in the log than held, or a buy
    without its time, is left out: held from before."""
    out = {}
    for iid, lots in _held_lots(held, buys).items():
        if sum(n for _, n, _ in lots) >= held[iid] and lots[-1][0]:
            out[iid] = datetime.fromisoformat(lots[-1][0]).timestamp()
    return out


def last_sales():
    """{item_id: when our store last sold one (epoch s)}, from the sales log (STORE_SALES). A sale starts the clock of its
    price cuts again (store.plan): what sells is priced right."""
    out = {}
    try:
        with open(STORE_SALES, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    at = datetime.fromisoformat(r["at"]).timestamp()
                    out[int(r["item_id"])] = max(out.get(int(r["item_id"]), 0), at)
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return out


def _held_lots(held, buys=None):
    """{item_id: [(bought at, units, cost each), ...]} newest first: the newest bought units, as many as held."""
    buys = list(_buys()) if buys is None else buys
    lots = {}
    for b in buys:
        if b.get("outcome") == "bought" and b.get("units"):
            lots.setdefault(b["item_id"], []).append((str(b.get("at") or ""), b["units"], b["cost"] / b["units"]))
    out = {}
    for iid, need in held.items():
        n = 0
        for at, u, each in sorted(lots.get(iid, []), reverse=True):
            take = min(u, need - n)
            if take > 0:
                out.setdefault(iid, []).append((at, take, each))
            n += take
            if n >= need:
                break
    return out


_TRADED = []


def traded_ids():
    """The traded items' ids (stat scrolls, NX, stars, the owner's Etc items: trade_items.py), from this PC's database
    (once)."""
    import sys
    sr = sys.modules.get("shop_reader")   # (a runner's: game_items read in again, shop_reader.game_items_current)
    gen = sr.GAME_ITEMS_GEN[0] if sr is not None else 0
    if not _TRADED or _TRADED[1] != gen:   # (made again when game_items is read in again)
        import sqlite3
        import trade_items
        _TRADED[:] = [set(trade_items.tradeable_ids(sqlite3.connect(os.path.join(ROOT, "market.db")), etc=True)), gen]
    return _TRADED[0]


def traded_buys():
    """Every live buy of a traded item (with its fair), oldest first."""
    ids = traded_ids()
    return [b for b in _buys() if b.get("outcome") == "bought" and b.get("fair") and b["item_id"] in ids]


def buy_totals():
    """All the buying so far (owner, 2026-10-12: "use all data"): {hours, deals, units, spent, margin} since the first
    traded-item buy (margin at our store's price, after the fee)."""
    import store
    buys = traded_buys()
    if not buys:
        return {"hours": 0.0, "deals": 0, "units": 0, "spent": 0.0, "margin": 0.0, "since": None}
    since = buys[0]["at"]
    return {"hours": active_buy_hours(since=datetime.fromisoformat(since).timestamp()), "deals": len(buys),
            "units": sum(b["units"] for b in buys), "spent": sum(b["cost"] for b in buys),
            "margin": sum(b["units"] * (0.97 * store.sell_price(b["fair"]) - b["price_each"]) for b in buys),
            "since": since}


def buy_rates(t=None):
    """(r, c): margin bought (at our store's price) and mesos spent per hour of buying, over ALL the buying so far
    (buy_totals, or t: its result already worked out); the defaults until there's an hour of it."""
    t = t or buy_totals()
    if t["hours"] < 1.0:
        return DEFAULT_R, DEFAULT_C
    return t["margin"] / t["hours"], t["spent"] / t["hours"]


def buy_value(cash, r, c):
    if cash is None:
        return r
    return r * min(1.0, max(0.0, cash) / c)


K_PRIOR_PRED = 20_000   # the prior: as if one session had sold exactly as predicted, 20,000 of profit (k = 1)


def k_store(real_now=0.0, pred_now=0.0):
    """Our store's real profit / the predicted one, over the recorded store sessions and the one open now (real_now,
    pred_now), with a prior worth K_PRIOR_PRED at k = 1 (one short session can't swing it far); 0.2 .. 5."""
    s = []
    try:
        with open(SESSIONS, encoding="utf-8") as fh:
            for line in fh:
                try:
                    if line.strip():
                        s.append(json.loads(line))
                except ValueError:   # (a line cut short by a kill)
                    continue
    except OSError:
        pass
    real = sum(x["realized_profit"] for x in s) + real_now + K_PRIOR_PRED
    pred = sum(x["predicted_profit"] for x in s) + pred_now + K_PRIOR_PRED
    return max(0.2, min(5.0, real / pred))


def best_listings(stock, feed, mf):
    """What the store would hold if opened now: stock [{item_id, units}] as listings at our price, the SLOTS best
    by profit per hour (a piece per slot; a stat scroll's units on one stack, up to its stack limit)."""
    import store
    cost = costs()
    out = []
    for s in stock:
        row = feed.get(s["item_id"])
        if row is None or s["units"] <= 0:
            continue
        price = store.sell_price(row["fair"])   # (our price: the listing's, by kind)
        c = cost.get(s["item_id"], price * 0.6)
        if 2040000 <= s["item_id"] < 2050000:
            out.append({"item_id": s["item_id"], "units": min(s["units"], len(mf["H"]) - 1), "price": price, "cost_each": c})
        else:
            out += [{"item_id": s["item_id"], "units": 1, "price": price, "cost_each": c}] * int(s["units"])
    out.sort(key=lambda l: -sale_rate(l["item_id"], l["units"], mf) * (0.97 * l["price"] - l["cost_each"]))
    return out[:SLOTS]


def active_buy_hours(since=None):
    """Hours AMWF spent scraping and buying since `since` (a timestamp; default the last WINDOW_H hours): its logs'
    room visits and order trips, a gap over 10 minutes counting as idle; runs with buying off (dry runs) left out."""
    import glob
    import re
    cut_ts = since if since is not None else time.time() - WINDOW_H * 3600
    stamps = []
    for p in glob.glob(os.path.join(ROOT, "logs", "crawl_*.log")):
        if os.path.getmtime(p) < cut_ts:
            continue
        day = re.search(r"crawl_(\d{4}-\d\d-\d\d)", p).group(1)
        text = open(p, encoding="utf-8", errors="ignore").read()
        if "WOULD BUY (dry run)" in text:
            continue   # (a run with buying off isn't buying time: 3 such runs on 2026-10-11 cut r by a third)
        d, last = datetime.fromisoformat(day), None
        for m in re.finditer(r"^Room \d+: (\d\d:\d\d:\d\d)|^=== buy order trip, (\d\d:\d\d:\d\d)", text, re.M):
            t = datetime.combine(d.date(), datetime.strptime(m.group(1) or m.group(2), "%H:%M:%S").time())
            if last is not None and (last - t).total_seconds() >= 12 * 3600:   # (past midnight)
                d += timedelta(days=1)
                t += timedelta(days=1)
            last = t
            if t.timestamp() >= cut_ts:
                stamps.append(t.timestamp())
    stamps.sort()
    return sum(min(b - a, 600) for a, b in zip(stamps, stamps[1:]) if b - a <= 600) / 3600


def mf_params(feed_meta):
    """The buy rule's sale speeds: the feed's, else the committed ones."""
    mf = (feed_meta or {}).get("mesos_filter")
    if mf:
        return mf
    return json.load(open(os.path.join(ROOT, "research", "optimize", "mesos_filter_params.json"), encoding="utf-8"))


def check_buying(cash, stock, feed, feed_meta):
    """While scraping and buying: (decision, record). stock: [{item_id, units}]; feed: {item_id: row}."""
    mf = mf_params(feed_meta)
    t = buy_totals()
    hours = t["hours"]
    r, c = buy_rates(t)
    k = k_store()
    listings = best_listings(stock, feed, mf)
    vs, vb = store_value(listings, mf, k), buy_value(cash, r, c)
    d = decide("buy", vs, vb, cash, c)
    return d, {"mode": "buy", "decision": d, "v_store_if_opened": round(vs), "v_buy": round(vb), "cash": cash,
               "r": round(r), "c": round(c), "buy_hours": round(hours, 2), "k_store": round(k, 3),
               "listings": len(listings)}


OPEN_ROWS = os.path.join(ROOT, "logs", "store_open_rows.json")   # the store's rows when it opened (save_open_rows)
# every opening's rows, a line each (owner, 2026-12-02: "a metric of listed hours. so it logs the length of time the item
# is actually listed for"): buyer_report.listed_spans makes each item's hours in our store from these, the closings
# (store.CLOSED_LOG) and the sales (STORE_SALES), for the Buyers tab's holdings
STORE_LISTED = os.path.join(ROOT, "logs", "store_listed.jsonl")


def save_open_rows(rows, opened_ts=None, slots=None):
    """The store's rows as it opens: what its sales are counted against (units sold = opened with - left); a line in
    STORE_LISTED too (never in the way of the opening). slots: the game server's own list of them (packet_shop.
    store_slots: [item_id, price, the copy's serial], its order the sales' slots), kept beside them when it holds the
    same listings: each sale's copy (record_packet_sales; owner, 2026-12-09, the Blue Sauna Robe paid 560,000 "sold" at
    112,999: the Buyers tab took the sale for the wrong copy)."""
    opened_ts = opened_ts or time.time()
    slots = same_slots(rows, slots)
    with open(OPEN_ROWS, "w", encoding="utf-8") as f:
        json.dump(dict({"opened_at": opened_ts, "rows": rows}, **({"slots": slots} if slots else {})), f)
    try:
        with open(STORE_LISTED, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict({"opened_at": round(opened_ts, 3), "rows": [
                {k: r.get(k) for k in ("item_id", "item_name", "price", "quantity", "sold")} for r in rows]},
                **({"slots": slots} if slots else {})), ensure_ascii=False) + "\n")
    except (OSError, TypeError, ValueError, AttributeError):
        pass


def same_slots(rows, slots):
    """The game server's slots as lists when they hold the rows' listings (item and price, any order), else None."""
    try:
        if slots and sorted((r["item_id"], r["price"]) for r in rows) == sorted((s[0], s[1]) for s in slots):
            return [list(s) for s in slots]
    except (KeyError, TypeError, IndexError):
        pass
    return None


def fill_slots():
    """The open store's slots (packet_shop.store_slots) put beside its opening rows when they aren't there yet (the
    opening's try found none: Brahma's 2026-12-10 00:07 opening). -> "kept" (there already, or put now), "no rows",
    "packets off", "no list of our store recorded", or "another list (not our store's listings)"."""
    try:
        d = json.load(open(OPEN_ROWS, encoding="utf-8"))
    except (OSError, ValueError):
        return "no rows"
    if d.get("slots"):
        return "kept"
    import packet_shop
    if packet_shop.FEED is None:
        return "packets off"
    try:
        got = packet_shop.store_slots(float(d.get("opened_at") or time.time()) - 900)
    except Exception:   # noqa: BLE001
        got = None
    if not got:
        return "no list of our store recorded"
    slots = same_slots(d.get("rows") or [], got)
    if not slots:
        return "another list (not our store's listings)"
    d["slots"] = slots
    tmp = OPEN_ROWS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, OPEN_ROWS)
    return "kept"


def slot_serial(slot, item_id):
    """The serial of the copy in our store's slot (the game server's order), from the opening's slots; None: not
    known (no slots kept, or that slot holds another item)."""
    try:
        s = json.load(open(OPEN_ROWS, encoding="utf-8")).get("slots") or []
        return s[slot][2] if slot is not None and 0 <= slot < len(s) and s[slot][0] == item_id else None
    except (OSError, ValueError, TypeError, IndexError, AttributeError):
        return None


def open_rows(current):
    """(rows the store opened with, when) from OPEN_ROWS when they're this store's (the same listings), else None."""
    try:
        d = json.load(open(OPEN_ROWS, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    key = lambda rs: sorted((r["item_name"], r["price"]) for r in rs)
    return (d["rows"], d["opened_at"]) if key(d["rows"]) == key(current) else None


STORE_SALES = os.path.join(ROOT, "logs", "store_sales.jsonl")   # our own store's sales, a line a sale (record_packet_sales)
BUYER_PROFILES = os.path.join(ROOT, "logs", "buyer_profiles.jsonl")   # who bought from our store, a line a sale (profile)


def record_packet_sales(log=print):
    """Our own store's sales as the game server lists them (packet_shop.store_sold: its SOLD ITEMS list, sent whole at
    every sale; owner, 2026-11-25: "see what in packets that looked like and incorporate it into our logs of sales"):
    the rows not yet in STORE_SALES added, {at, session, row, buyer, slot, item_id, name, units, each, paid, fee, net,
    serial (the copy's, slot_serial; None: not known)}. The
    list holds every sale since the store was set up: one that doesn't begin with the last session's logged rows is a
    new store's (session: when its first sale was logged). Nothing read on the screen. Returns the rows added."""
    import packet_shop
    got = packet_shop.store_sold()
    if not got or not got[1]:
        return []
    at = datetime.fromtimestamp(got[0] / 1e9).astimezone().isoformat(timespec="seconds")
    old = []
    try:
        with open(STORE_SALES, encoding="utf-8") as f:
            old = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        pass
    try:   # (the copies' serials beside the opening rows, if the opening didn't get them)
        fill_slots()
    except OSError:
        pass
    logged = [r for r in old if r["session"] == old[-1]["session"]] if old else []
    key = lambda r: (r["buyer"], r["item_id"], r["units"], r["paid"])   # noqa: E731
    same = bool(logged) and len(got[1]) >= len(logged) and all(key(a) == key(b) for a, b in zip(logged, got[1]))
    new = [dict(r, at=at, session=logged[0]["session"] if same else at, row=i, name=packet_shop.item_name(r["item_id"]),
                each=r["paid"] // max(1, r["units"]), net=r["paid"] - r["fee"],
                serial=slot_serial(r.get("slot"), r["item_id"]))   # (the copy that sold: the Buyers tab's match)
           for i, r in enumerate(got[1]) if not same or i >= len(logged)]
    if new:
        os.makedirs(os.path.dirname(STORE_SALES), exist_ok=True)
        with open(STORE_SALES, "a", encoding="utf-8") as f:
            for r in new:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        with open(BUYER_PROFILES, "a", encoding="utf-8") as f:
            for r in new:
                f.write(json.dumps(profile(r), ensure_ascii=False) + "\n")
                log(f"  our store sold {r['units']} x {r['name']} at {r['each']:,} to {r['buyer']}: {r['net']:,} mesos after "
                    f"the fee")
    return new


def profile(sale):
    """A sale of our store with what the game told us about its buyer (owner, 2026-11-29: "log it in terms of buyers who
    actually buy something. to get a list of buyer profiles ... once we have enough we see if there is patterns"):
    their level, guild and fame (when they came into the room), gender, job, everything they wear (NX and the gear
    under it) and their pet (when they came into our store), by packet_shop.person; known False when nothing was."""
    import packet_shop
    import store
    p = dict(packet_shop.person(sale["buyer"]) or {})
    seen = p.pop("seen_at", None)
    items = p.pop("items", None)
    return {"at": sale["at"], "buyer": sale["buyer"], "item_id": sale["item_id"], "item": sale["name"],
            "units": sale["units"], "each": sale["each"], "paid": sale["paid"], "store": store.store_location(),
            "known": bool(p), **p,
            "pet": packet_shop.item_name(p["pet"]) if p.get("pet") else None,
            "wears": [{"id": i, "name": packet_shop.item_name(i)} for i in items] if items is not None else None,
            "seen_at": datetime.fromtimestamp(seen / 1e9).astimezone().isoformat(timespec="seconds") if seen else None}


SELL_ONLY_SOLD = 4        # shop sell only mode: more of our store's slots than this sold out (6 until the owner's
                          # "lets set it to 4 instead of 6", 2026-12-05)...
SELL_ONLY_EMPTY_S = 0     # ...and nobody in it this long (120 until the owner's "cut it to 1minute", 2026-12-05; 60 until
                          # "do it the moment the shop is empty ... not wait 1min", 2026-12-15, OWNER_DECISIONS 236): our store
                          # closed and opened again (owner, 2026-12-05: "without
                          # doing any mouse or keyboard or any input, i want you to have a tracker with packet data during
                          # the selling only logic where if more than 6 slots of the 12 has been sold and no one is in the
                          # shop for 2 min or more, you restart the shop")


def _empty_since(since):
    """Since when nobody has been in our standing store (packet_shop.store_empty_since), None: someone is, or not known.
    From its opening when the runner started after it (since: its start then), so one who came in before isn't missed."""
    import packet_shop
    return packet_shop.store_empty_since(min(since, opened_at() or since))


def sell_only_restart(since, now=None, asked=0.0):
    """(due, slots sold): our store (set up at `since`) to be closed and opened again, by the game server's data only:
    its list's rows with nothing left (packet_shop.store_list, sent whole at every sale) and nobody in it
    (_empty_since). Not due when either isn't known, nor within RELIST_AGAIN_S of asked (the last relist asked for) while
    the store from before it still stands (put off, or it didn't close)."""
    import packet_shop
    rows = packet_shop.store_list(0) or []   # (the newest list: ours, no shop visited in this mode; so a runner
                                              #  restarted with the store open counts what sold before it too)
    sold = sum(1 for _, units, _ in rows if units == 0)
    empty = _empty_since(since)
    now = time.time() if now is None else now
    if now - asked < RELIST_AGAIN_S and (opened_at() or 0.0) <= asked:
        return False, sold
    return sold > SELL_ONLY_SOLD and empty is not None and now - empty >= SELL_ONLY_EMPTY_S, sold


CROWDED_S = 5 * 60   # our store full (3 visitors) this long with no sale: closed, set up in another room (crowded)


def crowded(since, now=None):
    """Seconds our store (set up at `since`) has stood full with nobody buying, coming or going, when that is CROWDED_S
    or more (packet_shop.store_crowded_since), else 0: the three in it keep every other buyer out."""
    import packet_shop
    at = packet_shop.store_crowded_since(min(since, opened_at() or since))
    stood = ((time.time() if now is None else now) - at) if at is not None else 0
    return stood if stood >= CROWDED_S else 0


# Our store closed and opened again once it has stood this long since it was set up, as soon as nobody has been in it for
# SELL_ONLY_EMPTY_S (owner, 2026-12-15: "shops automatically relist every 30min its been set up when atleast 1min has passed
# and nobody is inside. because i see we aren't relisting our items for cheaper due to cut"; OWNER_DECISIONS 230): the cuts'
# own 30 minutes (pricing.CUT_EVERY_MIN), so what stood through it lists one cut lower. 5 s more: a closing is logged to
# the whole second, and 29:59 in the store is no cut
RELIST_STOOD_S = pricing.CUT_EVERY_MIN * 60 + 5
RELIST_AGAIN_S = 300      # one asked for that left the store standing (the server out of reach: put off): asked again then


def opened_at():
    """When our store now standing was opened (epoch s: its opening rows', kept through a runner's restart), or None."""
    try:
        with open(OPEN_ROWS, encoding="utf-8") as f:
            return float(json.load(f)["opened_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ...or sooner, once this many of its unsold items have stood their 30 minutes since their last cut (a buy trip closes the
# store and starts its own 30 minutes again, not the items': 5 minutes before it and 25 after are an item's 30; owner,
# 2026-12-15: "we should relist earlier at 25min mark if say 9 or more items get a cut"; OWNER_DECISIONS 237)
CUTS_READY = 9
_SETUP_ROWS = [None, []]   # (our standing store's opening, its set-up's rows: cuts_ready)


def _setup_rows(opened):
    """The rows our standing store's set-up listed (store.note_list_rule), read once an opening."""
    if _SETUP_ROWS[0] != opened:
        import store
        before = 0.0   # (the opening before it: a set-up earlier than that is another store's)
        try:
            with open(STORE_LISTED, encoding="utf-8") as f:
                before = max([t for t in (float(json.loads(x)["opened_at"]) for x in f if x.strip()) if t < opened - 1] or [0.0])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        _SETUP_ROWS[:] = [opened, [r for t, rows in store.set_ups() if before < t <= opened + 5 and opened - t <= store.SET_UP_S
                                   for r in rows]]
    return _SETUP_ROWS[1]


def cuts_ready(now=None):
    """How many of our standing store's unsold rows are due a cut that lowers their price if it were set up again now:
    each one's timer as the store opened (its set-up's "timer_min") and the time since. Anything but equipment starts
    again at a sale of it (store.plan's clock). 0 when the opening, its set-up or its rows aren't known."""
    import packet_shop
    now = time.time() if now is None else now
    opened, left = opened_at(), {}
    if opened is None:
        return 0
    up = (now - opened - (RELIST_STOOD_S - pricing.CUT_EVERY_MIN * 60)) / 60   # (the same 5 s more)
    rows = [r for r in _setup_rows(opened) if r.get("timer_min") is not None and (r.get("next") or r["price"]) < r["price"]
            and r["timer_min"] + up >= pricing.CUT_EVERY_MIN]
    if len(rows) < CUTS_READY:   # (the usual case: no look at what sold)
        return len(rows)
    for iid, units, price in packet_shop.store_list(0) or []:
        if units:
            left[(iid, price)] = left.get((iid, price), 0) + 1
    sales, n = last_sales(), 0
    for r in rows:
        k = (r["item_id"], r["price"])
        if left.get(k) and (r["kind"] == "equip" or (sales.get(r["item_id"]) or 0) <= opened):
            left[k] -= 1
            n += 1
    return n


def timed_relist(since, asked=0.0, now=None):
    """(due, seconds it has stood, its items due a cut): our store to be closed and opened again for its time
    (RELIST_STOOD_S) or for CUTS_READY items due a cut (cuts_ready), by the game server's data only. since: the runner's own
    time for it (its set-up's start, or when a runner started again took it over); asked: when the last one was asked for
    (not again within RELIST_AGAIN_S while the store from before it still stands). Not due while someone is in it, or that
    isn't known."""
    now = time.time() if now is None else now
    opened = opened_at()
    stood, ready = now - (opened or since), cuts_ready(now)
    if (stood < RELIST_STOOD_S and ready < CUTS_READY) or (now - asked < RELIST_AGAIN_S and (opened or 0.0) <= asked):
        return False, stood, ready
    empty = _empty_since(since)
    return empty is not None and now - empty >= SELL_ONLY_EMPTY_S, stood, ready


def store_gone(since, hwnd):
    """True when our own store, set up since `since`, no longer stands: the game closes a store by itself once every
    row is sold (owner, 2026-11-25: "when you are sold out the store automatically exits ... so you don't think your in
    store when you actually arent"; :8 that morning: its one row sold at 09:38:48 and the runner waited "in it" until
    10:14). Packets first: the server sends our store's list whole at every sale, a sold row with nothing left (that
    sale: 1 row, 0 left, then our store's sign gone); no list since: nothing sold, it stands. The screen (our store's
    window, its CLOSE STORE button, 4 looks) only when no fresh recording can tell. Our store's sign gone from the room
    (packet_shop.own_store_sign: closed for any reason, not only sold out) says so first."""
    import packet_shop
    if packet_shop.own_store_sign() == "gone":
        return True
    feed = packet_shop.FEED
    if feed is not None and feed.fresh():
        rows = packet_shop.store_list(since)
        return bool(rows) and all(units == 0 for _, units, _ in rows)
    import store_watch
    return not store_watch.still_own_store(hwnd, None)


def sold_units(opened, current, feed):
    """[{item_id, name, units, price, cost_each, profit}]: what sold since opening, row by row (a stack partly sold
    counts its units: opened with minus left; a sold row, all of it)."""
    cost = costs()
    now = {}
    for r in current:
        now.setdefault((r["item_name"], r["price"]), []).append(r)
    out = []
    for r in opened:
        if r["price"] is None:   # (F7: a price not read can't be valued)
            continue
        same = now.get((r["item_name"], r["price"]))
        c = same.pop(0) if same else None
        units = (r["quantity"] or 1) - (0 if c is None or c.get("sold") else (c["quantity"] or 1))
        if units <= 0:
            continue
        import store
        iid = store.item_id_of_row(r["item_name"], r["price"], feed, cost)
        ce = cost.get(iid, r["price"] * 0.6) if iid else r["price"] * 0.6
        out.append({"item_id": iid, "name": r["item_name"], "units": units, "price": r["price"], "cost_each": round(ce),
                    "profit": round(units * (0.97 * r["price"] - ce))})
    return out


def session_so_far(rows, mf, feed, opened_ts, opened=None):
    """(real profit, predicted profit at k = 1, what sold) of the store open since opened_ts: the units sold so far
    (against the rows it opened with: opened, else these rows with nothing sold as the start), and the opening
    listings' rate times the hours open."""
    start = opened if opened is not None else [dict(x, sold=False) for x in rows]
    sold = sold_units(start, rows, feed)
    pred = store_value(store_listings([dict(x, sold=False) for x in start], feed), mf, 1.0) * \
        max(0.0, time.time() - opened_ts) / 3600
    return sum(x["profit"] for x in sold), pred, sold


def check_store(cash, rows, feed_meta, feed, opened_ts, opened=None):
    """While the store is open (since opened_ts): (decision, record). rows: the store's rows."""
    mf = mf_params(feed_meta)
    t = buy_totals()
    hours = t["hours"]
    r, c = buy_rates(t)
    real, pred, _ = session_so_far(rows, mf, feed, opened_ts, opened)
    k = k_store(real, pred)
    unsold = store_listings(rows, feed)
    vs, vb = store_value(unsold, mf, k), buy_value(cash, r, c)
    d = decide("store", vs, vb, cash, c)
    return d, {"mode": "store", "decision": d, "v_store": round(vs), "v_buy": round(vb), "cash": cash, "r": round(r),
               "c": round(c), "buy_hours": round(hours, 2), "k_store": round(k, 3), "unsold": len(unsold),
               "sold": sum(1 for x in rows if x.get("sold")), "session_real": round(real), "session_pred": round(pred)}


def store_listings(rows, feed=None):
    """The store's unsold rows as listings [{item_id, units, price, cost_each}] (a name cut short told apart by its
    price, feed: {item_id: row}; rows not identified: left out)."""
    import store
    cost = costs()
    out = []
    for x in rows:
        if x.get("sold") or x["price"] is None:
            continue
        iid = store.item_id_of_row(x["item_name"], x["price"], feed, cost)
        if iid is None:
            continue
        out.append({"item_id": iid, "units": x["quantity"] or 1, "price": x["price"], "cost_each": cost.get(iid, x["price"] * 0.6)})
    return out


def record_session(rows, feed_meta, feed, opened_ts, opened=None):
    """A store session, closed now: its real profit (the units sold, item by item) against the predicted (k = 1), to
    SESSIONS (k_store learns from these; store_report.py sums them)."""
    real, pred, sold = session_so_far(rows, mf_params(feed_meta), feed, opened_ts, opened)
    rec = {"opened_at": datetime.fromtimestamp(opened_ts).astimezone().isoformat(timespec="seconds"),
           "closed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "hours": round((time.time() - opened_ts) / 3600, 3), "listings": len(opened or rows),
           "units_sold": sum(x["units"] for x in sold), "realized_profit": round(real), "predicted_profit": round(pred),
           "sold": sold}
    with open(SESSIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


T_STORE_STAY_H = 1.0   # a store stay, to spread the round trip over when deciding to open one


def decide(mode, v_store, v_buy, cash=None, c=None):
    """The mode to be in: "store" or "buy". A switch is a round trip (we'll come back: the store reopened after buying,
    T_OPEN_H + T_CLOSE_H of nothing earned), so the other mode must earn it back over its stay: buying lasts cash / c
    hours (the mesos run out), a store stay T_STORE_STAY_H. (2026-10-12 09:44: counting only the close, it closed an
    18-listing store after 10 minutes for 46k/h of buying vs 39k/h of store with 80k mesos, under an hour of buying.)"""
    trip = T_OPEN_H + T_CLOSE_H
    if mode == "buy":
        t = T_STORE_STAY_H
        return "store" if v_store * t > v_buy * (t + trip) else "buy"
    t = max(0.25, (cash or 0) / c) if c else 1.0
    return "buy" if v_buy * t > v_store * (t + trip) else "store"


def log(rec):
    rec = dict(rec, at=datetime.now().astimezone().isoformat(timespec="seconds"))
    os.makedirs(os.path.dirname(DECISIONS), exist_ok=True)
    with open(DECISIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec

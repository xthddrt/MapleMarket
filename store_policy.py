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

    Switch to the other mode when  V_other x (1 - t_switch) > V_current   (t_switch in hours: the time the switch
    takes, the spot search and listing to open, ~0.3 h; the close and the stock count to close, ~0.05 h).

Buying -> store: V_store is what the store would make if opened now (the best SLOTS listings from the stock: the last
stock record + what was bought since). Store -> buying: checked every CHECK_MIN minutes on the store's unsold rows and
the mesos in its window. Every decision is logged to DECISIONS with its numbers.
"""
import json
import os
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
DECISIONS = os.path.join(ROOT, "logs", "store_policy.jsonl")
SESSIONS = os.path.join(ROOT, "logs", "store_sessions.jsonl")
BUY_LOG = os.path.join(ROOT, "logs", "buys.jsonl")
T_OPEN_H = 0.3        # opening a store: spot search + permit + listing (2026-10-12 runs: 2-6 min, longer when full)
T_CLOSE_H = 0.05      # closing it: CLOSE STORE + the stock count
CHECK_MIN = 10        # how often the store is looked at while open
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
    try:
        return [json.loads(l) for l in open(BUY_LOG, encoding="utf-8") if l.strip()]
    except OSError:
        return []


def costs():
    """{item_id: average cost per unit} of everything bought."""
    tot = {}
    for b in _buys():
        if b.get("outcome") == "bought":
            t = tot.setdefault(b["item_id"], [0, 0.0])
            t[0] += b["units"]
            t[1] += b["cost"]
    return {i: c / u for i, (u, c) in tot.items() if u}


def buy_rates(active_hours):
    """(r, c): margin bought (at our store's price) and mesos spent per hour of buying, over the buys of the last
    WINDOW_H hours of buying (active_hours: hours AMWF spent scraping and buying in that window; the defaults
    until there is at least one hour of it)."""
    import store
    if not active_hours or active_hours < 1.0:
        return DEFAULT_R, DEFAULT_C
    cut = time.time() - WINDOW_H * 3600
    margin = spent = 0.0
    for b in _buys():
        if b.get("outcome") != "bought" or not b.get("fair"):
            continue
        if datetime.fromisoformat(b["at"]).timestamp() < cut:
            continue
        margin += b["units"] * (0.97 * store.sell_price(b["fair"]) - b["price_each"])
        spent += b["cost"]
    return margin / active_hours, spent / active_hours


def buy_value(cash, r, c):
    if cash is None:
        return r
    return r * min(1.0, max(0.0, cash) / c)


K_PRIOR_PRED = 20_000   # the prior: as if one session had sold exactly as predicted, 20,000 of profit (k = 1)


def k_store(real_now=0.0, pred_now=0.0):
    """Our store's real profit / the predicted one, over the recorded store sessions and the one open now (real_now,
    pred_now), with a prior worth K_PRIOR_PRED at k = 1 (one short session can't swing it far); 0.2 .. 5."""
    try:
        s = [json.loads(l) for l in open(SESSIONS, encoding="utf-8") if l.strip()]
    except OSError:
        s = []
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
        price = store.sell_price(row["fair"])   # (our price: store.SELL_DISCOUNT, the buy rule's loc)
        c = cost.get(s["item_id"], price * 0.6)
        if 2040000 <= s["item_id"] < 2050000:
            out.append({"item_id": s["item_id"], "units": min(s["units"], len(mf["H"]) - 1), "price": price, "cost_each": c})
        else:
            out += [{"item_id": s["item_id"], "units": 1, "price": price, "cost_each": c}] * int(s["units"])
    out.sort(key=lambda l: -sale_rate(l["item_id"], l["units"], mf) * (0.97 * l["price"] - l["cost_each"]))
    return out[:SLOTS]


def active_buy_hours(hours=WINDOW_H):
    """Hours AMWF spent scraping and buying in the last `hours` (its logs' room visits and order trips, a gap over 10
    minutes counting as idle)."""
    import glob
    import re
    cut = time.time() - hours * 3600
    stamps = []
    for p in glob.glob(os.path.join(ROOT, "logs", "crawl_*.log")):
        if os.path.getmtime(p) < cut:
            continue
        day = re.search(r"crawl_(\d{4}-\d\d-\d\d)", p).group(1)
        text = open(p, encoding="utf-8", errors="ignore").read()
        for m in re.finditer(r"^Room \d+: (\d\d:\d\d:\d\d)|^=== buy order trip, (\d\d:\d\d:\d\d)", text, re.M):
            t = datetime.fromisoformat(f"{day}T{m.group(1) or m.group(2)}").timestamp()
            if t >= cut:
                stamps.append(t)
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
    hours = active_buy_hours()
    r, c = buy_rates(hours)
    k = k_store()
    listings = best_listings(stock, feed, mf)
    vs, vb = store_value(listings, mf, k), buy_value(cash, r, c)
    d = decide("buy", vs, vb)
    return d, {"mode": "buy", "decision": d, "v_store_if_opened": round(vs), "v_buy": round(vb), "cash": cash,
               "r": round(r), "c": round(c), "buy_hours": round(hours, 2), "k_store": round(k, 3),
               "listings": len(listings)}


def session_so_far(rows, mf, feed, opened_ts):
    """(real profit, predicted profit at k = 1) of the store open since opened_ts: the rows sold so far, and the
    opening listings' rate (every row, sold or not) times the hours open."""
    real = sum(l["units"] * (0.97 * l["price"] - l["cost_each"])
               for l in store_listings([dict(x, sold=False) for x in rows if x.get("sold")], feed))
    pred = store_value(store_listings([dict(x, sold=False) for x in rows], feed), mf, 1.0) *         max(0.0, time.time() - opened_ts) / 3600
    return real, pred


def check_store(cash, rows, feed_meta, feed, opened_ts):
    """While the store is open (since opened_ts): (decision, record). rows: the store's rows."""
    mf = mf_params(feed_meta)
    hours = active_buy_hours()
    r, c = buy_rates(hours)
    real, pred = session_so_far(rows, mf, feed, opened_ts)
    k = k_store(real, pred)
    unsold = store_listings(rows, feed)
    vs, vb = store_value(unsold, mf, k), buy_value(cash, r, c)
    d = decide("store", vs, vb)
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
        if x.get("sold"):
            continue
        iid = store.item_id_of_row(x["item_name"], x["price"], feed, cost)
        if iid is None:
            continue
        out.append({"item_id": iid, "units": x["quantity"] or 1, "price": x["price"], "cost_each": cost.get(iid, x["price"] * 0.6)})
    return out


def record_session(rows, feed_meta, feed, opened_ts):
    """A store session, closed now: its real profit (the rows sold) against the predicted (k = 1), to SESSIONS
    (k_store learns from these)."""
    real, pred = session_so_far(rows, mf_params(feed_meta), feed, opened_ts)
    rec = {"opened_at": datetime.fromtimestamp(opened_ts).astimezone().isoformat(timespec="seconds"),
           "closed_at": datetime.now().astimezone().isoformat(timespec="seconds"), "listings": len(rows),
           "sold": sum(1 for x in rows if x.get("sold")), "realized_profit": round(real), "predicted_profit": round(pred)}
    with open(SESSIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def decide(mode, v_store, v_buy):
    """The mode to be in: "store" or "buy" (switching only when it pays for the switch's time)."""
    if mode == "buy":
        return "store" if v_store * (1 - T_OPEN_H) > v_buy else "buy"
    return "buy" if v_buy * (1 - T_CLOSE_H) > v_store else "store"


def log(rec):
    rec = dict(rec, at=datetime.now().astimezone().isoformat(timespec="seconds"))
    os.makedirs(os.path.dirname(DECISIONS), exist_ok=True)
    with open(DECISIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec

"""The pricing feed (the PCs' buy check: buyer.py pulls it from /api/feed) as a copy of the Fair price tab's table just
made (owner, 2026-11-24: "why can't we just update fair price tab and immediately just use that for substitute for fair
price feed ... literally as minimal of a run for updated price for buy trigger as possible").

No model run of its own: each item's fair, sigma and sales counts are the table's (fair.py, this run's), in the file
research/optimize/export_feed.py wrote (central/feed_web/items.json, a row an item by item_id). Added from the game's
item table: whether it stacks (strategy.stackable's rule, as the Deviation tab's) and how many fit a slot. What the
buy rule reads of a row: fair, kind, n_sales (buy_rule.py's S-curve; buyer.py); the rest is logged beside a buy.

Not as export_feed.py's: an item we don't trade has the Fair tab's price (it had the older fair_v3's), an equipment
item its clean normal copy's (equipment is bought from the equipment table, equip_feed.json, never from this file);
sigma comes with the table's 3 digits; nothing of the 24 h backtest, the fill tables or the measured rule parameters
(none decide anything since buy_rule.SAVED, 2026-10-17: net_24h, roi_24h, stat_typical, mesos_filter, factors: null).
"""
import ast
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (HERE, REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import buy_rule  # noqa: E402
import deviation  # noqa: E402  (the items that stack, kept between runs)
import sales_fair as fair  # noqa: E402  (its state's meta, rnd, an item's line)
import trade_items  # noqa: E402
from trade_items import NX_LIKE, RECHARGE  # noqa: E402

RULES = ("B_KIND", "MIN_EDGE", "MIN_ROI_KIND", "SELL_LOC", "SELL_FRAC", "CAP_FRAC", "BUY_FILTER_NET", "BUY_FILTER_SLOT_GAIN",
         "BUY_FILTER_ROI", "BUY_FILTER_ROI_KIND")


def strategy_rules():
    """research/optimize/strategy.py's rule constants, read from its source (importing it loads the backtest engine)."""
    src = ast.parse(open(os.path.join(os.path.dirname(HERE), "optimize", "strategy.py"), encoding="utf-8").read())
    out = {}
    for node in src.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", None) in RULES:
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


PALETTE_COUPON = 2430045   # Mystery Palette Exchange Coupon (the store lists every item at this fair, rounded down)


def nx_floor(items):
    """The palette coupon's fair / 5, the lowest fair of any NX piece (owner, 2026-12-07: "that should also be the floor
    price for all nx items in terms of their fairs as well. so that should also affect how we buy them"); None: no fair."""
    c = next((r for r in items if str(r["key"]) == str(PALETTE_COUPON) and r.get("fair")), None)
    return float(c["fair"]) / 5 if c else None


def nx_fair(r, floor):
    """r's fair; an NX piece's at least floor (stars, bullets and the coupon itself as they are)."""
    f, iid = float(r["fair"]), int(r["key"])
    if floor and r["kind"] == "NX" and iid // 10000 not in RECHARGE and iid != PALETTE_COUPON:
        return max(f, floor)
    return f


LOW_ASK_H = 2   # an offer read this recently is "the current lowest offer" (Steely: one known at 98% of refreshes)


def low_asks(st, ids, now):
    """{item: the lowest price each of its offers read in the LOW_ASK_H hours to now} for the items of ids that have one:
    the state's quote points (the unsold listings of each shop's first read, our own stores' left out; sales_fair.Quotes)."""
    out = {}
    for iid in ids:
        r = st.execute("SELECT pts FROM quote WHERE key = ?", (str(iid),)).fetchone()
        lps = [lp for t, _, lp in json.loads(r[0]) if t >= now - LOW_ASK_H * 3_600_000] if r else []
        if lps:
            out[iid] = round(10 ** min(lps))
    return out


def build(db, st, fair_out):
    table = json.load(open(os.path.join(fair_out, "items.json"), encoding="utf-8"))
    R = strategy_rules()
    stack = deviation._stackable(db, st)
    slot = dict(db.execute("SELECT item_id, stack_limit FROM game_items")) \
        if "stack_limit" in {r[1] for r in db.execute("PRAGMA table_info(game_items)")} else {}
    rows, recs = [], trade_items.item_records(db)   # (each item's group and sub-kinds: trade_items.item_group, item_tags)
    floor = nx_floor(table["items"])
    low = low_asks(st, trade_items.LIST_AT_LOWEST, fair.meta(st, "ask_now", 0))   # (store.plan lists at the higher)
    for r in table["items"]:
        if not r.get("fair") or not r.get("sigma_pct") or not str(r["key"]).isdigit():
            continue   # (no fair price: nothing to buy by)
        iid, f = int(r["key"]), nx_fair(r, floor)
        sg = math.log10(1 + r["sigma_pct"] / 100)
        kind = ("NX piece" if iid // 10000 in RECHARGE else "stackable" if iid in stack
                else "NX piece" if r["kind"] == "NX" or iid in NX_LIKE else "equip piece")
        rows.append({
            "key": r["key"], "item_id": iid, "name": r["name"], "kind": kind, "fair": fair.rnd(f, 6), "sigma_log10": fair.rnd(sg, 4),
            "group": (recs.get(iid) or {}).get("group", "Unknown"), "tags": (recs.get(iid) or {}).get("tags", []),
            "buy_limit": fair.rnd(min(f * 10 ** (-R["B_KIND"][kind] * sg), f * (1 - R["MIN_EDGE"]),
                                      f / (1 + R["MIN_ROI_KIND"].get(kind, 0.0))), 6),
            "sell_at": fair.rnd(f * R["SELL_LOC"] if R["SELL_LOC"] else f * 10 ** (R["B_KIND"][kind] * R["SELL_FRAC"] * sg), 6),
            "stock_cap": None, "slot_units": (slot.get(iid) or None) if kind == "stackable" else 1,
            "avg_units_12h": fair.rnd(r["units_24h"] / 2, 4), "net_24h": None, "roi_24h": None, "sales_24h": r["sales_24h"],
            "n_sales": r["sales"], "last_sale_ms": r["last_sale"], "stat_typical": None,
            "first_seen_ms": buy_rule.first_seen_new(r["first_seen"], table["meta"]["first_ms"]),   # (buy_rule.trigger_fair)
            **({"low_ask": low[iid]} if iid in low else {})})
    m = table["meta"]
    meta = {"generated_ms": m["generated_ms"], "snapshot_ms": m["snapshot_ms"], "fair_model": "the Fair price tab's (research/lean)",
            "rule": "buy_rule.py's S-curve on fair (buy_limit and sell_at here: logged only)",
            "b": R["B_KIND"], "sell_frac": R["SELL_FRAC"], "sell_loc": R["SELL_LOC"], "cap_frac": R["CAP_FRAC"],
            "min_edge": R["MIN_EDGE"], "min_roi_kind": R["MIN_ROI_KIND"], "min_sales": buy_rule.MIN_SALES,
            "buy_filter_net": R["BUY_FILTER_NET"], "buy_filter_slot_gain": R["BUY_FILTER_SLOT_GAIN"],
            "buy_filter_roi": R["BUY_FILTER_ROI"], "buy_filter_roi_kind": R["BUY_FILTER_ROI_KIND"],
            "stats_snapshot_ms": None, "mesos_filter": None, "factors": None, "fee": 0.03, "n_items": len(rows)}
    return {"meta": meta, "items": rows}


def write(db, st, fair_out, out):
    st.execute("BEGIN")
    data = build(db, st, fair_out)
    st.execute("COMMIT")
    os.makedirs(os.path.join(out, "item"), exist_ok=True)   # (item/: the publishing check's layout, empty)
    tmp = os.path.join(out, "items.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, separators=(",", ":"), ensure_ascii=False))
    os.replace(tmp, os.path.join(out, "items.json"))
    return data["meta"]

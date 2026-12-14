"""The pricing feed (the PCs' buy check: buyer.py pulls it from /api/feed) as a copy of the Fair price tab's table just
made (owner, 2026-11-24: "why can't we just update fair price tab and immediately just use that for substitute for fair
price feed ... literally as minimal of a run for updated price for buy trigger as possible").

No model run of its own: each item's fair (pricing.py's step 1) and sales counts are the table's (fair.py, this run's),
a row an item by item_id. Added from the game's item table: its group (trade_items.item_group: pricing.kind_of reads
it) and whether it stacks. What the rule reads of a row: fair, group, kind ("stackable": the whole offer is bought),
n_sales, first_seen_ms, blend (the server's step 2: central_server.feed_cl). An equipment item's row is its clean
normal copy's (equipment is bought from the equipment table, equip_feed.json, never from this file).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (HERE, REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import fair_formula as F  # noqa: E402
import pricing  # noqa: E402
import deviation  # noqa: E402  (the items that stack, kept between runs)
import sales_fair as fair  # noqa: E402  (its state's meta, rnd, an item's line)
import trade_items  # noqa: E402
from trade_items import NX_LIKE, RECHARGE  # noqa: E402

PALETTE_COUPON = 2430045   # Mystery Palette Exchange Coupon (the store lists every item at this fair, rounded down)


def nx_floor(items):
    """The palette coupon's fair / 5, the lowest fair of any NX piece (owner, 2026-12-07: "that should also be the floor
    price for all nx items in terms of their fairs as well. so that should also affect how we buy them"); None: no fair."""
    c = next((r for r in items if str(r["key"]) == str(PALETTE_COUPON) and r.get("fair")), None)
    return float(c["fair"]) / 5 if c else None


def nx_fair(r, floor):
    """r's fair; an NX piece's at least floor (stars, bullets and the coupon itself as they are)."""
    f = float(r["fair"])
    return max(f, floor) if floor_of(r, floor) else f


def floor_of(r, floor):
    """The floor r's fair stands on (an NX piece's: the palette coupon's / 5), or None."""
    iid = int(r["key"])
    return floor if floor and r["kind"] == "NX" and iid // 10000 not in RECHARGE and iid != PALETTE_COUPON else None


def blend_of(r):
    """The blend of r's two medians at its kind's premium (pricing.blend), or None without both (owner, 2026-12-13;
    OWNER_DECISIONS 207: the stores list at it when the credible low and the cheapest offer are over the fair)."""
    if not r.get("s_med") or not r.get("q_med"):
        return None
    k = pricing.fair_kind(int(r["key"]), r.get("category"), r.get("kind") == "NX")
    return fair.rnd(10 ** pricing.blend(k, math.log10(r["s_med"]), r.get("s_n") or 0.0, math.log10(r["q_med"]), r.get("q_n") or 0.0), 6)


def build(db, st, fair_out):
    table = json.load(open(os.path.join(fair_out, "items.json"), encoding="utf-8"))
    stack = deviation._stackable(db, st)
    rows, recs = [], trade_items.item_records(db)   # (each item's group: trade_items.item_group)
    floor = nx_floor(table["items"])
    for r in table["items"]:
        if not r.get("fair") or not r.get("sigma_pct") or not str(r["key"]).isdigit():
            continue   # (no fair price: nothing to buy by)
        iid, f = int(r["key"]), nx_fair(r, floor)
        # "kind": how it is sold. "stackable": many to a slot, the whole offer bought; "NX piece": one a slot (an NX
        # piece, a star or bullet set); "equip piece": an equipment item (its copies go by the equipment table)
        kind = ("NX piece" if iid // 10000 in RECHARGE else "stackable" if iid in stack
                else "NX piece" if r["kind"] == "NX" or iid in NX_LIKE else "equip piece")
        group = (recs.get(iid) or {}).get("group", "Unknown")
        rows.append({
            "key": r["key"], "item_id": iid, "name": r["name"], "kind": kind, "group": group, "fair": fair.rnd(f, 6),
            "n_sales": r["sales"], "sales_24h": r["sales_24h"],
            "blend": blend_of(r),   # (the stores' list fair when the offers are over fair: central_server.feed_cl)
            "first_seen_ms": pricing.first_seen_new(r["first_seen"], table["meta"]["first_ms"]),   # (pricing.new_share)
            # read by the PCs still on the code before 2026-12-14 (buyer.on_page: row["..."]), deciding nothing: to go
            # once every PC is past it
            "sigma_log10": fair.rnd(math.log10(1 + r["sigma_pct"] / 100), 4), "stock_cap": None, "sell_at": fair.rnd(f, 6),
            "buy_limit": fair.rnd(pricing.bid(pricing.kind(group), f), 6), "s_n": r.get("s_n")})
    m = table["meta"]
    meta = {"generated_ms": m["generated_ms"], "snapshot_ms": m["snapshot_ms"], "fair_model": "the Fair price tab's (research/lean)",
            "rule": pricing.describe(), "fee": pricing.FEE, "n_items": len(rows),
            "mesos_filter": None, "factors": None}   # (these two: the code before 2026-12-14 reads them, deciding nothing)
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

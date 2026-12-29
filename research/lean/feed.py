"""The pricing feed (the PCs' buy check: buyer.py pulls it from /api/feed): the Fair price tab's table just made, in
the buyers' shape, no model run of its own (owner, 2026-11-24).

A row an item, by item_id. From the table (sales_fair.py's, this run's): "fair", what we buy on, by pricing.py's step 1
(step1), an NX piece's never under nx_floor; "blend", the table's fair itself (OWNER_DECISIONS 215); the sales counts.
Added from the game's item table: its group (trade_items.item_group: pricing.kind_of reads it) and whether it stacks.
What the rule reads of a row: fair, group, kind ("stackable": the whole offer is bought), n_sales, first_seen_ms, blend
(the server's step 2: central_server.feed_cl), chance (the bid's and the bargain line's). An equipment item's row is its
most-sold copy's (equipment is bought from the equipment table, equip_feed.json, never from this file).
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
import pricing  # noqa: E402
import deviation  # noqa: E402  (the items that stack, kept between runs)
import sales_fair as fair  # noqa: E402  (its rnd)
import trade_items  # noqa: E402
from trade_items import NX_LIKE, RECHARGE  # noqa: E402

PALETTE_COUPON = 2430045   # Mystery Palette Exchange Coupon


def step1(r):
    """r's fair by pricing.py's step 1 (pricing.fair): the lower of its sales median and its quote median over its kind's
    premium (its own: fair_formula.OWN; the one there is when only one); a kind on the blend (none since OWNER_DECISIONS 250): the table's fair."""
    k = pricing.fair_kind(int(r["key"]), r.get("category"), r.get("kind") == "NX")
    if pricing.KINDS[k]["fair"] == "blend" or not (r.get("s_med") or r.get("q_med")):
        return float(r["fair"])
    lg = lambda x: math.log10(x) if x else None   # noqa: E731
    return 10 ** pricing.fair(k, lg(r.get("s_med")), r.get("s_n") or 0.0, lg(r.get("q_med")), r.get("q_n") or 0.0, pricing.F.own(str(r["key"])))


def nx_floor(items):
    """The palette coupon's fair (step 1) / 5, the lowest fair of any NX piece, also to buy by (owner, 2026-12-07); None:
    the coupon has no fair."""
    c = next((r for r in items if str(r["key"]) == str(PALETTE_COUPON) and r.get("fair")), None)
    return step1(c) / 5 if c else None


def nx_fair(r, floor):
    """r's fair (step 1); an NX piece's at least floor (stars, bullets and the coupon itself as they are)."""
    f = step1(r)
    return max(f, floor) if floor_of(r, floor) else f


def floor_of(r, floor):
    """The floor r's fair stands on (an NX piece's: the palette coupon's / 5), or None."""
    iid = int(r["key"])
    return floor if floor and r["kind"] == "NX" and iid // 10000 not in RECHARGE and iid != PALETTE_COUPON else None


def chance_of(r, f):
    """The chance the table's row r sells (pricing.chance; OWNER_DECISIONS 226) on f, the fair it is bought by (nx_fair's):
    by the table's N as of the newest sale and quote ("chance_n"); a table without it: its N as of now; no N in it at
    all: None (pricing.row_chance takes 1)."""
    if r.get("chance_n") is not None:
        return pricing.chance(r["chance_n"], 0.0, f)
    if r.get("s_n") is not None or r.get("q_n") is not None:
        return pricing.chance(r.get("s_n"), r.get("q_n"), f)
    return None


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
        chance = chance_of(r, f)
        rows.append({
            "key": r["key"], "item_id": iid, "name": r["name"], "kind": kind, "group": group, "fair": fair.rnd(f, 6),
            "n_sales": r["sales"], "sales_24h": r["sales_24h"],
            "blend": fair.rnd(float(r["fair"]), 6),   # (THE fair, the table's: what our stores list at, pricing.store_fair)
            "floor": fair.rnd(floor_of(r, floor), 6),   # (the least our stores list an NX piece at: pricing.store_floor)
            "first_seen_ms": pricing.first_seen_new(r["first_seen"], table["meta"]["first_ms"]),   # (pricing.new_share)
            # read by the PCs still on the code before 2026-12-14 (buyer.on_page: row["..."]), deciding nothing: to go
            # once every PC is past it
            "sigma_log10": fair.rnd(math.log10(1 + r["sigma_pct"] / 100), 4), "stock_cap": None, "sell_at": fair.rnd(f, 6),
            "chance": fair.rnd(chance, 6),   # (the bid and the bargain line x it, every kind: pricing.row_chance)
            "buy_limit": fair.rnd(pricing.bid(pricing.kind(group), f, 1.0 if chance is None else chance), 6),
            "s_n": r.get("s_n")})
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

"""What was offered but never seen sold, on the Fair price and Variants tabs (owner, 2026-12-23: "I want to add all items with
at least 1 offer and variant to be included on the tabs"; OWNER_DECISIONS 315). The refresh lists what has a sale
(research/lean/sales_fair.py) and keeps every group's offers in its state either way (its quote table: the unsold listings
of each shop's first read, a group's last 300); this reads the groups without a sale from there when the server makes the
two lists. They have no fair (that takes a sale), so no bid, and they are in none of the files the buyers and
the stores price by (the feed, equip_feed.json): only in the pages' lists and charts.

Pure Python, read-only on the state (sales_fair.db)."""
import json

import fair_formula as F
import variants

LIVE_H = 6   # (hours a copy's last read counts as listed now: sales_fair.LIVE_H, whose file isn't on the server's path)


def read(st, sold):
    """[(group key, quote median log10, quotes N, its time ms, offers kept, the oldest one's time ms)] of the groups sold(key)
    is False for, the one offered last first. st: the state; the sold ones' points aren't read."""
    st.create_function("sold", 1, lambda k: 1 if sold(k) else 0)
    return st.execute("SELECT key, q, n, nt, json_array_length(pts), json_extract(pts, '$[0][0]') FROM quote "
                      "WHERE NOT sold(key) AND q IS NOT NULL ORDER BY nt DESC").fetchall()


def lows(st):
    """{copy group key: its cheapest copy listed now} (the Variants tab's "Cheapest offer", as the buyers' table's "a" has it
    for a copy with a sale: sales_fair.asks_of)."""
    r = st.execute("SELECT v FROM meta WHERE k = 'ask_now'").fetchone()
    now = (json.loads(r[0]) if r else 0) or 0
    return {f"{i}|{ck}": round(p) for i, ck, p in st.execute(
        "SELECT item, ck, MIN(price) FROM ask WHERE t >= ? GROUP BY item, ck", (now - LIVE_H * 3_600_000,))}


def item_rows(st, sold, info, recs, now_ms):
    """The Fair tab's rows of the items never seen sold (sales_fair.run's columns, nothing where a sale is needed). sold: the
    keys its table has. An equipment item is its copies' offers together: no quote median, as every equipment row (each
    copy's own: the Variants tab). info: {item id: (name, category, is_cash)}; recs: trade_items.item_records."""
    out = {}
    for key, q, n, nt, _, first in read(st, lambda k: k.split("|", 1)[0] in sold):
        iid, _, ck = key.partition("|")
        r = out.get(iid)
        if r is None:
            i = int(iid)
            name, cat, cash = info.get(i) or (None, None, None)
            rec = recs.get(i) or {}
            r = out[iid] = dict.fromkeys(("fair", "lo", "hi", "sigma_pct", "chg_24h", "med_24h", "last_sale", "last_price", "offers_now",
                                          "ask_now", "listed_now", "listed_days", "s_med", "q_med", "s_w"))
            r.update(key=iid, name=name or iid, category=cat, kind="equipment" if ck else "NX" if cash == 1 else "stackable",
                     sales=0, sales_24h=0, units_24h=0, mesos_24h=0, timed=0, s_n=0, q_n=0, chance_n=0, first_seen=first,
                     group=rec.get("group", "Unknown"), tags=rec.get("tags", []))
        r["first_seen"] = min(r["first_seen"], first)
        if not ck:
            r.update(q_med=round(10 ** q, 6), q_n=round(F.n_at(n, nt, now_ms), 3))
    return sorted(out.values(), key=lambda r: r["key"])


def item_chart(st, key, name, generated_ms):
    """The Fair tab's chart of an item never seen sold: review_server's /api/fair/item, its offers alone (an equipment
    item's: every copy's, whatever its stats); None: never offered either."""
    pts = [p for (p,) in st.execute("SELECT pts FROM quote WHERE key = ? OR (key > ? AND key < ?)", (key, key + "|", key + "}"))]
    if not pts:
        return None
    q = sorted([t, round(10 ** lp, 6), 1] for p in pts for t, _, lp in json.loads(p))
    return {"generated_ms": generated_ms, "key": key, "name": name or key, "fair_src": None, "q": q, "fair": [], "buys": [],
            "fills": [], "sales": [], "quotes": [], "timed": []}


COLS = ("key", "item", "name", "cls", "lvl", "variant", "left", "low", "q_med", "q_n", "q_used", "q_half", "pay_why")


def variant_rows(st, table, names, never, now_ms, jobs=None, levels=None):
    """The Variants tab's copies never seen sold, those its table (equip_feed.json) hasn't: {"cols", "rows", "all"}, "all" the
    columns every one of them has the same (no sale, no bid); the columns in neither: nothing. never: the item ids we
    never buy (equip_feed.excluded)."""
    items, low, rows = (table or {}).get("items") or {}, lows(st), []
    for key, q, n, nt, kept, _ in read(st, lambda k: "|" not in k or k.split("|", 1)[1] in items.get(k.split("|", 1)[0], ())):
        iid, _, vk = key.partition("|")
        i, q_med = int(iid), round(10 ** q)
        used, half = variants.q_used({"q": q_med, "nq": n}, kept)
        rows.append([key, i, names.get(i) or iid, variants.classes((jobs or {}).get(i)), (levels or {}).get(i), variants.label(vk),
                     json.loads(vk)[1], low.get(key), q_med, round(F.n_at(n, nt, now_ms), 2), used, half and round(half, 2),
                     "never" if i in never else "sales"])
    return {"cols": COLS, "rows": rows, "all": {"sales": 0, "m7": 0, "m_all": 0, "pay": 0}}

"""What was offered but never seen sold, on the Fair price and Variants tabs (owner, 2026-12-23: "I want to add all items with
at least 1 offer and variant to be included on the tabs"; OWNER_DECISIONS 315). The refresh lists what has a sale
(research/lean/sales_fair.py) and keeps every group's offers in its state either way (its quote table: the unsold listings
of each shop's first read, a group's last 300); this reads the groups without a sale from there when the server makes the
two lists. Their fair is the formula's without a sale (owner, the same day: "Make sure you have fair for these items. Which would just
be based on offer median"): the quote median over the kind's premium (fair_formula.fair). A bid still takes a sale, and they
are in none of the files the buyers and the stores price by (the feed, equip_feed.json): only in the pages' lists and charts.

Pure Python, read-only on the state (sales_fair.db)."""
import bisect
import json

import fair_formula as F
import pricing as P
import variants

SIGMA = 0.1  # (the band's half, log10, of an item without 10 sales to measure it on: sales_fair.SIGMA_DEFAULT)
LIVE_H = 6   # (hours a copy's last read counts as listed now: sales_fair.LIVE_H, whose file isn't on the server's path)


def read(st, sold):
    """[(group key, quote median log10, quotes N, its time ms, offers kept, the oldest one's time ms, the median the fair goes by)] of the groups sold(key)
    is False for, the one offered last first. st: the state; the sold ones' points aren't read."""
    st.create_function("sold", 1, lambda k: 1 if sold(k) else 0)
    return st.execute("SELECT key, q, n, nt, json_array_length(pts), json_extract(pts, '$[0][0]'), " + variants.fair_q(st) + " FROM quote "
                      "WHERE NOT sold(key) AND q IS NOT NULL ORDER BY nt DESC").fetchall()


def lows(st):
    """{copy group key: its cheapest copy listed now} (the Variants tab's "Cheapest offer", as the buyers' table's "a" has it
    for a copy with a sale: sales_fair.asks_of)."""
    r = st.execute("SELECT v FROM meta WHERE k = 'ask_now'").fetchone()
    now = (json.loads(r[0]) if r else 0) or 0
    return {f"{i}|{ck}": round(p) for i, ck, p in st.execute(
        "SELECT item, ck, MIN(price) FROM ask WHERE t >= ? GROUP BY item, ck", (now - LIVE_H * 3_600_000,))}


def fair(kind, q, n):
    """The fair (log10) by the offers alone: q (log10), their median without those over it x 1.5 (fair_formula.CUT), over the kind's
    premium (pricing.blend without a sale)."""
    return P.blend(kind, None, 0.0, q, n)


def item_rows(st, sold, info, recs, now_ms):
    """The Fair tab's rows of the items never seen sold (sales_fair.run's columns, nothing where a sale is needed). sold: the
    keys its table has. An equipment item's fair and quote median are its typical copy's, as for a sold one: without a sale
    the one offered most (the newest on a tie). info: {item id: (name, category, is_cash)}; recs: trade_items.item_records."""
    out, most = {}, {}
    for key, q, n, nt, kept, first, ql in read(st, lambda k: k.split("|", 1)[0] in sold):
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
        most[iid] = max(most.get(iid, (0, 0, "")), (kept, nt, key))
        if most[iid][2] == key:
            kind = P.fair_kind(int(iid), *(info.get(int(iid)) or (None, None, None))[1:])
            f = fair(kind, ql, n)
            r.update(q_med=round(10 ** q, 6), q_n=round(F.n_at(n, nt, now_ms), 3), fair=round(10 ** f, 6), lo=round(10 ** (f - SIGMA), 6),
                     hi=round(10 ** (f + SIGMA), 6), sigma_pct=round(100 * (10 ** SIGMA - 1), 1), kind_=kind)
    for iid, r in out.items():   # (the fair a day ago; younger: its first)
        line = _line(st, most[iid][2], r.pop("kind_"))
        i = bisect.bisect_right([t for t, _ in line], now_ms - 864e5)
        r["chg_24h"] = round(100 * (r["fair"] / line[max(0, i - 1)][1] - 1), 1)
    return sorted(out.values(), key=lambda r: r["key"])


def _line(st, key, kind):
    """The fair of one group after each of its offers kept (variants.offers_line)."""
    (pts,) = st.execute("SELECT pts FROM quote WHERE key = ?", (key,)).fetchone()
    return variants.offers_line([(t, lp) for t, _, lp, *_ in json.loads(pts)], P.KINDS[kind]["premium"])


def item_chart(st, row, info, generated_ms):
    """The Fair tab's chart of an item never seen sold (its row of item_rows, its info): review_server's /api/fair/item, its
    offers and the fair by them, up to the list's; an equipment item's: every copy's offers, the fair its typical copy's
    ("typical", its stats). None: none kept any more."""
    key = row["key"]
    got = st.execute("SELECT key, pts, nt FROM quote WHERE key = ? OR (key > ? AND key < ?)", (key, key + "|", key + "}")).fetchall()
    if not got:
        return None
    pts = [(k, json.loads(p), nt) for k, p, nt in got]
    top = max((len(p), nt, k) for k, p, nt in pts)[2]
    ck = top.partition("|")[2]
    line = _line(st, top, P.fair_kind(int(key), *(info or (None, None, None))[1:]))
    line.append([max(generated_ms, line[-1][0]), row["fair"]])
    lo, hi = 10 ** -SIGMA, 10 ** SIGMA
    return {"generated_ms": generated_ms, "key": key, "name": row["name"], "fair_src": "offers",
            "typical": f"{variants.label(ck) or 'no stats'}, {json.loads(ck)[1]} slots left" if ck else None,
            "q": sorted([t, round(10 ** lp, 6), 1] for _, p, _ in pts for t, _, lp, *_ in p),
            "fair": variants.steps([[t, round(f, 6), round(f * lo, 6), round(f * hi, 6)] for t, f in line]),
            "buys": [], "fills": [], "sales": [], "quotes": [], "timed": []}


COLS = ("key", "item", "name", "cls", "lvl", "variant", "left", "fair", "low", "q_med", "q_n", "q_used", "q_half", "pay_why")


def variant_rows(st, table, names, never, now_ms, jobs=None, levels=None):
    """The Variants tab's copies never seen sold, those its table (equip_feed.json) hasn't: {"cols", "rows", "all"}, "all" the
    columns every one of them has the same (no sale, no bid); the columns in neither: nothing. Their fair: fair(). never: the item ids we
    never buy (equip_feed.excluded)."""
    items, low, rows = (table or {}).get("items") or {}, lows(st), []
    for key, q, n, nt, kept, _, ql in read(st, lambda k: "|" not in k or k.split("|", 1)[1] in items.get(k.split("|", 1)[0], ())):
        iid, _, vk = key.partition("|")
        i, q_med = int(iid), round(10 ** q)
        used, half = variants.q_used({"q": q_med, "nq": n}, kept)
        rows.append([key, i, names.get(i) or iid, variants.classes((jobs or {}).get(i)), (levels or {}).get(i), variants.label(vk),
                     json.loads(vk)[1], round(10 ** fair("Equipment", ql, n)), low.get(key), q_med, round(F.n_at(n, nt, now_ms), 2), used, half and round(half, 2),
                     "never" if i in never else "sales"])
    return {"cols": COLS, "rows": rows, "all": {"sales": 0, "m7": 0, "m_all": 0, "pay": 0}}

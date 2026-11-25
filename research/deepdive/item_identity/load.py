"""Shared loaders for the item-identity lens (read-only on research.db).

sales_df():  every sale with price_each, times (julianday), window flags, parsed stat quality.
quotes_df(): every unsold listing row on a usable scan (one row per scan x slot), with session key.
"""
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

_RESEARCH = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RESEARCH not in sys.path:
    sys.path.append(_RESEARCH)
import mm_paths  # noqa: E402  (the snapshot: MM_DB / MM_WORK)

DB = mm_paths.ro_uri()
T_END = mm_paths.last_scan_jd()     # last scan of the snapshot, read from it (was 2461324.2639930556 for the 2026-10-10 12:20 snapshot)
T_TEST = T_END - 0.5
USABLE = "s.excluded IS NULL AND s.complete IS NOT 0"

STAT_COLUMNS = {"Weapon Attack": "weapon_attack", "Magic Attack": "magic_attack", "Weapon Def.": "weapon_def",
                "Magic Def.": "magic_def", "STR": "str", "DEX": "dex", "INT": "int", "LUK": "luk",
                "MaxHP": "max_hp", "MaxMP": "max_mp", "Accuracy": "accuracy", "Avoidability": "evasion",
                "Evasion": "evasion", "Speed": "speed", "Jump": "jump", "Critical Damage": "critical_damage",
                "Critical Rate": "critical_rate", "Knockback Chance": "knockback_chance"}
PRIMARY = {"weapon_attack", "magic_attack", "str", "dex", "int", "luk"}
MISSING_STAT_MAX = 4


def connect():
    return sqlite3.connect(DB, uri=True)


def _sql_text(text):
    """text as an SQL string literal."""
    return "'" + text.replace("'", "''") + "'"


def read_sql(sql, db):
    """pd.read_sql_query(sql, db) with equal texts kept as one shared string (memory: e.g. 300,000 listing rows
    carry ~5,000 distinct stats texts and a handful of categories). The same frame: pandas' own conversion."""
    cur = db.execute(sql)
    cols = [d[0] for d in cur.description]
    pool = {}
    data = [tuple(pool.setdefault(v, v) if type(v) is str else v for v in row) for row in cur]
    cur.close()
    del pool
    try:
        from pandas.io.sql import _wrap_result     # what read_sql_query uses (pandas 2.x)
    except ImportError:                            # (another pandas: the documented equivalent)
        return pd.DataFrame.from_records(data, columns=cols, coerce_float=True)
    return _wrap_result(data, cols, coerce_float=True)


def game_base(db):
    cols = sorted(set(STAT_COLUMNS.values()))
    g = pd.read_sql_query(f"SELECT item_id, name, category, is_cash, upgrade_slots, {', '.join(cols)} FROM game_items", db)
    for c in cols + ["upgrade_slots", "item_id", "is_cash"]:
        g[c] = pd.to_numeric(g[c], errors="coerce")
    return g.set_index("item_id"), cols


def stat_quality(stats_json, base_row, cols):
    """-> dict of derived stat-quality fields for one equipment reading, or {} if no stats."""
    if not stats_json:
        return {}
    try:
        st = json.loads(stats_json)
    except Exception:
        return {"st_parse_error": 1}
    out = {"st_unread": int("_unread" in st)}
    deltas = {}
    seen = set()
    for k, v in st.items():
        col = STAT_COLUMNS.get(k)
        if col is None or not isinstance(v, dict) or "value" not in v:
            continue
        seen.add(col)
        val = v["value"]
        if "base" in v:
            b = v["base"]
        else:
            gb = base_row.get(col) if base_row is not None else None
            b = val if gb is None or np.isnan(gb) or gb == val else (0 if gb == 0 else val)
            # value shown without a note == its base (tooltip rule); a stat the item lacks (game base 0) came
            # from a scroll: delta = value.
            if gb is not None and not np.isnan(gb) and gb == 0:
                b = 0
        deltas[col] = deltas.get(col, 0) + (val - b)
    if base_row is not None:
        for col in cols:
            gb = base_row.get(col)
            if gb is not None and not np.isnan(gb) and 0 < gb <= MISSING_STAT_MAX and col not in seen:
                deltas[col] = deltas.get(col, 0) - gb     # rolled down to 0 (not shown)
    re_ = st.get("Remaining Enhancements")
    slots_left = re_.get("value") if isinstance(re_, dict) else None
    slots = base_row.get("upgrade_slots") if base_row is not None else None
    out["slots_left"] = slots_left
    out["slots_used"] = (slots - slots_left) if (slots_left is not None and slots is not None and not np.isnan(slots)) else None
    out["d_total"] = sum(deltas.values())
    out["d_primary"] = sum(v for c, v in deltas.items() if c in PRIMARY)
    out["d_watk"] = deltas.get("weapon_attack", 0)
    out["d_matk"] = deltas.get("magic_attack", 0)
    out["d_attack"] = deltas.get("weapon_attack", 0) + deltas.get("magic_attack", 0)
    out["d_main4"] = sum(deltas.get(c, 0) for c in ("str", "dex", "int", "luk"))
    out["n_plus"] = sum(1 for v in deltas.values() if v > 0)
    out["n_minus"] = sum(1 for v in deltas.values() if v < 0)
    out["clean"] = int(all(v == 0 for v in deltas.values()))
    out["deltas"] = json.dumps({k: v for k, v in sorted(deltas.items()) if v})
    return out


def _add_quality(df, db):
    g, cols = game_base(db)
    g = g[~g.index.duplicated()]
    bases = g.to_dict(orient="index")
    cache = {}
    recs = []
    for sid, js in zip(df["item_id"].values, df["stats"].values):
        key = (sid, js)
        if key not in cache:
            cache[key] = stat_quality(js, bases.get(sid), cols) if js else {}
        recs.append(cache[key])
    q = pd.DataFrame(recs, index=df.index)
    return pd.concat([df, q], axis=1)


def server_columns(db, alias="l."):
    """upgrades (scrolls that took) and expires_at (a time-limited copy's end) of a listing, from the game server's data
    (packet_shop, 2026-11-15; NULL for screen readings), as SELECT columns: NULL AS ... on a snapshot made before
    listings had them."""
    have = {r[1] for r in db.execute("PRAGMA table_info(listings)")}
    return ", ".join(f"{alias}{c}" if c in have else f"NULL AS {c}" for c in ("upgrades", "expires_at"))


def sales_df(db=None, quality=True, since=None, until=None):
    """since (julian day): only the sales seen from then on (harness/data.py keeps the earlier ones between builds);
    until: only those seen before then (research/fairprice/fair_store.py)."""
    db = db or connect()
    # (the sale's own listing: the copy seen sold; sales of the older layout don't carry these)
    extra = server_columns(db, "")
    extra = ", ".join(c if c.startswith("NULL") else f"(SELECT {c} FROM listings WHERE listings.id = sales.listing_id) AS {c}"
                      for c in extra.split(", "))
    s = read_sql(f"""
        SELECT id, kind, quantity, quantity_assumed, unit_price, bundle_size, mesos, item_name, item_id, category,
               item_type, is_cash, nx_period_days, req_level, stats, stats_checked, name_verified, price_verified,
               item_id_verified, seller, channel, room, session_id, scan_id, listing_id,
               julianday(sold_after) AS t_after, julianday(seen_at) AS t_seen, {extra}
        FROM sales WHERE 1{"" if since is None else f" AND julianday(seen_at) >= {float(since)!r}"}{
            "" if until is None else f" AND julianday(seen_at) < {float(until)!r}"}""", db)
    s["price_each"] = s["unit_price"] / s["bundle_size"]
    s["in_test"] = s["t_seen"] >= T_TEST
    if quality:
        s = _add_quality(s, db)
    return s


def quotes_df(db=None, quality=False, lean=False, since=None, ids=None):
    """Unsold listing rows on usable scans; channel_confirmed=0 crawls flagged. lean: only the columns
    item_key.keyed(lean=True) needs for the key (the same rows, less memory). since (julian day): only the rows of
    scans from then on. ids: only these listings (research/fairprice/fair_store.py)."""
    db = db or connect()
    recent = "" if since is None else f" AND julianday(s.scanned_at) >= {float(since)!r}"
    if ids is not None:   # (a JSON array read by json_each: any number of them, on a read-only connection)
        import json
        recent += " AND l.id IN (SELECT value FROM json_each(%s))" % _sql_text(json.dumps([int(i) for i in ids]))
    if lean:
        l = read_sql(f"""
        SELECT l.id AS listing_id, l.item_id, l.bundle_size, l.price, l.stats, g.category, g.is_cash, {server_columns(db)}
        FROM listings l JOIN scans s ON s.id = l.scan_id
        LEFT JOIN crawls c ON c.id = s.crawl_id
        LEFT JOIN game_items g ON g.item_id = +l.item_id
        WHERE l.sold = 0 AND {USABLE}{recent}""", db)
        return _add_quality(l, db) if quality else l
    l = read_sql(f"""
        SELECT l.id AS listing_id, l.scan_id, l.position, l.item_name, l.item_id, l.quantity, l.bundle_size, l.price,
               l.stats, l.stats_checked, l.name_checked, l.price_checked, l.item_id_checked,
               s.session_id, s.seller, s.channel, s.room, julianday(s.scanned_at) AS t, s.machine,
               c.channel_confirmed, g.category, g.is_cash, {server_columns(db)}
        FROM listings l JOIN scans s ON s.id = l.scan_id
        LEFT JOIN crawls c ON c.id = s.crawl_id
        LEFT JOIN game_items g ON g.item_id = +l.item_id
        WHERE l.sold = 0 AND {USABLE}{recent}""", db)
    l["price_each"] = l["price"] / l["bundle_size"]
    l["in_test"] = l["t"] >= T_TEST
    l["quote_key"] = l["session_id"].astype("Int64").astype(str) + ":" + l["position"].astype(str)
    if quality:
        l = _add_quality(l, db)
    return l


def robust(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return dict(n=0)
    med = np.median(x)
    lx = np.log(x[x > 0])
    mad_log = np.median(np.abs(lx - np.median(lx))) * 1.4826 if len(lx) else np.nan
    q1, q3 = np.percentile(x, [25, 75])
    return dict(n=len(x), median=med, p10=np.percentile(x, 10), p90=np.percentile(x, 90),
                iqr_rel=(q3 - q1) / med if med else np.nan, mad_log=mad_log)

"""Load the frozen research snapshot into pandas frames (cached as pickles next to this file).

Read-only: opens research.db with mode=ro. Times are converted with julianday() in SQL.
"""
import os
import sqlite3

import numpy as np
import pandas as pd

DB = "file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro"
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
T_END = 2461324.2639930556
T_TEST = T_END - 0.5


def connect():
    return sqlite3.connect(DB, uri=True)


def _cached(name, build):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name + ".pkl")
    if os.path.exists(path):
        return pd.read_pickle(path)
    df = build()
    df.to_pickle(path)
    return df


def game_items():
    def b():
        db = connect()
        g = pd.read_sql("SELECT item_id, name, category, sub_category, item_type, is_cash, npc_price, max_stack "
                        "FROM game_items", db)
        g["item_id"] = pd.to_numeric(g["item_id"], errors="coerce").astype("Int64")
        return g
    return _cached("game_items", b)


def scans():
    def b():
        db = connect()
        s = pd.read_sql("SELECT s.id AS scan_id, julianday(s.scanned_at) AS t, "
                        "julianday(coalesce(s.started_at, s.scanned_at)) AS t_start, s.channel, s.room, "
                        "s.seller, lower(s.seller) AS who, s.shop_title, s.session_id, s.session_note, "
                        "s.excluded IS NULL AND s.complete IS NOT 0 AS usable, s.crawl_id, s.machine, "
                        "s.sign_x, s.sign_y, c.channel_confirmed "
                        "FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id", db)
        return s
    return _cached("scans", b)


def listings():
    def b():
        db = connect()
        li = pd.read_sql("SELECT id AS listing_id, scan_id, position, item_name, quantity, bundle_size, price, sold, "
                         "item_id, stats, name_checked, price_checked FROM listings", db)
        li["item_id"] = pd.to_numeric(li["item_id"], errors="coerce").astype("Int64")
        return li
    return _cached("listings", b)


def crawls():
    def b():
        db = connect()
        return pd.read_sql("SELECT id AS crawl_id, julianday(started_at) AS t0, julianday(finished_at) AS t1, "
                           "channel, room, shops_found, shops_logged, shops_failed, finished_all, channel_confirmed "
                           "FROM crawls", db)
    return _cached("crawls", b)


def crawl_shops():
    def b():
        db = connect()
        return pd.read_sql("SELECT crawl_id, x, y, outcome, scan_id FROM crawl_shops", db)
    return _cached("crawl_shops", b)


def sales():
    def b():
        db = connect()
        s = pd.read_sql("SELECT id AS sale_id, kind, quantity, quantity_assumed, unit_price, bundle_size, mesos, "
                        "item_name, item_id, category, is_cash, stats, channel, room, seller, lower(seller) AS who, "
                        "sign_x, sign_y, julianday(sold_after) AS sa, julianday(seen_at) AS se, session_id, "
                        "julianday(session_first_seen) AS sfs, scan_id, prev_scan_id, listing_id, prev_listing_id, "
                        "crawl_id FROM sales", db)
        s["item_id"] = pd.to_numeric(s["item_id"], errors="coerce").astype("Int64")
        s["pe"] = s["unit_price"] / s["bundle_size"]
        return s
    return _cached("sales", b)


def obs():
    """Every listing row of a usable scan, with its scan's time/location/session: the order book as observed."""
    def b():
        sc = scans()
        sc = sc[(sc.usable == 1) & (sc.channel_confirmed.fillna(1) != 0)]
        li = listings()
        o = li.merge(sc[["scan_id", "t", "t_start", "channel", "room", "seller", "who", "session_id", "crawl_id",
                         "machine", "sign_x", "sign_y"]], on="scan_id")
        o["pe"] = o["price"] / o["bundle_size"]
        g = game_items()[["item_id", "category", "is_cash"]]
        o = o.merge(g, on="item_id", how="left")
        return o
    return _cached("obs", b)

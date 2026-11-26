"""Every packet-read store reading and its rows, from the local central.db snapshot: stores.pkl, rows.pkl."""
import sqlite3, sys
import pandas as pd
S = sys.argv[1]
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
st = pd.read_sql_query(
    "SELECT id AS scan, CAST(strftime('%s', scanned_at) AS INTEGER) AS t, channel AS ch, room, seller_id AS acct, shop_id AS shop, machine "
    "FROM scans WHERE source = 'server' AND seller_id IS NOT NULL AND shop_id IS NOT NULL AND channel IS NOT NULL AND room IS NOT NULL "
    "AND COALESCE(excluded, 0) = 0 AND scanned_at >= '2026-11-18T22:00'", db)
print("store readings", len(st), flush=True)
lo, hi = int(st.scan.min()), int(st.scan.max())
rows = pd.read_sql_query(
    "SELECT scan_id AS scan, item_id AS item, price, bundle_size AS bundle, quantity AS qty, listed_quantity AS listed, sold "
    f"FROM listings WHERE scan_id BETWEEN {lo} AND {hi} AND item_id IS NOT NULL AND price > 0", db)
rows = rows[rows.scan.isin(set(st.scan))]
print("rows", len(rows), flush=True)
st.to_pickle(S + "/stores.pkl"); rows.to_pickle(S + "/rows.pkl")
print(st.head(3).to_string()); print(rows.head(5).to_string())
print(rows.sold.value_counts().to_dict(), "listed null", int(rows.listed.isna().sum()))

import sqlite3, pandas as pd, numpy as np
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
db = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
ev = pd.read_pickle("/Users/sallyliu/MapleMarket/research/deepdive/quotes/quote_events.pkl")
for sale, lin, item in [(53142, '10474:0', 1442004), (45322, '6766:1', 1092002)]:
    s = pd.read_sql(f"SELECT id, kind, quantity, unit_price, julianday(sold_after) sa, julianday(seen_at) se, listing_id, prev_listing_id, scan_id, prev_scan_id, stats FROM sales WHERE id={sale}", db)
    print(s.to_string())
    who = ev.loc[ev.lineage_id == lin, 'who'].iloc[0]
    e = ev[(ev.who == who) & (ev.item_id == item)][['listing_id','scan_id','t','channel','room','session_id','position','price_bundle','qty_items','outcome','next_listing_id','quote_id','lineage_id','liftable','stats']]
    print(e.sort_values('t').to_string())
    pl = int(s.prev_listing_id.iloc[0]) if pd.notna(s.prev_listing_id.iloc[0]) else None
    print("prev listing in ev:", pl in set(ev.listing_id))
    if pl:
        print(pd.read_sql(f"SELECT l.id, l.scan_id, l.position, l.item_name, l.price, l.quantity, l.sold, l.name_checked, l.price_checked, l.item_id_checked, s.excluded, s.complete, s.scanned_at FROM listings l JOIN scans s ON s.id=l.scan_id WHERE l.id={pl}", db).to_string())
    # all scans of this seller around
    sc = pd.read_sql(f"SELECT id, julianday(scanned_at) t, channel, room, session_id, excluded, complete FROM scans WHERE lower(seller)=(SELECT lower(seller) FROM sales WHERE id={sale}) ORDER BY t", db)
    print(sc[(sc.t > e.t.min() - 0.01) & (sc.t < s.se.iloc[0] + 0.01)].to_string())

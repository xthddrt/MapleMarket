"""More friction checks (read-only snapshot): simultaneous shops per seller, quote persistence between
visits, placeholder/fat-finger prices, NX:meso anchor, room capacity, resale (flipping) evidence.

    /Users/sallyliu/MapleMarket/.venv/bin/python research/deepdive/game_mechanics/mechanics_checks2.py
"""
import json
import os
import sqlite3

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DB = "file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro"
T_END = 2461324.2639930556
T0 = T_END - 0.5
USABLE = "s.excluded IS NULL AND s.complete IS NOT 0"
db = sqlite3.connect(DB, uri=True)


def q(sql, *a):
    return pd.read_sql_query(sql, db, params=a)


def pct(s, ps=(5, 25, 50, 75, 95, 99)):
    s = pd.Series(s).dropna()
    if not len(s):
        return {"n": 0}
    return {f"p{p}": round(float(np.percentile(s, p)), 3) for p in ps} | {"n": len(s)}


def head(t):
    print("\n" + "=" * 8, t, "=" * 8)


# A. Simultaneous shops: a seller's two sessions in different rooms whose observed spans overlap
head("A. sellers with overlapping sessions in different channel/rooms")
ss = q(f"""SELECT s.session_id, lower(s.seller) AS who, s.channel, s.room, MIN(julianday(s.scanned_at)) AS a,
                  MAX(julianday(s.scanned_at)) AS b, COUNT(*) AS visits, MAX(s.shop_title) AS title,
                  MIN(s.seller_checked) AS seller_ok
           FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id
           WHERE {USABLE} AND s.session_id IS NOT NULL AND c.channel_confirmed IS NOT 0
           GROUP BY s.session_id""")
pairs = ss.merge(ss, on="who", suffixes=("1", "2"))
pairs = pairs[(pairs.session_id1 < pairs.session_id2) &
              ((pairs.channel1 != pairs.channel2) | (pairs.room1 != pairs.room2)) &
              (pairs.a1 < pairs.b2) & (pairs.a2 < pairs.b1)]
print("overlapping session pairs:", len(pairs), " sellers:", pairs.who.nunique(),
      " both seller names read exactly:", int(((pairs.seller_ok1 == 1) & (pairs.seller_ok2 == 1)).sum()))
print("same channel / different channel:", int((pairs.channel1 == pairs.channel2).sum()),
      int((pairs.channel1 != pairs.channel2).sum()))
# max simultaneous sessions per seller (sweep)
mx = {}
for who, g in ss.groupby("who"):
    ev = sorted([(a, 1) for a in g.a] + [(b, -1) for b in g.b], key=lambda x: (x[0], -x[1]))
    cur = best = 0
    for _, d in ev:
        cur += d
        best = max(best, cur)
    mx[who] = best
print("max simultaneous observed sessions per seller:", pd.Series(mx).value_counts().sort_index().to_dict())
print(pairs.sort_values("visits1", ascending=False)[["who", "channel1", "room1", "title1", "channel2", "room2", "title2", "visits1", "visits2"]].head(6).to_string())

# B. Quote persistence: an unsold row at a visit; at the shop's next usable visit, is the same session still
#    showing it unsold (same position, price, bundle)? Test window only.
head("B. quote persistence between consecutive visits of the same seller (test window)")
sc = q(f"""SELECT s.id, lower(s.seller) AS who, s.session_id, julianday(s.scanned_at) AS t, s.channel, s.room
           FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id
           WHERE {USABLE} AND s.seller IS NOT NULL AND c.channel_confirmed IS NOT 0 ORDER BY who, t""")
sc["next_id"] = sc.groupby("who").id.shift(-1)
sc["next_session"] = sc.groupby("who").session_id.shift(-1)
sc["next_t"] = sc.groupby("who").t.shift(-1)
sc = sc[(sc.t >= T0)]
print("test-window usable scans:", len(sc), " with a later visit of the seller:", int(sc.next_id.notna().sum()))
nx = sc.dropna(subset=["next_id"])
print("next visit same session (shop not relisted):", round((nx.session_id == nx.next_session).mean(), 3),
      " gap hours:", pct((nx.next_t - nx.t) * 24))
li = q(f"""SELECT l.scan_id, l.position, l.item_name, l.quantity, l.bundle_size, l.price, l.sold
           FROM listings l JOIN scans s ON s.id = l.scan_id WHERE {USABLE} AND julianday(s.scanned_at) >= ?""", T0 - 1)
cur = li[li.sold == 0].merge(nx[["id", "next_id", "session_id", "next_session"]], left_on="scan_id", right_on="id")
nxt = li.rename(columns={"scan_id": "next_id", "quantity": "q2", "sold": "sold2", "price": "p2", "bundle_size": "b2",
                         "item_name": "n2"})
m = cur.merge(nxt[["next_id", "position", "q2", "sold2", "p2", "b2", "n2"]], on=["next_id", "position"], how="left")
same = m.session_id == m.next_session
state = np.select([~same, m.sold2 == 1, m.q2 < m.quantity, m.q2 == m.quantity],
                  ["relisted/closed", "sold out", "partly sold", "unchanged"], "other")
print(pd.Series(state).value_counts(normalize=True).round(3).to_string())

# C. Placeholder and fat-finger prices
head("C. placeholder / fat-finger prices (unsold rows, usable scans)")
u = q(f"""SELECT l.id, l.item_name, l.price, l.bundle_size, l.price_checked, l.sold FROM listings l
          JOIN scans s ON s.id = l.scan_id WHERE {USABLE}""")
uu = u[u.sold == 0]
for v in (499999999999, 99999999999, 9999999999, 2147483647, 999999999, 123456789, 99999999):
    print(f"price == {v:,}: rows {int((uu.price == v).sum())}")
print("price >= 100,000,000:", int((uu.price >= 1e8).sum()), " >= 10M:", int((uu.price >= 1e7).sum()))
sold_big = q("SELECT COUNT(*) n, MAX(unit_price) mx FROM sales WHERE unit_price >= 10000000")
print("sales with price per bundle >= 10M:", sold_big.to_dict("records"))
print("max sale price per bundle by kind:", q("SELECT kind, MAX(unit_price) mx, COUNT(*) n FROM sales GROUP BY kind").to_dict("records"))
one = q("""SELECT kind, COUNT(*) n, SUM(price_verified = 1) verified FROM sales WHERE unit_price = 1 GROUP BY kind""")
print("sales at price 1:", one.to_dict("records"))
print("unsold rows at price 1, price_checked share:", round(uu[uu.price == 1].price_checked.mean(), 3))

# D. NX anchor: Selective 5-slot Coupon (Cash Shop 5,000 NX) sale prices over time
head("D. NX:meso anchor via Cash Shop items with a known NX price")
nxs = q("""SELECT item_name, nx_price, COUNT(*) n, SUM(quantity) items, SUM(mesos) mesos FROM sales
           WHERE is_cash = 1 AND nx_price > 0 AND kind IN ('sold','partial') GROUP BY item_name, nx_price
           ORDER BY n DESC LIMIT 12""")
nxs["mesos_each"] = nxs.mesos / nxs["items"]
nxs["mesos_per_nx"] = nxs.mesos_each / nxs.nx_price
print(nxs.to_string())
c5 = q("""SELECT julianday(seen_at) AS t, unit_price * 1.0 / bundle_size AS each, kind FROM sales
          WHERE item_name = 'Selective 5-slot Coupon' AND kind IN ('sold','partial')""")
c5["day"] = pd.cut(c5.t, [T_END - 3, T_END - 1, T_END - 0.5, T_END - 0.25, T_END + 1],
                   labels=["<T-24h", "T-24..12h", "T-12..6h", "last 6h"])
print("Selective 5-slot Coupon price each by period:\n",
      c5.groupby("day", observed=False).each.describe()[["count", "25%", "50%", "75%"]].to_string())

# E. Room capacity: max shops found per room
head("E. shops found per room (complete crawls)")
cr = q("""SELECT channel, room, shops_found FROM crawls WHERE finished_all = 1 AND channel_confirmed IS NOT 0""")
print(cr.groupby("room").shops_found.agg(["median", "max", "count"]).T.to_string())
print("overall max shops in one room:", int(cr.shops_found.max()))
print("by channel, median:", cr.groupby("channel").shops_found.median().to_dict())

# F. Flipping evidence: an equipment copy (exact stats JSON) sold by A, later listed by another seller B
head("F. resale of a sold equipment copy by another seller (exact stats match)")
es = q("""SELECT id, item_name, stats, lower(seller) AS who, julianday(seen_at) AS t, unit_price FROM sales
          WHERE category = 'Equip' AND stats IS NOT NULL AND stats_checked = 1 AND kind IN ('sold','partial')""")
el = q(f"""SELECT l.item_name, l.stats, lower(s.seller) AS who, MIN(julianday(s.scanned_at)) AS t, MIN(l.price) AS price
           FROM listings l JOIN scans s ON s.id = l.scan_id
           WHERE {USABLE} AND l.stats IS NOT NULL AND l.stats_checked = 1 GROUP BY l.item_name, l.stats, who""")
ncopies = el.groupby(["item_name", "stats"]).who.nunique().rename("sellers_with_combo")
mm = es.merge(el, on=["item_name", "stats"], suffixes=("", "_l"))
mm = mm[(mm.who_l != mm.who) & (mm.t_l > mm.t)]
mm = mm.merge(ncopies, left_on=["item_name", "stats"], right_index=True)
rare = mm[mm.sellers_with_combo <= 2]
print("sales later relisted by another seller (any combo):", mm.id.nunique(), " of", len(es),
      "; where only these 2 sellers ever listed that exact stat line:", rare.id.nunique())
rare = rare.assign(markup=rare.price / rare.unit_price, hours=(rare.t_l - rare.t) * 24)
print("markup new list / bought price:", pct(rare.markup), " hours to relist:", pct(rare.hours))
print(rare.sort_values("unit_price", ascending=False)[["id", "item_name", "who", "unit_price", "who_l", "price", "hours"]].head(10).to_string())
rare.to_csv(os.path.join(HERE, "equip_flips.csv"), index=False)

# G. Shop 'full' (3 visitors) by room, as a buyer-access friction
head("G. shops that could not be entered because full, by room")
f = q("""SELECT c.room, SUM(cs.outcome = 'full') AS full, COUNT(*) AS n FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id
         GROUP BY c.room""")
f["share"] = (f.full / f.n).round(3)
print(f.to_string())

# H. full stacks: quantity == game max_stack
head("H. stack sizes")
st = q(f"""SELECT l.quantity, l.bundle_size, g.max_stack, g.category FROM listings l JOIN scans s ON s.id = l.scan_id
           JOIN game_items g ON g.item_id = +l.item_id WHERE {USABLE} AND l.sold = 0 AND g.max_stack IS NOT NULL""")
print("rows at a full stack:", round((st.quantity == st.max_stack).mean(), 3), " max_stack values:",
      st.max_stack.value_counts().head(6).to_dict())
gm = q("SELECT category, max_stack, COUNT(*) n FROM game_items WHERE max_stack IS NOT NULL GROUP BY 1, 2 ORDER BY n DESC LIMIT 12")
print(gm.to_string())

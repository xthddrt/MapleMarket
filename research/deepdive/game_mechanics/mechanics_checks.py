"""Game-mechanics / friction checks on the frozen research snapshot (read-only).

    /Users/sallyliu/MapleMarket/.venv/bin/python research/deepdive/game_mechanics/mechanics_checks.py

Prints numbered sections; writes a few CSVs next to this file.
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
    return {f"p{p}": round(float(np.percentile(s, p)), 3) for p in ps} | {"n": len(s)}


def head(t):
    print("\n" + "=" * 8, t, "=" * 8)


# 1. Shop size: rows per scan (permit / merchant slot limits: 12, 16, 18, 24?)
head("1. rows per usable scan (max position + 1)")
rows = q(f"""SELECT s.id, s.seller, COUNT(l.id) AS n_rows, MAX(l.position)+1 AS max_pos
             FROM scans s JOIN listings l ON l.scan_id = s.id WHERE {USABLE} GROUP BY s.id""")
vc = rows.max_pos.value_counts().sort_index()
print(vc.to_string())
print("rows per scan:", pct(rows.n_rows))
print("scans with > 24 rows:", int((rows.max_pos > 24).sum()))

# 2. Bundle sizes; quantity multiple of bundle; quantity vs game max_stack
head("2. bundle sizes and quantities (unsold listing rows in usable scans)")
li = q(f"""SELECT l.id, l.item_name, l.item_id, l.quantity, l.bundle_size, l.price, l.sold, l.price_checked,
                  l.name_checked, g.category, g.max_stack, g.untradeable, g.is_cash, g.npc_price
           FROM listings l JOIN scans s ON s.id = l.scan_id
           LEFT JOIN game_items g ON g.item_id = +l.item_id WHERE {USABLE}""")
uns = li[li.sold == 0]
print("listing rows:", len(li), "unsold:", len(uns))
print("bundle_size value counts (top 15):\n", uns.bundle_size.value_counts().head(15).to_string())
print("share bundle_size == 1:", round((uns.bundle_size == 1).mean(), 4))
by_cat = uns.groupby(uns.category.fillna("?")).agg(rows=("id", "size"),
                                                   bundle1=("bundle_size", lambda x: round((x == 1).mean(), 3)),
                                                   qty_med=("quantity", "median"),
                                                   qty_p95=("quantity", lambda x: np.percentile(x.dropna(), 95) if x.notna().any() else np.nan))
print(by_cat.to_string())
ok = uns.dropna(subset=["quantity", "bundle_size"])
ok = ok[ok.bundle_size > 0]
notmult = ok[(ok.quantity % ok.bundle_size) != 0]
print("unsold rows whose quantity is not a multiple of bundle_size:", len(notmult), "of", len(ok))
print(notmult[["id", "item_name", "quantity", "bundle_size", "price"]].head(8).to_string())
ms = ok.dropna(subset=["max_stack"])
over = ms[ms.quantity > ms.max_stack]
print("rows with quantity > game max_stack:", len(over), "of", len(ms), "(rows with a max_stack)")
print(over[["id", "item_name", "quantity", "bundle_size", "max_stack", "category"]].head(10).to_string())
eq = ok[ok.category == "Equip"]
print("Equip rows: quantity values", eq.quantity.value_counts().head(5).to_dict(),
      "bundle values", eq.bundle_size.value_counts().head(5).to_dict())
print("untradeable items listed (game says tradeBlock):", int((uns.untradeable == 1).sum()))
print(uns[uns.untradeable == 1].item_name.value_counts().head(10).to_string())

# 3. Price range / meso cap / fat fingers
head("3. prices per bundle and per item")
uns = uns.assign(each=uns.price / uns.bundle_size)
print("price per bundle:", pct(uns.price, (0.1, 1, 5, 50, 95, 99, 99.9, 100)))
print("max price per bundle:", int(uns.price.max()), " rows > 2,147,483,647:", int((uns.price > 2147483647).sum()))
print("rows priced exactly 1 per bundle:", int((uns.price == 1).sum()), " <= 10:", int((uns.price <= 10).sum()))
big = uns.sort_values("price", ascending=False).head(8)
print(big[["id", "item_name", "quantity", "bundle_size", "price", "price_checked"]].to_string())
# round-number pricing: share of prices that are multiples of 1000 / 10000 for each >= 10k
p = uns.price[uns.price >= 10000]
print("prices >= 10k that are multiples of 1,000:", round((p % 1000 == 0).mean(), 3), " of 10,000:",
      round((p % 10000 == 0).mean(), 3), " of 100,000 (>=1M):", round((uns.price[uns.price >= 1e6] % 100000 == 0).mean(), 3))
# NPC sell price floor: offers below the NPC buy-back price (free arbitrage, or misreads)
w = uns.dropna(subset=["npc_price"])
w = w[w.npc_price > 0]
below = w[w.each < w.npc_price]
print("unsold rows with price each < NPC sell price:", len(below), "of", len(w))
print(below[["id", "item_name", "each", "npc_price", "price_checked"]].head(10).to_string())

# 4. Sales: partial quantities in whole bundles?
head("4. sales: quantity vs bundle")
sa = q("""SELECT id, kind, quantity, quantity_assumed, unit_price, bundle_size, mesos, item_name, category, is_cash,
                 seller, channel, room, sold_after, seen_at, session_first_seen,
                 julianday(sold_after) AS ja, julianday(seen_at) AS jb, julianday(session_first_seen) AS jf,
                 price_verified, name_verified FROM sales""")
print(sa.kind.value_counts().to_string())
pr = sa[sa.kind == "partial"]
print("partial sales with quantity not a multiple of bundle_size:",
      int(((pr.quantity % pr.bundle_size) != 0).sum()), "of", len(pr))
print("partial: bundles bought per sale:", pct(pr.quantity / pr.bundle_size))
sd = sa[sa.kind == "sold"]
print("'sold' (row went grey) bundles per sale:", pct(sd.quantity / sd.bundle_size))
print("sold_on_first_sight with quantity_assumed:", int(sa[(sa.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')))].quantity_assumed.sum()),
      "of", int((sa.kind.isin(("sold_on_first_sight", "partial_on_first_sight"))).sum()))
print("sales by category:\n", sa.groupby(sa.category.fillna("?")).agg(n=("id", "size"), mesos=("mesos", "sum")).sort_values("n", ascending=False).to_string())
print("sales in test window by kind:\n", sa[sa.jb >= T0].kind.value_counts().to_string())

# 5. Sale timing uncertainty: window between sold_after and seen_at
head("5. sale time windows (seen_at - sold_after), hours")
win = (sa.jb - sa.ja) * 24
print("all with sold_after:", pct(win))
for k in ("sold", "partial", "sold_on_first_sight"):
    print(k, "null sold_after:", int(sa[(sa.kind == k)].ja.isna().sum()), pct(win[sa.kind == k]))

# 6. Room revisit intervals (crawls of the same channel+room, confirmed, finished)
head("6. room revisit gaps, hours (crawls with channel_confirmed != 0)")
cr = q("""SELECT id, channel, room, julianday(started_at) AS js, julianday(finished_at) AS jf, finished_all,
                 channel_confirmed, shops_found, shops_logged, shops_failed FROM crawls
          WHERE channel_confirmed IS NOT 0 ORDER BY channel, room, js""")
cr["gap_h"] = cr.groupby(["channel", "room"]).js.diff() * 24
print("all:", pct(cr.gap_h))
print("test window:", pct(cr[cr.js >= T0].gap_h))
print("crawl duration (min):", pct((cr.jf - cr.js) * 1440))
print("crawls with channel_confirmed = 0:", int(q("SELECT COUNT(*) n FROM crawls WHERE channel_confirmed = 0").n[0]))
print("shops per room per crawl (finished_all):", pct(cr[cr.finished_all == 1].shops_found))
per_room = cr[cr.finished_all == 1].groupby("room").shops_found.median()
print("median shops found by room:", per_room.to_dict())
print("shops_failed share (full/not opened):", round(cr.shops_failed.sum() / cr.shops_found.sum(), 4))
cs = q("SELECT outcome, COUNT(*) n FROM crawl_shops GROUP BY outcome ORDER BY n DESC")
print(cs.to_string())

# 7. Travel time between consecutive crawls of one machine (room-to-room, channel change)
head("7. travel: gap between one crawl's finish and the machine's next crawl start (minutes)")
cm = q("""SELECT c.id, c.channel, c.room, julianday(c.started_at) AS js, julianday(c.finished_at) AS jf,
                 (SELECT s.machine FROM scans s WHERE s.crawl_id = c.id LIMIT 1) AS machine
          FROM crawls c WHERE c.finished_at IS NOT NULL ORDER BY js""")
cm = cm.dropna(subset=["machine"]).sort_values(["machine", "js"])
cm["next_js"] = cm.groupby("machine").js.shift(-1)
cm["next_ch"] = cm.groupby("machine").channel.shift(-1)
cm["next_room"] = cm.groupby("machine").room.shift(-1)
cm["travel_min"] = (cm.next_js - cm.jf) * 1440
same_ch = cm[(cm.next_ch == cm.channel) & (cm.next_room != cm.room)]
diff_ch = cm[(cm.next_ch != cm.channel)]
print("same channel, next room:", pct(same_ch.travel_min))
print("channel change:", pct(diff_ch.travel_min))
print("crawl duration by machine (min):", cm.assign(d=(cm.jf - cm.js) * 1440).groupby("machine").d.median().to_dict())

# 8. Session (listing) lifetimes: first seen -> last seen of a session; > 24 h?
head("8. shop session lifetimes (first to last usable scan of a session), hours")
ss = q(f"""SELECT s.session_id, s.seller, MIN(julianday(s.scanned_at)) AS a, MAX(julianday(s.scanned_at)) AS b,
                  COUNT(*) AS visits FROM scans s WHERE {USABLE} AND s.session_id IS NOT NULL GROUP BY s.session_id""")
ss["life_h"] = (ss.b - ss.a) * 24
multi = ss[ss.visits >= 2]
print("sessions:", len(ss), "with >=2 visits:", len(multi))
print("observed lifetime (>=2 visits):", pct(multi.life_h, (25, 50, 75, 90, 95, 99, 100)))
print("sessions observed > 24 h:", int((multi.life_h > 24).sum()), " > 25 h:", int((multi.life_h > 25).sum()))
print(multi.sort_values("life_h", ascending=False).head(8).to_string())

# 9. Sellers with two shops at once (hired merchant + personal store), and one seller's distinct rooms
head("9. sellers seen in 2+ different channel/rooms within 1 hour")
sc = q(f"""SELECT s.id, lower(s.seller) AS who, s.channel, s.room, julianday(s.scanned_at) AS t, s.shop_title
           FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id
           WHERE {USABLE} AND s.seller IS NOT NULL AND c.channel_confirmed IS NOT 0 ORDER BY who, t""")
sc["loc"] = sc.channel.astype(str) + "-" + sc.room.astype(str)
sc["prev_loc"] = sc.groupby("who").loc.shift()
sc["prev_t"] = sc.groupby("who").t.shift()
sc["dt_min"] = (sc.t - sc.prev_t) * 1440
jump = sc[(sc.loc != sc.prev_loc) & sc.prev_loc.notna()]
print("consecutive visits of one seller in a different room:", len(jump), "; within 60 min:", int((jump.dt_min <= 60).sum()),
      "; sellers:", jump[jump.dt_min <= 60].who.nunique())
print("sellers total:", sc.who.nunique())
locs = sc.groupby("who").loc.nunique()
print("distinct rooms per seller:", locs.value_counts().sort_index().head(10).to_dict())

# 10. Test-window item counts and liquidity
head("10. test window liquidity")
tw = sa[sa.jb >= T0]
g = tw.groupby("item_name").agg(sales=("id", "size"), items=("quantity", "sum"), mesos=("mesos", "sum"))
print("items with >= 1 / 5 / 20 sales in the test window:", int((g.sales >= 1).sum()), int((g.sales >= 5).sum()),
      int((g.sales >= 20).sum()))
print("top by mesos:\n", g.sort_values("mesos", ascending=False).head(10).to_string())
print("mesos traded in test window (all kinds):", int(tw.mesos.sum()), " excluding sold_on_first_sight:",
      int(tw[~tw.kind.isin(("sold_on_first_sight", "partial_on_first_sight"))].mesos.sum()))
# trade-fee tier exposure: share of sale mesos per transaction size bucket (per-sale mesos, a proxy for one purchase)
bins = [0, 1e5, 1e6, 5e6, 1e7, 2.5e7, 1e8, 1e15]
lab = ["<100k", "100k-1M", "1M-5M", "5M-10M", "10M-25M", "25M-100M", ">=100M"]
tw2 = sa[~sa.kind.isin(("sold_on_first_sight", "partial_on_first_sight"))].copy()
tw2["bucket"] = pd.cut(tw2.mesos, bins, labels=lab, right=False)
print("sales (sold+partial) by per-sale mesos bucket:\n",
      tw2.groupby("bucket", observed=False).agg(n=("id", "size"), mesos=("mesos", "sum")).to_string())
tw2["unit_bucket"] = pd.cut(tw2.unit_price, bins, labels=lab, right=False)
print("by price per bundle:\n", tw2.groupby("unit_bucket", observed=False).agg(n=("id", "size")).to_string())

# 11. Repricing: how often a seller's session changes, and whether the same item+seller changes price
head("11. relists: same seller+item, consecutive sessions, price change")
rl = q(f"""SELECT lower(s.seller) AS who, s.session_id, MIN(julianday(s.scanned_at)) AS t, l.item_name,
                  MIN(l.price * 1.0 / l.bundle_size) AS each
           FROM scans s JOIN listings l ON l.scan_id = s.id
           WHERE {USABLE} AND s.session_id IS NOT NULL AND l.sold = 0 AND l.bundle_size > 0
           GROUP BY who, s.session_id, l.item_name ORDER BY who, l.item_name, t""")
rl["prev_each"] = rl.groupby(["who", "item_name"]).each.shift()
rl["prev_t"] = rl.groupby(["who", "item_name"]).t.shift()
r2 = rl.dropna(subset=["prev_each"])
r2 = r2[r2.session_id != r2.groupby(["who", "item_name"]).session_id.shift().loc[r2.index]]
chg = r2.each / r2.prev_each
print("relisted item pairs:", len(r2), " price unchanged:", round((chg == 1).mean(), 3), " cut:",
      round((chg < 1).mean(), 3), " raised:", round((chg > 1).mean(), 3))
print("ratio new/old among changed:", pct(chg[chg != 1]))
print("hours between sessions:", pct((r2.t - r2.prev_t) * 24))

rows.to_csv(os.path.join(HERE, "rows_per_scan.csv"), index=False)
cr.to_csv(os.path.join(HERE, "room_revisits.csv"), index=False)

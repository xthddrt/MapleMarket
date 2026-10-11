"""Which Cash Shop item turns NX into the most mesos, and sells? For every item with a Cash Shop price in the game
data (game_items.nx_price; crates priced from nx_boxes, cheapest per-draw price), fair_v3 at the snapshot end,
sales and listings of the last 24 h. Mesos per NX = what one NX turns into: 0.97 x price / NX (after the 3% fee).
Crates also get the expected fair value of their contents (nx_box_items rates x fair_v3). Read-only."""
import json, os, sqlite3, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "research", "fairprice"))
from fair_v3 import FairModel
db = sqlite3.connect(f"file:{os.path.join(REPO, 'central', 'research.db')}?mode=ro", uri=True)
T = db.execute("SELECT MAX(julianday(scanned_at)) FROM scans").fetchone()[0]
g = pd.read_sql("SELECT item_id, name, category, is_cash, nx_price, nx_period_days, untradeable, info FROM game_items", db)
box = pd.read_sql("SELECT box_name, box_item_id, cost_per_draw, currency FROM nx_boxes WHERE currency = 'NX' AND box_item_id IS NOT NULL", db)
g["nx_cost"] = pd.to_numeric(g.nx_price, errors="coerce")
for b in box.itertuples():
    g.loc[g.item_id == b.box_item_id, "nx_cost"] = b.cost_per_draw
items = g[g.nx_cost > 0].copy()
s = pd.read_sql(f"""SELECT item_id, kind, quantity, 1.0*unit_price/bundle_size AS pe FROM sales
                   WHERE julianday(seen_at) >= {T} - 1.0""", db)
l = pd.read_sql(f"""SELECT l.item_id, COUNT(*) AS rows, SUM(l.quantity) AS qty FROM listings l JOIN scans c ON c.id = l.scan_id
                   WHERE l.sold = 0 AND julianday(c.scanned_at) >= {T} - 0.25 GROUP BY l.item_id""", db)
m = FairModel.from_db()
def fair_now(iid):
    try:
        f, sg = m.predict(str(int(iid)), np.array([T]))
        return (10 ** float(f[0]), float(sg[0])) if np.isfinite(f[0]) else (np.nan, np.nan)
    except Exception:
        return (np.nan, np.nan)
rows = []
for it in items.itertuples():
    ss = s[s.item_id == it.item_id]
    fair, sg = fair_now(it.item_id)
    lq = l[l.item_id == it.item_id]
    rows.append(dict(item_id=it.item_id, name=it.name, nx=it.nx_cost, days=it.nx_period_days,
                     fair=fair, sigma=sg, sales_24h=len(ss), units_24h=ss.quantity.sum(),
                     median_sale_24h=ss.pe.median() if len(ss) else np.nan,
                     mesos_24h=(ss.pe * ss.quantity).sum(), listings_now=int(lq.rows.sum()) if len(lq) else 0))
r = pd.DataFrame(rows)
r["mesos_per_nx_fair"] = 0.97 * r.fair / r.nx
r["mesos_per_nx_median"] = 0.97 * r.median_sale_24h / r.nx
# crates: expected fair value of the contents per NX
bi = pd.read_sql("SELECT box_name, item_id, item_name, rate FROM nx_box_items", db)
for b in box.itertuples():
    x = bi[bi.box_name == b.box_name].copy()
    x["fair"] = [fair_now(i)[0] if pd.notna(i) else np.nan for i in x.item_id]
    priced = x.fair.notna()
    ev = (x.rate[priced] / 100 * x.fair[priced]).sum()
    cover = x.rate[priced].sum()
    print(f"{b.box_name}: {b.cost_per_draw:,.0f} NX per draw; contents priced {cover:.0f}% of the draw odds; "
          f"expected fair value of a draw {ev:,.0f} mesos (+ unpriced {100 - cover:.0f}%) -> {0.97 * ev / b.cost_per_draw:.2f} mesos/NX if sold at fair")
r.to_csv(os.path.join(HERE, "nx_ratio.csv"), index=False)
pd.set_option("display.width", 220)
show = r[r.sales_24h > 0].sort_values("mesos_per_nx_fair", ascending=False)
print(show[["name", "nx", "days", "fair", "median_sale_24h", "mesos_per_nx_fair", "mesos_per_nx_median", "sales_24h", "units_24h", "listings_now"]].round(2).to_string(index=False))
print("no sales in 24 h:", ", ".join(r[r.sales_24h == 0].name.tolist()))

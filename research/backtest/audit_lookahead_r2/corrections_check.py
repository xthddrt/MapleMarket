"""Look-ahead audit r2: hindsight corrections (central corrections table) on readings the default run uses."""
import re, sys
import numpy as np, pandas as pd
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine
db = engine.connect()
c = pd.read_sql("select * from corrections", db)
o = pd.read_sql("select machine, tbl, local_id, central_id from origin", db)
c = c.merge(o, on=["machine", "tbl", "local_id"], how="left")
print("corrections without central id:", c.central_id.isna().sum())
lt = pd.read_sql("select l.id, julianday(s.scanned_at) t from listings l join scans s on s.id=l.scan_id", db).set_index("id").t
st = pd.read_sql("select id, julianday(scanned_at) t from scans", db).set_index("id").t
c["t_read"] = np.where(c.tbl == "listings", c.central_id.map(lt), c.central_id.map(st))
# referenced other listing (local id on the same machine)
def other(note):
    m = re.search(r"listing (\d+)\)", note or "")
    return int(m.group(1)) if m else None
c["other_local"] = c.note.map(other)
om = o[o.tbl == "listings"].set_index(["machine", "local_id"]).central_id
c["other_central"] = [om.get((m, x)) if x is not None else None for m, x in zip(c.machine, c.other_local)]
c["t_other"] = c.other_central.map(lambda x: lt.get(x) if x is not None and not pd.isna(x) else np.nan)
c["kind"] = np.select([c.note.str.startswith("game item"), c.note.str.contains("another visit"),
                       c.note.str.startswith("owner"), c.note.str.startswith("visible start"),
                       c.note.str.startswith("saved tooltip")], ["rule_same_name", "other_visit", "owner", "visible_start", "tooltip"], "other")
c["other_later"] = c.t_other > c.t_read
print(c.groupby(["kind", "col"]).agg(n=("col", "size"), other_later=("other_later", "sum")).to_string())
T_START = engine.T_START
data = engine.load_data()
res = engine.run(data, {})
buys = res["buys"]
ev = data["ev"]
lid_in_book = set(ev.loc[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder, "listing_id"])
L = c[c.tbl == "listings"].copy()
L["in_book"] = L.central_id.isin(lid_in_book)
L["lifted"] = L.central_id.isin(set(buys.listing_id)) if "listing_id" in buys else False
L["in_window"] = L.t_read >= T_START
print("\nlisting corrections on readings in the engine book:")
print(L[L.in_book].groupby(["kind", "col", "was", "value"]).agg(n=("col", "size"), win=("in_window", "sum"),
      lifted=("lifted", "sum"), other_later=("other_later", "sum")).to_string())
# lifts whose liftability or key rests on a correction using a LATER visit / made after the read
bl = buys.set_index("listing_id") if "listing_id" in buys else None
x = L[L.lifted]
print("\nlifted readings with any correction:", x.central_id.nunique())
print(x[["central_id", "col", "was", "value", "kind", "other_later"]].to_string())
m = buys.merge(ev[["scan_id", "quote_id", "listing_id"]], on=["scan_id", "quote_id"], how="left")
print("\nbuys mapped to listing ids:", m.listing_id.notna().sum(), "of", len(m))
L["lifted"] = L.central_id.isin(set(m.listing_id))
x = L[L.lifted]
print("lifted readings with any correction:", x.central_id.nunique())
print(x.groupby(["kind", "col"]).agg(n=("col", "size"), other_later=("other_later", "sum")).to_string())
xx = m[m.listing_id.isin(set(x[x.kind != "rule_same_name"].central_id))]
print(xx[["key", "name", "t", "price_each", "units", "lot_pnl"]].to_string() if "name" in xx else xx[["key", "t", "price_each", "units"]].to_string())
r2 = res["buys"].merge(ev[["scan_id", "quote_id", "listing_id"]], on=["scan_id", "quote_id"])
rs = set(x[x.kind == "rule_same_name"].central_id)
print("lifts resting on the same-name rule correction:", r2.listing_id.isin(rs).sum())

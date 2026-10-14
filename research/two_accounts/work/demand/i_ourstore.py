"""Our own store's sessions: stock at opening vs stock after (closed / given in a swap): units sold per hour."""
import json
from datetime import datetime
import numpy as np, pandas as pd
from common import ro, OUTD
db = ro()
inv = {r[0]: dict(machine=r[1], at=r[2], why=r[3], items=json.loads(r[4])) for r in db.execute("select id,machine,taken_at,reason,items from inventory")}
sw = {}
for r in db.execute("select id,created_at,giver,info from swaps"):
    info = json.loads(r[3]) if r[3] else {}
    man = (info.get("giver") or {}).get("manifest")
    sw[r[0]] = dict(at=r[1], giver=r[2], items=man)
api = json.load(open(OUTD + "/api_money.json"))
ls = api["last_swap"]
sw[ls["id"]] = dict(at=ls["created_at"], giver=ls["giver"], items=ls["info"]["giver"]["manifest"])
def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() / 3600
pairs = [("inv", 1, "inv", 2), ("inv", 3, "inv", 4), ("inv", 6, "inv", 7), ("inv", 8, "inv", 9), ("inv", 10, "inv", 11),
         ("inv", 13, "sw", 10), ("inv", 16, "sw", 11), ("inv", 27, "sw", 16)]
rows = []
for a, i, b, j in pairs:
    A = inv[i]; B = inv[j] if b == "inv" else sw[j]
    if not B.get("items"):
        print("no manifest", b, j); continue
    h = ts(B["at"]) - ts(A["at"])
    ua, ub = {}, {}
    for x in A["items"]:
        ua[x["item_id"]] = ua.get(x["item_id"], 0) + x["units"]
    for x in B["items"]:
        ub[x["item_id"]] = ub.get(x["item_id"], 0) + x["units"]
    nitems = len(ua)
    for k, u in ua.items():
        if k is None: continue
        kind = "scroll" if 2040000 <= k <= 2049999 else ("NX" if k < 2000000 or k >= 5000000 else "other")
        rows.append(dict(session=f"{a}{i}->{b}{j}", hours=h, items_in_stock=nitems, item_id=k, kind=kind, units0=u,
                         sold=max(0, u - ub.get(k, 0)), more_after=ub.get(k, 0) > u))
R = pd.DataFrame(rows)
g = R.groupby(["session", "kind"]).agg(hours=("hours", "first"), items=("item_id", "size"), units0=("units0", "sum"),
                                       sold=("sold", "sum"), items_sold_any=("sold", lambda x: (x > 0).sum()))
print(g.round(2).to_string())
tot = R.groupby("kind").apply(lambda d: pd.Series(dict(item_hours=(d.hours).sum(), items=len(d), sold=d.sold.sum(),
                                                      items_with_sale=(d.sold > 0).sum())))
tot["units_per_item_hour"] = tot.sold / tot.item_hours
print(tot.round(3))
# names of what sold
names = {r[0]: r[1] for r in db.execute("select item_id, name from game_items")}
R["name"] = R.item_id.map(names)
print(R[R.sold > 0][["session", "name", "units0", "sold", "hours"]].round(2).to_string())
R.to_csv(OUTD + "/i_ourstore.csv", index=False)

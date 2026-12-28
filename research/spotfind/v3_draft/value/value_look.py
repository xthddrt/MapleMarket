import sys, json
import numpy as np, pandas as pd
S = sys.argv[1]
st = pd.read_pickle(S + "/fit.pkl")
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
st["lay"] = np.where(st.room.isin(A), "A", "B")
NAME = {975: "top", 1185: "middle", 1425: "rock", 1515: "bottom", -445: "top step", -416: "third", -206: "second", -146: "tree step", -86: "step", -26: "ledge", 34: "ground"}
st["floor"] = st.y.map(NAME)
st = st[st.floor.notna()].copy()
st["door"] = np.where(st.lay == "A", 793, 50)
st["dx"] = (st.x - st.door).abs()
half = st.t < st.t.quantile(0.6)
def lift(key, d=st):
    g = d.groupby(key).agg(O=("O", "sum"), E=("E", "sum"), stores=("O", "size"))
    g["lift"] = g.O / g.E
    return g
def both(key):
    a, b, c = lift(key), lift(key, st[half]), lift(key, st[~half])
    a["first"], a["later"] = b.lift, c.lift
    return a
pd.set_option("display.width", 250)
print("lift = rows sold / rows expected from the item, its price and the store's age. 1.00 = average.")
c = both("ch"); print("by channel (corr of first 60 pct of the days vs the rest: %.2f)" % np.corrcoef(c["first"], c.later)[0, 1])
print("  " + "  ".join(f"{k}:{v:.2f}" for k, v in c.lift.items()))
r = both("room"); print("by room (corr %.2f)" % np.corrcoef(r["first"], r.later)[0, 1])
print("  " + "  ".join(f"{k}:{v:.2f}" for k, v in r.lift.items()))
f = both(["lay", "floor"]); print("by floor"); print(f.round(2).to_string())
st["band"] = (st.dx // 150 * 150).astype(int)
f = both(["lay", "floor", "band"]); f = f[f.stores >= 800]; print("by floor and distance from the door (px sideways), 800+ stores (corr %.2f)" % np.corrcoef(f["first"], f.later)[0, 1])
print(f.round(2).to_string())
# "visitors": really the shop's state (1 being set up, 2 open), not a visitor count (packet_shop.parse_shop)
rows = []
for line in open(S + "/looks2.jsonl"):
    l = json.loads(line)
    for s in l["shops"]:
        if s[5] <= 3: rows.append((l["ch"], l["room"], s[1], s[2], s[7]))
v = pd.DataFrame(rows, columns=["ch", "room", "x", "y", "users"])
v["lay"] = np.where(v.room.isin(A), "A", "B"); v["floor"] = v.y.map(NAME); v = v[v.floor.notna()]
v["band"] = ((v.x - np.where(v.lay == "A", 793, 50)).abs() // 150 * 150).astype(int)
m = v.users.mean()
print(f"visitors inside a store at a look: mean {m:.3f}; share with any {100 * (v.users > 0).mean():.1f}%")
vc, vr = v.groupby("ch").users.mean() / m, v.groupby("room").users.mean() / m
print("visitors by channel, relative: " + "  ".join(f"{k}:{x:.2f}" for k, x in vc.items()))
print("visitors by room, relative: " + "  ".join(f"{k}:{x:.2f}" for k, x in vr.items()))
print("corr of sales lift and visitors: channels %.2f, rooms %.2f" % (np.corrcoef(c.lift, vc.reindex(c.index))[0, 1], np.corrcoef(r.lift, vr.reindex(r.index))[0, 1]))
vf = (v.groupby(["lay", "floor", "band"]).users.mean() / m).rename("visitors")
j = f.join(vf); print("corr of sales lift and visitors over the floor-distance cells: %.2f" % np.corrcoef(j.lift, j.visitors)[0, 1])
print(j[["stores", "lift", "visitors"]].round(2).to_string())
v.to_pickle(S + "/visitors.pkl"); st.to_pickle(S + "/fit2.pkl")

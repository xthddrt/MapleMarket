import sys, json, collections
import numpy as np, pandas as pd
S = sys.argv[1]
st = pd.read_pickle(S + "/fit2.pkl")
st["day"] = (st.t - 6 * 3600) // 86400
d = st.groupby("day").agg(O=("O", "sum"), E=("E", "sum"))
st["E"] = st.E * st.day.map(d.O / d.E)            # (each day's level taken out: the lift is against that day's average)
def lift(d, key):
    g = d.groupby(key).agg(O=("O", "sum"), E=("E", "sum"), n=("O", "size")); g["lift"] = g.O / g.E; return g
st["chg"] = pd.cut(st.ch, [0, 5, 10, 20, 30, 40], labels=["ch 1-5", "ch 6-10", "ch 11-20", "ch 21-30", "ch 31-40"])
st["rmg"] = pd.cut(st.room, [0, 1, 3, 6, 12, 16, 20], labels=["room 1", "2-3", "4-6", "7-12", "13-16", "17-20"])
st["near"] = pd.cut(st.dx, [-1, 200, 500, 2000], labels=["0-200 px from the door", "200-500", "500+"])
st["up"] = np.where(st.floor.isin(["ground", "ledge", "step", "tree step", "rock", "bottom"]), "door's floor or beside it", np.where(st.floor.isin(["second", "middle"]), "one floor up", "top floor"))
print("lift by the store's age when read (young stores: none has sold out and closed yet)")
for name, m in (("all", st.age > -1), ("under 30 min", st.age < 0.5), ("30 min - 2 h", (st.age >= 0.5) & (st.age < 2)), ("2 h +", st.age >= 2)):
    out = []
    for key in ("chg", "rmg", "up", "near"):
        g = lift(st[m], key)
        out.append(" | ".join(f"{k}: {v:.2f}" for k, v in g.lift.items()))
    print(f"  {name} ({int(m.sum())} stores)"); [print("      " + o) for o in out]
# how long a store stands, by where: from the looks (a store first seen at one look of its room, gone at a later one)
seen = {}
for line in open(S + "/looks2.jsonl"):
    l = json.loads(line)
    for s in l["shops"]:
        k = (l["ch"], l["room"], s[0], s[4])
        e = seen.get(k)
        if e is None: seen[k] = [l["t"], l["t"], s[1], s[2]]
        else: e[0], e[1] = min(e[0], l["t"]), max(e[1], l["t"])
v = pd.DataFrame([(k[0], k[1], e[2], e[3], (e[1] - e[0]) / 3600) for k, e in seen.items()], columns=["ch", "room", "x", "y", "span"])
v["chg"] = pd.cut(v.ch, [0, 5, 10, 20, 30, 40], labels=["ch 1-5", "ch 6-10", "ch 11-20", "ch 21-30", "ch 31-40"])
v["rmg"] = pd.cut(v.room, [0, 1, 3, 6, 12, 16, 20], labels=["room 1", "2-3", "4-6", "7-12", "13-16", "17-20"])
print("stores seen at 2+ looks of their room (stood at least from one look to the next), share and mean hours between first and last look:")
for key in ("chg", "rmg"):
    g = v.groupby(key, observed=True).span.agg(again=lambda s: (s > 0).mean(), hours=lambda s: s[s > 0].mean(), n="size")
    print("   " + " | ".join(f"{k}: {100 * r.again:.0f}% / {r.hours:.1f} h" for k, r in g.iterrows()))
# stores per room and rows per store by channel group: how crowded
occ = collections.defaultdict(list)
for line in open(S + "/looks2.jsonl"):
    l = json.loads(line); occ[l["ch"]].append(len(l["shops"]))
print("stores per room at a look, by channel: " + "  ".join(f"{c}:{np.mean(occ[c]):.0f}" for c in sorted(occ)))
st.to_pickle(S + "/fit3.pkl")

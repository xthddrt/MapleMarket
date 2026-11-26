import json, sys, collections
import numpy as np, pandas as pd
S = sys.argv[1]
V = [json.loads(l) for l in open(S + "/visits.jsonl")]
# our own scrapers: in each recording the account inside (nearly) every store we opened
by_file = collections.defaultdict(collections.Counter); nfile = collections.Counter()
for v in V:
    nfile[v[1]] += 1
    for b in v[12]: by_file[v[1]][b[0]] += 1
ours = {a for f, c in by_file.items() for a, n in c.items() if n >= 0.5 * nfile[f]}
print(f"store visits {len(V)}; our own scrapers' accounts found: {len(ours)}")
rows = []
for i, v in enumerate(V):
    for b in v[12]:
        if b[0] not in ours: rows.append((i, v[2], v[3], v[4], b[0], b[2], b[3], b[4], b[5], b[6]))
B = pd.DataFrame(rows, columns=["visit", "t", "ch", "room", "acct", "job", "born", "worn", "cash", "pet"])
nb = B.groupby("visit").size()
occ = np.zeros(len(V), int); occ[nb.index] = nb.to_numpy()
print("other people inside when we opened the store: " + ", ".join(f"{k}: {100 * (occ == k).mean():.2f}%" for k in range(4)) + f" | mean {occ.mean():.4f}")
per = B.groupby("acct").agg(n=("visit", "size"), chs=("ch", "nunique"), days=("t", lambda t: (t // 86400).nunique()), span=("t", lambda t: (t.max() - t.min()) / 3600))
print(f"distinct people seen inside stores: {len(per)}; sightings {len(B)}")
bins = [0, 1, 2, 5, 20, 100, 1e9]
c = pd.cut(per.n, bins, labels=["1", "2", "3-5", "6-20", "21-100", "100+"])
t = per.groupby(c, observed=True).agg(people=("n", "size"), sightings=("n", "sum"), channels=("chs", "median"))
t["share"] = (100 * t.sightings / len(B)).round(1)
print("by how often a person was seen (sightings each): people, sightings, median channels, % of all sightings"); print(t.to_string())
top = per.sort_values("n", ascending=False).head(15)
print("the 15 most seen (no names): sightings, channels, days seen, hours first to last")
print(top.assign(span=top.span.round(0)).to_string(index=False))
# a person seen in two stores under 60 s apart: where was the second store?
B = B.sort_values(["acct", "t"])
d = B.assign(pt=B.groupby("acct").t.shift(), pch=B.groupby("acct").ch.shift(), prm=B.groupby("acct").room.shift())
d = d[(d.t - d.pt).between(0.5, 120)]
print(f"a person seen again within 2 min ({len(d)} times): same room {100 * ((d.ch == d.pch) & (d.room == d.prm)).mean():.0f}%, same channel another room {100 * ((d.ch == d.pch) & (d.room != d.prm)).mean():.0f}%, another channel {100 * (d.ch != d.pch).mean():.0f}%")
B["jobg"] = np.select([B.job == 0, B.job < 200, B.job < 300, B.job < 400, B.job < 500], ["beginner", "warrior", "mage", "archer", "thief"], "pirate")
print("jobs of the people inside: " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in B.jobg.value_counts(normalize=True).items()))
print("items they wear: median", B.worn.median(), "| cash items worn: median", B.cash.median(), "| with a pet out:", f"{100 * (B.pet > 0).mean():.0f}%")
per.to_pickle(S + "/buyers.pkl"); B.to_pickle(S + "/sightings.pkl"); json.dump(sorted(ours), open(S + "/ours.json", "w"))

# The review data: every variant with a buy only without the chance rule, its offers, sales and fair line (the Variants
# tab's, variants.fair_line), and its circled points; dearest first.
import json, sys, collections
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import variants as V
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
names = dict(l.rstrip("\n").split("\t", 1) for l in open(D + "names.tsv"))
B = json.load(open(D + "nochance.json"))["buys"]
by = collections.defaultdict(list)
for b in B:
    by[b["key"]].append(b)
keys = [k for k, v in by.items() if any(not b["live"] for b in v)]
keys.sort(key=lambda k: -max(b["price"] for b in by[k] if not b["live"]))
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json"))}
need = set(keys); quotes = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in need: quotes[k] = [(t, round(10 ** lp)) for t, _, lp in json.loads(pts)]
T0 = 1793000000000  # minutes from here
m = lambda t: round((t - T0) / 60000)
out, pid = [], 0
for k in keys:
    s = [(r[0], round(10 ** r[1]), r[3], r[4]) for r in grp[k]]
    q = quotes.get(k, [])
    line, _ = V.fair_line(s, q)
    fl, last = [], None
    for t, f in line:
        f = round(f)
        if f != last: fl.append([m(t), f]); last = f
    pts = []
    for b in sorted(by[k], key=lambda b: b["t"]):
        pts.append([pid if not b["live"] else -1, m(b["t"]), b["price"], b["kind"][0], b["fair"], b["bid_live"], b["bid_nc"], b["n"]])
        if not b["live"]: pid += 1
    iid = k.split("|", 1)[0]
    out.append({"k": k, "name": names.get(iid, iid), "v": V.label(k.split("|", 1)[1]), "left": json.loads(k.split("|", 1)[1])[1],
                "o": [[m(t), p] for t, p in q], "s": [[m(t), p] for t, p, *_ in s], "f": fl, "p": pts})
json.dump({"t0": T0, "variants": out}, open(D + "data.json", "w"), separators=(",", ":"))
print(len(out), "variants", pid, "points")

# Can we tell, while a shop is still being set up, that it will hold a 250k+ deal? Every new shop instance of the two
# days with room-visit history; what is known at its first sighting; lift tables and a top-slice capture.
import sys, json, collections, bisect, math, re
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
deals = json.load(open(D + "deals.json")); sess = json.load(open(D + "sellers.json"))
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
prior = collections.defaultdict(list)                      # seller id -> [(t, ep)] of every deal ever found in their shops
for d in deals:
    if d["seller_id"] is not None and not crash(d): prior[d["seller_id"]].append((d["t"], d["ep"]))
for v in prior.values(): v.sort()
R = []
for name in ("crawls_1209", "crawls_25h"):
    w = json.load(open(D + f"shops_{name}.json"))
    for s in w["shops"]:
        if s["edge"]: continue
        t0 = s["first"]; sid = s["owner"]; ss = sess.get(str(sid), [])
        nb = bisect.bisect_left(ss, t0 - 120)                # shop sessions of this seller read before this one
        pd = [x for x in prior.get(sid, ()) if x[0] < t0 - 120]
        dl = [x for x in s["deals"] if not (name == "crawls_1209" and x[3] == "stars")]
        big = [x for x in dl if x[1] >= BIG]
        R.append({"win": name, "owner": sid, "shop": s["shop"], "first_read": s["first_read"], "last": s["last"], "t0": t0, "setup": bool(s["unread"]), "n_unread": len(s["unread"]), "read": s["first_read"] is not None,
                  "wait": (s["first_read"] - t0) if (s["first_read"] and s["unread"]) else None, "last_unread": max(s["unread"]) if s["unread"] else None,
                  "sessions": nb, "age_d": (t0 - ss[0]) / 86400 if nb else None, "last_gap_h": (t0 - ss[nb - 1]) / 3600 if nb else None,
                  "pdeals": len(pd), "pbig": sum(1 for x in pd if x[1] >= BIG), "title": s["title"] or "", "room": s["room"], "channel": s["channel"],
                  "deal": bool(dl), "big": bool(big), "big_ep": sum(x[1] for x in big), "big_missed": sum(x[1] for x in big if x[2] != "bought"),
                  "ep": sum(x[1] for x in dl)})
print("new shop instances:", len(R), "| seen being set up first:", sum(r["setup"] for r in R), "| any deal:", sum(r["deal"] for r in R), "| 250k+ deal:", sum(r["big"] for r in R))
S = [r for r in R if r["setup"]]
print(f"SET-UP SEEN shops: {len(S)}; with a deal {sum(r['deal'] for r in S)} (1 in {len(S)//max(sum(r['deal'] for r in S),1)}); with a 250k+ deal {sum(r['big'] for r in S)} "
      f"(1 in {len(S)//max(sum(r['big'] for r in S),1)}), {sum(r['big_ep'] for r in S)/1e6:.1f}M, of it missed {sum(r['big_missed'] for r in S)/1e6:.1f}M")
w = sorted(r["wait"] for r in S if r["wait"] is not None); q = lambda p: w[int(p * (len(w) - 1))] / 60
print(f"first sighting closed -> our first read of it open (min): 10% {q(.1):.1f}, 25% {q(.25):.1f}, median {q(.5):.1f}, 75% {q(.75):.1f}, 90% {q(.9):.1f}; never read {100*sum(not r['read'] for r in S)/len(S):.0f}%")
def lift(title, key, rows=S):
    base = sum(r["big"] for r in rows) / len(rows); g = collections.defaultdict(lambda: [0, 0, 0, 0.0])
    for r in rows:
        x = g[key(r)]; x[0] += 1; x[1] += r["big"]; x[2] += r["deal"]; x[3] += r["big_ep"]
    print(f"\n{title} (share of shops | 250k+ shops | per 1,000 shops | lift | any deal per 1,000)")
    for k, (n, b, dd, ep) in sorted(g.items(), key=lambda kv: str(kv[0])):
        print(f"   {str(k)[:34]:34s} {100*n/len(rows):5.1f}% | {b:3d} | {1000*b/n:5.2f} | x{(b/n)/base if base else 0:4.1f} | {1000*dd/n:5.1f}")
lift("seller's earlier shop sessions (read by us before)", lambda r: "0 (never seen)" if r["sessions"] == 0 else "1-2" if r["sessions"] <= 2 else "3-9" if r["sessions"] <= 9 else "10-49" if r["sessions"] <= 49 else "50+")
lift("seller first seen", lambda r: "a never" if r["age_d"] is None else "b under 1 day ago" if r["age_d"] < 1 else "c 1-7 days" if r["age_d"] < 7 else "d 7+ days")
lift("seller's last shop", lambda r: "a never" if r["last_gap_h"] is None else "b under 10 min ago" if r["last_gap_h"] < 1/6 else "c 10-60 min" if r["last_gap_h"] < 1 else "d 1-24 h" if r["last_gap_h"] < 24 else "e 1+ days")
lift("deals found in this seller's shops before", lambda r: "0" if r["pdeals"] == 0 else "1" if r["pdeals"] == 1 else "2-4" if r["pdeals"] <= 4 else "5+")
lift("250k+ deals found in this seller's shops before", lambda r: "0" if r["pbig"] == 0 else "1" if r["pbig"] == 1 else "2+")
lift("room", lambda r: f"{'1-6' if r['room'] <= 6 else '7-12' if r['room'] <= 12 else '13-22'}")
lift("channel", lambda r: f"{'1-5' if r['channel'] <= 5 else '6-10' if r['channel'] <= 10 else '11-20' if r['channel'] <= 20 else '21-40'}")
lift("title length", lambda r: "a empty/1-3" if len(r["title"]) <= 3 else "b 4-10" if len(r["title"]) <= 10 else "c 11-20" if len(r["title"]) <= 20 else "d 21+")
lift("sightings while closed before it opened", lambda r: "1" if r["n_unread"] == 1 else "2" if r["n_unread"] == 2 else "3-5" if r["n_unread"] <= 5 else "6+")
lift("hour (CST)", lambda r: f"{(int(cst(r['t0'], '%H')) // 6) * 6:02d}-{(int(cst(r['t0'], '%H')) // 6) * 6 + 6:02d}")
lift("seen set up first vs not (ALL new shops)", lambda r: "set-up seen" if r["setup"] else "new between two visits", rows=R)
# repeat sellers over the month: of the sellers with a 250k+ deal, how many had one before
bigd = sorted([d for d in deals if d["ep"] >= BIG and not crash(d) and d["seller_id"] is not None], key=lambda d: d["t"])
seen = {}; rep = 0; rep7 = 0
for d in bigd:
    if d["seller_id"] in seen:
        rep += 1; rep7 += (d["t"] - seen[d["seller_id"]]) > 3600
    seen[d["seller_id"]] = d["t"]
print(f"\n250k+ deals with a seller id since 11-12: {len(bigd)} from {len(seen)} sellers; {rep} ({100*rep/len(bigd):.0f}%) came from a seller who already had one, {rep7} of them over an hour after the earlier one")
c = collections.Counter(d["seller_id"] for d in bigd); print("sellers by number of 250k+ deals:", sorted(collections.Counter(c.values()).items()))
json.dump(R, open(D + "instances.json", "w"), separators=(",", ":"))

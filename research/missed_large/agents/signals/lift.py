# Lift tables: for every signal known while a shop is still being set up, the rate of large-deal shops (250k+) and of
# any-deal shops per 1,000 set-up shops, the lift against all set-up shops, and the counts on each of the two days.
import sys, json, collections, math, re
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
R = json.load(open(D + "agents/signals/feat.json")); S = [r for r in R if r["setup"]]
D1, D2 = "crawls_1209", "crawls_25h"
NB = sum(r["big"] for r in S); ND = sum(r["deal"] for r in S); N = len(S)
print(f"set-up shops {N}: large-deal shops {NB} ({1000*NB/N:.2f} per 1,000), any-deal shops {ND} ({1000*ND/N:.2f} per 1,000), 100k+ shops {sum(r['mid'] for r in S)}")
for w in (D1, D2):
    q = [r for r in S if r["win"] == w]
    print(f"  {w}: {len(q)} shops, large {sum(r['big'] for r in q)}, any {sum(r['deal'] for r in q)}, large ep {sum(r['big_ep'] for r in q)/1e6:.1f}M missed {sum(r['big_missed'] for r in q)/1e6:.1f}M;"
          f" all-deal ep {sum(r['ep'] for r in q)/1e6:.1f}M missed {sum(r['ep_missed'] for r in q)/1e6:.1f}M; never read {sum(r['first_read'] is None for r in q)}")
def lift(title, key, rows=S, order=None):
    nb = sum(r["big"] for r in rows); nd = sum(r["deal"] for r in rows); n = len(rows); g = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0, 0.0])
    for r in rows:
        x = g[key(r)]; x[0] += 1; x[1] += r["big"]; x[2] += r["deal"]; d = r["win"] == D2
        x[3 + d] += r["big"]; x[5 + d] += r["deal"]; x[7] += r["big_missed"]
    print(f"\n{title}\n   {'group':28s} {'shops':>6s} {'share':>6s} | large: n (exp)  /1000  lift  d1+d2 | any: n  /1000  lift  d1+d2 | large missed M")
    for k in sorted(g, key=(lambda k: str(k)) if order is None else order):
        m, b, dd, b1, b2, e1, e2, ms = g[k]
        print(f"   {str(k)[:28]:28s} {m:6d} {100*m/n:5.1f}% | {b:3d} ({nb*m/n:5.1f}) {1000*b/m:6.2f} x{(b/m)/(nb/n):4.1f}  {b1:2d}+{b2:<2d} | {dd:3d} {1000*dd/m:6.1f} x{(dd/m)/(nd/n):4.1f}  {e1:3d}+{e2:<3d} | {ms/1e6:5.1f}")
def cut(v, edges, labels, none="a none"):
    if v is None: return none
    for e, l in zip(edges, labels):
        if v < e: return l
    return labels[-1]
print("\n================ SELLER HISTORY ================")
lift("seller's earlier shop sessions read by us", lambda r: cut(r["sessions"], [1, 3, 10, 50], ["a 0 (never seen)", "b 1-2", "c 3-9", "d 10-49", "e 50+"]))
lift("days since we first read this seller", lambda r: cut(r["age_d"], [1, 7, 21], ["b under 1 day", "c 1-7 days", "d 7-21 days", "e 21+ days"], "a never seen"))
lift("days on which we read this seller before", lambda r: cut(r["days_active"], [1, 2, 6, 15], ["a 0", "b 1", "c 2-5", "d 6-14", "e 15+"]))
lift("time since the seller's last shop session", lambda r: cut(r["gap_h"], [1/6, 1, 24, 168], ["b under 10 min", "c 10-60 min", "d 1-24 h", "e 1-7 days", "f 7+ days"], "a never seen"))
lift("seller's sessions in the last 24 h", lambda r: cut(r["sess_24h"], [1, 2, 5, 10], ["a 0", "b 1", "c 2-4", "d 5-9", "e 10+"]))
lift("last earlier shop was in this same room", lambda r: "a never seen" if r["same_room_last"] is None else "b same room" if r["same_room_last"] else "c same channel, other room" if r["same_ch_last"] else "d other channel")
lift("share of the seller's earlier shops in this room", lambda r: cut(r["same_room_share"], [0.01, 0.5, 0.9], ["b none", "c under half", "d half to 90%", "e 90%+"], "a never seen"))
lift("rooms the seller used before", lambda r: cut(r["n_rooms"], [2, 4, 10], ["b 1", "c 2-3", "d 4-9", "e 10+"], "a never seen"))
lift("seller's other shops earlier the same day (visit history)", lambda r: cut(r["inst_today"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]))
lift("the seller's previous shop closed ... before this sighting (same day)", lambda r: cut(r["prev_close_min"], [5, 30, 180], ["b under 5 min", "c 5-30 min", "d 30 min-3 h", "e 3+ h"], "a no earlier shop today"))
lift("previous shop today in the same room", lambda r: "a no earlier shop today" if r["prev_same_room"] is None else "b same room" if r["prev_same_room"] else "c elsewhere")
lift("how long the seller's previous shop today stood", lambda r: cut(r["prev_life_min"], [10, 60, 240], ["b under 10 min", "c 10-60 min", "d 1-4 h", "e 4+ h"], "a no earlier shop today"))
print("\n================ DEALS FOUND IN THIS SELLER'S SHOPS BEFORE ================")
lift("deals before", lambda r: cut(r["pdeals"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]))
lift("large deals before", lambda r: cut(r["pbig"], [1, 2], ["a 0", "b 1", "c 2+"]))
lift("deals in the last 24 h", lambda r: cut(r["pdeals_24h"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]))
lift("deals in the last 3 days", lambda r: cut(r["pdeals_3d"], [1, 2, 5], ["a 0", "b 1", "c 2-4", "d 5+"]))
lift("days with a deal before", lambda r: cut(r["p_days"], [1, 2, 3], ["a 0", "b 1", "c 2", "d 3+"]))
lift("deals per earlier session", lambda r: "a no deal before" if not r["pdeals"] else cut(r["pdeals"] / max(r["sessions"], 1), [0.05, 0.2, 0.5], ["b under 0.05", "c 0.05-0.2", "d 0.2-0.5", "e 0.5+"]))
lift("median price / fair of the earlier deals", lambda r: cut(r["p_ratio"], [0.3, 0.6, 0.75], ["b under 0.3", "c 0.3-0.6", "d 0.6-0.75", "e 0.75+"], "a no deal before"))
print("\n================ THE SELLER'S EARLIER STOCK (reads to 12-09 09:50 CST only) ================")
for w in (None, D1, D2):
    rows = S if w is None else [r for r in S if r["win"] == w]; tag = "both days" if w is None else w
    lift(f"dearest item in the seller's last shop we read [{tag}]", lambda r: cut(r["st_top"], [3e5, 1e6, 3e6, 1e7], ["b under 300k", "c 300k-1M", "d 1-3M", "e 3-10M", "f 10M+"], "a unknown"), rows)
lift("items at 1M+ in the last shop", lambda r: cut(r["st_n1m"], [1, 3, 8], ["b 0", "c 1-2", "d 3-7", "e 8+"], "a unknown"))
lift("items at 300k+ in the last shop", lambda r: cut(r["st_n300"], [1, 3, 8], ["b 0", "c 1-2", "d 3-7", "e 8+"], "a unknown"))
lift("items in the last shop", lambda r: cut(r["st_items"], [4, 10, 16], ["b 1-3", "c 4-9", "d 10-15", "e 16+"], "a unknown"))
lift("dearest item ever seen from the seller", lambda r: cut(r["st_topmax"], [3e5, 1e6, 3e6, 1e7], ["b under 300k", "c 300k-1M", "d 1-3M", "e 3-10M", "f 10M+"], "a unknown"))
print("\n================ TITLE ================")
T = lambda r: r["title"]
lift("title length", lambda r: cut(len(T(r)), [4, 11, 21, 31], ["a 1-3", "b 4-10", "c 11-20", "d 21-30", "e 31+"]))
lift("title has a digit", lambda r: bool(re.search(r"\d", T(r))))
lift("title has a % sign", lambda r: "%" in T(r))
lift("title has letters outside English", lambda r: bool(re.search(r"[^\x00-\x7f]", T(r))))
lift("title case", lambda r: "a no letters" if not re.search(r"[A-Za-z]", T(r)) else "b ALL CAPS" if T(r) == T(r).upper() else "c all lower" if T(r) == T(r).lower() else "d Mixed")
lift("title has a price-like word (k, m, mil, ea)", lambda r: bool(re.search(r"\d\s?(k|m|mil|ea)\b", T(r).lower())))
lift("title has symbols (@ # * ~ ! < > = + |)", lambda r: bool(re.search(r"[@#*~!<>=+|]", T(r))))
lift("title is one of the game's default-looking short words", lambda r: T(r).strip().lower() in ("", ".", "..", "...", "a", "s", "1", "shop", "store", "asd", "hi", "sale", "cheap"))
tok = lambda s: set(re.findall(r"[a-z]+|\d+%?", s.lower()))
cnt = collections.Counter(); cb = collections.Counter(); cd = {D1: collections.Counter(), D2: collections.Counter()}; cn = {D1: collections.Counter(), D2: collections.Counter()}
for r in S:
    for t in tok(T(r)):
        cnt[t] += 1; cb[t] += r["big"]; cd[r["win"]][t] += r["deal"]; cn[r["win"]][t] += 1
base = {w: sum(r["deal"] for r in S if r["win"] == w) / sum(1 for r in S if r["win"] == w) for w in (D1, D2)}
print("\ntitle words on 400+ set-up shops: any-deal lift on day 1 / day 2 (words where both days agree above x1.5 or under x0.67 are marked)")
rows = []
for t, n in cnt.items():
    if n < 400 or min(cn[D1][t], cn[D2][t]) < 100: continue
    l1 = cd[D1][t] / cn[D1][t] / base[D1]; l2 = cd[D2][t] / cn[D2][t] / base[D2]
    rows.append((t, n, cb[t], cd[D1][t], cd[D2][t], l1, l2))
for t, n, b, e1, e2, l1, l2 in sorted(rows, key=lambda x: -(x[5] + x[6])):
    mark = "UP" if min(l1, l2) > 1.5 else "DOWN" if max(l1, l2) < 0.67 else ""
    print(f"   {t[:14]:14s} shops {n:6d} ({100*n/N:4.1f}%) large {b:2d} (exp {NB*n/N:4.1f}) | any deal {e1:3d}+{e2:<3d} lift x{l1:4.2f} / x{l2:4.2f} {mark}")
print("\n================ PLACE AND TIME ================")
lift("room", lambda r: f"{r['room']:02d}")
lift("room group", lambda r: "a 1-6" if r["room"] <= 6 else "b 7-12" if r["room"] <= 12 else "c 13-22")
lift("channel group", lambda r: "a 1" if r["channel"] == 1 else "b 2-5" if r["channel"] <= 5 else "c 6-10" if r["channel"] <= 10 else "d 11-20" if r["channel"] <= 20 else "e 21-40")
lift("hour of the first sighting (CST)", lambda r: f"{(int(cst(r['t0'], '%H')) // 3) * 3:02d}-{(int(cst(r['t0'], '%H')) // 3) * 3 + 3:02d}")
lift("shops listed in the room at the first sighting", lambda r: cut(r["room_shops"], [0, 10, 20, 25], ["a unknown", "b 0-9", "c 10-19", "d 20-24", "e 25+"], "a unknown"))
lift("shops not read yet in the room at that visit (this one included)", lambda r: cut(r["room_unread"], [1, 2, 3, 5], ["a unknown", "b 1 (alone)", "c 2", "d 3-4", "e 5+"], "a unknown"))
lift("the room's visit before the first sighting was ... earlier", lambda r: cut(r["prev_visit_s"], [120, 240, 360], ["b under 2 min", "c 2-4 min", "d 4-6 min", "e 6+ min"], "a unknown"))
print("\n================ NOT KNOWN AT THE FIRST SIGHTING (only as the wait goes on) ================")
lift("sightings while closed before the read", lambda r: cut(r["n_unread"], [2, 3, 6], ["a 1", "b 2", "c 3-5", "d 6+"]))
lift("closed for ... between the first and the last closed sighting", lambda r: cut(r["closed_s"], [1, 300, 900, 3600], ["a one sighting", "b under 5 min", "c 5-15 min", "d 15-60 min", "e 1+ h"]))
lift("first closed sighting -> our first read", lambda r: cut(r["wait"], [180, 300, 480, 900, 3600], ["b under 3 min", "c 3-5 min", "d 5-8 min", "e 8-15 min", "f 15-60 min", "g 1+ h"], "a never read"))
print("\n================ ALL NEW SHOPS: seen being set up or not ================")
lift("seen being set up first", lambda r: "set-up seen" if r["setup"] else "new between two visits", rows=R)

"""Audit tables (1)-(5) from my own files (deals_audit.json, day_*.json). No table of the lead's is read here."""
import json, collections, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml
OUT = ml.D + "agents/audit/"
C = collections.Counter
BIG = 250_000
T0, T1 = ml.ts("2026-12-06T19:25:00Z"), ml.ts("2026-12-13T19:25:00Z")
CRASH = (ml.ts("2026-12-08T18:00:00Z"), ml.ts("2026-12-09T18:00:00Z"))
crash = lambda d: d["star"] and CRASH[0] <= d["t"] < CRASH[1]
M = lambda x: "%.1fM" % (x / 1e6)
def pct(a, b): return "%.0f%% (%d of %d)" % (100 * a / b, a, b) if b else "- (0)"

deals = json.load(open(OUT + "deals_audit.json"))

def group(d):
    """(group, detail) of a deal."""
    if d["src"] == "order":
        if d["cls"] == "bought": return "bought", ""
        if d["cls"] == "skipped": return "skipped", d["why"]
        return "ordered, lost on the trip", d["why"]
    if d["src"] == "noorder":
        if d.get("dup_order"): return "DOUBLE: no-order row of an offer we had ordered", "order was " + "/".join(d["dup_cls"])
        if d.get("line") == "refused": return "sold before we read it, but over the low line (we would have skipped it)", ""
        return "sold before we read it", ""
    if d["src"] == "noorder_skip": return "skipped", "no order: " + d["why"]
    return "read unsold, no order sent", ""

def table(S, title, detail=True):
    print("\n" + title)
    g = collections.defaultdict(list)
    for d in S: g[group(d)].append(d)
    tot = collections.defaultdict(list)
    for (a, b), v in g.items(): tot[a] += v
    for a in sorted(tot, key=lambda a: -sum(d["ep"] for d in tot[a])):
        v = tot[a]; print("  %-46s %5d  %8s" % (a, len(v), M(sum(d["ep"] for d in v))))
        subs = sorted(((b, w) for (x, b), w in g.items() if x == a and b), key=lambda x: -len(x[1]))
        if detail:
            for b, w in subs: print("      %-42s %5d  %8s" % (b, len(w), M(sum(d["ep"] for d in w))))
    print("  %-46s %5d  %8s" % ("ALL", len(S), M(sum(d["ep"] for d in S))))

# ---------------- (1) the last 7 days
W = [d for d in deals if T0 <= d["t"] < T1]
print("(1) LAST 7 DAYS, %s .. %s CST: all deals %d, large %d; crash stars %d (large %d)" % (ml.cst(T0), ml.cst(T1), len(W), sum(d["ep"] >= BIG for d in W),
      sum(crash(d) for d in W), sum(crash(d) and d["ep"] >= BIG for d in W)))
L = [d for d in W if d["ep"] >= BIG and not crash(d)]
table(L, "LARGE (ep >= 250k), crash stars left out: what became of them (count, mesos)")
table([d for d in W if d["ep"] >= BIG and crash(d)], "LARGE crash stars (12-08 12:00 .. 12-09 12:00 CST), shown apart")
table([d for d in W if d["ep"] < BIG and not crash(d)], "SMALL (under 250k), crash stars left out", detail=False)
nb = [d for d in L if d["src"] == "noorder" and not d.get("dup_order")]
rr = [d for d in nb if any(t < d["t_read"] - 1 for t in d.get("same_shop_reads", []))]
print("\n large sold-before no-orders: %d; found on a RE-read of a shop we had read before (same seller id + shop id): %d (%s)" % (len(nb), len(rr), M(sum(d["ep"] for d in rr))))
print(" large no-orders by period: before the cut %d, after %d; with no low-line numbers %d" % (sum(d["t"] < ml.ts("2026-12-09T16:17:00Z") for d in nb),
      sum(d["t"] >= ml.ts("2026-12-09T16:17:00Z") for d in nb), sum(d.get("line") is None and d["t"] >= ml.ts("2026-12-09T16:17:00Z") for d in nb)))
caught = [d for d in L if d["src"] == "order" and d["cls"] != "skipped"]; bought = [d for d in L if d["src"] == "order" and d["cls"] == "bought"]
real = caught + nb
print(" of the large deals we wanted (bought + lost + sold before): read unsold %s, bought %s; by mesos read unsold %.0f%%, bought %.0f%%" % (
      pct(len(caught), len(real)), pct(len(bought), len(real)), 100 * sum(d["ep"] for d in caught) / sum(d["ep"] for d in real),
      100 * sum(d["ep"] for d in bought) / sum(d["ep"] for d in real)))
print(" by CST day (large, no crash stars): day: bought / lost on trip / sold before read / skipped")
byd = collections.defaultdict(C); bym = collections.defaultdict(C)
for d in L:
    g = group(d)[0]; g = {"bought": "b", "ordered, lost on the trip": "l", "sold before we read it": "s", "skipped": "k"}.get(g, "o")
    byd[ml.cst(d["t"], "%m-%d")][g] += 1; bym[ml.cst(d["t"], "%m-%d")][g] += d["ep"]
for k in sorted(byd): print("   %s  %3d / %3d / %3d / %3d   mesos %s / %s / %s / %s   other %d" % (k, byd[k]["b"], byd[k]["l"], byd[k]["s"], byd[k]["k"], M(bym[k]["b"]), M(bym[k]["l"]), M(bym[k]["s"]), M(bym[k]["k"]), byd[k]["o"]))
print(" top items among the large sold-before:", C(d["item"] for d in nb).most_common(8))

# ---------------- (2), (3), (5): the two visit-history days
both = []
for name, label in (("crawls_1209", "DAY 1, 12-08 08:57 .. 12-09 09:00 CST (15-17 scrapers; all stars left out)"), ("crawls_25h", "DAY 2, 12-12 13:19 .. 12-13 13:23 CST (17 then 26 scrapers)")):
    J = json.load(open(OUT + "day_" + name + ".json"))
    S = [d for d in J["deals"] if not (d["star"] and (name == "crawls_1209" or crash(d)))]
    stars_out = len(J["deals"]) - len(S)
    for d in S: d["day"] = name
    print("\n(2) %s: deals %d (stars left out %d), large %d" % (label, len(S), stars_out, sum(d["ep"] >= BIG for d in S)))
    for size, f in (("LARGE", lambda d: d["ep"] >= BIG), ("small", lambda d: d["ep"] < BIG)):
        print("  %s: class of the shop instance x what became of the deal (n, mesos)" % size)
        tab = collections.defaultdict(lambda: collections.defaultdict(list))
        for d in S:
            if not f(d): continue
            g = group(d)[0]
            g = {"bought": "bought", "ordered, lost on the trip": "lost on trip", "sold before we read it": "sold before read", "skipped": "skipped"}.get(g, "other")
            tab[d["icls"]][g].append(d["ep"])
        cols = ["bought", "lost on trip", "sold before read", "skipped", "other"]
        print("    %-14s" % "" + "".join("%20s" % c for c in cols) + "%18s" % "missed (lost+sold)")
        for c in ("set-up seen", "new", "edge", "known shop", "no instance"):
            if c not in tab: continue
            miss = tab[c]["lost on trip"] + tab[c]["sold before read"]
            print("    %-14s" % c + "".join("%20s" % ("%d  %s" % (len(tab[c][k]), M(sum(tab[c][k])))) for k in cols) + "%18s" % ("%d  %s" % (len(miss), M(sum(miss)))))
        want = {c: [e for k in ("bought", "lost on trip", "sold before read") for e in tab[c][k]] for c in tab}
        miss = {c: tab[c]["lost on trip"] + tab[c]["sold before read"] for c in tab}
        nw, nm = sum(len(v) for v in want.values()), sum(len(v) for v in miss.values())
        mw, mm = sum(sum(v) for v in want.values()), sum(sum(v) for v in miss.values())
        if nw:
            print("    wanted deals (not skipped): set-up seen %s, by mesos %.0f%%; MISSED: set-up seen %s, of the missed mesos %.0f%% (%s of %s)" % (
                pct(len(want.get("set-up seen", [])), nw), 100 * sum(want.get("set-up seen", [])) / mw, pct(len(miss.get("set-up seen", [])), nm),
                100 * sum(miss.get("set-up seen", [])) / mm if mm else 0, M(sum(miss.get("set-up seen", []))), M(mm)))
            for c in ("set-up seen", "new"):
                w = want.get(c, []); b = tab[c]["bought"]; u = tab[c]["bought"] + tab[c]["lost on trip"]
                print("      %-12s read unsold %s, bought %s" % (c, pct(len(u), len(w)), pct(len(b), len(w))))
    # (3) instances
    I = J["inst"]
    new_i = {k: v for k, v in I.items() if not v[5] and v[4] in ("set-up seen", "new", "never read")}
    cnt = C(v[4] for v in new_i.values())
    hours = (J["w1"] - J["w0"]) / 3600
    print("(3) instances listed in the day %d; there at a room's first visit or read before their first listing (old) %d; NEW in the day %d (%.0f an hour over %.1f h)" % (
        len(I), len(I) - len(new_i), len(new_i), len(new_i) / hours, hours))
    read = cnt["set-up seen"] + cnt["new"]
    print("    of the new: seen being set up first then read %d, read at their first listing %d, listed but never read %d" % (cnt["set-up seen"], cnt["new"], cnt["never read"]))
    print("    share seen being set up first: of those read %s; counting the never-read as seen being set up %s" % (pct(cnt["set-up seen"], read), pct(cnt["set-up seen"] + cnt["never read"], len(new_i))))
    hold = collections.defaultdict(lambda: [0, 0, 0.0, 0])
    for d in S:
        if d["icls"] not in ("set-up seen", "new") or group(d)[0] == "skipped" or group(d)[0].startswith("DOUBLE"): continue
        h = hold["%d|%s|%s" % (d["channel"], d.get("sid"), d.get("shop_id"))]
        h[0] += 1; h[1] += d["ep"] >= BIG; h[2] += d["ep"]; h[3] = d["icls"]
    for c in ("set-up seen", "new"):
        n_i = cnt[c]; hd = [h for h in hold.values() if h[3] == c]
        print("    %-12s instances %6d: with a deal %4d (%.2f%%), with a LARGE deal %3d (%.2f%% = 1 in %d); large deals in them %d" % (c, n_i, len(hd), 100 * len(hd) / n_i,
              sum(h[1] > 0 for h in hd), 100 * sum(h[1] > 0 for h in hd) / n_i, n_i / max(sum(h[1] > 0 for h in hd), 1), sum(h[1] for h in hd)))
    both += S

# ---------------- (5) read unsold by minutes since the last closed sighting (set-up seen deals, both days)
print("\n(5) set-up seen deals of both days: share READ UNSOLD (an order: bought or lost) by minutes from the last closed sighting to our read; skipped left out")
bins = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 8), (8, 12), (12, 1e9)]
rows = []
for d in both:
    if d["icls"] != "set-up seen": continue
    g = group(d)[0]
    if g not in ("bought", "ordered, lost on the trip", "sold before we read it"): continue
    last = d.get("last_unread") or d.get("t_prev_visit")
    if last is None: continue
    rows.append(((d["t_read"] - last) / 60, g != "sold before we read it", g == "bought", d["ep"] >= BIG, d["day"], d["ep"]))
for size, f in (("LARGE", lambda r: r[3]), ("small", lambda r: not r[3]), ("all", lambda r: True)):
    R = [r for r in rows if f(r)]
    print("  %s (n %d): overall read unsold %s, bought %s; median minutes %.1f" % (size, len(R), pct(sum(r[1] for r in R), len(R)), pct(sum(r[2] for r in R), len(R)),
          sorted(r[0] for r in R)[len(R) // 2] if R else 0))
    for lo, hi in bins:
        B = [r for r in R if lo <= r[0] < hi]
        if B: print("     %4s-%-4s min  n %4d  read unsold %-18s bought %s" % (lo, hi if hi < 1e8 else "", len(B), pct(sum(r[1] for r in B), len(B)), pct(sum(r[2] for r in B), len(B))))
    for day in ("crawls_1209", "crawls_25h"):
        B = [r for r in R if r[4] == day]
        print("     %s: n %d read unsold %s" % (day, len(B), pct(sum(r[1] for r in B), len(B))))
print("  'new' deals (never seen closed), both days, by minutes since the room's visit before:")
for size, f in (("LARGE", lambda d: d["ep"] >= BIG), ("small", lambda d: d["ep"] < BIG)):
    R = [((d["t_read"] - d["t_prev_visit"]) / 60, group(d)[0] != "sold before we read it") for d in both if d["icls"] == "new" and d.get("t_prev_visit")
         and group(d)[0] in ("bought", "ordered, lost on the trip", "sold before we read it") and f(d)]
    print("  %s (n %d): read unsold %s; median minutes since the room's visit before %.1f" % (size, len(R), pct(sum(r[1] for r in R), len(R)), sorted(r[0] for r in R)[len(R) // 2] if R else 0))
    for lo, hi in bins:
        B = [r for r in R if lo <= r[0] < hi]
        if B: print("     %4s-%-4s min  n %4d  read unsold %s" % (lo, hi if hi < 1e8 else "", len(B), pct(sum(r[1] for r in B), len(B))))

# ---------------- (4) seller repeat, large deals since 11-12
print("\n(4) SELLER REPEAT: large deals since 11-12 (orders) / 12-05 (no-orders), crash stars and doubles left out")
for label, keep in (("wanted deals (bought, lost, sold before read)", ("bought", "ordered, lost on the trip", "sold before we read it")),
                    ("the same plus skipped", ("bought", "ordered, lost on the trip", "sold before we read it", "skipped"))):
    LL = sorted((d for d in deals if d["ep"] >= BIG and not crash(d) and group(d)[0] in keep), key=lambda d: d["t"])
    with_id = [d for d in LL if (d["seller_id"] or d.get("sid"))]
    seen = {}; seen_read = {}; rep_any = rep_read = rep_day = 0; mes = mes_rep = 0.0
    firsts = C()
    for d in with_id:
        s = d["seller_id"] or d["sid"]
        prev = seen.get(s, [])
        if prev: rep_any += 1
        if any(p[1] != d.get("scan") for p in prev): rep_read += 1; mes_rep += d["ep"]
        if any(d["t"] - p[0] >= 3600 for p in prev): rep_day += 1
        mes += d["ep"]
        seen.setdefault(s, []).append((d["t"], d.get("scan")))
    ns = len(seen); multi = sum(len({p[1] for p in v}) > 1 for v in seen.values())
    print("  %s: large deals %d, with a seller id %d, sellers %d" % (label, len(LL), len(with_id), ns))
    print("     from a seller with a large deal before: any earlier deal %s; in an EARLIER SHOP READ %s (mesos %.0f%%); 1 h+ earlier %s" % (
        pct(rep_any, len(with_id)), pct(rep_read, len(with_id)), 100 * mes_rep / mes, pct(rep_day, len(with_id))))
    top = sorted((len({p[1] for p in v}) for v in seen.values()), reverse=True)
    print("     sellers with large deals in 2+ separate shop reads: %s; reads with a large deal, top sellers: %s; the top 10 sellers hold %s of the deals" % (
        pct(multi, ns), top[:10], pct(sum(sorted((len(v) for v in seen.values()), reverse=True)[:10]), len(with_id))))
    # last 7 days only: does the seller have a large deal in an earlier read at any time since 11-12
    seen = {}; n7 = r7 = 0; m7 = mr7 = 0.0; miss7 = missr7 = 0; mm7 = mmr7 = 0.0
    for d in with_id:
        s = d["seller_id"] or d["sid"]; prev = seen.get(s, [])
        rep = any(p[1] != d.get("scan") for p in prev)
        if T0 <= d["t"] < T1:
            n7 += 1; r7 += rep; m7 += d["ep"]; mr7 += d["ep"] * rep
            if group(d)[0] in ("ordered, lost on the trip", "sold before we read it"): miss7 += 1; missr7 += rep; mm7 += d["ep"]; mmr7 += d["ep"] * rep
        seen.setdefault(s, []).append((d["t"], d.get("scan")))
    print("     last 7 days only: %s from a repeat seller (mesos %.0f%%); of the MISSED large %s (mesos %.0f%%)" % (pct(r7, n7), 100 * mr7 / m7 if m7 else 0, pct(missr7, miss7), 100 * mmr7 / mm7 if mm7 else 0))

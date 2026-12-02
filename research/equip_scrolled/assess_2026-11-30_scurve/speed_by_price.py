"""How fast a single unit sells by its price against fair, on the current data, in fine steps around fair (owner,
2026-12-01: "lets assess what is the optimal discount percentage first ... 2% discount is HUGE in terms of speed of sale.
almost 2x faster is that correct?").

    <repo>/.venv-research/bin/python speed_by_price.py <repo> <fair_web folder> [<the buyer's logs folder>]

Every shop row of the traded stat scrolls, NX and Etc items the first time its shop (session) was read: already sold
then (the fair export's sales of kind "f") or still for sale (its quotes), one unit, no bundle; its price against the
fair at that moment. The share already sold says how fast rows at that price go: with the first reading at a random
age of mean m, share = h m / (1 + h m) for a row selling at rate h, so h = share / ((1 - share) m) and the middle hours
to sell = ln 2 / h. m is set so rows at 0.95-0.99 of fair come out at the 1.6 h of research/sell_price/README.md (store
ages measured there); every other price is this data. "Same items": each item's share against its own share at
0.95-0.99, averaged over items (so a price where slow items crowd doesn't look slow for that).
shortcut: no store ages here (the server's shop ids), so the hours hang on that one calibration; the shares don't.
"""
import json, math, os, sqlite3, sys
from collections import defaultdict
import numpy as np

repo = os.path.abspath(sys.argv[1]); FW = sys.argv[2]
L = sys.argv[3] if len(sys.argv) > 3 else "/home/bob/MapleMarket-4/logs"
sys.path[:0] = [repo]
import buy_rule as BR, trade_items            # noqa: E402
from fair_item import assemble                # noqa: E402

E = [0.80, 0.90, 0.94, 0.96, 0.97, 0.98, 0.99, 0.995, 1.00, 1.005, 1.01, 1.02, 1.04, 1.08, 1.15, 1.30]
REF = (0.95, 0.99)
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
traded = trade_items.tradeable_ids(db, etc=True)
untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
ours = {b["item_id"] for b in map(json.loads, open(L + "/buys.jsonl")) if b.get("outcome") == "bought"}
kind_of = lambda i: "Etc" if trade_items.is_etc(i) else ("stat scrolls" if i // 10000 not in (207, 233) and (stack.get(i) or 1) > 1 else "NX")
C = defaultdict(lambda: np.zeros((2, len(E) - 1)))          # kind -> [sold at first sight, still for sale] by price band
ITEM = {}                                                    # item -> the same, and its two counts in the reference band
for iid in sorted(set(traded) - untradable):
    if not os.path.exists(os.path.join(FW, "item", f"{iid}.json")):
        continue
    s = assemble(FW, str(iid))
    line = [(r[0], r[1]) for r in s["fair"] if r[1]]
    if len(s["sales"]) < BR.MIN_SALES or not line:
        continue
    ft, fv = (np.array(c, float) for c in zip(*line))
    def ratio(t, p):
        i = np.searchsorted(ft, t, "right") - 1
        return np.where(i >= 0, p / fv[np.maximum(i, 0)], np.nan)
    f = np.array([(r[0], r[3]) for r in s["sales"] if r[2] == "f" and r[4] == 1 and r[5] == 1 and r[3]], float).reshape(-1, 2)
    u = np.array([(r[0], r[2]) for r in s["quotes"] if r[3] == 1 and r[4] == 1 and r[2]], float).reshape(-1, 2)
    m = np.zeros((2, len(E) - 1)); ref = np.zeros(2)
    for j, x in enumerate((f, u)):
        if len(x):
            r = ratio(x[:, 0], x[:, 1]); m[j] = np.histogram(r[np.isfinite(r)], E)[0]; ref[j] = ((r >= REF[0]) & (r < REF[1])).sum()
    k = kind_of(iid); C[k] += m; ITEM[iid] = (k, m, ref)
    if iid in ours: C[k + ", the items we bought"] += m

def hours(share, m):
    return math.log(2) * (1 - share) * m / share if 0 < share < 1 else float("nan")

for k in ("stat scrolls", "NX", "Etc", "stat scrolls, the items we bought", "NX, the items we bought"):
    m = C[k]; i0, i1 = E.index(0.94), E.index(0.99)          # (0.94-0.99 stands in for the study's 0.95-0.99)
    sref = m[0, i0:i1].sum() / m[:, i0:i1].sum(); mean_age = sref / ((1 - sref) * (math.log(2) / 1.6))
    its = [(mm, rr) for kk, mm, rr in ITEM.values() if kk == k.split(",")[0] and rr.sum() >= 50 and 0 < rr[0] < rr.sum()]
    print(f"\n{k}: {int(m.sum()):,} single-unit rows; at 0.94-0.99 of fair {sref:.1%} already sold at first sight (first reading at a mean age of {mean_age:.1f} h)")
    print("  price / fair | rows | already sold | middle hours to sell | speed against 0.97-0.98 | same items: speed against their own 0.95-0.99 (items)")
    j2 = E.index(0.97); s2 = m[0, j2] / m[:, j2].sum(); h2 = s2 / (1 - s2)
    for j in range(len(E) - 1):
        n = m[:, j].sum()
        if n < 200: continue
        sh = m[0, j] / n; rel = []
        for mm, rr in its:
            if mm[:, j].sum() >= 20 and 0 < mm[0, j] < mm[:, j].sum():
                a, b = mm[0, j] / mm[:, j].sum(), rr[0] / rr.sum(); rel.append((a / (1 - a)) / (b / (1 - b)))
        print(f"  {E[j]:.3f}-{E[j + 1]:.3f} | {int(n):>8,} | {sh:5.1%} | {hours(sh, mean_age):5.1f} | x {(sh / (1 - sh)) / h2:4.2f} | " + (f"x {np.median(rel):4.2f} ({len(rel)})" if len(rel) >= 5 else "-"))

# the price that is worth most: 0.97 x r x fair less what the hours cost, our own mean hours at 0.98 (our_sell_speed.py)
# scaled by the speeds above; a slot-hour 500 (two accounts, a store each) or 2,060 (one account)
OURS = {"stat scrolls": 2.4, "NX": 3.4, "Etc": 2.4}
print("\nbest price / fair by the item's fair (and what it adds a lot over 0.97-0.98), prices up to 1.04")
for mu, lab in ((500, "two accounts, a store each"), (2060, "one account")):
    for k in ("stat scrolls", "NX", "Etc"):
        m = C[k]; j2 = E.index(0.97); s2 = m[0, j2] / m[:, j2].sum(); h2 = s2 / (1 - s2); row = []
        for F in (5e3, 20e3, 50e3, 100e3, 300e3, 1e6):
            v = {}
            for j in range(E.index(0.94), E.index(1.04)):
                sh = m[0, j] / m[:, j].sum(); v[(E[j], E[j + 1])] = 0.97 * (E[j] + E[j + 1]) / 2 * F - mu * OURS[k] * h2 / (sh / (1 - sh))
            b = max(v, key=v.get); row.append(f"{F / 1e3:,.0f}k: {b[0]:.3f}-{b[1]:.3f} (+{v[b] - v[(0.97, 0.98)]:,.0f})")
        print(f"  {lab:27s} {k:12s} " + " | ".join(row))

"""An equipment copy that isn't selling: how long to wait before cutting its price, and to what (owner, 2026-11-27: "if an
equip isn't selling, how long we should wait before listing it at the lower of lowest offer seen or fair or some sort of
prev identical sale ... a simple and good generalization for all items like that").

Every equipment copy other sellers listed (central.db listings with a serial; one episode = one seller's listing of one
copy, from its first sighting to its sale or its last sighting), priced from 3+ identical sales (the lean state's fair at
its first listing), fair 40k+:
  1. the chance it sells in each day since it was first listed, by its first price / fair and by how often its group
     sells (actuarial: at risk = unsold and still seen at the day's start);
  2. copies still unsold after a day: those whose seller cut the price 10%+ against those kept, what share sold in the
     next 2 days and at what price / fair.
    python eq_q.py <state.db>"""
import collections, math, sqlite3, sys
from datetime import datetime
import numpy as np

H = 3600.0
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
key = lambda s: s[6:] if s.startswith("000000") else s[:10]
equip = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category='Equip' AND is_cash=0")}
fair0, cellof = {}, {}
for item, cell, serial, seller, f, ns in st.execute("SELECT item, cell, serial, seller, fair, ns FROM e_copy WHERE fair IS NOT NULL AND ns >= 3"):
    fair0.setdefault((item, serial, seller), 10 ** f); cellof[(item, serial)] = cell
rate = collections.Counter((item, cell) for item, cell in st.execute("SELECT item, cell FROM e_sale"))
t_lo, t_hi = st.execute("SELECT MIN(t), MAX(t) FROM e_sale").fetchone()
span_d = (t_hi - t_lo) / 86400e3
ep = {}   # (item, serial, seller) -> [t0, t_last_unsold, t_sold, p0, [(t, price)], sold_price]
q = ("SELECT l.item_id, l.serial, s.seller, s.scanned_at, l.price, l.sold FROM listings l JOIN scans s ON s.id = l.scan_id "
     "WHERE l.serial IS NOT NULL")
for item, serial, seller, at, price, sold in db.execute(q):
    if item not in equip or not price:
        continue
    k = (item, key(serial), seller)
    if k not in fair0:
        continue
    t = datetime.fromisoformat(at).timestamp()
    e = ep.get(k)
    if e is None:
        e = ep[k] = [t, t, None, price, [], None]
    e[0] = min(e[0], t)
    if sold:
        if e[2] is None or t < e[2]:
            e[2], e[5] = t, price
    else:
        e[1] = max(e[1], t)
        e[4].append((t, price))
end = max(e[1] for e in ep.values())
rows = []
for (item, ser, seller), (t0, tl, ts, p0, path, sp) in ep.items():
    f = fair0[(item, ser, seller)]
    if f < 40_000 or t0 > end - 4 * 86400:   # (4 days left to follow it)
        continue
    path.sort()
    p_first = path[0][1] if path else p0
    rows.append(dict(f=f, r0=p_first / f, t0=t0, tl=tl, ts=ts, sp=sp, path=path, g=(item, cellof.get((item, ser))), seller=seller,
                     p0=p_first, rate=rate[(item, cellof.get((item, ser)))] / span_d))
print(f"{len(rows):,} listed copies (fair 40k+, 3+ identical sales), {sum(r['ts'] is not None for r in rows):,} seen sold; "
      f"data to {datetime.fromtimestamp(end):%m-%d %H:%M}")
DAYS = [(0, 1), (1, 2), (2, 3), (3, 5)]


def hazard(sub):
    out = []
    for a, b in DAYS:
        at_risk = ev = 0.0
        for r in sub:
            A, B = r["t0"] + a * 86400, r["t0"] + b * 86400
            if r["ts"] is not None and r["ts"] < A:
                continue
            if r["ts"] is None and r["tl"] < A:
                continue
            if r["ts"] is not None and r["ts"] < B:
                at_risk += 1; ev += 1
            else:
                at_risk += 1 if (r["ts"] is not None or r["tl"] >= B) else 0.5   # (seen to its end, or half)
        out.append((ev / at_risk if at_risk else float("nan"), int(at_risk)))
    return out


print("\n1. CHANCE OF SELLING IN EACH DAY SINCE FIRST LISTED (copies still unsold and still up at that day's start)")
print("   group           first price/fair   copies |  day 1        day 2        day 3        days 4-5 (per day)")
for gname, lo, hi in (("sells <0.5/day", 0, 0.5), ("0.5-2/day", 0.5, 2), ("2-10/day", 2, 10), ("10+/day", 10, 1e9)):
    for pname, a, b in (("under 0.9", 0, 0.9), ("0.9-1.1", 0.9, 1.1), ("1.1-1.5", 1.1, 1.5), ("1.5+", 1.5, 1e9)):
        sub = [r for r in rows if lo <= r["rate"] < hi and a <= r["r0"] < b]
        if len(sub) < 40:
            continue
        hz = hazard(sub)
        cells = "  ".join(f"{(h if i < 3 else 1 - (1 - h) ** 0.5) * 100:5.1f}% ({n:5d})" for i, (h, n) in enumerate(hz))
        print(f"   {gname:15s} {pname:10s} {len(sub):12,d} | {cells}")

print("\n2. UNSOLD AFTER A DAY (still up): price cut 10%+ in the next 12 h, or kept; what sold in the 2 days after")
print("   group           first price/fair  | kept: copies, sold, sold at /fair   | cut: copies, sold, sold at /fair, cut to /fair")
for gname, lo, hi in (("sells <0.5/day", 0, 0.5), ("0.5-2/day", 0.5, 2), ("2+/day", 2, 1e9)):
    for pname, a, b in (("0.9-1.1", 0.9, 1.1), ("1.1-1.5", 1.1, 1.5), ("1.5+", 1.5, 1e9)):
        kept, cut = [], []
        for r in rows:
            if not (lo <= r["rate"] < hi and a <= r["r0"] < b):
                continue
            T = r["t0"] + 86400
            if (r["ts"] is not None and r["ts"] < T) or (r["ts"] is None and r["tl"] < T + 2 * 86400):
                continue   # (sold in day 1, or not followed 2 more days)
            before = [p for t, p in r["path"] if t <= T]
            after = [p for t, p in r["path"] if T < t <= T + 12 * H]
            if not before:
                continue
            sold = r["ts"] is not None and r["ts"] < T + 2 * 86400
            new = min(after) if after else before[-1]
            (cut if new <= 0.9 * before[-1] else kept).append((sold, (r["sp"] or 0) / r["f"], new / r["f"]))
        if len(kept) + len(cut) < 30:
            continue
        sk = [x for x in kept if x[0]]; sc = [x for x in cut if x[0]]
        print(f"   {gname:15s} {pname:10s}        | {len(kept):5d} {100 * len(sk) / max(len(kept), 1):5.1f}%  "
              f"{np.median([x[1] for x in sk]) if sk else float('nan'):.2f}"
              f"            | {len(cut):5d} {100 * len(sc) / max(len(cut), 1):5.1f}%  {np.median([x[1] for x in sc]) if sc else float('nan'):.2f}"
              f"  {np.median([x[2] for x in cut]) if cut else float('nan'):.2f}")

# 3. Against the cheapest identical copy another seller had up when it was first listed
by_g = collections.defaultdict(list)
for (item, ser, seller), (t0, tl, ts, p0, path, sp) in ep.items():
    by_g[(item, cellof.get((item, ser)))].append((t0, ts if ts is not None else tl, seller, path))
for r in rows:
    others = [min([p for t, p in path if t <= r["t0"]] or [1e18]) for t0, t_end, sel, path in by_g[r["g"]]
              if sel != r["seller"] and t0 <= r["t0"] <= t_end]
    r["c"] = min(others) if others and min(others) < 1e17 else None
print("\n3. CHANCE OF SELLING IN EACH DAY, BY FIRST PRICE AGAINST THE CHEAPEST IDENTICAL COPY OTHERS HAD UP THEN")
print("   group           price / cheapest other     copies |  day 1        day 2        day 3        days 4-5 (per day)")
for gname, lo, hi in (("sells <2/day", 0, 2), ("2+/day", 2, 1e9)):
    for pname, a, b in (("no other copy up", None, None), ("at or under it", 0, 1.0001), ("1-1.2x", 1.0001, 1.2),
                        ("1.2-1.5x", 1.2, 1.5), ("1.5x+", 1.5, 1e9)):
        sub = [r for r in rows if lo <= r["rate"] < hi and 0.7 <= r["r0"] < 1.5 and
               ((r["c"] is None) if a is None else (r["c"] is not None and a <= r["p0"] / r["c"] < b))]
        if len(sub) < 40:
            continue
        hz = hazard(sub)
        cells = "  ".join(f"{(h if i < 3 else 1 - (1 - h) ** 0.5) * 100:5.1f}% ({n:5d})" for i, (h, n) in enumerate(hz))
        print(f"   {gname:15s} {pname:22s} {len(sub):8,d} | {cells}")

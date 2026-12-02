"""Is "the store sells 0.25 of an item's daily volume" what our own store did? (owner, 2026-12-01: "we need to assess if
this is an accurate measurement of sales ... maybe all our items can sell faster"). Per real lot: units / (days x the
item's daily volume), on the wall clock and on the hours the store was open (store_closed.jsonl's spans); whether hours
to sell grow with units / volume at all (the model says in proportion: slope 1); the cheapest fair the proposed pairs
buy; what the C floors cost; and the proposed pairs replayed at the measured speeds.

    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python sell_rate_check.py <repo> <cache dir> <equipment scratch> <lean state.db folder>
"""
import json, time
from datetime import datetime, timedelta, timezone
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB
SS = TB.SS

CST = timezone(timedelta(hours=-6))
ts = lambda s: datetime.fromisoformat(s).replace(tzinfo=CST).timestamp()
SP = np.array(sorted((ts(r["opened_at"]), ts(r["closed_at"])) for r in map(json.loads, open(SS.L + "/store_closed.jsonl")) if r.get("opened_at") and r.get("closed_at")))
SP = SP[SP[:, 1] > SP[:, 0]]
open_s = lambda lo, hi: float(np.clip(np.minimum(SP[:, 1], hi) - np.maximum(SP[:, 0], lo), 0, None).sum())
print(f"store open {open_s(SP[0, 0], SP[-1, 1]) / (SP[-1, 1] - SP[0, 0]):.0%} of the time, {datetime.fromtimestamp(SP[0, 0], CST):%m-%d %H:%M} to {datetime.fromtimestamp(SP[-1, 1], CST):%m-%d %H:%M} ({len(SP)} openings)")

rows = {"stackable": [], "NX piece": [], "equip piece": []}
for b in SS.buys:
    if b["kind"] not in rows or b["left"] or not b["sold"] or any(h == "NPC" for h, *_ in b["sold"]): continue
    t1 = max(x[3] for x in b["sold"])
    if b["kind"] == "equip piece":
        r = SS.st_.execute("SELECT ns FROM e_copy WHERE item = ? AND seller = ? AND abs(price - ?) < 1 AND t <= ? ORDER BY t DESC LIMIT 1", (b["item_id"], b.get("seller"), b["price_each"], b["t"] * 1000 + 600e3)).fetchone()
        v = r[0] / SS.TAU if r and r[0] else 0
    else:
        v = float(SS.volume(str(b["item_id"]), np.array([b["t"] / 86400 + 2440587.5]))[0])
    if v > 0: rows[b["kind"]].append((b["units"], max(t1 - b["t"], 300) / 3600, max(open_s(b["t"], t1), 300) / 3600, v))
q = lambda x: f"{np.quantile(x, .25):.2f} / {np.median(x):.2f} / {np.quantile(x, .75):.2f}"
print("\nour real lots (quarter / middle / three quarters): hours buy to sold | of them the store open | share of daily volume a day, wall clock | the same, store open | slope of log hours on log(units / volume), open hours")
MEAS = {}
for k, r in rows.items():
    u, hw, ho, v = np.array(r).T
    sw, so = u / (hw / 24 * v), u / (ho / 24 * v); MEAS[k] = float(np.median(so))
    x, y = np.log(u / v), np.log(ho); sl = np.polyfit(x, y, 1)[0]; r2 = np.corrcoef(x, y)[0, 1] ** 2
    print(f"  {k:12s} {len(u):3d} lots | {q(hw)} | {q(ho)} | {q(sw)} | {q(so)} | slope {sl:.2f}, r2 {r2:.2f}")
    print(f"      the replay's hours for the same lots at {'3.0' if k == 'equip piece' else '0.25'}: {q(u / ((3.0 if k == 'equip piece' else 0.25) * v) * 24)}")
    lo, hi = np.quantile(v, [1 / 3, 2 / 3]); med = lambda m: f"{np.median(ho[m]):.2f} h ({m.sum()})" if m.any() else "-"
    print(f"      units a lot: middle {np.median(u):.0f}, three quarters {np.quantile(u, .75):.0f}, most {u.max():.0f}; open hours to sell by the item's volume: low third {med(v <= lo)}, middle {med((v > lo) & (v <= hi))}, high {med(v > hi)}; by units: 1 {med(u == 1)}, 2-5 {med((u > 1) & (u <= 5))}, 6+ {med(u > 5)}")

ONE = {0: (8, 2000), 1: (2, 2345), 2: (1, 1745), 3: (2, 8000)}; TWO = {0: (10, 1500), 1: (8, 750), 2: (0, 500), 3: (1, 4000)}
LIVE_MIN = (10_000, 40_000, 10_000, 60_000); end = TB.DAYS * 1440
print("\nthe cheapest fair the proposed pairs buy (no least fair in the rule): lowest | 5% of buys under | buys under live's least fair, their share of the kind's buys and of its profit if sold")
for lab, par in (("one account", ONE), ("two accounts", TWO)):
    for ki in range(4):
        seen, f, g = set(), [], []
        for t, k, key, u, ug, pc, v, ft, nn, cid, lv, tab, lim, fcut in TB.C2:
            if k != ki or t > end or (cid >= 0 and cid in seen): continue
            a, c = par[ki]
            if u * (0.8 * ft * (nn / (nn + a) if nn + a > 0 else 1.0) - pc) >= c:
                seen.add(cid); f.append(fcut); g.append(u * ug)
        f, g = np.array(f), np.array(g); low = f < LIVE_MIN[ki]
        print(f"  {lab:12s} {TB.KINDS[ki][:12]:12s} {len(f):5d} buys | {f.min():9,.0f} | {np.quantile(f, .05):9,.0f} | under {LIVE_MIN[ki]:,}: {low.sum()} ({low.mean():.0%} of buys, {g[low].sum() / g.sum():.0%} of profit, {FC.M(g[low].sum())})")

t0 = time.time(); base1 = TB.sim(ONE, accounts=1); dt = time.time() - t0
line = lambda lab, r: print(f"  {lab:58s} gained {FC.M(r['earned'])}, unsold {r['left'] / 1e6:.2f}M, {sum(r['nb']) / TB.DAYS:.0f} buys a day, bag slots {r['avg'].sum(1).max():.0f} average | {max(r['pk_all']):.0f} peak, store {r['used']:.1f} of 18")
print(f"\nthe C floor, one account (a replay takes {dt:.1f} s): NX and Etc sit on their floors (2,345 and 1,745)")
line("proposed", base1)
for lab, ch in (("NX C 1,500", {1: (2, 1500)}), ("NX C 750", {1: (2, 750)}), ("Etc C 500", {2: (1, 500)}), ("NX C 750 and Etc C 500", {1: (2, 750), 2: (1, 500)})):
    line(lab, TB.sim({**ONE, **ch}, accounts=1))

# the measured speeds: the share of its volume a day an item sells while the store is open (Etc: the scrolls', no sales of our own yet)
f = {0: MEAS["stackable"] / TB.PHI, 1: MEAS["NX piece"] / TB.PHI, 2: MEAS["stackable"] / TB.PHI, 3: MEAS["equip piece"] / TB.EQ_RATE}
print(f"\nthe same pairs at the measured speeds (scrolls and Etc {MEAS['stackable']:.2f}, NX {MEAS['NX piece']:.2f}, equipment {MEAS['equip piece']:.1f} of their volume a day while the store is open)")
keep = TB.C2[:]
TB.C2[:] = [x[:6] + (x[6] * f[x[1]],) + x[7:] for x in keep]
for lab, par, acc in (("one account, proposed", ONE, 1), ("two accounts, proposed", TWO, 2), ("two accounts, A 0 C 0 (everything at or under 0.80)", {k: (0, 0) for k in range(4)}, 2)):
    line(lab, TB.sim(par, accounts=acc))
line("one account, live", TB.sim(None, live=True, accounts=1))
WALL = {0: 0.13 / TB.PHI, 1: 0.33 / TB.PHI, 2: 0.13 / TB.PHI, 3: 2.99 / TB.EQ_RATE}      # (the wall-clock shares: the real store, open 53% of the time)
TB.C2[:] = [x[:6] + (x[6] * WALL[x[1]],) + x[7:] for x in keep]
line("one account, proposed, the store open as little as ours (53%)", TB.sim(ONE, accounts=1)); line("one account, live, the same", TB.sim(None, live=True, accounts=1))
TB.C2[:] = keep
line("at 0.25 / 3.0 for comparison: two accounts, A 0 C 0", TB.sim({k: (0, 0) for k in range(4)}, accounts=2))

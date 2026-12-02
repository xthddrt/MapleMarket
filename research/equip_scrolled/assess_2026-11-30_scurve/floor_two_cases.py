"""The floor on C at a list price of MM_SELL x fair (default 0.99), for the owner's two cases (2026-12-01):
  one account    "you have to relist after each buy and you have to close shop each time to go buy and per slot opportunity
                 cost of selling": floor = the trip (the store down and restarting) + the slot the lot holds
  two accounts   "two accounts who function as buyer an seller. so they functionally remove the cost of buy trips and store
                 setup time as cost. but the per slot listing cost is still real and the same": floor = the slot only

    <repo>/.venv-research/bin/python floor_two_cases.py [<the buyer's logs folder>]

floor_cost.py's measure (a slot-hour costs the share of the time 18+ lots are held x what the weakest quarter of our lots
earns an hour held), carried from our real 2%-under sales to the new price: a lot is held longer by how much slower the
market's rows sell at 0.98-0.99 than at 0.97-0.98 (speed_by_price.py: scrolls x 1/0.95, NX x 1/0.92; equipment taken
as scrolls'), earns MM_SELL / 0.98 of what it got, and the share of the time the store is full comes from replaying the
real buys with those longer holds (two_stores.py's replay, set to today's 29%).
"""
import contextlib, io, json, os, runpy, sys
from datetime import datetime
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
L = sys.argv[1] if len(sys.argv) > 1 else "/home/bob/MapleMarket-4/logs"
SELL = float(os.environ.get("MM_SELL", "0.99"))
SLOW = {0.98: {}, 0.99: {"stackable": 1 / 0.95, "NX piece": 1 / 0.92, "equip piece": 1 / 0.95},
        1.0: {"stackable": 1 / 0.91, "NX piece": 1 / 0.63, "equip piece": 1 / 0.88}}[SELL]
slow = lambda k: SLOW.get(k, 1.0)
sys.argv = sys.argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(HERE, "real_losers.py"))["buys"]
t0, t1 = buys[0]["t"], max(b["t"] for b in buys)
SLOTS, TRIP_MIN, DT, SELLING_NOW, FULL_NOW = 18, 3.3, 60.0, 0.40, 0.29
done = [b for b in buys if b["left"] == 0 and b["sold"] and not any(h == "NPC" for h, *_ in b["sold"])]
hold = lambda b: (max(s[3] for s in b["sold"]) - b["t"]) / 3600
med = {k: float(np.median([hold(b) for b in done if b["kind"] == k])) for k in ("stackable", "NX piece", "equip piece")}
lots = sorted((b["t"], (hold(b) if b["left"] == 0 and b["sold"] else (t1 - b["t"]) / 3600 + med.get(b["kind"], 1.0)) * SELLING_NOW, slow(b["kind"])) for b in buys)

def replay(rho, slowed):
    acc, down, i, full, n = [], 0.0, 0, 0, 0
    for t in np.arange(t0, t1, DT):
        while i < len(lots) and lots[i][0] <= t:
            acc.append(lots[i][1] * (lots[i][2] if slowed else 1.0)); down = TRIP_MIN * 60; i += 1
        if down > 0: down -= DT
        else: acc = [x - DT / 3600 * rho for x in acc[:SLOTS]] + acc[SLOTS:]; acc = [x for x in acc if x > 0]
        full += len(acc) >= SLOTS; n += 1
    return full / n

rho = min((abs(replay(r, False) - FULL_NOW), r) for r in (0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 1.0))[1]
full = replay(rho, True) if SLOW else FULL_NOW
weak = float(np.quantile([(b["got"] * SELL / 0.98 - b["units"] * b["price_each"]) / max(hold(b) * slow(b["kind"]), 0.05) for b in done], .25))
hour = full * weak; trip = hour * SLOTS * TRIP_MIN / 60
print(f"list price {SELL:g} x fair: lots held " + (", ".join(f"{k} x {v:.2f}" for k, v in SLOW.items()) or "as now") + f"; the store full {full:.0%} of the time (today {FULL_NOW:.0%}); the weakest quarter earns {weak:,.0f} a lot-hour")
print(f"a slot-hour costs {hour:,.0f}; a trip stops 18 slots {TRIP_MIN} min: {trip:,.0f}")
print("kind | hours held | the slot | ONE ACCOUNT: trip + slot | TWO ACCOUNTS: the slot only")
for lab, k in (("stat scrolls, Etc", "stackable"), ("NX", "NX piece"), ("equipment", "equip piece")):
    h = float(np.mean([hold(b) for b in done if b["kind"] == k])) * slow(k)
    print(f"  {lab:17s} | {h:4.1f} | {hour * h:>7,.0f} | {trip + hour * h:>7,.0f} | {hour * h:>7,.0f}")

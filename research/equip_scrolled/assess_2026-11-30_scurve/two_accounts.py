"""The floor cost of a buy with TWO accounts that take turns: one stands as the store, the other serves every buy order,
and they swap (owner, 2026-12-01: "say there is actually two accounts ... one buy all the buy order for a while then one
store set up and the other swap. what will be the C cost for buy trips and store listing cost then").

    <repo>/.venv-research/bin/python two_accounts.py [<the buyer's logs folder>]

What changes against one account (floor_cost.py):
  the trip   no store closes for it. It costs the buyer's time only: another order that comes while it is away waits.
  the slot   the store stands all the time it is online, with no restart after every buy, so the same lots clear faster
             and 18+ lots are on the selling account less often. A slot-hour still costs (share of the time the seller
             has 18+ lots) x (what the weakest quarter of our lots earns an hour held).
  the swap   new: the store is gone for the minutes of closing one and opening the other, once a turn, not once a buy;
             and a lot bought waits in the buyer's bag until its account is the store.
The replay: the real buys at their real times; each lot needs the selling time it really took (hours held x the 40% of
the clock the one account's store was up and selling); the store sells 16 h in 24 (the login limit). The accounts swap
when the buyer's bag would fill at least SWAP more of the 18 slots than the seller's stock does; a swap takes SWAP_MIN
minutes. "one store": the same replay with every lot on one always-standing store (no swap), the best two accounts could do.
shortcut: lots are listed first come first served and need the time they needed in the one-account store (which waited
for slots 29% of the time, so the need is on the high side); upgrade with the store's real listing order.
"""
import contextlib, io, os, runpy, sys
import numpy as np

L = sys.argv[1] if len(sys.argv) > 1 else "/home/bob/MapleMarket-4/logs"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = sys.argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(HERE, "real_losers.py"))["buys"]
t0, t1 = buys[0]["t"], max(b["t"] for b in buys)
SELLING_NOW, ONLINE, SLOTS, SWAP_MIN, DT = 0.40, 16 / 24, 18, 5.0, 60.0
FULL_NOW, WEAK = 0.29, 7103.0                       # floor_cost.py: 18+ lots held 29% of the time; the weakest quarter's profit a lot-hour
SLOT_NOW = {"stat scrolls, Etc": 2.4, "NX": 3.4, "equipment": 7.0}   # mean hours a lot is held now
med = {k: float(np.median([(max(s[3] for s in b["sold"]) - b["t"]) / 3600 for b in buys if b["kind"] == k and b["left"] == 0 and b["sold"]])) for k in ("stackable", "NX piece", "equip piece")}
lots = sorted((b["t"], ((max(s[3] for s in b["sold"]) - b["t"]) / 3600 if b["left"] == 0 and b["sold"] else (t1 - b["t"]) / 3600 + med.get(b["kind"], 1.0)) * SELLING_NOW)
              for b in buys)


def replay(swap_at, one_store=False):
    seller, buyer, i, down, swaps = [], [], 0, 0.0, 0
    full = n = 0; held = []; waits = []
    for t in np.arange(t0, t1, DT):
        while i < len(lots) and lots[i][0] <= t:
            (seller if one_store else buyer).append([lots[i][1], lots[i][0]]); i += 1
        if down > 0:
            down -= DT
        else:
            for x in seller[:SLOTS]:
                x[0] -= DT / 3600 * ONLINE
            for x in [x for x in seller[:SLOTS] if x[0] <= 0]:
                waits.append((t - x[1]) / 3600)
            seller = [x for x in seller if x[0] > 0]
            if min(SLOTS, len(buyer)) - min(SLOTS, len(seller)) >= swap_at:
                seller, buyer, down, swaps = buyer, seller, SWAP_MIN * 60, swaps + 1
        n += 1; full += len(seller) >= SLOTS; held.append(len(seller) + len(buyer))
    return full / n, swaps, float(np.mean(held)), float(np.mean(waits)), len(waits)


days = (t1 - t0) / 86400
print(f"{len(lots)} real buys over {days:.1f} days ({len(lots) / days:.0f} a day); one account now: 18+ lots held {FULL_NOW:.0%} of the time, a lot held {np.mean([w for w in SLOT_NOW.values()]):.1f} h on average")
print("swap when it fills ... more slots | swaps a day | hours a turn | seller has 18+ lots | lots held, both accounts | hours from buy to sale")
f1, _, h1, w1, s1 = replay(99, True)
print(f"  one store, no swap     |   0.0 |     - | {f1:5.1%} | {h1:5.1f} | {w1:4.1f}  ({s1} sold)")
res = {}
for k in (2, 4, 6, 9):
    f, sw, h, w, sold = replay(k); res[k] = f
    print(f"  {k:2d} or more             | {sw / days:5.1f} | {24 * days / max(sw, 1):5.1f} | {f:5.1%} | {h:5.1f} | {w:4.1f}  ({sold} sold)")
PICK = 4
f = res[PICK]
# the buyer's time: another order that comes while it is on a trip waits
rate_h = len(lots) / (days * 24 * ONLINE); trip_s = 20.0; lost = 46 / 597; react_s = 60.0; profit = 49.0e6 / 551
trip = rate_h * trip_s / 3600 * (lost * (trip_s / 2) / react_s) * profit
swap = f * WEAK * SLOTS * SWAP_MIN / 60 / (len(lots) / max(replay(PICK)[1], 1))
print(f"\nthe trip: {rate_h:.1f} orders an hour online x a {trip_s:.0f} s trip = {rate_h * trip_s / 3600:.1%} chance another order waits, half a trip on average; orders lost to others now {lost:.1%} over about {react_s:.0f} s"
      f" -> {trip:,.0f} mesos a buy;  the swap, shared by a turn's buys: {swap:,.0f}")
print(f"a slot-hour: {f:.1%} x {WEAK:,.0f} = {f * WEAK:,.0f} (one account: {FULL_NOW * WEAK:,.0f})")
for lab, h in SLOT_NOW.items():
    print(f"  {lab:17s}: slot {f * WEAK * h:>6,.0f} + trip and swap {trip + swap:,.0f} = FLOOR {f * WEAK * h + trip + swap:>6,.0f}   (one account: {FULL_NOW * WEAK * (h + 1.0):,.0f})")

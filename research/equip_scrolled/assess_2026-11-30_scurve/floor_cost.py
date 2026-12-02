"""The least a buy must bring: what it costs us to make it and hold it (owner, 2026-12-01: "the floor is cost of the trip to
go buy it and the cost of listing it and holding a slot up ... first estimate what is the true floor opportunity cost").

    <repo>/.venv-research/bin/python floor_cost.py [<the buyer's logs folder>]

From the buyer's own logs (buys.jsonl, store_sales.jsonl, store_closed.jsonl, matched as real_losers.py does). A buy uses
two things the one account has only so much of: the store's selling time (it closes for the trip, and sells next to nothing
in the first 2 minutes after it opens again) and one of its 18 slots until the lot is sold. Neither costs anything while
the store has free slots: the sale just comes minutes later. They cost when the store is full and another lot waits, so

    floor = (share of the time 18+ lots are held) x (what the weakest quarter of our lots earns an hour held)
            x (the hours the lot holds its slot + the slot-hours the trip stops: 18 slots x the minutes down and restarting)

shortcut: the hours held run from the buy, not the listing (no listing time is logged), and Etc lots take scrolls' (13
real buys); upgrade when store.py logs a listing's time.
"""
import contextlib, io, json, os, runpy, sys
from datetime import datetime
import numpy as np

L = sys.argv[1] if len(sys.argv) > 1 else "/home/bob/MapleMarket-4/logs"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = sys.argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(HERE, "real_losers.py"))["buys"]
ts = lambda s: datetime.fromisoformat(s[:19]).timestamp()
t0, t1 = buys[0]["t"], max(b["t"] for b in buys)
ses = sorted((ts(r["opened_at"]), ts(r["closed_at"])) for r in map(json.loads, open(L + "/store_closed.jsonl")) if r.get("opened_at") and r.get("closed_at"))
opens, closes = [a for a, b in ses], [b for a, b in ses]
down = []
for b in buys:                                      # the store's time down around each buy
    c = [x for x in closes if x <= b["t"]]; o = [x for x in opens if x >= b["t"]]
    if c and o and o[0] - c[-1] < 900: down.append(o[0] - c[-1])
down = np.array(down)
RESTART_MIN = 2.0                                   # (sales an hour standing: 0.3 in a session's first minute, 1.6 in its second, 7-9 from then on)
ev = [(b["t"], max(s[3] for s in b["sold"]), b) for b in buys if b["left"] == 0 and b["sold"]]
held = np.array([sum(1 for b in buys if b["t"] <= t < (max((s[3] for s in b["sold"]), default=t1) if b["left"] == 0 else t1)) for t in np.arange(t0, t1, 600)])
full = float((held >= 18).mean())
rate = np.array([(b["got"] - b["units"] * b["price_each"]) / max((z - a) / 3600, 0.05) for a, z, b in ev])
weak = float(np.quantile(rate, .25))
trip_h = 18 * (down.mean() / 60 + RESTART_MIN) / 60
print(f"{len(buys)} real buys over {(t1 - t0) / 86400:.1f} days; lots held: mean {held.mean():.1f} of 18 slots, 18 or more {full:.0%} of the time")
print(f"store down around a buy: middle {np.median(down):.0f} s, mean {down.mean():.0f} s; with {RESTART_MIN:g} min to sell again, a trip stops 18 slots for {down.mean() / 60 + RESTART_MIN:.1f} min = {trip_h:.2f} slot-hours")
print(f"profit a lot earns an hour held: weakest quarter {weak:,.0f}, middle {np.median(rate):,.0f}, mean over all lot-hours {sum((b['got'] - b['units'] * b['price_each']) for a, z, b in ev) / sum((z - a) / 3600 for a, z, b in ev):,.0f}")
print(f"a slot-hour's cost: {full:.0%} x {weak:,.0f} = {full * weak:,.0f}; the trip: {full * weak * trip_h:,.0f}")
for kind, lab in (("stackable", "stat scrolls, Etc"), ("NX piece", "NX"), ("equip piece", "equipment")):
    h = np.array([(z - a) / 3600 for a, z, b in ev if b["kind"] == kind])
    print(f"  {lab:17s}: {len(h):3d} lots; hours held: middle {np.median(h):.1f}, mean {h.mean():.1f} -> slot {full * weak * h.mean():>7,.0f} + trip {full * weak * trip_h:,.0f} = FLOOR {full * weak * (h.mean() + trip_h):>7,.0f}")

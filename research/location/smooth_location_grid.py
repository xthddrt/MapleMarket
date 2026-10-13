"""Our store's location factor table (owner, 2026-10-13: "i want nx and scrolls together smoothed table ... save this
table and use it for store pricing. when we sell"): from location_by_group.py's output (the channel and room premium
vs fair of NX and stat-scroll sales together, shrunk), the channel effects smoothed by a x exp(-(channel - 1) / tau) + c
(weighted by sales: location_premium.smooth_channel's form), the room effects as fitted; factor(channel, room) =
10^(smoothed channel + room). store.sell_price lists at fair x the factor of where the store is (store.location_factor).

    .venv-research/Scripts/python.exe research/location/smooth_location_grid.py \
        [research/location/results/location_by_group_2026-10-13.txt]
Writes research/location/store_location_factors.json (committed)."""
import json
import os
import sys
import time

import numpy as np
from scipy.optimize import curve_fit

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results", "location_by_group_2026-10-13.txt")
OUT = os.path.join(HERE, "store_location_factors.json")
COL, NCOL = 3, 6   # the table's "scrolls+NX" column and its sales count (after the index column)


def block(text, head):
    lines = text.split(head)[1].split("===")[0].splitlines()
    return np.array([list(map(float, l.split())) for l in lines if l.strip()[:1].isdigit()])


text = open(SRC, encoding="utf-8").read()
ch, rm = block(text, "=== channel premium"), block(text, "=== room premium")
f = lambda x, a, tau, c: a * np.exp(-(x - 1) / tau) + c
x, y, w = ch[:, 0], np.log10(1 + ch[:, COL] / 100), np.sqrt(ch[:, NCOL])
p, _ = curve_fit(f, x, y, p0=[0.05, 1.0, -0.01], sigma=1 / w, maxfev=20000, bounds=([-1, 0.1, -1], [1, 50, 1]))
chs = {int(c): float(f(c, *p)) for c in x}
rms = {int(r): float(np.log10(1 + v / 100)) for r, v in zip(rm[:, 0], rm[:, COL])}
out = {
    "made": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "from": os.path.relpath(SRC, os.path.dirname(os.path.dirname(HERE))).replace("\\", "/"),
    "sales": int(ch[:, NCOL].sum()),
    "what": "NX and stat scrolls together: price vs the market-wide fair by where the store is",
    "method": "channel premium smoothed: a x exp(-(channel - 1) / tau) + c (log10, weighted by sqrt(sales)); room premium "
              "as fitted (shrunk); factor = 10^(channel + room)",
    "smooth_channel_log10": {"a": round(float(p[0]), 5), "tau": round(float(p[1]), 4), "c": round(float(p[2]), 5)},
    "channel_log10": {str(c): round(v, 5) for c, v in chs.items()},
    "room_log10": {str(r): round(v, 5) for r, v in rms.items()},
    "factor": {str(c): {str(r): round(10 ** (cv + rv), 4) for r, rv in rms.items()} for c, cv in chs.items()},
    "use": "store.sell_price: fair x factor[channel][room] of where our store stands, rounded down to ...999 "
           "(buy_rule.store_price); location unknown: fair x (1 - store.SELL_DISCOUNT)",
}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1)
print(f"saved {OUT}: ch1 x room1 {out['factor']['1']['1']}, ch10 x room 9 {out['factor']['10']['9']}")

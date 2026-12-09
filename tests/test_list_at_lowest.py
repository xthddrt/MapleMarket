"""Steely listed at the higher of fair or the lowest offer (owner, 2026-12-08; OWNER_DECISIONS 110): the feed's low_ask
(research/lean/feed.low_asks: the cheapest quote point read in the last LOW_ASK_H hours) and store.plan's price on it.
And its selling stopped for now (owner, 2026-12-08 late; OWNER_DECISIONS 111): on the hold list, no store lists it; the
price rule is checked with that line taken out, as it will be when the owner lifts the stop.
Made-up state and stock. Prints each case and ends with "FAILURES: n"."""
import json
import math
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "research", "lean")]
import store  # noqa: E402
import trade_items  # noqa: E402

checks = []
STEELY = 2070005
H = 3_600_000
now = 1_800_000_000_000
st = sqlite3.connect(":memory:")
st.execute("CREATE TABLE quote (key TEXT PRIMARY KEY, pts TEXT, q REAL, n REAL, nt INTEGER)")
pts = [[now - 5 * H, 1, math.log10(9_000_000)],     # (old: out of the window)
       [now - 90 * 60_000, 2, math.log10(15_500_000)],
       [now - 10 * 60_000, 3, math.log10(16_000_000)]]
st.execute("INSERT INTO quote VALUES (?, ?, 0, 0, 0)", (str(STEELY), json.dumps(pts)))
import feed  # noqa: E402  (research/lean/feed.py)
checks.append(("the lowest offer of the last 2 h, not an older one", feed.low_asks(st, [STEELY, 2070004], now), {STEELY: 15_500_000}))
checks.append(("none in the last 2 h: no low_ask", feed.low_asks(st, [STEELY], now + 3 * H), {}))
checks.append(("Steely is on the list", STEELY in trade_items.LIST_AT_LOWEST, True))

store.STORE_LOCATION = os.path.join(tempfile.mkdtemp(), "store_location.json")
store._live_factors = lambda: None
store.traded_names = lambda: {"Steely Throwing Knives": STEELY}
store.SELL_NX = True
inv = {"use": [{"slot": 0, "name": "Steely Throwing Knives", "count": 1, "why": "ok", "item_id": STEELY}]}
buys = [{"outcome": "bought", "item_id": STEELY, "units": 1, "cost": 16_999_999}]


def price(row):
    chosen, notes = store.plan(inv, {STEELY: {"item_id": STEELY, **row}}, buys)
    return [e["price"] for e in chosen] or notes


# Selling stopped, for now (owner, 2026-12-08 late: "for now stop selling steelies"; OWNER_DECISIONS 111): Steely is on
# the hold list, so the plan lists none and says why; the other stars are not on it; the server's copy has the same ids.
# Take these checks out with the line in trade_items.HOLD_IDS when the owner lifts it.
import re  # noqa: E402
_src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read()
_server = {int(n) for n in re.findall(r"\d+", re.search(r"^HOLD_IDS = \{([^}]*)\}", _src, re.M).group(1))}
checks.append(("Steely's selling is stopped: on the hold list, the only star on it; central_server.HOLD_IDS has the same ids",
               (STEELY in trade_items.HOLD_IDS, [i for i in trade_items.HOLD_IDS if i // 10000 == 207], _server == set(trade_items.HOLD_IDS)),
               (True, [STEELY], True)))
checks.append(("stopped: the plan lists no Steely, whatever the feed says, and says why",
               price({"fair": 15_000_000, "low_ask": 15_555_555}), ["Steely Throwing Knives: held, not sold (the owner's hold list)"]))
_held = trade_items.HOLD_IDS.pop(STEELY)   # (the price rule below: as with the stop lifted)

checks.append(("lowest offer over fair: at the lowest offer, rounded down to 3 digits then 9s",
               price({"fair": 15_000_000, "low_ask": 15_555_555}), [15_499_999]))
checks.append(("lowest offer under fair: at fair", price({"fair": 15_000_000, "low_ask": 14_000_000}), [14_999_999]))
checks.append(("no lowest offer in the feed: at fair", price({"fair": 15_000_000}), [14_999_999]))
trade_items.HOLD_IDS[STEELY] = _held

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")

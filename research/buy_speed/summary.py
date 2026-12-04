"""The steps of a buy trip in seconds (trips.py's table): middle and 90th percentile, for trips at the usual buy pace
and at top speed, with and without our store to close first and a channel to change.
    python3 summary.py <trips.csv>"""
import csv, statistics, sys

R = list(csv.DictReader(open(sys.argv[1])))
f = lambda r, k: float(r[k]) if r[k] not in ("", None) else None
STEPS = [("seen -> claimed", "seen", "claimed", "a scraper saw it -> the server gave it to us"),
         ("claimed -> close", "claimed", "close", "-> our store's close asked"),
         ("close -> out", "close", "out", "-> out of our room (walk to its portal)"),
         ("out -> channel", "out", "channel", "-> the new channel loaded (Entrance, channel window, load)"),
         ("channel -> portal", "channel", "portal", "-> the room's portal taken (walk, climb)"),
         ("portal -> room", "portal", "room", "-> the room loaded (the game)"),
         ("room -> visit", "room", "visit", "-> the shop's visit asked (find the sign, double-click)"),
         ("visit -> list", "visit", "list", "-> its item list in (the server)"),
         ("list -> buy", "list", "buy", "-> our first buy asked (row, double-click, box, Enter)"),
         ("buy -> bought", "buy", "bought", "-> bought (the server)"),
         ("seen -> buy", "seen", "buy", "THE WHOLE TRIP: a scraper saw it -> our buy asked")]


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))]


def table(rows, title):
    print(f"\n{title}: {len(rows)} trips")
    print(f"  {'step':18} {'n':>4} {'middle':>7} {'90%':>6}   what")
    for lab, a, b, what in STEPS:
        v = [f(r, b) - f(r, a) for r in rows if f(r, a) is not None and f(r, b) is not None and f(r, b) >= f(r, a)]
        if v:
            print(f"  {lab:18} {len(v):4d} {statistics.median(v):7.2f} {q(v, 0.9):6.2f}   {what}")


table(R, "every trip")
table([r for r in R if r["top"] == "0"], "the usual buy pace (top 10% of people)")
table([r for r in R if r["top"] == "1"], "top speed (x 0.7: the fastest 0.1%), orders worth 100-200k+")
table([r for r in R if r["store"] == "1" and r["same_channel"] == "0"], "from our open store, another channel")

# the logs' own sub-steps
import re
SUB = [("channel window + double-click", r"window and double-click ([\d.]+)s"), ("channel loading", r"loading ([\d.]+)s"),
       ("to the floor", r"rushed in: floor ([\d.]+)s"), ("to the room's portal", r"the room's portal ([\d.]+)s"),
       ("view still", r"view still ([\d.]+)s"), ("shop open (sign click -> window)", r"open in ([\d.]+)s"),
       ("sign click -> at the row", r"at the row ([\d.]+)s"), ("row checked (from the page)", r"checked ([\d.]+)s"),
       ("double-clicked (from the page)", r"clicked ([\d.]+)s"), ("first box (from the page)", r"first box ([\d.]+)s"),
       ("bought seen (from the page)", r"bought seen ([\d.]+)s")]
for title, rows in (("usual pace", [r for r in R if r["top"] == "0"]), ("top speed", [r for r in R if r["top"] == "1"])):
    print(f"\nsub-steps from the logs, {title} ({len(rows)} trips): middle / 90%")
    for lab, rx in SUB:
        v = [float(m.group(1)) for r in rows for m in [re.search(rx, r["lines"])] if m]
        if v:
            print(f"  {lab:34} {len(v):4d} {statistics.median(v):6.2f} {q(v, 0.9):6.2f}")

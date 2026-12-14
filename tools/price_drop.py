"""Ask runners' stores for a price drop by hand, on a group of listings by fair (owner, 2026-12-14: "make it so i can
manually request a price drop at any time for any items by fair price grouping. so in future you can easily implement
it"; OWNER_DECISIONS 210). ONLY ON THE OWNER'S WORD, AND A ONE-OFF (owner, 2026-12-14: "its not automatic. its a one off
thing. and its something only i can decide"): a drop takes the stock held now (bought before this run) and nothing
bought later. It is kept in each checkout's store_drops.json (price_drops.py) until cleared or its --hours run out,
so every plan of that store takes it while that stock lasts; a quick relist is asked at once (tools/relist.py) unless
--no-relist.

    .venv/bin/python tools/price_drop.py 8 9 11 --kind equip --fair-max 250000 --down
                        every equipment copy of fair 250,000 or less at its 3 h price-down at once
    .venv/bin/python tools/price_drop.py 9 --kind NX --fair-min 1000000 --pct 10 --hours 24
                        NX of fair 1M or more listed 10% under fair, for a day
    .venv/bin/python tools/price_drop.py 9 --kind any --fair-max 50000 --pct 5 --why "the owner's words"
    .venv/bin/python tools/price_drop.py 8 9 11 --list
    .venv/bin/python tools/price_drop.py 9 --clear 3          (or --clear all)

--kind: equip, NX, stars, use (the Use tab: stat scrolls, sacks), etc (the Etc and Set-up tabs) or any.
--fair-min / --fair-max: the listing's fair, both ends in (equipment: the copy's own fair). --cost-min / --cost-max: what
a unit cost us, both ends in. --down (equipment): its 3 h price-down's price; --pct N: at most fair x (1 - N%), rounded
as our prices are. A listing in several groups takes the lowest price they give.
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import price_drops  # noqa: E402
import relist  # noqa: E402


def parse(argv):
    ap = argparse.ArgumentParser(description="a price drop asked by hand on a group of listings by fair")
    ap.add_argument("displays", nargs="+", help="display numbers (their checkouts) or checkout paths")
    ap.add_argument("--kind", choices=price_drops.KINDS, default="any")
    ap.add_argument("--fair-min", type=float)
    ap.add_argument("--fair-max", type=float)
    ap.add_argument("--cost-min", type=float)
    ap.add_argument("--cost-max", type=float)
    ap.add_argument("--down", action="store_true", help="equipment: its 3 h price-down's price at once")
    ap.add_argument("--pct", type=float, help="at most fair this many percent lower")
    ap.add_argument("--hours", type=float, help="in force this long (default: until cleared)")
    ap.add_argument("--why", help="the owner's words, kept with the drop")
    ap.add_argument("--no-relist", action="store_true", help="only written: taken at the store's next plan")
    ap.add_argument("--list", action="store_true", help="show the drops in force")
    ap.add_argument("--clear", help="a drop's id, ids joined by commas, or all")
    a = ap.parse_args(argv)
    if not (a.list or a.clear):
        if not a.down and not a.pct:
            ap.error("say how far: --down (equipment) and/or --pct N")
        if a.down and a.kind not in ("equip", "any"):
            ap.error("--down is equipment's price-down: --kind equip (or any)")
        if a.pct is not None and not 0 < a.pct < 100:
            ap.error("--pct is a percent between 0 and 100")
    return a


def main(argv):
    a = parse(argv)
    rc = 0
    for name in a.displays:
        co = relist.checkout(name)
        if co is None:
            print(f"{name}: no checkout found")
            rc = 1
            continue
        path = os.path.join(co, os.path.basename(price_drops.PATH))
        if a.list:
            drops = price_drops.active(path)
            print(f"{name}: " + ("no price drops" if not drops else f"{len(drops)} price drop(s)"))
            for d in drops:
                print("   " + price_drops.describe(d))
            continue
        if a.clear:
            ids = None if a.clear == "all" else [int(x) for x in a.clear.split(",")]
            print(f"{name}: {price_drops.clear(ids, path)} price drop(s) cleared")
        else:
            drop = {"made": time.strftime("%Y-%m-%d %H:%M"), "why": a.why, "kind": a.kind,
                    "fair_min": a.fair_min, "fair_max": a.fair_max, "cost_min": a.cost_min, "cost_max": a.cost_max,
                    "down": bool(a.down), "pct": a.pct, "before": time.time(),
                    "until": time.time() + a.hours * 3600 if a.hours else None}
            drop["id"] = price_drops.add(drop, path)
            print(f"{name}: " + price_drops.describe(drop))
        if not a.no_relist:
            relist.ask(co, False)
            print(f"{name}: quick relist asked" + ("" if relist.runner_in(co) else ": NO RUNNER RUNNING there, taken when one starts"))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

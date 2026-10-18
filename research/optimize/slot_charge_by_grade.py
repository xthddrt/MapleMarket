"""The slot charges with stat scrolls split by grade (owner, 2026-10-18: "scrolls are not all the same, i see lesser
scrolls and intermediate scrolls both sell tremendously faster than greater scrolls ... check based on all our sales
data from all 3 accounts for the entire history we have what the slot hour value is for scrolls split by category").

The same data and method as bt_store_sales.py (every listing of our 3 stores, the tracker's exact rows and the backfill
from stock records; cost = the median of what we paid / fair, from every buy): a unit's slot charge = what a slot-hour
earns (the store's, all kinds together: the slot's opportunity cost) x the hours a unit of that group holds a slot
(listing-hours / units sold), at prices near our list price (BAND), and at every price as a check. Each group's own
earnings per listing-hour are printed too.

    .venv-research/Scripts/python.exe research/optimize/slot_charge_by_grade.py [--fetch]
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
import bt_store_sales as b   # noqa: E402
import buy_rule              # noqa: E402


NAMES = {}   # item id -> the game's full name (the tracker's rows carry names cut short: "Dagger Attack Scroll: Les...")


def grade(row):
    if row["kind"] != "scroll":
        return "NX"
    name = NAMES.get(int(row["item_id"]), str(row["name"]))
    tail = name.rsplit(": ", 1)[-1] if ": " in name else ""
    return "scroll " + (tail if tail in ("Greater", "Intermediate", "Lesser") else "other")


def table(x, sigma, paid, title):
    x = x.copy()
    x["profit"] = x.sold * (0.97 * x.price - x.kind.map(paid) * x.fair)
    print(f"\n{title}")
    print(f"  {'group':20s} {'listings':>8s} {'units':>6s} {'sold':>6s} {'sold %':>6s} {'listing-h':>9s} "
          f"{'units/listing-h':>15s} {'h per unit':>10s} {'own earn/slot-h':>15s} {'charge':>8s}")
    for g, y in sorted(x.groupby("group"), key=lambda t: t[0]):
        sold, hours = y.sold.sum(), y.hours.sum()
        hpu = hours / sold if sold else float("nan")
        print(f"  {g:20s} {len(y):8d} {y.units.sum():6.0f} {sold:6.0f} {sold / max(y.units.sum(), 1):6.0%} "
              f"{hours:9.0f} {sold / hours:15.3f} {hpu:10.2f} {y.profit.sum() / hours:15,.0f} "
              f"{sigma * hpu if sold else float('nan'):8,.0f}")


def main():
    if "--fetch" in sys.argv:
        import subprocess
        subprocess.run([sys.executable, os.path.join(b.REPO, "deploy", "fetch_central.py")], cwd=b.REPO, check=True)
    L, unmatched = b.listings()
    import sqlite3
    db = sqlite3.connect("file:" + os.path.join(b.REPO, "central", "central.db").replace(os.sep, "/") + "?mode=ro", uri=True)
    NAMES.update(db.execute("SELECT item_id, name FROM game_items"))
    L["group"] = L.apply(grade, axis=1)
    print(f"{len(L)} listings over {L.machine.nunique()} machine(s) ({sorted(L.machine.unique())}); "
          f"{L.hours.sum():,.0f} listing-hours, {L.sold.sum():,.0f} units sold; sources {L.source.value_counts().to_dict()}; "
          f"from {min(L.opened):.0f} to {max(L.opened):.0f} (unix)")
    sigma, ch, paid, n = b.slot_charges(L)   # (the store's slot-hour value, as bt_store_sales: all kinds together)
    print(f"cost = what we paid / fair {({k: round(v, 3) for k, v in paid.items()})} from {n} buys; "
          f"a slot-hour earns {sigma:,.0f} mesos (listings at {b.BAND[0]}-{b.BAND[1]} x fair, all kinds)")
    near = L[(L.r >= b.BAND[0]) & (L.r < b.BAND[1])]
    table(near, sigma, paid, f"near our list price ({b.BAND[0]}-{b.BAND[1]} x fair): charge = {sigma:,.0f} x hours per unit")
    table(L, sigma, paid, "every listing, any price (a check)")
    print(f"\nbuy_rule now: scroll unit {buy_rule.A_SCROLL_UNIT:,}, NX piece {buy_rule.A_PIECE:,}")


if __name__ == "__main__":
    main()

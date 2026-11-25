"""Was a buy trigger still a buy 12 h and 24 h later? (owner, 2026-11-25: a new NX item's fair starts high and falls
within a day, so its first triggers are no buys; "very simple logic ... backtest ... buy trigger for all items we would
have bought in all our data history. and see if after 12h or 24h the fair at that time was still a buy trigger")

Read from the lean refresh's own files (central/lean_out: each item's fair line every 10 minutes as it was known then,
its readings, its sales). A trigger: an offer's first reading at or under buy_rule's S-curve bid on the fair of that
moment, the item on the buy list with MIN_SALES sales known by then. Still a buy at +h: the same price against the
S-curve on the fair h hours later. Then each candidate rule: the triggers it keeps and the good ones it loses.

    .venv-research/bin/python research/new_item_trigger/backtest.py [--csv triggers.csv]
"""
import bisect
import csv
import json
import os
import sqlite3
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)
import buy_rule  # noqa: E402
import trade_items  # noqa: E402

OUT = os.path.join(REPO, "central", "lean_out")
H = 3_600_000
START_DAYS = 3   # an item first seen in the data's first days was there before: its age isn't known (counted as old)


def series(key):
    """An item's whole fair line, readings and sales: its history file's lines and its rows since the last cut."""
    f, o, s = [], {}, []
    parts = []
    try:
        with open(os.path.join(OUT, "fair_web", "hist", f"{key}.jsonl"), encoding="utf-8") as fh:
            parts = [json.loads(line) for line in fh]
    except OSError:
        pass
    try:
        parts.append(json.load(open(os.path.join(OUT, "fair_web", "item", f"{key}.json"), encoding="utf-8")))
    except OSError:
        pass
    for d in parts:
        f += [(x[0], x[1]) for x in d.get("f", ())]
        o.update({(x[0], x[1]): x[3] for x in d.get("o", ())})   # (offer, time): unit price
        s += [x[0] for x in d.get("s", ())]   # (a sale is in one part only: the history's up to its cut, the rest after)
    f.sort()
    return f, sorted((t, code, p) for (code, t), p in o.items()), sorted(s)


def bid_ok(stackable, fair, price):
    return bool(fair) and price <= buy_rule.s_share(stackable, fair) * fair


def fair_at(ft, fv, t):
    """The fair line's value at t (None: before the line, or after the data ends)."""
    i = bisect.bisect_right(ft, t) - 1
    return fv[i] if i >= 0 and t <= ft[-1] + H else None


def items():
    """Each item we buy that has a fair line and MIN_SALES sales: (feed row, stackable, line times, line values, offers,
    sale times, first sight)."""
    feed = json.load(open(os.path.join(OUT, "feed_web", "items.json"), encoding="utf-8"))["items"]
    db = sqlite3.connect(f"file:{os.path.join(REPO, 'central', 'central.db')}?mode=ro", uri=True)
    buy = trade_items.buy_ids(db)
    for row in feed:
        if row["item_id"] not in buy or row["kind"] == "equip piece":
            continue
        f, offers, sales = series(row["key"])
        if f and len(sales) >= buy_rule.MIN_SALES:
            yield (row, row["kind"] == "stackable", [x[0] for x in f], [x[1] for x in f], offers, sales,
                   min(offers[0][0] if offers else sales[0], sales[0]))


def triggers():
    out = []
    for row, stack, ft, fv, offers, sales, first in items():
        t10, done = sales[buy_rule.MIN_SALES - 1], set()
        for t, code, price in offers:
            fa = fair_at(ft, fv, t)
            if code in done or t < t10 or not bid_ok(stack, fa, price):
                continue
            done.add(code)   # (bought at its first trigger: its later readings aren't more triggers)
            out.append({"item": row["name"], "id": row["item_id"], "kind": "scroll" if stack else "NX", "t": t, "price": price,
                        "fair": fa, "first": first, "age_h": (t - first) / H, "sale_h": (t - sales[0]) / H,
                        "n_sales": bisect.bisect_right(sales, t), "back12": fair_at(ft, fv, t - 12 * H),
                        "back24": fair_at(ft, fv, t - 24 * H), "fair12": fair_at(ft, fv, t + 12 * H),
                        "fair24": fair_at(ft, fv, t + 24 * H), "fair_end": fv[-1], "stack": stack})
    return out


def settle(t0):
    """How long a new item's fair stays too high: of the items first seen after the data's first days and 6+ days before
    its end, the share whose fair at an age was still 10%+ over their newest fair, and the middle item's fair / newest."""
    ages, got = (6, 12, 24, 48, 72, 96), {}
    for row, stack, ft, fv, offers, sales, first in items():
        if t0 + START_DAYS * 24 * H <= first <= ft[-1] - 144 * H:
            for a in ages:
                v = fair_at(ft, fv, first + a * H)
                if v:
                    got.setdefault(("scroll" if stack else "NX", a), []).append(v / fv[-1])
    print("\nnew items: fair at an age against the same item's newest fair (6+ days later)")
    for (kind, a), v in sorted(got.items()):
        print(f"  {kind:6} {a:>3} h after first sight: middle item {sorted(v)[len(v) // 2]:.2f}x, "
              f"{100 * sum(x > 1.1 for x in v) / len(v):3.0f}% of {len(v)} items still 10%+ too high")


def pct(rows, h):
    known = [r for r in rows if r[f"fair{h}"]]
    good = sum(bid_ok(r["stack"], r[f"fair{h}"], r["price"]) for r in known)
    return f"{100 * good / len(known):5.1f}% of {len(known):>6,}" if known else "    - of      0"


def main():
    rows = triggers()
    t0 = min(r["first"] for r in rows)
    for r in rows:
        r["old"] = r["first"] < t0 + START_DAYS * 24 * H   # there from the data's start: age unknown, counted as old
    day = lambda ms: time.strftime("%m-%d %H:%M", time.localtime(ms / 1000))   # noqa: E731
    print(f"{len(rows):,} triggers, {day(min(r['t'] for r in rows))} to {day(max(r['t'] for r in rows))}\n")
    print("still a buy at            +12 h              +24 h")
    groups = [("all", rows), ("NX", [r for r in rows if r["kind"] == "NX"]), ("scroll", [r for r in rows if r["kind"] == "scroll"])]
    ages = ((0, 12), (12, 24), (24, 48), (48, 72), (72, 168), (168, 1e9))
    for kind in ("NX", "scroll"):
        groups += [(f"{kind}, first seen {a}-{b} h before" if b < 1e9 else f"{kind}, first seen {a}+ h before",
                    [r for r in rows if r["kind"] == kind and not r["old"] and a <= r["age_h"] < b]) for a, b in ages]
        groups.append((f"{kind}, there from the data's start", [r for r in rows if r["kind"] == kind and r["old"]]))
    for name, g in groups:
        print(f"  {name:38} {pct(g, 12)}   {pct(g, 24)}")

    fell = lambda r, back, x: bool(r[back]) and r["fair"] < (1 - x) * r[back]   # noqa: E731
    rules = [("first seen 24 h+ before", lambda r: r["old"] or r["age_h"] >= 24),
             ("first seen 48 h+ before", lambda r: r["old"] or r["age_h"] >= 48),
             ("first seen 72 h+ before", lambda r: r["old"] or r["age_h"] >= 72),
             ("first sale 24 h+ before", lambda r: r["old"] or r["sale_h"] >= 24),
             ("first sale 48 h+ before", lambda r: r["old"] or r["sale_h"] >= 48),
             ("20+ sales known", lambda r: r["n_sales"] >= 20),
             ("50+ sales known", lambda r: r["n_sales"] >= 50),
             ("fair not 10% under 12 h before", lambda r: not fell(r, "back12", 0.10)),
             ("fair not 10% under 24 h before", lambda r: not fell(r, "back24", 0.10)),
             ("fair not 20% under 24 h before", lambda r: not fell(r, "back24", 0.20))]
    known = [r for r in rows if r["fair24"]]
    good = lambda g: sum(bid_ok(r["stack"], r["fair24"], r["price"]) for r in g)   # noqa: E731
    print(f"\nrule (triggers with the fair 24 h later known: {len(known):,}, {good(known):,} still buys)")
    print(f"  {'':34} {'kept':>7} {'still buys':>11} {'stopped':>8} {'bad stopped':>12} {'good lost':>10}")
    for name, keep in rules:
        k, x = [r for r in known if keep(r)], [r for r in known if not keep(r)]
        print(f"  {name:34} {len(k):>7,} {100 * good(k) / max(1, len(k)):>10.1f}% {len(x):>8,} {len(x) - good(x):>12,} {good(x):>10,}")

    new = [r for r in rows if not r["old"] and r["age_h"] < 24]
    print(f"\nthe {len(new)} triggers within 24 h of the item's first sight, against its newest fair:")
    for r in sorted(new, key=lambda r: r["t"]):
        print(f"  {day(r['t'])} {r['item'][:34]:34} {r['kind']:6} price {r['price']:>9,.0f} fair {r['fair']:>9,.0f} "
              f"-> {r['fair_end']:>9,.0f}  age {r['age_h']:4.1f} h  {'still a buy' if bid_ok(r['stack'], r['fair_end'], r['price']) else 'NOT a buy now'}")
    settle(t0)
    if "--csv" in sys.argv:
        with open(sys.argv[sys.argv.index("--csv") + 1], "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()

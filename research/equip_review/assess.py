"""Equipment buy rules scored on review.py's replay (owner, 2026-12-09: "can we investigate what exact logic is making
buy logic so unstable and see what we can do to improve it. also make sure whatever you propose is simple and
generalizes well to all equipments"; then "if we do your point 1 in the proposal can you re plot for me the dashboard").

  rules   live    the replay's own calls (equip_feed.decide + buy_rule.lot_pays): bid = S(base) x base, base = the
                  lower of our list fair and the cheapest copy read in 3 days and not seen sold, x chance
          prop1   proposal 1: the same without that cap, base = list fair x chance (review.bid1)
          prop1_55 proposal 1 with the S-curve's floor at 0.55 (0.42 live), for cheap copies
          A, B, C ab.py's: A the chance on the sales N as of the newest sale; B no chance term; C A on the fair (on
                  ab.py's output)
          each with the live buy line (price each <= 0.875 x the lowest offer by another seller read in the 30 minutes
          before; none: buy), as the replay recorded it, and without it
  judge   research/scurve_refit/2026-12-08/replay.py's: 0.97 x the lower of our list (store_price of the list fair)
          and 0.98 x the middle of the next 5 identical sales by others, less the price; no later sale: never resold
          (the price lost). Offers up to 2 days before the data's end; each copy bought once.

    .venv/bin/python research/equip_review/assess.py <central.db> <review.json>     writes <review>_assess.json
"""
import bisect
import json
import os
import sqlite3
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [os.path.join(REPO, "research", "lean"), REPO]
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import sales_fair as SF  # noqa: E402
import trade_items  # noqa: E402

DAY = 86_400_000
LINE = 0.875
RULES = ("live", "prop1", "prop1_55", "A", "B", "C")
SOLD = """SELECT x.item_id, x.unit_price, julianday(x.seen_at), l.stats, x.seller FROM sales x
JOIN listings l ON l.id = x.listing_id WHERE x.unit_price > 0 AND l.stats IS NOT NULL AND x.item_id IN ({})"""


def value(buy_t, price, sell, later):
    """What a copy bought at buy_t brings: 0.97 x min(our list, 0.98 x the middle of the next 5 sales) - price; None:
    no later sale."""
    i = bisect.bisect_right(later, (buy_t, float("inf")))
    nxt = sorted(p for _, p in later[i:i + 5])
    if not nxt:
        return None
    return 0.97 * min(BR.store_price(sell, BR.LIST_AT), 0.98 * nxt[len(nxt) // 2]) - price


def calls(v, o):
    """{rule: buy?} without the line, and whether the line lets it through."""
    t, price, ok, why, sk, bid, stood, sell, ch, low, one = o[:11]
    out = {"live": bool(ok), "prop1": one > 0, "prop1_55": False,
           "A": len(o) > 11 and o[11] > 0, "B": len(o) > 12 and o[12] > 0,
           "C": len(o) > 13 and o[13] > 0}
    if sell is not None and (sell >= EF.MIN_FAIR or EF.BASE_ANY_FAIR.get(v["item"]) == v["key"].split("|", 1)[1]) \
            and BR.lot_pays(False, sell, price):
        base = sell * ch
        out["prop1_55"] = price <= max(0.55, EF.share(base)) * base
    return out, low is None or price <= LINE * low


def main(src, review):
    d = json.load(open(review))
    vs = {v["key"]: v for v in d["variants"]}
    end = d["generated"]
    db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    later = {k: [] for k in vs}
    items = sorted({v["item"] for v in vs.values()})
    for item, price, jd, stats, seller in db.execute(SOLD.format(",".join("?" * len(items))), items):
        try:
            k = f"{item}|{EF.copy_key(stats)}"
        except (ValueError, TypeError, AttributeError):
            continue
        if k in later and jd is not None and (seller or "").lower() not in ours:
            later[k].append((SF.jd_ms(jd), price))
    stop = end - 2 * DAY
    res = {f"{r}{w}": {} for r in RULES for w in ("", "+line")}
    for k, v in vs.items():
        later[k].sort()
        got = {r: set() for r in res}
        for o in sorted(o for o in v["offers"] if o[2] is not None and o[0] <= stop):
            c, line_ok = calls(v, o)
            for r, yes in c.items():
                for w, flag in (("", True), ("+line", line_ok)):
                    if yes and flag and o[4] not in got[r + w]:
                        got[r + w].add(o[4])
                        res[r + w].setdefault(k, []).append([o[0], o[1], value(o[0], o[1], o[7], later[k])])
    summary = {}
    for r, by in res.items():
        xs = [x for ks in by.values() for x in ks]
        los = [x for x in xs if x[2] is not None and x[2] < 0]
        summary[r] = {"buys": len(xs), "spend": sum(x[1] for x in xs),
                      "profit": sum(x[2] if x[2] is not None else -x[1] for x in xs),
                      "losers": len(los), "lost": sum(x[2] for x in los), "nosell": sum(1 for x in xs if x[2] is None),
                      "variants": len(by)}
    days = (stop - min(o[0] for v in vs.values() for o in v["offers"])) / DAY
    print(f"{len(vs)} variants, offers over {days:.1f} days (to 2 days before the data's end)")
    print(f"{'':16}{'buys':>7}{'spend':>9}{'profit':>9}{'losers':>8}{'lost':>8}{'no sell':>9}{'variants':>10}")
    for r, s in summary.items():
        print(f"{r:16}{s['buys']:>7}{s['spend'] / 1e6:>8.1f}M{s['profit'] / 1e6:>8.1f}M{s['losers']:>8}"
              f"{s['lost'] / 1e6:>7.1f}M{s['nosell']:>9}{s['variants']:>10}")
    json.dump({"stop": stop, "days": days, "summary": summary, "by_key": res},
              open(os.path.splitext(review)[0] + "_assess.json", "w"), separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:3])

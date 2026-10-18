"""The deviation study (owner, 2026-10-17): of the offers of the items we buy, how the live buy rule relates to how far
below fair (in the item's standard deviations) each one is, and a ranking that favours big, unusual deals. Uses the
Deviation tab's own rows (research/optimize/export_deviation.py: central/central.db and central/feed_web/items.json).

    .venv-research/Scripts/python.exe research/deviation/sigma_study.py [--hours 18] [--top 30]

Prints: (1) of the offers at least N sd below fair, the share the live rule buys (scrolls / NX); (2) how far below fair
the rule's buys are; (3) the offers ranked by the score below; (4) the >= 2 sd offers the rule didn't buy, closest to its
limit first. Score ("profit at the low end of fair's band"): 0.97 x fair one sigma down - price - slot charge, per unit.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "optimize"))
import export_deviation as X  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=18)
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--db", default=os.path.join(X.CENTRAL, "central.db"))
    ap.add_argument("--feed", default=os.path.join(X.CENTRAL, "feed_web", "items.json"))
    args = ap.parse_args(argv)
    d = X.build(args.db, args.feed, args.hours)
    C = {c: i for i, c in enumerate(d["cols"])}
    rows = [dict(zip(d["cols"], r)) for r in d["rows"]]
    slot = d["meta"]["slot_charge"]
    print(f"{d['meta']['since']} - {d['meta']['until']}: {len(rows):,} offers; rule: {d['meta']['rule']}")
    print("\n1) offers at least N sd below fair: how many the live rule buys")
    for z in (1.5, 2, 2.5, 3, 4):
        g = [r for r in rows if r["sd"] <= -z]
        part = lambda k: f"{sum(r['buys'] for r in g if r['kind'] == k)}/{sum(1 for r in g if r['kind'] == k)}"
        print(f"  >= {z} sd: {len(g):5d} offers, rule buys {sum(r['buys'] for r in g):4d} "
              f"({100 * sum(r['buys'] for r in g) / max(len(g), 1):3.0f}%) | scrolls {part('S')} | NX {part('N')}")
    b = sorted(r["sd"] for r in rows if r["buys"])
    if b:
        q = lambda f: b[min(len(b) - 1, int(f * len(b)))]
        print(f"\n2) the {len(b)} offers the rule buys: sd below fair: median {q(0.5):.2f}, quartiles {q(0.75):.2f} / "
              f"{q(0.25):.2f}, least below {b[-1]:.2f}, most {b[0]:.2f}")
    for r in rows:
        a = slot["scroll"] if r["kind"] == "S" else slot["nx"]
        r["score"] = 0.97 * r["fair"] / (1 + r["sigma_pct"] / 100) - r["price"] - a
    print(f"\n3) ranked by profit at the low end of fair's band (one sigma down), per unit:")
    seen = set()
    for r in sorted(rows, key=lambda r: -r["score"]):
        k = (r["item"], r["price"])
        if k in seen:
            continue
        seen.add(k)
        print(f"  {r['seen']} {r['item'][:40]:40s} {'scroll' if r['kind'] == 'S' else 'NX':6s} {r['price']:>9,} fair "
              f"{r['fair']:>9,} ({r['price'] / r['fair']:.2f}) sd {r['sd']:6.2f} score {r['score']:>9,.0f} "
              f"{'BUY' if r['buys'] else ''}")
        if len(seen) >= args.top:
            break
    print("\n4) >= 2 sd below fair, not bought, closest to the limit first:")
    nb = sorted([r for r in rows if r["sd"] <= -2 and not r["buys"] and r["limit"] > 0], key=lambda r: r["price"] / r["limit"])
    for r in nb[:args.top]:
        print(f"  {r['seen']} {r['item'][:40]:40s} {r['price']:>9,} fair {r['fair']:>9,} sd {r['sd']:6.2f} limit "
              f"{r['limit']:>9,} ({r['price'] / r['limit']:.2f}x) sales/24h {r['s24']}")


if __name__ == "__main__":
    main()

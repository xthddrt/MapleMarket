"""The list price that earns most per lot, by kind and fair, once waiting is priced at what a store slot-hour costs (owner,
2026-12-01: "what should the ideal sell price be set at per category? is it still a blanket 2% for all ... should it be
paramterized with N value as well? again the aim is to maximize profits").

    python3 best_list_price.py

value of listing at r x fair = 0.97 x r x fair - (a slot-hour's cost) x (hours to sell at r)
  hours to sell at r: OUR mean hours at 0.98 of fair (our_sell_speed.py: scrolls 2.4, NX 3.4, equipment 7.0) x how much
  slower the market's rows are at r than at 0.95-0.99 (research/sell_price/README.md, middle hours by price / fair).
  a slot-hour: 2,060 with one account (floor_cost.py), about 500 with two accounts each with a store (two_stores.py).
shortcut: the market's shape, not our own (we have only ever listed at 0.98); a test at the prices it points to decides.
"""
SHAPE = {"scrolls": {0.925: 1.0, 0.97: 1.6, 1.00: 3.1, 1.03: 12.2, 1.125: 30.5}, "NX": {0.925: 1.0, 0.97: 1.6, 1.00: 3.1, 1.03: 12.2, 1.125: 30.5},
         "equipment": {0.925: 7.0, 0.97: 9.5, 1.00: 9.7, 1.03: 9.7, 1.125: 19.6}}
OURS = {"scrolls": 2.4, "NX": 3.4, "equipment": 7.0}
for mu, lab in ((2060, "one account (a slot-hour 2,060)"), (500, "two accounts, a store each (a slot-hour 500)")):
    print(f"\n{lab}: best price / fair, and what it adds a lot over 0.98 (hours to sell there)")
    for kind, sh in SHAPE.items():
        row = []
        for F in (5e3, 20e3, 50e3, 100e3, 300e3, 1e6, 3e6):
            v = {r: 0.97 * r * F - mu * OURS[kind] * h / sh[0.97] for r, h in sh.items()}
            base = 0.97 * 0.98 * F - mu * OURS[kind]
            best = max(v, key=v.get); solid = max((r for r in v if r <= 1.03), key=v.get)
            row.append(f"{F / 1e3:>5,.0f}k: {solid:.3g} (+{v[solid] - base:,.0f}, {OURS[kind] * sh[solid] / sh[0.97]:.0f} h)" + (f" [{best:.3g}: +{v[best] - base:,.0f}]" if best != solid else ""))
        print(f"  {kind:9s} " + " | ".join(row))

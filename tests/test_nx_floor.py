"""NX floor (owner, 2026-12-07): no NX piece's fair under the Mystery Palette Exchange Coupon's fair / 5 (the feed,
research/lean/feed.py); the store lists at that fair rounded down, as every item (owner, 2026-12-07: "no discount"; first "it should be .975* fair. and fair is
the higher of fair originally or floor").

    python tests/test_nx_floor.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "lean"))
import feed  # noqa: E402

items = [{"key": "2430045", "fair": 400_000, "kind": "NX"}, {"key": "1002000", "fair": 5_000, "kind": "NX"},
         {"key": "1002001", "fair": 900_000, "kind": "NX"}, {"key": "2070000", "fair": 3_000, "kind": "NX"},
         {"key": "2040301", "fair": 9_000, "kind": "Use"}]
fl = feed.nx_floor(items)
got = {r["key"]: feed.nx_fair(r, fl) for r in items}
checks = [("the floor: the coupon's fair / 5", fl, 80_000),
          ("a cheap NX piece raised to it", got["1002000"], 80_000),
          ("a dear one as it is", got["1002001"], 900_000),
          ("stars as they are", got["2070000"], 3_000),
          ("not NX: as it is", got["2040301"], 9_000),
          ("the coupon itself as it is", got["2430045"], 400_000),
          ("no coupon fair: no floor", feed.nx_floor(items[1:]), None),
          # the chance it sells (owner, 2026-12-15; OWNER_DECISIONS 225): N x fair / (N x fair + 250,000) on the fair it is
          # bought by: the floor's 80,000 for the cheap piece, N 5: 400,000 / 650,000
          ("the chance on the floor's fair", round(feed.chance_of({"chance_n": 5.0, "s_n": 1.0}, got["1002000"]), 6), round(400 / 650, 6)),
          ("... a table without its N as of the newest sale: the N as of now (4 sales + 20 quotes)",
           round(feed.chance_of({"s_n": 4.0, "q_n": 20.0}, 80_000), 6), round(400 / 650, 6)),
          ("... no N at all: none", feed.chance_of({}, 80_000), None)]
# the feed's rows carry the blend our store lists at and the floor it never cuts an NX piece under (OWNER_DECISIONS 226)
import json  # noqa: E402
import tempfile  # noqa: E402
import pricing  # noqa: E402
tmp = tempfile.mkdtemp()
base = {"name": "n", "sigma_pct": 10.0, "sales": 9, "sales_24h": 1, "first_seen": None, "s_n": 4.0, "q_n": 0.0}
with open(os.path.join(tmp, "items.json"), "w", encoding="utf-8") as f:
    json.dump({"items": [dict(r, **base) for r in items], "meta": {"first_ms": 0, "generated_ms": 1, "snapshot_ms": 1}}, f)
group = {"1002000": "NX", "1002001": "NX", "2430045": "NX", "2070000": "Throwing Stars", "2040301": "Use"}
feed.deviation._stackable, feed.trade_items.item_records = lambda *a: {}, lambda db: {int(k): {"group": g} for k, g in group.items()}
feed.pricing.first_seen_new = lambda *a: None
rows = {r["key"]: r for r in feed.build(None, None, tmp)["items"]}
checks.append(("the feed: each row's blend and floor; our store's price and the least it cuts to",
               {k: (r["fair"], r["blend"], r["floor"], pricing.store_fair(r), pricing.store_floor(r)) for k, r in rows.items()},
               {"2430045": (400_000, 400_000, None, 400_000, None), "1002000": (80_000, 5_000, 80_000, 80_000, 80_000),
                "1002001": (900_000, 900_000, 80_000, 900_000, 80_000), "2070000": (3_000, 3_000, None, 3_000, None),
                "2040301": (9_000, 9_000, None, 9_000, None)}))
bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)

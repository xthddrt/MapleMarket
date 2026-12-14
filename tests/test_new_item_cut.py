"""A new item's list price is cut for the bid by its kind's cut (pricing.new_share, pricing.row_price; owner,
2026-11-25, NX; 2026-12-09, every kind: "ok lets implement median fits for all items"): NX, scrolls, Use, Etc a fast
part and a slow part worked out at each check, equipment too ("no i want a nice fit for all, for equipments too so it
can increment by the hour"), every cut gone 5 days after the item's first sale with no step on the way; an item the
feed gives no first sight for, stars and bullets decided by the plain list price. One classifier since 2026-12-14
(pricing.GROUP_KIND, OWNER_DECISIONS 215): a pet, an NX stackable and a row without a group take NX's cut, a Setup item
Etc's (they took none before).
Run: python tests/test_new_item_cut.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pricing  # noqa: E402

NOW, H = 1_800_000_000_000, 3_600_000
nx = lambda hours: {"kind": "NX piece", "group": "NX", "fair": 200_000, "first_seen_ms": NOW - hours * H}   # noqa: E731
st = lambda group, hours: {"kind": "stackable", "group": group, "fair": 100_000, "first_seen_ms": NOW - hours * H}   # noqa: E731
# (the list price the bid is worked out on: the row's list fair x its new-item share, pricing.row_price's "new")
tf = lambda row: round(pricing.row_list_fair(row) * pricing.row_price(row, at_ms=NOW)["new"])   # noqa: E731
buy = lambda fair, price, new=1.0: pricing.why_not("NX", fair, price, new=new) is None   # noqa: E731
two = lambda a, h1, b, h2, h, k=None: (1 - a * 0.5 ** (h / h1) - b * (0.5 ** (h / h2) if h2 else 1)   # noqa: E731
                                       * (1 - (h / 120) ** k if k else 1))
eq = lambda hours: round(pricing.new_share("Equipment", NOW - hours * H, NOW), 4)   # noqa: E731
hourly = lambda g: [pricing.new_share(g, NOW - h * H, NOW) for h in range(0, 122)]   # noqa: E731
checks = [("NX at first sight: 36% off", tf(nx(0)), 128_000),
          ("NX at 12 h", tf(nx(12)), round(200_000 * two(0.20, 2, 0.16, 16, 12))),
          ("NX at 24 h: 6% off", round(100 - tf(nx(24)) / 2_000), 6),
          ("NX just before 5 days: under 1% off", 199_000 < tf(nx(119.9)) < 200_000, True),
          ("NX at 5 days and on: the fair", (tf(nx(120)), tf(nx(336))), (200_000, 200_000)),
          ("a first sight after now (a clock a little off): as first sight", tf(nx(-1)), 128_000),
          ("an NX item known all along (no first sight in the feed)", tf(dict(nx(0), first_seen_ms=None)), 200_000),
          ("a feed from before the field", tf({"kind": "NX piece", "fair": 200_000}), 200_000),
          ("an NX piece in a feed without groups: NX", tf({"kind": "NX piece", "fair": 200_000, "first_seen_ms": NOW}), 128_000),
          ("a scroll at first sight: 69% off", tf(st("Scroll", 0)), 31_000),
          ("a scroll at 96 h", tf(st("Scroll", 96)), round(100_000 * two(0.56, 3, 0.13, None, 96, k=2))),
          ("Use at 24 h", tf(st("Use", 24)), round(100_000 * two(0.03, 12, 0.22, 16, 24))),
          ("Etc at 48 h", tf(st("Etc", 48)), round(100_000 * two(0.17, 5, 0.10, 120, 48, k=2))),
          # (one classifier since 2026-12-14, pricing.GROUP_KIND: a Setup item is priced as Etc, a row without a group and
          #  a pet as NX; until then none of the three had a cut. Setup items aren't on the buy list)
          ("Setup: priced as Etc, its cut (27% at first sight)", tf(st("Setup", 0)), 73_000),
          ("a stackable without a group (an old feed): NX, its cut", tf({"kind": "stackable", "fair": 9_000, "first_seen_ms": NOW}), 5_760),
          ("an NX stackable (a megaphone, a crate): NX's cut", tf(st("NX", 0)), 64_000),
          ("stars and bullets (an NX piece of group Throwing Stars / Bullets): no cut",
           (tf(dict(nx(0), group="Throwing Stars")), tf(dict(nx(0), group="Bullets"))), (200_000, 200_000)),
          ("a pet: NX's cut", tf(dict(nx(0), group="Pet")), 128_000),
          # (a copy's cut is equip_feed.decide's, on its own list price: buyer.on_page never asks a feed row's for an
          #  "equip piece"; the kind's share is the same curve either way)
          ("an equipment row of the feed: its kind's share is Equipment's (the copy's cut: equip_feed.decide)",
           pricing.row_price({"kind": "equip piece", "group": "Equipment", "fair": 200_000, "first_seen_ms": NOW}, at_ms=NOW)["new"],
           pricing.new_share("Equipment", NOW, NOW)),
          ("equipment: 62% off at first sale, 11% held from 12 h to 2 days, 9% at 4 days", (eq(0), eq(12), eq(48), eq(96)),
           (0.38, round(two(0.51, 1.75, 0.11, None, 12, k=8), 4), round(two(0.51, 1.75, 0.11, None, 48, k=8), 4), 0.9085)),
          ("... none from 5 days, nor for an item that isn't new", (eq(120), pricing.new_share("Equipment", None, NOW)), (1.0, 1.0)),
          ("every group: from 6 h on, under 3 points in any hour, never less cut later, the last hour into 5 days too",
           [g for g, r in pricing.KINDS.items() if r["new_cut"]
            and not all(-1e-12 <= b - a < 0.03 for a, b in zip(hourly(g)[6:], hourly(g)[7:]))], []),
          # (the numbers as fitted on 2026-12-09, buy_rule.NEW_CUTS until 2026-12-14: the consolidation changed none)
          ("the curves' numbers: NX, Scroll, Use, Etc and Equipment as fitted, Stars none; ended at 5 days",
           ({k: r["new_cut"] for k, r in pricing.KINDS.items()}, pricing.NEW_CUT_END_H),
           ({"NX": (0.20, 2, 0.16, 16, None), "Scroll": (0.56, 3, 0.13, None, 2), "Use": (0.03, 12, 0.22, 16, None),
             "Etc": (0.17, 5, 0.10, 120, 2), "Stars": None, "Equipment": (0.51, 1.75, 0.11, None, 8)}, 120.0)),
          # order 88 of 2026-11-25: Dark Musician Headphones at 124,000, fair 214,071, first seen 2.2 h before
          ("a buy by the plain fair", buy(214_071, 124_000), True),
          ("... and by the 2.2 h old item's cut fair (24% off)",
           buy(214_071, 124_000, pricing.new_share("NX", NOW - 2.2 * H, NOW)), True),
          ("... an offer near the plain fair's bid is not",
           (buy(214_071, 160_000), buy(214_071, 160_000, pricing.new_share("NX", NOW - 2.2 * H, NOW))), (True, False)),
          ("... the same through the feed row (pricing.units): one unit at 124,000, none at 160,000",
           [pricing.units(dict(nx(2.2), fair=214_071, n_sales=50), 1, p, at_ms=NOW)[0] for p in (124_000, 160_000)], [1, 0])]
D0 = NOW - 20 * 24 * H   # our data's first scan
checks += [("new: first seen after the data's first 3 days", pricing.first_seen_new(D0 + 4 * 24 * H, D0), D0 + 4 * 24 * H),
           ("first seen while our data was starting: traded all along, not new", pricing.first_seen_new(D0 + 2 * 24 * H, D0), None),
           ("no first sight, or no data start: not new", (pricing.first_seen_new(None, D0), pricing.first_seen_new(NOW, None)), (None, None)),
           ("the Deviation tab's share for an offer seen 12 h after the item's first sight", round(pricing.new_share("NX", NOW - 12 * H, NOW), 6),
            round(two(0.20, 2, 0.16, 16, 12), 6)),
           ("... for an item that isn't new", pricing.new_share("NX", None, NOW), 1.0)]
bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

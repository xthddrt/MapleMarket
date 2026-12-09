"""A new item's fair is cut for the buy trigger by its group's cut (buy_rule.trigger_fair, buy_rule.new_share; owner,
2026-11-25, NX; 2026-12-09, every kind: "ok lets implement median fits for all items"): NX, scrolls, Use, Etc a fast
part and a slow part worked out at each check, equipment too ("no i want a nice fit for all, for equipments too so it
can increment by the hour"), every cut gone 5 days after the item's first sale with no step on the way; an item the
feed gives no first sight for, stars, bullets, pets and Setup decided by the plain fair.
Run: python tests/test_new_item_cut.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buy_rule  # noqa: E402

NOW, H = 1_800_000_000_000, 3_600_000
nx = lambda hours: {"kind": "NX piece", "group": "NX", "fair": 200_000, "first_seen_ms": NOW - hours * H}   # noqa: E731
st = lambda group, hours: {"kind": "stackable", "group": group, "fair": 100_000, "first_seen_ms": NOW - hours * H}   # noqa: E731
tf = lambda row: round(buy_rule.trigger_fair(row, NOW))   # noqa: E731
two = lambda a, h1, b, h2, h, k=None: (1 - a * 0.5 ** (h / h1) - b * (0.5 ** (h / h2) if h2 else 1)   # noqa: E731
                                       * (1 - (h / 120) ** k if k else 1))
eq = lambda hours: round(buy_rule.new_share("Equipment", NOW - hours * H, NOW), 4)   # noqa: E731
hourly = lambda g: [buy_rule.new_share(g, NOW - h * H, NOW) for h in range(0, 122)]   # noqa: E731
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
          ("Setup: no cut", tf(st("Setup", 0)), 100_000),
          ("a stackable without a group (an old feed): no cut", tf({"kind": "stackable", "fair": 9_000, "first_seen_ms": NOW}), 9_000),
          ("stars (an NX piece of group Throwing Stars): no cut", tf(dict(nx(0), group="Throwing Stars")), 200_000),
          ("a pet: no cut", tf(dict(nx(0), group="Pet")), 200_000),
          ("an equipment row of the feed: no cut here (buyer.on_page cuts its copy's bid)",
           tf({"kind": "equip piece", "group": "Equipment", "fair": 200_000, "first_seen_ms": NOW}), 200_000),
          ("equipment: 62% off at first sale, 11% held from 12 h to 2 days, 9% at 4 days", (eq(0), eq(12), eq(48), eq(96)),
           (0.38, round(two(0.51, 1.75, 0.11, None, 12, k=8), 4), round(two(0.51, 1.75, 0.11, None, 48, k=8), 4), 0.9085)),
          ("... none from 5 days, nor for an item that isn't new", (eq(120), buy_rule.new_share("Equipment", None, NOW)), (1.0, 1.0)),
          ("every group: from 6 h on, under 3 points in any hour, never less cut later, the last hour into 5 days too",
           [g for g in buy_rule.NEW_CUTS if not all(-1e-12 <= b - a < 0.03 for a, b in zip(hourly(g)[6:], hourly(g)[7:]))], []),
          # order 88 of 2026-11-25: Dark Musician Headphones at 124,000, fair 214,071, first seen 2.2 h before
          ("a buy by the plain fair", buy_rule.is_buy(None, False, 214_071, 124_000, None), True),
          ("... and by the 2.2 h old item's cut fair (24% off)", buy_rule.is_buy(None, False, buy_rule.trigger_fair(
              dict(nx(2.2), fair=214_071), NOW), 124_000, None), True),
          ("... an offer near the plain fair's bid is not", buy_rule.is_buy(None, False, buy_rule.trigger_fair(
              dict(nx(2.2), fair=214_071), NOW), 160_000, None), False)]
D0 = NOW - 20 * 24 * H   # our data's first scan
checks += [("new: first seen after the data's first 3 days", buy_rule.first_seen_new(D0 + 4 * 24 * H, D0), D0 + 4 * 24 * H),
           ("first seen while our data was starting: traded all along, not new", buy_rule.first_seen_new(D0 + 2 * 24 * H, D0), None),
           ("no first sight, or no data start: not new", (buy_rule.first_seen_new(None, D0), buy_rule.first_seen_new(NOW, None)), (None, None)),
           ("the Deviation tab's share for an offer seen 12 h after the item's first sight", round(buy_rule.new_nx_share(NOW - 12 * H, NOW), 6),
            round(two(0.20, 2, 0.16, 16, 12), 6)),
           ("... for an item that isn't new", buy_rule.new_nx_share(None, NOW), 1.0)]
bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

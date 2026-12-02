"""A new NX item's fair is cut for the buy trigger (buy_rule.trigger_fair; owner, 2026-11-25: "any nx item never seen
sold before should be considered this way with how we have discount them for buy trigger"): half at first sight, the
cut halving every 12 hours; an item the feed gives no first sight for, and a stat scroll, decided by the plain fair.
Run: python tests/test_new_nx_cut.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buy_rule  # noqa: E402

NOW, H = 1_800_000_000_000, 3_600_000
nx = lambda hours: {"kind": "NX piece", "fair": 200_000, "first_seen_ms": NOW - hours * H}   # noqa: E731
tf = lambda row: round(buy_rule.trigger_fair(row, NOW))   # noqa: E731
checks = [("first sight: half the fair", tf(nx(0)), 100_000),
          ("12 h: three quarters", tf(nx(12)), 150_000),
          ("24 h", tf(nx(24)), 175_000),
          ("48 h", tf(nx(48)), 193_750),
          ("two weeks: the fair", tf(nx(336)), 200_000),
          ("a first sight after now (a clock a little off): as first sight", tf(nx(-1)), 100_000),
          ("an NX item known all along (no first sight in the feed)", tf({"kind": "NX piece", "fair": 200_000, "first_seen_ms": None}), 200_000),
          ("a feed from before the field", tf({"kind": "NX piece", "fair": 200_000}), 200_000),
          ("a new stat scroll: no cut", tf({"kind": "stackable", "fair": 9_000, "first_seen_ms": NOW}), 9_000),
          # this morning's order 88: Dark Musician Headphones at 124,000, fair 214,071, first seen 2.2 h before (N 100: the
          # N / (N + A) - C rule since 2026-12-01)
          ("a buy by the plain fair", buy_rule.is_buy(None, False, 214_071, 124_000, None, n=100), True),
          ("... not by a 2.2 h old item's", buy_rule.is_buy(None, False, buy_rule.trigger_fair(
              {"kind": "NX piece", "fair": 214_071, "first_seen_ms": NOW - 2.2 * H}, NOW), 124_000, None, n=100), False),
          ("... a deep enough offer still is", buy_rule.is_buy(None, False, buy_rule.trigger_fair(
              {"kind": "NX piece", "fair": 214_071, "first_seen_ms": NOW - 2.2 * H}, NOW), 60_000, None, n=100), True)]
D0 = NOW - 20 * 24 * H   # our data's first scan
checks += [("new: first seen after the data's first 3 days", buy_rule.first_seen_new(D0 + 4 * 24 * H, D0), D0 + 4 * 24 * H),
           ("first seen while our data was starting: traded all along, not new", buy_rule.first_seen_new(D0 + 2 * 24 * H, D0), None),
           ("no first sight, or no data start: not new", (buy_rule.first_seen_new(None, D0), buy_rule.first_seen_new(NOW, None)), (None, None)),
           ("the Deviation tab's share for an offer seen 12 h after the item's first sight", buy_rule.new_nx_share(NOW - 12 * H, NOW), 0.75),
           ("... for an item that isn't new", buy_rule.new_nx_share(None, NOW), 1.0)]
bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)

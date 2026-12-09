"""store.listed_hours (owner, 2026-12-07: the equipment cut by listed time, 6 h): hours each item stood in our store since
its latest buy, from the Buyers tab's spans. Offline: the spans faked.

    python tests/test_equip_listed_cut.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer_report  # noqa: E402
import store  # noqa: E402

H = 3600
buyer_report.listed_spans = lambda: ([[1, "A", 0, 4 * H], [1, "A", 5 * H, 8 * H],   # 7 h over two openings
                                      [2, "B", 0, 10 * H],                              # bought again at 6 h: 4 h since
                                      [3, "C", 0, None]], 0)                            # (no end: not counted)
got = store.listed_hours({2: 6 * H})
checks = [("two openings add up", round(got.get(1, 0), 3), 7.0),
          ("only since the latest buy", round(got.get(2, 0), 3), 4.0),
          ("a span with no end isn't counted", got.get(3, 0), 0),
          ("the cut's line (owner, 2026-12-09: 3 h, was 6)", store.UNSOLD_H, 3)]
buyer_report.listed_spans = lambda: 1 / 0
checks.append(("logs unreadable: no cut", store.listed_hours({}), {}))
bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)

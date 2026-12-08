"""An upstairs room is jumped in only for a top-row balloon not read before (room_mover.top_row_needs_jump with
packet_shop.room_list_state; owner, 2026-11-23). Offline: the recording and the read-before lookup faked.

    python tests/test_jump_needs.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402

BALLOON, BOOTH = ps.BALLOON_PERMITS[0], ps.BOOTH_PERMITS[0]
saved = (rc.known_shops, rm.sqlite3.connect)
asked = []
rm.sqlite3.connect = lambda path: None


def run(signs, read_before):
    rc.known_shops = lambda db, ch, view, log=print: (asked.append(sorted(view)), {o: (0, 0, "t") for o in view if o in read_before})[1]
    return rm.top_row_needs_jump()(signs)


checks = []
try:
    top = lambda permit: {"y": 970, "permit": permit, "shop_id": 1}   # noqa: E731
    checks.append(("an unread balloon on the top row: jump", run({1: top(BALLOON)}, set()), True))
    checks.append(("only booths on the top row: no jump (they show from below), nothing looked up",
                   (run({1: top(BOOTH), 2: top(BOOTH)}, set()), asked[-1] if asked and asked[-1] == [1, 2] else None),
                   (False, None)))
    checks.append(("balloons all read before: no jump", run({1: top(BALLOON), 2: top(BALLOON)}, {1, 2}), False))
    checks.append(("one of them unread: jump", run({1: top(BALLOON), 2: top(BALLOON)}, {1}), True))
    checks.append(("a permit not known yet counts as a balloon", run({3: top(5140001)}, set()), True))
    checks.append(("an unread balloon being set up (no click opens it): no jump",
                   run({1: dict(top(BALLOON), users=1), 2: top(BOOTH)}, set()), False))
    checks.append(("... one open beside it: jump", run({1: dict(top(BALLOON), users=1), 2: dict(top(BALLOON), users=2)}, set()), True))
    needs = rm.top_row_needs_jump()
    rc.known_shops = lambda db, ch, view, log=print: (asked.append(sorted(view)), {})[1]
    asked.clear()
    needs({1: top(BALLOON)}), needs({1: top(BALLOON), 2: top(BALLOON)})
    checks.append(("each shop looked up once per entry", asked, [[1], [2]]))
finally:
    rc.known_shops, rm.sqlite3.connect = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

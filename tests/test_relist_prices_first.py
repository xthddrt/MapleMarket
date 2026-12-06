"""A relist fetches the prices before it closes our store (tests/store_open_live.py, the store_reprice.txt branch): on
2026-12-05 07:31 and in the night of 12-05/06 a relist closed the store, then the server's prices timed out during a
deploy, and the store stood empty until they came. Now a failed fetch puts the relist off and leaves the store
standing; a fetched feed is the one the plan uses (no second fetch with the empty store window up). Source checks:
the opener drives the live game. Ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, "tests", "store_open_live.py"), encoding="utf-8").read()
checks = []
branch = src[src.index('if os.path.exists(os.path.join(ROOT, "store_reprice.txt")):'):]
branch = branch[:branch.index("\n# Where the store stands prices it")]
fetch, reopen = branch.find('"/api/feed"'), branch.find("reopened = store.reopen_here(hwnd)")
checks.append(("the relist branch fetches the feed, then reopens", (fetch >= 0, reopen >= 0, 0 <= fetch < reopen), (True, True, True)))
checks.append(("... the reopen only in the fetch's else: (a failed fetch leaves the store standing)",
               "except Exception" in branch[fetch:reopen] and "else:" in branch[fetch:reopen], True))
checks.append(("... and says so", "relist put off" in branch, True))
checks.append(("the plan takes the relist's feed when it has one", "feed = _prices if _prices is not None else {" in src, True))
checks.append(("_prices starts as None on every run", "reopened, _prices = False, None" in src, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

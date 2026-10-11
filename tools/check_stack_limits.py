"""Check game_items.stack_limit against what the shops showed: a shop slot holds one stack, so no listing read exactly
may hold more of an item than its stack limit. Prints any item seen above its limit (none on 2026-10-11: 956 items),
and per kind of limit how many items were seen at exactly the limit (the strongest evidence it's right).

    .venv/bin/python tools/check_stack_limits.py                     # central/central.db (deploy/fetch_central.py)
    .venv/bin/python tools/check_stack_limits.py --db market.db      # this PC's own data
"""
import os
import sqlite3
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv):
    path = argv[argv.index("--db") + 1] if "--db" in argv else os.path.join(ROOT, "central", "central.db")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    if "stack_limit" not in {r[1] for r in db.execute("PRAGMA table_info(game_items)")}:
        raise SystemExit(f"{path}: game_items has no stack_limit yet (build_game_items.py)")
    rows = db.execute("""SELECT g.item_id, g.name, g.stack_limit, g.stack_limit_source, MAX(l.quantity), COUNT(*)
                         FROM listings l JOIN game_items g ON g.item_id = l.item_id
                         WHERE l.name_checked = 1 AND l.item_id_checked = 1 AND l.price_checked = 1 AND l.quantity IS NOT NULL
                         GROUP BY g.item_id""").fetchall()
    over = [r for r in rows if r[4] > r[2]]
    print(f"{len(rows)} items seen in listings read exactly; {len(over)} seen above their stack limit")
    for iid, name, lim, src, seen, n in over:
        print(f"  OVER: {name} ({iid}): limit {lim} ({src}), a stack of {seen} seen ({n} listings)")
    by = defaultdict(lambda: [0, 0])
    for iid, name, lim, src, seen, n in rows:
        by[src][0] += 1
        by[src][1] += seen == lim
    for src, (n, full) in sorted(by.items()):
        print(f"  {src}: {n} items seen, {full} of them at exactly the limit")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

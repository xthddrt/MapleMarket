"""How stale every channel and room is (owner, 2026-10-14: "we should have a channels and rooms staleness"): hours
since each room was last crawled by any PC with most of its shops read (room_mover.FRESH_SQL, the same rule the
channel picker uses), from the server's /api/coverage. One line per channel, stalest channel first; '--' = no good
crawl in the last 3 days; '*' marks the PC on that channel now.

    .venv/bin/python tools/staleness.py [channels, default 1-20]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover
import sync_client

ROUTE = [1, 7, 8, 9, 10, 11, 6, 5, 4, 3, 2]


def main():
    spec = sys.argv[1] if len(sys.argv) > 1 else "1-40"
    a, _, b = spec.partition("-")
    channels = list(range(int(a), int(b or a) + 1))
    cov = sync_client.get(sync_client.load_config(), "/api/coverage", timeout=20)
    now = time.time()
    last = {}
    for ch, room, at, _ in cov.get("rooms", []):
        t = room_mover._jd(at)
        if t is not None:
            last[(int(ch), int(room))] = max(last.get((int(ch), int(room)), 0.0), t)
    busy = {}
    for ch, machine, at in cov.get("active", []):
        busy.setdefault(int(ch), set()).add(machine)
    rows = []
    for ch in channels:
        ages = {r: (now - last[(ch, r)]) / 3600 if (ch, r) in last else None for r in range(1, 12)}
        stalest = max((a for a in ages.values() if a is not None), default=None)
        never = any(a is None for a in ages.values())
        rows.append((ch, ages, stalest, never))
    rows.sort(key=lambda x: (not x[3], -(x[2] or 0)))
    print("hours since each room was last crawled with most of its shops read (any PC)")
    print(f"{'ch':>3} {'stalest':>8}   " + " ".join(f"r{r:<4}" for r in ROUTE) + "   on it now")
    for ch, ages, stalest, never in rows:
        cells = " ".join(f"{ages[r]:5.1f}" if ages[r] is not None else "   --" for r in ROUTE)
        s = "never" if never else f"{stalest:.1f} h"
        print(f"{ch:>3} {s:>8}   {cells}   {', '.join(sorted(busy.get(ch, ()))) or ''}")


if __name__ == "__main__":
    main()

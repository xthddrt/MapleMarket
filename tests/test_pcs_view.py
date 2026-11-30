"""The PCs tab's rules (central_server.pc_status, channel_staleness; owner, 2026-11-28). No server, no database."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARKET_ROOT", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "central"))
import central_server as cs  # noqa: E402

N = "2026-11-28T10:00:00Z"
now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
all_rooms = [(ch, r, "2026-11-28T11:50:00Z") for ch in range(1, 41) for r in range(1, 21)]
checks = [
    ("a line 90 s ago: live", cs.pc_status("2026-11-28T09:58:30Z", "Room 4", N), "live"),
    ("10 min ago: quiet", cs.pc_status("2026-11-28T09:50:00Z", "Room 4", N), "quiet"),
    ("30 min ago: down", cs.pc_status("2026-11-28T09:30:00Z", "Room 4", N), "down"),
    ("the buyer waiting in its store 30 min: live",
     cs.pc_status("2026-11-28T09:30:00Z", "=== our store stands: waiting for buy orders in it", N), "live"),
    ("... a sale from its store 30 min ago: live", cs.pc_status("2026-11-28T09:30:00Z", "our store sold 1 x Claw", N), "live"),
    ("... but 90 min: down", cs.pc_status("2026-11-28T08:30:00Z", "our store sold 1 x Claw", N), "down"),
    ("every room 10 min ago: the stalest and the median 10 min",
     cs.channel_staleness(all_rooms, now, now - timedelta(days=1)),
     {"worst_channel": 1, "worst_at": "2026-11-28T11:50:00Z", "median_at": "2026-11-28T11:50:00Z"}),
    ("one room of ch 13 3 h ago, left behind (an older visit of another room doesn't count): ch 13, 09:00",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (13, 2)] + [(13, 2, "2026-11-28T09:00:00-00:00"),
                                                                         (7, 3, "2026-11-28T10:00:00Z")],
                          now, now - timedelta(days=1))["worst_at"], "2026-11-28T09:00:00Z"),
    ("a room not visited in the window: as old as the window",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (5, 20)], now, now - timedelta(days=1))[
         "worst_channel"], 5),
    # (the scrapers' rule, channel_age.age; owner, 2026-11-29: "most stale channel displayed on pc should reconcile with
    #  how our channel staleness is chosen for most stale for next scraper")
    ("one room of ch 9 10 min behind the rest (under 20 min): not the channel's age, which stays 11:50",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (9, 4)] + [(9, 4, "2026-11-28T11:40:00Z")],
                          now, now - timedelta(days=1))["worst_at"], "2026-11-28T11:50:00Z"),
    ("three rooms of ch 22 at 10:00, 10:10 and 10:20: its 3rd-stalest, 10:20",
     cs.channel_staleness([v for v in all_rooms if v[0] != 22 or v[1] > 3] +
                          [(22, 1, "2026-11-28T10:00:00Z"), (22, 2, "2026-11-28T10:10:00Z"), (22, 3, "2026-11-28T10:20:00Z")],
                          now, now - timedelta(days=1)), {"worst_channel": 22, "worst_at": "2026-11-28T10:20:00Z",
                                                          "median_at": "2026-11-28T11:50:00Z"}),
]
bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)

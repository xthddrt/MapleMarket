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
    ("one room of ch 13 3 h ago (an older visit of another room doesn't count): ch 13, 09:00",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (13, 2)] + [(13, 2, "2026-11-28T09:00:00-00:00"),
                                                                         (7, 3, "2026-11-28T10:00:00Z")],
                          now, now - timedelta(days=1))["worst_at"], "2026-11-28T09:00:00Z"),
    ("a room not visited in the window: as old as the window",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (5, 20)], now, now - timedelta(days=1))[
         "worst_channel"], 5),
]
bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)

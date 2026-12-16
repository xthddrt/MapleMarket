"""The buy-order runner's time in the game (online.py): counted, no limit since 2026-12-15 (owner: "turn that off the 19
hour limit"), and the limit's own rule as it works when one is set (owner, 2026-11-25: at most 16 h in any 24 h, the time
logged out waiting for orders counted out). Temp ledger, no game. Ends with "FAILURES: n"."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import online  # noqa: E402

H = 3600
online.PATH = os.path.join(tempfile.mkdtemp(prefix="mm_online_"), "online.json")
checks = []
T = 1_800_000_000.0   # (a fixed "now")
near = lambda a, b: abs(a - b) < 61   # noqa: E731  (the minute steps)

day = [[T - 24 * H, T]]   # (in the game all day and night)
checks.append(("no limit: in for 24 h straight, a day may still be spent, and one out may come in at once",
               (online.LIMIT_S, online.available(T, day) >= online.BACK_S, online.available(T, day), online.back_at(now=T)),
               (None, True, 24 * H, T)))
online.note(True, T - 20 * H)
checks.append(("... the hours still counted, and said so", (near(online.used(T), 20 * H), online.why(T)),
               (True, "no login limit: 20.0 h in the game over the last 24 h")))
online.PATH += ".0"
online.LIMIT_S = 16 * H   # (the rule itself, checked at the limit it was written for)
checks.append(("nothing logged: 16 h may be spent", near(online.available(T, []), 16 * H), True))
checks.append(("in the last 16 h straight: nothing left", online.available(T, [[T - 16 * H, T]]), 0.0))
checks.append(("in 15 h straight up to now, out the 9 h before: 1 h left", near(online.available(T, [[T - 15 * H, T]]), H),
               True))
checks.append(("in 16 h, out 8 h since (24 h after the start): in again for 16 h (16 on, 8 off)",
               near(online.available(T, [[T - 24 * H, T - 8 * H]]), 16 * H), True))
checks.append(("in 16 h, out 4 h since: still nothing (the window holds all 16 h)",
               online.available(T, [[T - 20 * H, T - 4 * H]]), 0.0))
checks.append(("short logins add up: 8 x 2 h in the last day = 16 h: nothing left",
               online.available(T, [[T - k * 3 * H - 2 * H, T - k * 3 * H] for k in range(8)]), 0.0))
# the ledger: notes, a gap counted in, an out closing it
online.note(True, T - 2 * H)
online.note(True, T - H)            # (the runner noted it in again an hour later: the hour between counted in)
checks.append(("noted in 2 h ago and 1 h ago, still in: 2 h used now", near(online.used(T), 2 * H), True))
online.note(False, T - 0.5 * H)     # (out: counted in until the note)
checks.append(("...out 30 min ago: 1.5 h used, the 30 min since not", near(online.used(T), 1.5 * H), True))
online.note(True, T - 0.1 * H)
checks.append(("...in again 6 min ago: a new span (1.6 h)", near(online.used(T), 1.6 * H), True))
online.note(False, T)
checks.append(("an old span (25+ h) is dropped from the ledger at the next note",
               (online.note(True, T + 26 * H), online.spans(T + 26 * H)[0][0] >= T)[1], True))
online.note(False, T + 26 * H)
# back_at: in for the last 16 h, out from now: in again 8 h later (when the window has room for NEED_S)
online.PATH += ".2"
online.note(True, T - 16 * H)
online.note(False, T)
b = online.back_at(online.NEED_S, T)
checks.append(("in 16 h up to now: back at ~8 h from now (15-min steps)", T + 8 * H <= b <= T + 8 * H + 900, True))
checks.append(("the address never in the ledger (hashed)", "@" in open(online.PATH).read(), False))
# a record left "in" (a runner stopped, a display closed): the start's wait counted itself as in, forever; noted out
# first (task_runner.py --orders-only), the account is back once the window has room (2026-12-06: 3 lockouts)
online.PATH += ".3"
online.note(True, T - 20 * H)
checks.append(("a record left in: a wait from now counts as in, nothing left 8 h later", online.available(T + 8 * H), 0.0))
online.note(False, T)
checks.append(("noted out at the start: in again 8 h later", online.available(T + 8 * H) >= online.NEED_S, True))
checks.append(("...back_at says so", T + 8 * H <= online.back_at(online.NEED_S, T) <= T + 8 * H + 900, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

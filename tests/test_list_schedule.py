"""The website's lists (owner, 2026-11-29: "lets do sales and quotes every 1 hour and no 5 min mode ... prev-quoted list
only built when someone opens it"): Sales and Quotes remade only by the background thread, once an hour, a visit never
waits once a copy exists; Previously quoted made only when asked for. Offline (list_gz and the clock faked).

    python tests/test_list_schedule.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import review_server as rs  # noqa: E402
import tempfile  # noqa: E402

rs.LIST_DIR = tempfile.mkdtemp()

checks, built, now = [], [], [1000.0]
rs.list_gz = lambda db, key: (built.append(key) or (key.encode(), b"head"))
rs.sqlite3.connect = lambda *a, **k: type("D", (), {"close": lambda self: None, "row_factory": None})()
rs.time.monotonic = lambda: now[0]


def round_():
    for key in rs.WARM:
        rs.refresh_list(key, rs.LIST_WARM_S)


round_()
checks.append(("at start: Sales and Quotes made, Previously quoted not", list(built), ["sales", "quotes"]))
now[0] += 1200
round_()
rs.cached_list("sales"), rs.cached_list("quotes", head=True)
checks.append(("20 min on, visits too: nothing remade (no 5-min mode), the ready copy served", list(built), ["sales", "quotes"]))
now[0] += 2401
round_()
checks.append(("an hour on: remade", built[2:], ["sales", "quotes"]))
now[0] += 3500
checks.append(("a visit to an old Sales copy doesn't wait for a new one", (rs.cached_list("sales"), built[4:]), (b"sales", [])))
rs.cached_list("previous")
rs.cached_list("previous")
round_()
checks.append(("Previously quoted: made once when opened, not by the thread's rounds", built[4:], ["previous"]))
now[0] += 1801
rs.cached_list("previous")
checks.append(("... opened again with a copy over 30 min old: made again", built[-1], "previous"))

# a restart (the copies in memory gone): the saved copies taken while young enough, nothing remade
n = len(built)
rs._lists.clear()
round_()
checks.append(("after a restart: Sales and Quotes taken from their saved copies, not remade",
               (built[n:], rs.cached_list("sales")), ([], b"sales")))
for name in os.listdir(rs.LIST_DIR):   # saved 2 h ago
    os.utime(os.path.join(rs.LIST_DIR, name), (rs.time.time() - 7200,) * 2)
rs._lists.clear()
round_()
checks.append(("... saved copies over an hour old: remade", built[n:], ["sales", "quotes"]))
rs._lists.clear()
checks.append(("Previously quoted saved 2 h ago, opened after a restart: made again", (rs.cached_list("previous"), built[-1]),
               (b"previous", "previous")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

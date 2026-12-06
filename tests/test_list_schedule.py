"""The website's lists (owner, 2026-11-29: "lets do sales and quotes every 1 hour and no 5 min mode ... prev-quoted list
only built when someone opens it"): Sales and Quotes remade only by the background thread, once an hour, a visit never
waits once a copy exists; Previously quoted made only when asked for. Offline (list_gz and the clock faked).

    python tests/test_list_schedule.py      ends with FAILURES: n
"""
import os as _os
_os.environ["MARKET_LISTS"] = "on"   # (the Sales and Quotes lists, off on the site since 2026-12-06: tested on)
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
two_h_ago = rs.time.time() - 7200
for name in os.listdir(rs.LIST_DIR):   # saved 2 h ago
    os.utime(os.path.join(rs.LIST_DIR, name), (two_h_ago,) * 2)
rs._lists.clear()
round_()
checks.append(("... saved copies over an hour old: remade", built[n:], ["sales", "quotes"]))
rs._lists.clear()
checks.append(("Previously quoted saved 2 h ago, opened after a restart: made again", (rs.cached_list("previous"), built[-1]),
               (b"previous", "previous")))

# a save cut short between its two files (the head from a newer build than the whole list): not taken, made again
ten_min_ago = rs.time.time() - 600
for name in os.listdir(rs.LIST_DIR):
    os.utime(os.path.join(rs.LIST_DIR, name), (ten_min_ago,) * 2)
os.utime(os.path.join(rs.LIST_DIR, "sales.head.gz"))
n = len(built)
rs._lists.clear()
round_()
checks.append(("a head newer than its whole list: Sales made again, Quotes (both 10 min old) taken", built[n:], ["sales"]))
checks.append(("no .tmp file left", [f for f in os.listdir(rs.LIST_DIR) if f.endswith(".tmp")], []))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "central_server.py"), encoding="utf-8").read()
checks.append(("new sales rules at start: the saved lists thrown away",
               'if state["rebuild"]:' in src and "shutil.rmtree(review_server.LIST_DIR" in src, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

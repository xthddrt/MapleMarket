"""A log post turned away when write_lock stays busy (central_server.PC_LOG_WAIT_S; 2026-11-29 07:35-08:18 UTC about 1,000
posts waited behind the lock and uploads timed out for 43 min): None (503), nothing written; written once the lock is free.

    python tests/test_pclog_busy.py      ends with FAILURES: n
"""
import os
import sys
import tempfile
import threading

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

cs.DB = cs.open_db()
cs.PC_LOG_WAIT_S = 0.2
n = lambda: cs.DB.execute("SELECT COUNT(*) FROM pc_log WHERE machine = 'pc-1'").fetchone()[0]   # noqa: E731
checks = []
got = []
with cs.write_lock:   # (an upload, or the sales worker, holding the lock)
    th = threading.Thread(target=lambda: got.append(cs.post_pclog({"machine": "pc-1", "lines": ["a", "b"]})))
    th.start()
    th.join(5)
checks.append(("busy past PC_LOG_WAIT_S: turned away (None), nothing written", (got, n()), ([None], 0)))
checks.append(("the lock is free again after a turned-away post", cs.write_lock.locked(), False))
checks.append(("free: written", (cs.post_pclog({"machine": "pc-1", "lines": ["a", "b"]}), n()), ({"n": 2}, 2)))
try:
    cs.post_pclog({"machine": "bad name!", "lines": []})
    checks.append(("a bad machine name is still refused", "no error", "ValueError"))
except ValueError:
    checks.append(("a bad machine name is still refused", "ValueError", "ValueError"))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)

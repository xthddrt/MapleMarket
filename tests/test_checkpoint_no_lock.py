"""The hourly cleanup's checkpoint never waits for the upload lock or for readers (2026-11-25 12:03-12:17 CST: a TRUNCATE
checkpoint under write_lock waited ~14 min for the website's readers, every upload behind it); the WAL is size-limited.

    python tests/test_checkpoint_no_lock.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile
import threading

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

checks = []
cs.DB = cs.open_db()
checks.append(("open_db: the WAL is cut back to 64 MB when it starts over",
               cs.DB.execute("PRAGMA journal_size_limit").fetchone()[0], 67108864))
cs.DB.execute("CREATE TABLE t (x)")
cs.DB.execute("INSERT INTO t VALUES (1)")
cs.DB.commit()
reader = sqlite3.connect(os.environ["MARKET_DB"])
reader.execute("BEGIN")
reader.execute("SELECT * FROM t").fetchall()   # (a reader holding its snapshot, as the website's long reads do)
done = threading.Event()
with cs.write_lock:   # (an upload in progress)
    th = threading.Thread(target=lambda: (cs.cleanup_images(), done.set()), daemon=True)
    th.start()
    th.join(10)
checks.append(("cleanup_images finishes while an upload holds write_lock and a reader is open", done.is_set(), True))
reader.close()

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)

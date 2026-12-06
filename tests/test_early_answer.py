"""A restart answers buy orders before the big database is open (owner, 2026-12-05: "answer buy orders right away"):
main() serves EARLY paths at once; every other request waits for READY. The price feed and the stock records too
(files and ops.db only): a store opened during a deploy timed out on /api/feed (2026-12-05/06)."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp()
os.makedirs(os.path.join(TMP, "feed_web"))   # (the price feed: a file, served before the big database is open)
with open(os.path.join(TMP, "feed_web", "items.json"), "w") as fh:
    fh.write('{"items": [], "meta": {"snapshot_ms": 0}}')
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ["INGEST_TOKEN"] = "t"
import central_server as cs  # noqa: E402

s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
real_open, SLOW = cs.open_db, 3.0
cs.open_db = lambda: (time.sleep(SLOW), real_open())[1]   # (the big database, slow to open)
sys.argv = ["central_server.py", "--port", str(PORT)]
threading.Thread(target=cs.main, daemon=True).start()


def get(path):
    t = time.time()
    for _ in range(50):   # (the port may not be open for the first moment)
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", headers={"Authorization": "Bearer t"})
            with urllib.request.urlopen(req, timeout=10) as r:
                json.loads(r.read())
            return time.time() - t
        except ConnectionRefusedError:
            time.sleep(0.02)
        except urllib.error.URLError as e:
            if not isinstance(e.reason, ConnectionRefusedError):
                raise
            time.sleep(0.02)
    raise RuntimeError("no answer")


checks = []
early = get("/api/orders/pending")
checks.append((f"buy orders answered while the database opens ({early:.2f} s)", early < 1.0))
feed = get("/api/feed")
checks.append((f"the price feed answered while the database opens ({feed:.2f} s)", feed < 1.0 and not cs.READY.is_set()))
inv = get("/api/inventory")
checks.append((f"stock records answered while the database opens ({inv:.2f} s)", inv < 1.0 and not cs.READY.is_set()))
late = get("/api/status")
checks.append((f"another request waits for it ({late:.2f} s)", late > 1.0 and cs.READY.is_set()))
again = get("/api/status")
checks.append((f"... and is answered at once after ({again:.2f} s)", again < 1.0))

fails = 0
for name, ok in checks:
    print(("ok  " if ok else "FAIL"), name)
    fails += not ok
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)

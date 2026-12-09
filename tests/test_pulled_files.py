"""The two files every PC pulls every 5 minutes (/api/feed, /api/equip-feed; owner, 2026-12-09: "Build it"): the server
answers 304 with no body when the PC holds its copy (sync_client.get_new sends the Last-Modified back), and the whole
file again once the refresh rewrites it; sync_client asks for gzip and unpacks it (the website's Caddy compresses).
A local server on a temp folder; ends with "FAILURES: n".

    python tests/test_pulled_files.py
"""
import gzip
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = tempfile.mkdtemp(prefix="mm_pulled_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402
import sync_client  # noqa: E402

checks = []
cs.TOKEN = "t"
cs.DB = cs.open_db()
srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CFG = {"server": f"http://127.0.0.1:{srv.server_address[1]}", "token": "t"}


def write(rel, obj, mtime):
    path = os.path.join(TMP, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh)
    os.utime(path, (mtime, mtime))


for path, rel in (("/api/feed", "feed_web/items.json"), ("/api/equip-feed", "equip_deviation_web/equip_feed.json")):
    try:
        sync_client.get(CFG, path)
        checks.append((f"{path}: none yet is a 404", "no error", "404"))
    except sync_client.urllib.error.HTTPError as e:
        checks.append((f"{path}: none yet is a 404", e.code, 404))
    write(rel, {"meta": {"snapshot_ms": 1}, "items": []}, 1_800_000_000)
    d, lm = sync_client.get_new(CFG, path, None)
    checks.append((f"{path}: the first pull, whole, with its stamp", (d["meta"]["snapshot_ms"], bool(lm)), (1, True)))
    checks.append((f"{path}: the same copy again: 304, nothing sent", sync_client.get_new(CFG, path, lm), (None, lm)))
    write(rel, {"meta": {"snapshot_ms": 2}, "items": []}, 1_800_001_800)   # (the next refresh, 30 min on)
    d2, lm2 = sync_client.get_new(CFG, path, lm)
    checks.append((f"{path}: rewritten: whole again, a new stamp", (d2["meta"]["snapshot_ms"], lm2 != lm), (2, True)))
    checks.append((f"{path}: get() as before", sync_client.get(CFG, path)["meta"]["snapshot_ms"], 2))
    try:
        sync_client.get_new(dict(CFG, token="x"), path, lm2)
        checks.append((f"{path}: a wrong token, even with a stamp: 401", "no error", 401))
    except sync_client.urllib.error.HTTPError as e:
        checks.append((f"{path}: a wrong token, even with a stamp: 401", e.code, 401))

# the buyer: a 304 keeps the copy it holds (and what the claims' prices put in it); a new file replaces it
import buyer  # noqa: E402
sync_client.load_config, sync_client.configured = (lambda: CFG), (lambda: True)
buyer._pull_feed()
meta = buyer._feed["meta"]
buyer._feed["items"][7] = {"item_id": 7}   # (as take_prices)
buyer._pull_feed()
checks.append(("buyer feed: unchanged, the copy held kept", (buyer._feed["meta"] is meta, 7 in buyer._feed["items"]), (True, True)))
buyer._equip_table()
t = buyer._equip["table"]
buyer._equip["pulled"] = 0.0
buyer._equip_table()
checks.append(("buyer equipment table: unchanged, the copy held kept", buyer._equip["table"] is t and t is not None, True))
write("feed_web/items.json", {"meta": {"snapshot_ms": 3}, "items": []}, 1_800_003_600)
buyer._pull_feed()
checks.append(("buyer feed: rewritten, replaced", (buyer._feed["meta"]["snapshot_ms"], 7 in buyer._feed["items"]), (3, False)))


class Gz(BaseHTTPRequestHandler):   # (as Caddy: gzip when asked)
    def do_GET(self):
        asked = "gzip" in self.headers.get("Accept-Encoding", "")
        body = gzip.compress(b'{"ok": 1}') if asked else b'{"ok": 0}'
        self.send_response(200)
        if asked:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


gz = ThreadingHTTPServer(("127.0.0.1", 0), Gz)
threading.Thread(target=gz.serve_forever, daemon=True).start()
checks.append(("asks for gzip and unpacks it", sync_client.get({"server": f"http://127.0.0.1:{gz.server_address[1]}", "token": "t"},
                                                               "/x"), {"ok": 1}))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL") + f" {name}" + ("" if ok else f" | got {got!r} want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)

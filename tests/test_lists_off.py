"""The Sales and Quotes tabs off (owner, 2026-12-06: "i want to phase out sales and quotes tab. just hide those for now. so
i can bring it back if i want them. but i don't see the need to constantly re-update those"): nothing made ahead, "/"
opens the Fair price tab, their data answers 404, central.db keeps no change log for them, and every page hides their
buttons. Temp folder, the server on 127.0.0.1.

    python tests/test_lists_off.py      ends with FAILURES: n
"""
import glob
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("MARKET_LISTS", None)
os.environ.pop("REVIEW_PASSWORD", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import central_server as cs  # noqa: E402
import review_server  # noqa: E402
import sales  # noqa: E402

checks = []
checks.append(("off by default: nothing made ahead", (review_server.LISTS_ON, review_server.WARM), (False, ())))
cs.DB = db = cs.open_db()
sales.ensure_table(db)
db.execute("CREATE TABLE IF NOT EXISTS web_changes (id INTEGER PRIMARY KEY, tbl TEXT NOT NULL, row_id INTEGER NOT NULL)")
db.execute("CREATE TRIGGER web_sales_ins AFTER INSERT ON sales BEGIN INSERT INTO web_changes (tbl, row_id) VALUES ('s', NEW.id); END")
db.execute("INSERT INTO web_changes (tbl, row_id) VALUES ('s', 1)")
# (the price refresh before's change log, read by nothing since the sales-only refresh: dropped at a start)
db.execute("CREATE TABLE fp_changes (id INTEGER PRIMARY KEY, jd REAL)")
db.execute("CREATE TRIGGER fp_scans_ins AFTER INSERT ON scans BEGIN INSERT INTO fp_changes (jd) VALUES (1); END")
cs.ensure_web_changes(db)
db.commit()
triggers = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
checks.append(("their change log: triggers dropped and emptied; the old refresh's log and triggers dropped too",
               (sorted(triggers), db.execute("SELECT count(*) FROM web_changes").fetchone()[0],
                db.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('fp_changes', 'sid_changes')").fetchone()[0]),
               ([], 0, 0)))

from http.server import ThreadingHTTPServer  # noqa: E402


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
opener = urllib.request.build_opener(NoRedirect)


def status(path):
    try:
        r = opener.open(base + path)
        return r.status, r.headers.get("Location")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location")


cs.READY.set()
checks.append(('"/" opens the Fair price tab', status("/"), (302, "/fair")))
checks.append(("their page and data: 404", [status(p)[0] for p in ("/sales", "/api/sales", "/api/quotes?head=1")], [404, 404, 404]))
srv.shutdown()
hidden = []
for p in sorted(glob.glob(os.path.join(ROOT, "review", "*.html"))):
    s = open(p).read()
    if '<div class="tabs"><a' in s and "market.html" not in p and "review.html" not in p:   # (links since 2026-12-15)
        hidden.append((os.path.basename(p), 'data-lists hidden href="/sales">Sales' in s))
checks.append(("every page's tab bar hides Sales and Quotes", all(h for _, h in hidden) and len(hidden) >= 8, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

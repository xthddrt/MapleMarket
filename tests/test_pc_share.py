"""pc_share.py and the server's /api/pclog, /api/pcshot, /api/notes: a run's log lines reach the server as they're
written (a line still being written waits), the failure screenshots too (as JPEG), another PC reads them back, notes
between the PCs' Claude sessions. In a temp folder against a server on 127.0.0.1. Prints each check and ends with
"FAILURES: n"."""
import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_share_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

checks = []
cs.DB = cs.open_db()
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cfgp = os.path.join(TMP, "cfg.json")
json.dump({"machine": "desk2", "server": f"http://127.0.0.1:{srv.server_address[1]}", "token": "t0ken"}, open(cfgp, "w"))
import sync_client  # noqa: E402
sync_client.CONFIG = cfgp
import pc_share  # noqa: E402
pc_share.SEND_S = 0.3
pc_share.ROOT = TMP

log_path = os.path.join(TMP, "crawl_test.log")
fh = open(log_path, "w", encoding="utf-8", buffering=1)
fh.write("Started 2026-10-12 21:40:00\n=== SWAP 1: taking the stock from Thrifty\n")
pc_share.start(log_path)
time.sleep(1.2)
fh.write("  couldn't get the dot onto 118.5\n  half a li")   # (the last line not finished yet)
time.sleep(1.2)
got = [l for _, _, l in pc_share.log_lines("desk2", 50)]
checks.append(("the run's lines on the server, a line still being written not yet",
               got, ["Started 2026-10-12 21:40:00", "=== SWAP 1: taking the stock from Thrifty",
                     "  couldn't get the dot onto 118.5"]))
fh.write("ne\n")
time.sleep(1.2)
checks.append(("...and once it's finished", pc_share.log_lines("desk2", 1)[0][2], "  half a line"))
first = pc_share.log_lines("desk2", 50)[0][0]
checks.append(("after an id: only the newer lines", [l for _, _, l in pc_share.log_lines("desk2", 50, after=first + 2)],
               ["  half a line"]))

# a failure screenshot: sent as JPEG, listed, fetched back
day = datetime.now().strftime("%Y-%m-%d")
d = os.path.join(TMP, "captures", day, "failed")
os.makedirs(d, exist_ok=True)
img = np.full((768, 1366, 3), 90, np.uint8)
cv2.putText(img, "AMWF", (600, 400), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
cv2.imwrite(os.path.join(d, "214001_trade_meet.png"), img)
time.sleep(2.0)
files = pc_share._get("/api/pcshot?machine=desk2")["files"]
checks.append(("the screenshot on the server, as JPEG", [f[0] for f in files], ["214001_trade_meet.jpg"]))
out = os.path.join(TMP, "back.jpg")
sys.argv = ["pc_share.py", "shot", "desk2", "214001_trade_meet.jpg", out]
pc_share.main(sys.argv[1:])
back = cv2.imread(out)
checks.append(("fetched back: the same picture", back is not None and back.shape == img.shape and
               float(np.abs(back.astype(int) - img.astype(int)).mean()) < 3, True))
try:
    cs.store_pcshot("desk2", "../../evil.png", b"x")
    name = "kept as " + os.listdir(os.path.join(TMP, "pcshots", "desk2"))[-1]
except ValueError:
    name = "refused"
checks.append(("a screenshot name can't leave its folder", os.path.exists(os.path.join(TMP, "evil.png")), False))

# notes between the Claude sessions
pc_share._post("/api/notes", {"sender": "desk1", "recipient": "desk2", "text": "pull and run the receiver test"})
pc_share._post("/api/notes", {"sender": "desk2", "recipient": "desk1", "text": "done: FAILURES 0"})
pc_share._post("/api/notes", {"sender": "desk1", "recipient": "all", "text": "server deployed"})
to2 = [(n["sender"], n["text"]) for n in pc_share._get("/api/notes?recipient=desk2")["notes"]]
checks.append(("desk2's notes: its own and everyone's", to2, [("desk1", "pull and run the receiver test"),
                                                               ("desk1", "server deployed")]))
to1 = [n["text"] for n in pc_share._get("/api/notes?recipient=desk1")["notes"]]
checks.append(("desk1's notes", to1, ["done: FAILURES 0", "server deployed"]))

# wait: blocks until another PC's note comes (not our own), then returns it
last = max(n["id"] for n in pc_share.all_notes("desk2"))
got = {}
th = threading.Thread(target=lambda: got.setdefault("notes", pc_share.wait_notes("desk2", last, every=0.2, timeout=10)))
th.start()
time.sleep(0.6)
pc_share._post("/api/notes", {"sender": "desk2", "recipient": "all", "text": "our own broadcast"})
time.sleep(0.6)
checks.append(("wait: our own note doesn't end it", th.is_alive(), True))
pc_share._post("/api/notes", {"sender": "desk1", "recipient": "desk2", "text": "your turn: start the receiver"})
th.join(5)
checks.append(("wait: ends with the other PC's note", [n["text"] for n in got.get("notes", [])],
               ["your turn: start the receiver"]))

# a run's last lines and screenshots: sent when it ends (the thread dies with the run: desk2's swap 3 tail and its
# screenshot never got there), here a run that ends long before the next regular send
import subprocess  # noqa: E402
cfg3 = os.path.join(TMP, "cfg3.json")
json.dump({"machine": "desk3", "server": f"http://127.0.0.1:{srv.server_address[1]}", "token": "t0ken"}, open(cfg3, "w"))
run = f"""
import sys, time
sys.path.insert(0, {ROOT!r})
import cv2, numpy as np, sync_client
sync_client.CONFIG = {cfg3!r}
import pc_share
pc_share.SEND_S, pc_share.ROOT = 3600, {TMP!r}
fh = open({os.path.join(TMP, "crawl_end.log")!r}, "w", encoding="utf-8", buffering=1)
fh.write("Started\\n")
pc_share.start(fh.name)
time.sleep(1.0)
fh.write("=== LIVE TEST FAILED: the last line\\nFINISHED\\n")
cv2.imwrite({os.path.join(d, "220000_trade_no_request.png")!r}, np.full((768, 1366, 3), 40, np.uint8))
"""
subprocess.run([sys.executable, "-c", run], timeout=60)
checks.append(("the run's last lines, sent as it ended", [l for _, _, l in pc_share.log_lines("desk3", 50)],
               ["Started", "=== LIVE TEST FAILED: the last line", "FINISHED"]))
checks.append(("...and its last screenshot", "220000_trade_no_request.jpg" in
               [f[0] for f in pc_share._get("/api/pcshot?machine=desk3")["files"]], True))

# the log kept to its last PC_LOG_KEEP lines
cs.PC_LOG_KEEP = 5
cs.post_pclog({"machine": "mac", "lines": [f"line {i}" for i in range(12)]})
checks.append(("only the last lines kept", [r[0] for r in cs.DB.execute("SELECT line FROM pc_log WHERE machine = 'mac'")],
               [f"line {i}" for i in range(7, 12)]))
fh.close()
srv.shutdown()

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)

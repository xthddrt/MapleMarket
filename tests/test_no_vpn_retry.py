"""No VPN, retried in time (owner, 2026-11-30: "fix this no vpn thing. make sure we are retrying in a timely manner say
every 2 min if no vpn and sandbox can't be up", "maybe 15 seconds"; :6 at 00:04-00:10: Mysterium answered every connect
with HTTP 429, no tunnel, no sandbox, then a 5 min wait):
- linux/vpn_netns.sh myst_connect: a 429 is the same connect again every RATE_WAIT_S, RATE_TRIES in all, then exit 9;
  any other answer passed through at once.
- login: a round whose sandbox was refused for want of its VPN (sandbox.sh's logs/sandbox-N.novpn) waits WAIT_NO_VPN_S.
Offline: mystvpn faked.

    python tests/test_no_vpn_retry.py      ends with FAILURES: n
"""
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import login  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
tmp = tempfile.mkdtemp()
src = open(os.path.join(ROOT, "linux", "vpn_netns.sh"), encoding="utf-8").read()
fn = re.search(r"^myst_connect\(\) \{.*?^\}", src, re.S | re.M).group(0)
script = os.path.join(tmp, "t.sh")
with open(script, "w") as f:
    f.write(f"""set -eu
NS=mmT; RATE_WAIT_S=0; RATE_TRIES=4; C={tmp}/count; echo 0 > $C
myst() {{ n=$(( $(cat $C) + 1 )); echo $n > $C
  case "$MODE" in ok2) [ $n -ge 3 ] && {{ echo connected; return 0; }}; echo "HTTP status 429 (Too Many Requests)"; return 1;;
  always) echo "HTTP status 429 (Too Many Requests)"; return 1;; other) echo "not currently available"; return 1;; esac; }}
{fn}
rc=0; out=$(myst_connect --x) || rc=$?; echo "$rc|$out|$(cat $C)"
""")
for mode, want, name in (("ok2", "0|connected|3", "429 twice, then through: connected on the 3rd"),
                         ("always", "9||4", "429 every time: 4 tries, then exit 9 (the connect stopped)"),
                         ("other", "1|not currently available|1", "another answer: passed through at once")):
    got = subprocess.run(["bash", script], env={**os.environ, "MODE": mode}, capture_output=True, text=True).stdout.strip()
    checks.append((f"myst_connect: {name}", got, want))

# a refused saved connection says Mysterium's own words: the wait and the limit (2026-12-16)
import http.server   # noqa: E402
import json   # noqa: E402
import threading   # noqa: E402


class Refuses(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(429)
        self.send_header("Retry-After", "42")
        self.send_header("X-RateLimit-Limit", "15")
        self.end_headers()
        self.wfile.write(b'{"error": "too many\\n connects"}')

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), Refuses)
threading.Thread(target=srv.serve_forever, daemon=True).start()
py = re.search(r"^resume\(\) \{.*?<<'PY'\n(.*?)^PY$", src, re.S | re.M).group(1)
conf = tempfile.mkdtemp()
os.makedirs(os.path.join(conf, "credentials"))
open(os.path.join(conf, "credentials", "access_token"), "w").write("t")
json.dump({"country": "CA", "city": "toronto", "public_key": "k", "ip_type": "residential"}, open(os.path.join(conf, "session.json"), "w"))
r = subprocess.run([sys.executable, "-I", "-", conf, "CA", "toronto"], capture_output=True, text=True,
                   input=py.replace("https://api.mysteriumvpn.com", f"http://127.0.0.1:{srv.server_port}"))
srv.shutdown()
checks.append(("resume refused: Mysterium's words in the log, no traceback", (r.returncode, r.stdout, all(
    w in r.stderr for w in ("HTTP 429", "Retry-After: 42", "X-RateLimit-Limit: 15", "too many")), "Traceback" in r.stderr), (1, "", True, False)))

d = tempfile.mkdtemp()
os.makedirs(os.path.join(d, "logs"))
saved, sr.ROOT, os.environ["DISPLAY"] = sr.ROOT, d, ":6"
t = time.time()
before = login._no_vpn_since(t)
open(os.path.join(d, "logs", "sandbox-6.novpn"), "w").close()
checks.append(("login: no mark: not a no-VPN round; a mark in the round: one; one from before the round: not",
               (before, login._no_vpn_since(t - 1), login._no_vpn_since(time.time() + 60)), (False, True, False)))
sr.ROOT = saved
checks.append(("sandbox.sh marks a start refused for want of its VPN",
               'touch "$MM/logs/sandbox-$N.novpn"' in open(os.path.join(ROOT, "linux", "sandbox.sh")).read(), True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

"""No rule against shared VPN exits (owner, 2026-12-07: "im ok with overlap mysterium vpn ip addresses. please do not have
a rule against that in the future"): linux/vpn_netns.sh and vpn_quality.py hold nothing of the 2026-12-05 one (an exit
another display or PC had passed over). What stays: the unreliable exits (BAD_FILE), `forget`, new_display.sh forgetting
its build exits. No network, no root.

    python tests/test_vpn_new_exit.py      ends with FAILURES: n
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_newexit_")
import vpn_quality as vq  # noqa: E402

checks = []
vq.STATE_DIR = os.path.join(TMP, "state")
vq.LOCAL = os.path.join(vq.STATE_DIR, "vpn_exits.jsonl")
vq.BAD_FILE = os.path.join(vq.STATE_DIR, "bad.txt")
vq.SERVER_BAD = os.path.join(vq.STATE_DIR, "server.json")
os.makedirs(vq.STATE_DIR)

# -- refresh: only the server's bad exits are kept (its whole list of exits is no longer a list to avoid)
with open(vq.LOCAL, "w") as f:
    f.write(json.dumps({"event": "up", "ip": "1.1.1.1", "at": time.time()}) + "\n")
import sync_client  # noqa: E402
saved = (sync_client.get, sync_client.load_config)
sync_client.load_config = lambda: {}
sync_client.get = lambda cfg, path, timeout=5: {"exits": [{"ip": "2.2.2.2"}, {"ip": "3.3.3.3"}], "bad": [{"ip": "3.3.3.3"}]}
try:
    vq.refresh()
finally:
    sync_client.get, sync_client.load_config = saved
checks.append(("refresh: BAD_FILE the server's bad ones; no list of exits other displays had",
               (open(vq.BAD_FILE).read().split(), sorted(os.listdir(vq.STATE_DIR)), hasattr(vq, "USED_FILE")),
               (["3.3.3.3"], ["bad.txt", "server.json", "vpn_exits.jsonl"], False)))

src = open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()
checks.append(("vpn_netns.sh: nothing passes over an exit for being another display's",
               [w for w in ("is_used", "used_ips", "strict_new", "USED_", "used_skips", "vpn_used_exits") if w in src], []))
checks.append(("forget: down, its history emptied", bool(re.search(r'^forget\) "\$0" down "\$N"\n\s+rm -f "\$HIST"', src,
                                                                 re.M)), True))
nd = open(os.path.join(ROOT, "linux", "new_display.sh")).read()
checks.append(("new_display.sh: a new display's build exits forgotten after the build, the server's bad list fetched first",
               (nd.index("vpn forget") > nd.index("end_build_display\n"), "vpn_quality.py refresh" in nd), (True, True)))
for script in ("vpn_netns.sh", "new_display.sh"):
    r = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", script)], capture_output=True, text=True)
    checks.append((f"{script} parses (bash -n)", (r.returncode, r.stderr), (0, "")))

bad = 0
for name, got_, want in checks:
    good = got_ == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got_!r}, want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

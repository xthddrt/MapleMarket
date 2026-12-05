"""linux/vpn_netns.sh's dns_true: an exit whose DNS blocks names (0.0.0.0 for geolocation.onetrust.com, the region
lookup a sandbox start needs) counts as reaching nothing, so connect takes the next exit (mini-4 :10's Toronto exit,
2026-12-05 11:46: the sandbox refused to start). Offline: dns_true taken from the script and run in bash, its lookup faked.

    python tests/test_vpn_dns_check.py      ends with FAILURES: n
"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = open(os.path.join(ROOT, "linux", "vpn_netns.sh"), encoding="utf-8").read()
FUNC = re.search(r"^dns_true\(\) \{.*?^\}\n", SCRIPT, re.S | re.M).group(0)
REACHES = re.search(r"^reaches\(\) \{.*?; \}$", SCRIPT, re.S | re.M).group(0)
# (the fake: `ip netns exec NS setpriv ... timeout 6 getent ahostsv4 NAME` prints $ANSWER as getent would)
HARNESS = r"""
NS=mm10; USERID=1000
ip() { [ -n "$ANSWER" ] && printf '%s STREAM geolocation.onetrust.com\n%s DGRAM\n' "$ANSWER" "$ANSWER"; [ -n "$ANSWER" ]; }
"""

checks = []


def run(answer):
    r = subprocess.run(["bash", "-c", HARNESS + FUNC + "dns_true"], env={**os.environ, "ANSWER": answer},
                       capture_output=True, text=True)
    return r.returncode, r.stderr.strip()


for answer, ok in (("104.18.32.137", True), ("172.64.155.119", True), ("0.0.0.0", False), ("127.0.0.1", False),
                   ("", False)):
    rc, err = run(answer)
    checks.append((f"answer {answer or 'none'}: {'kept' if ok else 'not kept, said why'}",
                   (rc == 0, bool(err) != ok), (ok, True)))
checks.append(("reaches needs the DNS check too", REACHES.endswith("&& dns_true; }"), True))

fails = 0
for name, got, want in checks:
    good = got == want
    fails += not good
    print(("ok   " if good else "FAIL ") + name + ("" if good else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)

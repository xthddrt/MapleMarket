"""linux/vpn_netns.sh VPN_COUNTRIES: exits only in the countries listed (owner, 2026-12-02: "lets only use vpn from Canada,
nothing from USA going forward until i change it"). A connect with no country tries this display's own last cities and
then FAST_PLACES, each only when its country is listed; a country given by hand that isn't listed is refused; `check`
fails for a tunnel up elsewhere; `allowed` answers for linux/sandbox.sh's live exit.
Offline: the functions taken from the script and run in bash.

    python tests/test_vpn_countries.py      ends with FAILURES: n
"""
import os
import re
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = open(os.path.join(ROOT, "linux", "vpn_netns.sh"), encoding="utf-8").read()
SANDBOX = open(os.path.join(ROOT, "linux", "sandbox.sh"), encoding="utf-8").read()


def part(pattern):
    return re.search(pattern, SCRIPT, re.S | re.M).group(0)


PARTS = "\n".join([
    part(r"^PLACES_OWN=\d+"),
    part(r"^FAST_PLACES=\(.*?\)"),
    part(r"^allowed_cc\(\) \{.*?\}$"),
    part(r"^allowed_places\(\) \{.*?^\}\n"),
    part(r"^connect_places\(\) \{.*?^\}\n"),
])
COUNTRIES = re.search(r'^VPN_COUNTRIES="([^"]*)"', SCRIPT, re.M).group(1)


def bash(body, countries=COUNTRIES, hist=""):
    with tempfile.NamedTemporaryFile("w", suffix=".hist", delete=False) as f:
        f.write(hist)
    try:
        out = subprocess.run(["bash", "-c", f'set -eu\nVPN_COUNTRIES="{countries}"; HIST="{f.name}"\n{PARTS}\n{body}'],
                             capture_output=True, text=True, timeout=30)
    finally:
        os.remove(f.name)
    return out


checks = []


def check(name, ok, detail=""):
    checks.append((name, ok))
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": {detail}"))


check("the setting is Canada only", COUNTRIES == "CA", COUNTRIES)

for cc, want in (("CA", 0), ("ca", 0), ("US", 1), ("us", 1), ("", 1), ("C", 1), ("CAN", 1)):
    rc = bash(f'allowed_cc "{cc}"').returncode
    check(f"allowed_cc {cc or '(empty)'}: {'yes' if want == 0 else 'no'}", rc == want, f"rc {rc}")

# own history, oldest first: "epoch ip country city"
HIST = "1 1.1.1.1 CA waterloo\n2 2.2.2.2 US washington\n3 3.3.3.3 CA regina\n4 4.4.4.4 US oregon\n"
CA_FAST = ["CA quebec", "CA montreal", "CA toronto", "CA ottawa", "CA calgary", "CA vancouver"]

out = bash("connect_places", hist=HIST)
places = out.stdout.split("\n")[:-1]
check("Canada only: no US place at all", not any(p.startswith("US ") for p in places), places)
check("Canada only: own Canadian cities first, newest first, then the Canadian fast places",
      places == ["CA regina", "CA waterloo"] + CA_FAST, places)

out = bash("connect_places", hist="")
check("no history: the Canadian fast places", out.stdout.split("\n")[:-1] == CA_FAST, out.stdout)

out = bash("connect_places", hist="1 9.9.9.9 US oregon\n2 8.8.8.8 US washington\n")
check("a display that was only in the US: still Canadian places to try", out.stdout.split("\n")[:-1] == CA_FAST,
      out.stdout)

out = bash("connect_places", countries="CA US", hist=HIST)
places = out.stdout.split("\n")[:-1]
check("set back to CA US: the US places come back, own 3 cities first",
      places[:3] == ["US oregon", "CA regina", "US washington"] and "US california" in places, places)

out = bash('printf "CA toronto\\nUS utah\\nca montreal\\n" | allowed_places')
check("allowed_places keeps only listed countries", out.stdout.split("\n")[:-1] == ["CA toronto", "ca montreal"],
      out.stdout)

# The places in `connect` and the refusal of a country given by hand; `check` and `allowed`
connect = part(r"^connect\).*?mark_wg ;;")
check("connect with no country uses connect_places", "places=$(connect_places)" in connect)
check("connect refuses a country given by hand that isn't listed",
      re.search(r'allowed_cc "\$3" \|\| \{[^}]*exit 2; \}', connect) is not None)
check("connect doesn't keep an up tunnel in another country",
      re.search(r'allowed_cc "\$cc_now"; then echo "\$NS: connected, and it reaches out"; exit 0; fi', connect) is not None)
chk = part(r"^check\).*?;;")
check("check fails for a tunnel up in another country", "allowed_cc \"$cc_now\" ||" in chk and "exit 1" in chk, chk)
check("allowed subcommand", re.search(r'^allowed\) allowed_cc "\$\{3:-\}" ;;', SCRIPT, re.M) is not None)
check("sandbox.sh asks `allowed` for the live exit's country",
      'sudo -n "$VPNS" allowed "$N" "${EXIT_REGION%%;*}"' in SANDBOX)

for f in ("vpn_netns.sh", "sandbox.sh"):
    r = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", f)], capture_output=True, text=True)
    check(f"bash -n linux/{f}", r.returncode == 0, r.stderr)

fails = sum(1 for _, ok in checks if not ok)
print(f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)

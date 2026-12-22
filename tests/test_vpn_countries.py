"""linux/vpn_netns.sh VPN_COUNTRIES: exits only in the countries listed (owner, 2026-12-02: "lets only use vpn from Canada,
nothing from USA going forward until i change it"; 2026-12-22: Canada or the US again, "i want it to be all Canada or USA
VPNs are allowed"). A connect with no country tries this display's own last cities and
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


def bash(body, countries="CA", hist=""):   # (the setting as the owner gave it, 2026-12-02; the script's own may change)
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


check("the script's own setting: Canada and the US (owner, 2026-12-22)",
      re.search(r'^VPN_COUNTRIES="CA US"$', SCRIPT, re.M) is not None)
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

# (the setting live: "CA US": the script's own; the checks above ran at "CA", the Canada-only logic)
out = bash("connect_places", countries="CA US", hist="")
check("CA US, no history: the fast places in the script's order, the US ones first (the game's servers are in Oregon)",
      out.stdout.split("\n")[0] == "US oregon" and "CA quebec" in out.stdout and len(out.stdout.split("\n")[:-1]) == 12, out.stdout)
out = bash("connect_places", countries="CA US", hist=HIST)
places = out.stdout.split("\n")[:-1]
check("set back to CA US: the US places come back, own 3 cities first",
      places[:3] == ["US oregon", "CA regina", "US washington"] and "US california" in places, places)

# This PC's own places (PC_PLACES, `places`; owner, 2026-12-21, Mini-2: "prefer calgary Vancouver or Toronto vs Quebec")
with tempfile.NamedTemporaryFile("w", suffix=".places", delete=False) as pf:
    pf.write("CA calgary\nCA vancouver\nUS oregon\nCA toronto\n")
try:
    out = bash(f'PC_PLACES="{pf.name}"; connect_places', hist="")
    check("this PC's places: before FAST_PLACES, in their order, other countries left out, each once",
          out.stdout.split("\n")[:-1] == ["CA calgary", "CA vancouver", "CA toronto", "CA quebec", "CA montreal", "CA ottawa"],
          out.stdout)
    out = bash(f'PC_PLACES="{pf.name}"; connect_places', hist=HIST)
    check("this PC's places: after the display's own cities (the account stays where it was)",
          out.stdout.split("\n")[:-1][:4] == ["CA regina", "CA waterloo", "CA calgary", "CA vancouver"], out.stdout)
finally:
    os.remove(pf.name)
out = bash('PC_PLACES=/nonexistent; connect_places', hist="")
check("no PC_PLACES file: FAST_PLACES' order", out.stdout.split("\n")[:-1] == CA_FAST, out.stdout)

out = bash('printf "CA toronto\\nUS utah\\nca montreal\\n" | allowed_places')
check("allowed_places keeps only listed countries", out.stdout.split("\n")[:-1] == ["CA toronto", "ca montreal"],
      out.stdout)

# The places in `connect` and the refusal of a country given by hand; `check` and `allowed`
connect = part(r"^connect\).*?mark_wg ;;")
check("connect with no country uses connect_places", "places=$(connect_places)" in connect)
check("connect refuses a country given by hand that isn't listed",
      re.search(r'allowed_cc "\$3" \|\| \{[^}]*exit 2; \}', connect) is not None)
check("connect doesn't keep an up tunnel in another country",
      re.search(r'allowed_cc "\$cc_now"; then echo "\$NS: connected, and it reaches out"; exit 0\n', connect) is not None)
chk = part(r"^check\).*?;;")
check("check fails for a tunnel up in another country", "allowed_cc \"$cc_now\" ||" in chk and "exit 1" in chk, chk)
check("allowed subcommand", re.search(r'^allowed\) if ! allowed_cc "\$\{3:-\}" \|\| blocked "\$\{4:-\}"; then exit 1; fi ;;', SCRIPT, re.M) is not None)
check("sandbox.sh asks `allowed` for the live exit's country",
      'sudo -n "$VPNS" allowed "$N" "${EXIT_REGION%%;*}" "$(live_ip)"' in SANDBOX)

fails = sum(1 for _, ok in checks if not ok)
print(f"FAILURES: {fails}")
raise SystemExit(1 if fails else 0)

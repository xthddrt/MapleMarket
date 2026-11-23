"""linux/sandbox_identity.py: one identity per account (owner, 2026-11-16). Offline, in a temporary folder with a
made-up system.reg in Wine's format.

    python tests/test_sandbox_identity.py      ends with FAILURES: n
"""
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux"))
import sandbox_identity as si  # noqa: E402

REG = r"""WINE REGISTRY Version 2
;; All keys relative to \\Machine

[Software\\Microsoft\\Cryptography] 1700000000
#time=1da0000000000000
"MachineGuid"="11111111-2222-3333-4444-555555555555"

[Software\\Microsoft\\Windows NT\\CurrentVersion] 1700000000
#time=1da0000000000000
"InstallDate"=dword:65000000
"ProductId"="12345-oem-0000001-54321"
"RegisteredOwner"=""

[Software\\Wow6432Node\\Microsoft\\Windows NT\\CurrentVersion] 1700000000
"InstallDate"=dword:65000000
"ProductId"="12345-oem-0000001-54321"

[System\\CurrentControlSet\\Control\\ComputerName\\ComputerName] 1700000000
"ComputerName"="MAPLE"
"""

checks = []
with tempfile.TemporaryDirectory() as t:
    state, prefix = os.path.join(t, "state"), os.path.join(t, "prefix")
    os.makedirs(state)
    os.makedirs(prefix)
    reg = os.path.join(prefix, "system.reg")
    open(reg, "w").write(REG)
    open(os.path.join(state, "machine-id"), "w").write("ab" * 16)
    open(os.path.join(state, "mac"), "w").write("02:aa:bb:cc:dd:ee")

    a = si.ensure(state, "Physics11rz@gmail.com", prefix)
    ia = json.load(open(os.path.join(a, "identity.json")))
    checks.append(("the first account takes over the identity in use",
                   (ia["machine_id"], ia["mac"], ia["hostname"], ia["machine_guid"]),
                   ("ab" * 16, "02:aa:bb:cc:dd:ee", "maple", "11111111-2222-3333-4444-555555555555")))
    checks.append(("the old shared files are gone",
                   [os.path.exists(os.path.join(state, f)) for f in ("machine-id", "mac")], [False, False]))
    checks.append(("its folder is the account in lower case", os.path.basename(a), "physics11rz@gmail.com"))
    checks.append(("its files for sandbox.sh", [open(os.path.join(a, f)).read().strip() for f in ("machine-id", "mac", "hostname")],
                   ["ab" * 16, "02:aa:bb:cc:dd:ee", "maple"]))
    checks.append(("the registry unchanged for it (its own values)", open(reg).read(), REG))

    checks.append(("the same account: the same identity", si.ensure(state, "physics11rz@gmail.com", prefix), a))

    b = si.ensure(state, "remathrepa@gmail.com", prefix)
    ib = json.load(open(os.path.join(b, "identity.json")))
    checks.append(("another account: every value its own",
                   [ib[k] != ia[k] for k in ("machine_id", "mac", "hostname", "machine_guid")], [True] * 4))
    checks.append(("its values in the right shapes",
                   [bool(re.fullmatch(r"[0-9a-f]{32}", ib["machine_id"])),
                    bool(re.fullmatch(r"02(:[0-9a-f]{2}){5}", ib["mac"])),
                    bool(re.fullmatch(r"desktop-[a-z0-9]{7}", ib["hostname"])),
                    bool(re.fullmatch(r"[0-9a-f-]{36}", ib["machine_guid"]))], [True] * 4))
    checks.append(("a gateway MAC of its own, in its file, kept for the same account",
                   (bool(re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", ib["gateway_mac"])), ib["gateway_mac"] != ia["gateway_mac"],
                    ib["gateway_mac"] != ib["mac"], open(os.path.join(b, "gateway-mac")).read(), ia["gateway_mac"] == json.load(open(os.path.join(a, "identity.json")))["gateway_mac"]),
                   (True, True, True, ib["gateway_mac"], True)))
    old = json.load(open(os.path.join(a, "identity.json"))); del old["gateway_mac"]
    json.dump(old, open(os.path.join(a, "identity.json"), "w"))
    si.ensure(state, "physics11rz@gmail.com", prefix)
    checks.append(("an identity from before the gateway MAC gets one once, then keeps it",
                   (bool(re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", json.load(open(os.path.join(a, "identity.json")))["gateway_mac"])),
                    open(os.path.join(a, "gateway-mac")).read() == json.load(open(os.path.join(a, "identity.json")))["gateway_mac"]), (True, True)))
    checks.append(("hardware: a new account and the taken-over one have a graphics name and RAM size, no made-up CPU (the real one shows)",
                   [(h["cpu"], bool(h["gpu"]), bool(h["ram_kb"])) for h in (ia["hw"], ib["hw"])], [("", True, True)] * 2))
    old = json.load(open(os.path.join(b, "identity.json"))); old["hw"]["cpu"] = "13th Gen Intel(R) Core(TM) i5-13400"
    json.dump(old, open(os.path.join(b, "identity.json"), "w"))
    si.ensure(state, "remathrepa@gmail.com", prefix)
    now = json.load(open(os.path.join(b, "identity.json")))["hw"]
    checks.append(("hardware: the CPU name made up before 2026-11-22 is cleared at the next start, the rest kept", now, {**old["hw"], "cpu": ""}))
    si.ensure(state, "remathrepa@gmail.com", prefix)   # (the registry is the last account's again)
    text = open(reg).read()
    checks.append(("the registry has its MachineGuid and ComputerName",
                   (f'"MachineGuid"="{ib["machine_guid"]}"' in text, f'"ComputerName"="{ib["hostname"].upper()}"' in text),
                   (True, True)))
    other = lambda s: [ln for ln in s.splitlines() if not re.match(r'"(MachineGuid|ComputerName)"=', ln)]
    checks.append(("every other line as it was (ProductId and InstallDate: Wine's defaults, not per account)",
                   other(text), other(REG)))

    si.ensure(state, "physics11rz@gmail.com", prefix)
    checks.append(("back to the first account: its values in the registry again", open(reg).read(), REG))

    # where the sandbox says it is: the live exit's province / state -> zone, country -> Wine's Geo (owner, 2026-11-22: "follow the live exit")
    zf = si.zone_for
    checks.append(("zone: Canadian provinces (OneTrust codes), Wine's empty-name zones avoided",
                   [zf("CA", p) for p in ("ON", "QC", "AB", "BC", "MB", "SK", "NS", "NB", "PE", "NL", "NT", "YT")],
                   ["America/Toronto", "America/Toronto", "America/Denver", "America/Los_Angeles", "America/Chicago", "America/Regina",
                    "America/Halifax", "America/Halifax", "America/Halifax", "America/St_Johns", "America/Denver", "America/Whitehorse"]))
    checks.append(("zone: US states by state, one-zone countries by country, case does not matter",
                   [zf("US", "NY"), zf("us", "az"), zf("US", "TX"), zf("US", "CA"), zf("US", "HI"), zf("GB", "ENG"), zf("DE", ""), zf("GB", None)],
                   ["America/New_York", "America/Phoenix", "America/Chicago", "America/Los_Angeles", "Pacific/Honolulu", "Europe/London", "Europe/Berlin", "Europe/London"]))
    checks.append(("zone: none for a province or country it doesn't know (no UTC)", [zf("CA", "XX"), zf("CA", ""), zf("US", ""), zf("FR", "75"), zf("", ""), zf(None, None)], [None] * 6))
    checks.append(("zone: every mapped zone is a real zone and none is one Wine gives an empty name",
                   [z for z in set(si.STATE_ZONES.values()) | set(si.COUNTRY_ZONES.values())
                    if z in si.WINE_EMPTY_ZONES or (os.path.isdir("/usr/share/zoneinfo") and not os.path.exists("/usr/share/zoneinfo/" + z))], []))
    checks.append(("zone: every region it lists is two capital letters, every country it has a zone for has a Wine country",
                   (all(len(st) == 2 and st.isupper() for _, st in si.STATE_ZONES), set(si.COUNTRY_ZONES) | {c for c, _ in si.STATE_ZONES} <= set(si.COUNTRY_GEO)), (True, True)))
    uw = os.path.join(prefix, "user.reg")
    open(uw, "w").write('WINE REGISTRY Version 2\n\n[Control Panel\\\\International\\\\Geo] 1\n"Name"="US"\n"Nation"="244"\n\n[Other] 1\n"Name"="keep"\n')
    got = si.region(state, prefix, "ca", "ON")
    checks.append(("region: the zone file and Wine's country follow the exit; other keys stay",
                   (got, open(os.path.join(state, "timezone")).read(), open(uw).read()),
                   ("America/Toronto", "America/Toronto\n", 'WINE REGISTRY Version 2\n\n[Control Panel\\\\International\\\\Geo] 1\n"Name"="CA"\n"Nation"="39"\n\n[Other] 1\n"Name"="keep"\n')))
    try:
        si.region(state, prefix, "CA", "XX")
        checks.append(("region: an exit with no zone is an error and leaves the zone file alone", "no error", "error"))
    except ValueError:
        checks.append(("region: an exit with no zone is an error and leaves the zone file alone", open(os.path.join(state, "timezone")).read(), "America/Toronto\n"))
    try:
        si.region(state, prefix, "FR", "75")
        checks.append(("region: another country is an error too", "no error", "error"))
    except ValueError:
        checks.append(("region: another country is an error too", "error", "error"))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

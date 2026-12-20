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

RELEASE = re.compile(r'"(ProductName|ReleaseId|DisplayVersion|BuildLab|BuildLabEx|InstallDate|InstallTime)"=')
no_release = lambda text: "".join(ln for ln in text.splitlines(True) if not RELEASE.match(ln))   # (put there by put_values: checked below)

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
    checks.append(("the registry unchanged for it (its own values), apart from the Windows release values",
                   no_release(open(reg).read()), no_release(REG)))
    checks.append(("a Windows 10 Pro 21H1's release values in both CurrentVersion keys (the game's C 0x229 release id was -1)",
                   [open(reg).read().count(f'"{n}"="{v}"\n') for n, v in si.WINDOWS_VALUES.items()], [2] * 5))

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
                   other(no_release(text)), other(no_release(REG))))

    si.ensure(state, "physics11rz@gmail.com", prefix)
    checks.append(("back to the first account: its values in the registry again", no_release(open(reg).read()), no_release(REG)))
    one = os.path.join(t, "one.reg")
    open(one, "w").write(REG.replace('"RegisteredOwner"=""', '"RegisteredOwner"=""\n"ProductName"="Microsoft Windows 10"\n"ReleaseId"="2004"'))
    n1 = si.put_values(one, si.WINDOWS_KEYS, si.WINDOWS_VALUES)
    text1 = open(one).read()
    checks.append(("release values: a wrong one is replaced, the missing ones added where the key's values end, a second run changes nothing",
                   (n1, si.put_values(one, si.WINDOWS_KEYS, si.WINDOWS_VALUES), text1.count('"ProductName"="Windows 10 Pro"'), text1.count('"ReleaseId"="2009"'),
                    "2004" in text1, no_release(text1) == no_release(REG)),
                   (10 - 0, 0, 2, 2, False, True)))


    # the install date: each account its own, kept, in both CurrentVersion keys with InstallTime agreeing (owner, 2026-11-24: "Yes, do it")
    import struct
    def dates(text):
        d = [int(m, 16) for m in re.findall(r'"InstallDate"=dword:([0-9a-f]{8})', text)]
        q = [struct.unpack("<Q", bytes.fromhex(m.replace(",", "")))[0] for m in re.findall(r'"InstallTime"=hex\(b\):([0-9a-f,]+)', text)]
        return d, q
    ida = json.load(open(os.path.join(a, "identity.json")))["install_date"]
    idb = json.load(open(os.path.join(b, "identity.json")))["install_date"]
    checks.append(("install date: each account has its own, in the range of a Windows 10 21H1 install, not Wine's 2010 default",
                   (ida != idb, all(si.INSTALL_DATES[0] <= x < si.INSTALL_DATES[1] for x in (ida, idb)), 1273299354 in (ida, idb)),
                   (True, True, False)))
    si.ensure(state, "remathrepa@gmail.com", prefix)
    d, q = dates(open(reg).read())
    checks.append(("install date: the registry has the account's InstallDate and an InstallTime of the same second in both keys",
                   (d, [x // 10**7 - si.FILETIME_EPOCH for x in q]), ([idb, idb], [idb, idb])))
    si.ensure(state, "physics11rz@gmail.com", prefix)
    d, q = dates(open(reg).read())
    checks.append(("install date: the other account starts, its own date is in the registry, the same as before", (d, json.load(open(os.path.join(a, "identity.json")))["install_date"] == ida),
                   ([ida, ida], True)))
    old = json.load(open(os.path.join(b, "identity.json"))); del old["install_date"]
    json.dump(old, open(os.path.join(b, "identity.json"), "w"))
    si.ensure(state, "remathrepa@gmail.com", prefix)
    got = json.load(open(os.path.join(b, "identity.json")))["install_date"]
    si.ensure(state, "remathrepa@gmail.com", prefix)
    checks.append(("install date: an identity from before it gets one once, then keeps it",
                   (si.INSTALL_DATES[0] <= got < si.INSTALL_DATES[1], json.load(open(os.path.join(b, "identity.json")))["install_date"] == got), (True, True)))
    si.ensure(state, "physics11rz@gmail.com", prefix)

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

    # the game's own marks (maple_ur, the device stamp maple_hf2, ...) are each account's: not shared through the one prefix
    # (owner, 2026-11-24: "Yes, fix it", after the 11-23 and 11-24 recordings showed two accounts sending the same maple_ur)
    UR = '''WINE REGISTRY Version 2
;; All keys relative to \\\\User\\\\S-1-5-21-0-0-0-1000

[Software\\\\Wizet\\\\MapleStoryClassic] 1795555508
#time=1dc0000000000000
"LCWN"="Windia"
"maple_hf"=hex:00
"maple_hf2"=hex:f8,68,8a,64,6c,8a,64,5a,86,72,70,6c,88,6e,5a,70,66,86,62,60,8a,5a,60,\\
  64,f8,60,70,6c,6a,66,72,6e,72,62,f8,70,60,6a,64,62,64,5e,68,64,62,62,6c,64,\\
  60,64
"maple_te"=hex:79,d5,6a,d0,c9,60,8e,bf,2b,13
"maple_ur"=hex:28,48,56,56,47,57,2b,4c,53,53,70
"MapleLab_HybridCpu_Active"=dword:00000000

[Software\\\\Wizet\\\\MapleStoryClassic\\\\g0_80_0008D195] 1795555231
"maple_ur"="a sub key's own value, not a mark of the install"

[Software\\\\Wizet\\\\Other] 1
"maple_x"="not in the game's key"
'''
    state2, prefix2 = os.path.join(t, "state2"), os.path.join(t, "prefix2")
    os.makedirs(state2)
    os.makedirs(prefix2)
    ureg = os.path.join(prefix2, "user.reg")
    open(ureg, "w").write(UR)
    open(os.path.join(prefix2, "system.reg"), "w").write(REG)
    mine = lambda acct: os.path.join(state2, "id", acct, "markers.json")
    names = lambda: sorted(si.read_markers(ureg))
    checks.append(("marks: read as the values of the game's key only (continuation lines with them, sub keys and other keys not)",
                   (names(), len(si.read_markers(ureg)["maple_hf2"])), (["maple_hf", "maple_hf2", "maple_te", "maple_ur"], 3)))
    marks = ["maple_hf", "maple_hf2", "maple_te", "maple_ur"]
    others = ['"maple_ur"="a sub key\'s own value, not a mark of the install"', '"maple_x"="not in the game\'s key"']
    own_lines = lambda text: [ln for ln in text.splitlines() if ln.startswith('"maple_') and ln not in others]
    # (owner, 2026-12-02: "never any overlap": a prefix whose marks no account of this display made is a copy; until then the first
    #  account took them over, and a copied prefix handed one account's device stamp to the next)
    si.ensure(state2, "first@gmail.com", prefix2)
    foreign = [f for f in os.listdir(state2) if f.startswith("foreign-marks-")]
    checks.append(("marks: a prefix with marks but no account of this display behind them (a copy): set aside, the account starts with none",
                   (names(), len(foreign), sorted(json.load(open(os.path.join(state2, foreign[0])))) if foreign else None,
                    os.path.exists(mine("first@gmail.com")), open(ureg + ".before-marker-split").read() == UR,
                    open(os.path.join(state2, "marker-owner")).read().strip()),
                   ([], 1, marks, False, True, "first@gmail.com")))
    open(ureg, "w").write(UR)   # (the game makes the first account's own marks while it runs)
    si.ensure(state2, "first@gmail.com", prefix2)
    checks.append(("marks: the same account again: its set saved in its folder, the registry untouched",
                   (open(ureg).read() == UR, sorted(json.load(open(mine("first@gmail.com"))))), (True, marks)))
    si.ensure(state2, "second@gmail.com", prefix2)
    left = open(ureg).read()
    checks.append(("marks: another account starts with none (a fresh install); the sub key's and other keys' values and everything else stay",
                   (names(), [ln for ln in left.splitlines() if "maple_" in ln and "Hybrid" not in ln],
                    all(x in left for x in ('"LCWN"="Windia"', "MapleLab_HybridCpu_Active", "#time=1dc0000000000000", "[Software\\\\Wizet\\\\Other] 1")),
                    open(ureg + ".before-marker-split").read() == UR),
                   ([], others, True, True)))
    # (the game writes the second account's own marks while it runs)
    open(ureg, "w").write(left.replace('"LCWN"="Windia"\n', '"LCWN"="Windia"\n"maple_hf2"=hex:11,22\n"maple_ur"=hex:99\n'))
    si.ensure(state2, "first@gmail.com", prefix2)
    checks.append(("marks: back to the first account: its own set as it was, the second's saved in its folder",
                   (names(), own_lines(open(ureg).read()), json.load(open(mine("second@gmail.com")))["maple_ur"]),
                   (marks, own_lines(UR), ['"maple_ur"=hex:99\n'])))
    si.ensure(state2, "second@gmail.com", prefix2)
    checks.append(("marks: and the second again: its own set back, the first's gone from the registry",
                   (names(), [ln.strip() for ln in open(ureg).read().splitlines() if ln.startswith('"maple_hf2"') or ln.startswith('"maple_ur"=hex')]),
                   (["maple_hf2", "maple_ur"], ['"maple_hf2"=hex:11,22', '"maple_ur"=hex:99'])))
    # another display's account with the first's maple_ur, and a device stamp issued to the first's account number (a copy, once)
    import display_walls as dw
    enc = lambda s: ",".join("%02x" % (ord(c) * 2) for c in s[::-1])
    checks.append(("marks: a device stamp names the account number it was issued to",
                   dw.stamp_account(dw.marks_from_lines(si.read_markers(ureg + ".before-marker-split"))["maple_hf2"]), "197935680"))
    third = os.path.join(t, "maple-sandbox-9", "id", "third@gmail.com")
    os.makedirs(third)
    json.dump({"maple_ur": ['"maple_ur"=hex:28,48,56,56,47,57,2b,4c,53,53,70\n'],
               "maple_hf2": [f'"maple_hf2"=hex:{enc("20261201/101010|197935680|20-E01C38-7D689C-2E62E4|")}\n']},
              open(os.path.join(third, "markers.json"), "w"))
    si.ensure(state2, "first@gmail.com", prefix2)
    checks.append(("marks: put back without a value another account here has too (maple_ur; the stamp by its account number)",
                   names(), ["maple_hf", "maple_te"]))
    # a prefix rebuilt from nothing (no game key yet): the account's own saved set goes back in, the key made for it
    state3, prefix3 = os.path.join(t, "maple-sandbox-8"), os.path.join(t, "prefix3")
    os.makedirs(os.path.join(state3, "id", "solo@gmail.com"))
    os.makedirs(prefix3)
    open(os.path.join(state3, "marker-owner"), "w").write("solo@gmail.com\n")
    json.dump({"maple_te": ['"maple_te"=hex:01,02,03,04,05\n'], "maple_ur": ['"maple_ur"=hex:aa,bb,cc,dd,ee\n']},
              open(os.path.join(state3, "id", "solo@gmail.com", "markers.json"), "w"))
    u3 = os.path.join(prefix3, "user.reg")
    open(u3, "w").write('WINE REGISTRY Version 2\n\n[Software\\\\Wine] 1\n"Version"="win10"\n')
    open(os.path.join(prefix3, "system.reg"), "w").write(REG)
    si.ensure(state3, "solo@gmail.com", prefix3)
    checks.append(("marks: a rebuilt prefix gets the account's own set back, in a game key made for it; the rest stays",
                   (sorted(si.read_markers(u3)), '"Version"="win10"' in open(u3).read(),
                    open(u3).read().count("[Software\\\\Wizet\\\\MapleStoryClassic]")),
                   (["maple_te", "maple_ur"], True, 1)))
    checks.append(("marks: save-marks keeps the running account's live set in its folder",
                   (si.save_markers(state3, prefix3), sorted(json.load(open(os.path.join(state3, "id", "solo@gmail.com", "markers.json"))))),
                   ("solo@gmail.com", ["maple_te", "maple_ur"])))
    os.remove(ureg)
    si.ensure(state2, "second@gmail.com", prefix2)
    checks.append(("marks: a prefix without user.reg (nothing run yet) is no error and makes none", os.path.exists(ureg), False))

# One account a display, for good (owner, 2026-12-10: "they should all be unique for all accounts ... put it in the code so
# you can't forget"): the sandbox's start (this file's command line, as linux/sandbox.sh calls it) refuses a second account
import subprocess  # noqa: E402
one = tempfile.mkdtemp(prefix="mm_one_account_")
os.makedirs(os.path.join(one, "id", "first@gmail.com"))
checks.append(("one account: its own display holds no other", si.other_accounts(one, "First@gmail.com"), []))
checks.append(("one account: another account's display is someone else's", si.other_accounts(one, "new@gmail.com"),
               ["first@gmail.com"]))
os.makedirs(os.path.join(one, "id", "default"))
checks.append(("one account: a 'default' folder (built before its account was known) is nobody's",
               si.other_accounts(one, "first@gmail.com"), []))
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux", "sandbox_identity.py"), one, "new@gmail.com",
                    os.path.join(one, "no-prefix")], capture_output=True, text=True)
checks.append(("one account: the sandbox's start refuses the new account, says why, and makes no identity for it",
               (r.returncode, "a new account gets its own display" in r.stderr and "first@gmail.com" in r.stderr,
                os.path.exists(os.path.join(one, "id", "new@gmail.com"))), (1, True, False)))

with open(os.path.join(one, "account_override.json"), "w") as f:
    json.dump({"account": "New@gmail.com", "owner": "owner, 2026-12-20: do it"}, f)
checks.append(("one account: the owner's override lets the named account have the display",
               si.other_accounts(one, "new@gmail.com"), []))
checks.append(("one account: the override is for that account only", si.other_accounts(one, "third@gmail.com"),
               ["first@gmail.com"]))
with open(os.path.join(one, "account_override.json"), "w") as f:
    json.dump({"account": "new@gmail.com"}, f)
checks.append(("one account: an override without the owner's words is none", si.other_accounts(one, "new@gmail.com"),
               ["first@gmail.com"]))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

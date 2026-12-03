"""The game sandbox's identity for the account that signs in (linux/sandbox.sh; the identity protocol in
linux/RUN_ON_OWN_DISPLAY.md, owner, 2026-11-16: "one identity per account"): each account its own made-up machine-id,
MAC, host name (Windows' ComputerName with it) and Windows MachineGuid, made once and kept in
STATE/id/<account>/; never shared between accounts, never new per login.

    python3 linux/sandbox_identity.py STATE_DIR ACCOUNT PREFIX     prints the account's identity folder

Before Wine starts (no wineserver of the prefix running), the account's MachineGuid and ComputerName are written into
the prefix's system.reg, with the account's own install date (InstallDate and InstallTime; Wine's default was 2010-05-08, the same on every
Wine install and older than Windows 10) and a Windows 10 Pro 21H1's release values. ProductId and DigitalProductId stay as they are: Wine's
defaults, the same on every Wine install (wine.inf), so not identifying; a random one would stand out.
The game's own marks in user.reg (maple_ur, maple_hf2 = the device stamp, maple_hf, maple_te) are the account's too: kept in its folder and
put back when it starts (switch_markers), without any value another account on this PC has too. The user name isn't part of it yet
(the protocol's status).

    python3 linux/sandbox_identity.py save-marks STATE_DIR PREFIX  the prefix's marks saved to the folder of the account that ran
                                                                    last (linux/new_display.sh, before it sets a prefix aside)

Migration: the identity in use before this protocol (STATE/machine-id and STATE/mac, host name "maple", the prefix's
own MachineGuid) only ever went with one account in the sandbox; it becomes the identity of the account given the
first time this runs, so that account doesn't look like a new device.
"""
import glob
import hashlib
import json
import os
import time
import re
import secrets
import shutil
import string
import sys
import uuid

# (key, value name, kind): the registry values an identity owns
REG_VALUES = (
    ("Software\\\\Microsoft\\\\Cryptography", "MachineGuid", "guid"),
    ("System\\\\CurrentControlSet\\\\Control\\\\ComputerName\\\\ComputerName", "ComputerName", "computer_name"),
    ("System\\\\CurrentControlSet\\\\Control\\\\ComputerName\\\\ActiveComputerName", "ComputerName", "computer_name"),
)


def slug(account):
    return re.sub(r"[^a-z0-9@._-]", "_", (account or "").strip().lower()) or "default"


def computer_name(hostname):
    return hostname.upper()[:15]


# The router's MAC as the guest sees it: pasta answers ARP for the gateway with its own source MAC (-M), which defaults to the
# host's route interface: the PC's real Wi-Fi MAC before the per-display VPN, a random veth MAC after it, and NGS sends it
# (collected_info env_obj.gateway_mac; tls13.md 6, owner, 2026-11-22: "fix all the leaks"). Each account gets a stable made-up one.
# shortcut: vendor prefixes of common consumer routers, from memory and not checked against the IEEE list.
ROUTER_OUIS = ("50:c7:bf", "a0:63:91", "c0:56:27", "d8:07:b6", "9c:3d:cf", "04:d4:c4", "24:5a:4c", "b0:be:76")


def new_gateway_mac():
    return secrets.choice(ROUTER_OUIS) + ":" + ":".join(f"{b:02x}" for b in secrets.token_bytes(3))


# The graphics name an i5-13x00-class PC with its own graphics would show (this PC's silicon is the A782 iGPU: the Windows name of a
# UHD 730) and a made-up RAM size. No CPU name: the anti-cheat runs `cpuid` itself and puts a hash of the real brand string into its
# hardware id, so a made-up name made every report disagree with what it reads; the real model isn't unique to this PC (owner,
# 2026-11-22: "Use real CPU name"). An empty hw.cpu leaves Wine's cpuid code and /proc/cpuinfo alone (linux/sandbox_hardware.py).
# shortcut: a single graphics name and a made-up 15.5 to 15.95 GiB (a 16 GB PC as Windows shows it; NGS rounds it to 16); another PC needs its own list.
GPU = "Intel(R) UHD Graphics 730"
RAM_KB = (16_250_000, 16_720_000)
MADE_UP_CPUS = ("13th Gen Intel(R) Core(TM) i5-13400",)   # (what identities made 2026-11-22 before the change carry: cleared once)


def new_hw():
    return {"cpu": "", "gpu": GPU, "ram_kb": secrets.randbelow(RAM_KB[1] - RAM_KB[0]) // 4 * 4 + RAM_KB[0]}


def new_identity():
    alnum = string.ascii_lowercase + string.digits
    return {
        "machine_id": secrets.token_hex(16),
        "mac": "02:" + ":".join(f"{b:02x}" for b in secrets.token_bytes(5)),   # (locally administered, unicast)
        "hostname": "desktop-" + "".join(secrets.choice(alnum) for _ in range(7)),
        "machine_guid": str(uuid.uuid4()),
        "dmi": new_dmi(),
        "gateway_mac": new_gateway_mac(),
        "hw": new_hw(),
        "install_date": new_install_date(),
    }


# The PC's make, model, BIOS and board serial as Wine reads them from /sys/class/dmi/id (Windows' SMBIOS: WMI's
# Win32_BaseBoard, Win32_ComputerSystem, Win32_BIOS; the analytics SDK's mid2 hashes the board's model and serial).
# Hidden, every account sent the same blanks (owner, 2026-11-21: "include in the sandbox CPU and graphics card", "Yes,
# do that"). Retail LGA1700 boards an i5-14400 using its own graphics fits; '#' a digit, '@' a capital letter.
# shortcut: the boards' strings are as these makers usually fill them, not copied from a real board's dmidecode.
COMMON = {"product_version": "System Version", "product_serial": "System Serial Number", "product_sku": "SKU",
          "product_family": "To be filled by O.E.M.", "board_asset_tag": "Default string", "chassis_type": "3",
          "chassis_vendor": "Default string", "chassis_version": "Default string", "chassis_serial": "Default string",
          "chassis_tag": "Default string", "chassis_asset_tag": "Default string"}
BOARDS = (
    {"sys_vendor": "ASUS", "product_name": "System Product Name", "board_vendor": "ASUSTeK COMPUTER INC.",
     "board_name": "PRIME B760M-A D4", "board_version": "Rev 1.xx", "board_serial": "23#############",
     "bios_vendor": "American Megatrends Inc.", "bios_version": "1820", "bios_date": "03/20/2024"},
    {"sys_vendor": "Micro-Star International Co., Ltd.", "product_name": "MS-7D98", "product_version": "1.0",
     "board_vendor": "Micro-Star International Co., Ltd.", "board_name": "PRO B760M-A WIFI DDR4 (MS-7D98)",
     "board_version": "1.0", "board_serial": "07D9811_N@1E######",
     "bios_vendor": "American Megatrends International, LLC.", "bios_version": "1.H0", "bios_date": "05/14/2024"},
    {"sys_vendor": "Gigabyte Technology Co., Ltd.", "product_name": "B760M DS3H DDR4", "product_version": "Default string",
     "board_vendor": "Gigabyte Technology Co., Ltd.", "board_name": "B760M DS3H DDR4", "board_version": "x.x",
     "board_serial": "SN#######@###", "bios_vendor": "American Megatrends International, LLC.",
     "bios_version": "F15", "bios_date": "04/11/2024"},
)


def new_dmi():
    d = {**COMMON, **secrets.choice(BOARDS)}
    d["board_serial"] = "".join(secrets.choice(string.digits) if c == "#" else
                                secrets.choice(string.ascii_uppercase) if c == "@" else c for c in d["board_serial"])
    return d


def read_reg(path):
    """{(key, name): raw value text} of REG_VALUES as they are in system.reg."""
    want = {(k, n) for k, n, _ in REG_VALUES}
    got, key = {}, None
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        for line in f:
            if line.startswith("["):
                key = line[1:line.index("]")]
            elif key is not None:
                m = re.match(r'"([^"]+)"=(.*)', line.rstrip("\n"))
                if m and (key, m.group(1)) in want:
                    got[(key, m.group(1))] = m.group(2)
    return got


def write_reg(path, ident):
    """The identity's values into system.reg (only values already there; written to a new file, then swapped in)."""
    value = {"guid": f'"{ident["machine_guid"]}"', "computer_name": f'"{computer_name(ident["hostname"])}"'}
    targets = {(k, n): value[kind] for k, n, kind in REG_VALUES}
    out, key, done = [], None, set()
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        for line in f:
            if line.startswith("["):
                key = line[1:line.index("]")]
            else:
                m = re.match(r'"([^"]+)"=', line)
                if m and (key, m.group(1)) in targets:
                    line = f'"{m.group(1)}"={targets[(key, m.group(1))]}\n'
                    done.add((key, m.group(1)))
            out.append(line)
    tmp = path + ".identity-tmp"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.writelines(out)
    os.replace(tmp, path)
    return done


# What a Windows 10 21H1 Pro (build 19043) has under CurrentVersion and this prefix lacked: the game reads `ReleaseId` into C 0x229 (-1 "none" in the
# 11-23 recording, 2026-11-24; Windows has "2009"), and the prefix's ProductName was "Microsoft Windows 10" (Windows' is "Windows 10 Pro"; "Microsoft "
# is WMI's prefix). The same for every account, like the build: nothing here identifies an account. Not touched: the build number and UBR.
# The install date, one per account (owner, 2026-11-24: "Yes, do it"): the game reads `FirstInstallDateTime|InstallDate|InstallTime|` from the same
# key into C 0x96 and got `-|1273299354|0|`: Wine's default install date (2010-05-08, the same on every Wine install, long before Windows 10 build
# 19043 existed) and no InstallTime (a Windows 10 has both). Now each account has its own date, made once and kept in identity.json, between
# 2021-09-01 and 2024-11-01 (an install after that build shipped), with InstallTime (a FILETIME) agreeing with it, as Windows writes them.
INSTALL_DATES = (1630454400, 1730419200)
FILETIME_EPOCH = 11644473600   # (seconds from 1601 to 1970)


def new_install_date():
    return INSTALL_DATES[0] + secrets.randbelow(INSTALL_DATES[1] - INSTALL_DATES[0])


def install_values(ident):
    """InstallDate (a DWORD of Unix seconds) and InstallTime (a QWORD FILETIME, the same moment, with the sub-second part Windows has)."""
    unix = ident["install_date"]
    frac = int(hashlib.sha256(ident["machine_id"].encode()).hexdigest()[:8], 16) % 10**7
    return {"InstallDate": unix, "InstallTime": ("qword", (unix + FILETIME_EPOCH) * 10**7 + frac)}


WINDOWS_KEYS = ("Software\\\\Microsoft\\\\Windows NT\\\\CurrentVersion", "Software\\\\Wow6432Node\\\\Microsoft\\\\Windows NT\\\\CurrentVersion")
WINDOWS_VALUES = {"ProductName": "Windows 10 Pro", "ReleaseId": "2009", "DisplayVersion": "21H1",
                  "BuildLab": "19041.vb_release.191206-1406", "BuildLabEx": "19041.1.amd64fre.vb_release.191206-1406"}


def put_values(path, keys, values):
    """The values (strings, DWORDs, QWORDs) into each of `keys` in a registry file (a value already there is replaced, a missing one added at the end of the key's values,
    a key that isn't there is left alone); a new file swapped in only when something changed. Returns the number of lines changed or added."""
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        lines = f.readlines()
    def text(v):   # a str is a REG_SZ, an int a DWORD, ("qword", n) a REG_QWORD
        if isinstance(v, int):
            return f"dword:{v:08x}"
        if isinstance(v, tuple):
            return "hex(b):" + ",".join(f"{b:02x}" for b in v[1].to_bytes(8, "little"))
        return f'"{v}"'
    want = {name: f'"{name}"={text(value)}\n' for name, value in values.items()}
    out, i, changed = [], 0, 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        if line.startswith("[") and line[1:].startswith(tuple(k + "]" for k in keys)):
            body = []
            while i < len(lines) and not lines[i].startswith("["):
                body.append(lines[i])
                i += 1
            done = set()
            for j, b in enumerate(body):
                m = re.match(r'"([^"]+)"=', b)
                if m and m.group(1) in want:
                    done.add(m.group(1))
                    if b != want[m.group(1)]:
                        body[j], changed = want[m.group(1)], changed + 1
            at = len(body)
            while at > 0 and not body[at - 1].strip():
                at -= 1
            body[at:at] = [want[n] for n in want if n not in done]
            changed += len(want) - len(done)
            out.extend(body)
    if changed:
        with open(path + ".release-tmp", "w", encoding="utf-8", errors="surrogateescape") as f:
            f.writelines(out)
        os.replace(path + ".release-tmp", path)
    return changed


# The game's own marks on the install, in the prefix's user.reg: `maple_ur` (replayed in C 0x71 and C 0x7d), `maple_hf2` (the device stamp
# the server issues and the game sends back in C 0xb9 on the next connection), `maple_hf`, `maple_te`. The prefix is shared by every account of
# a display, so they were shared: two accounts sent the same maple_ur, and one account's first C 0xb9 carried a stamp issued to the other's
# account number (checked in the 11-23 and 11-24 recordings, 2026-11-24; owner: "Yes, fix it"). Now each account keeps its own set in its
# identity folder (markers.json): when a different account starts, the one that ran last has its set saved, and the new one's set is put in
# the registry, or none at all (a new account starts like a fresh install; the game makes its own). STATE/marker-owner says whose set the
# prefix holds.
# Never another account's (owner, 2026-12-02: "so there is never any overlap"): a prefix that holds marks no account of this display made
# (no marker-owner yet: a copy of another display's prefix) has them set aside (STATE/foreign-marks-<time>.json) and the account starts
# with its own set or none; until then the first account took over what the prefix had, and a copied prefix handed one account's device
# stamp to the next (linux/NEW_PC_SETUP.md said to delete them by hand). A set put back leaves out every value another account on this PC
# has too (any display's STATE/id/*/markers.json; the device stamp by the account number it was issued to): the game makes that one again.
# A prefix with no marks gets the account's own saved set back (a prefix rebuilt from nothing: linux/new_display.sh --rebuild).
MARKER_KEY = "Software\\\\Wizet\\\\MapleStoryClassic"   # (as user.reg spells it)
MARKER_RE = re.compile(r'"(maple_[^"]*)"=')


def _marker_span(lines):
    """(first, end) line numbers of the values directly in MARKER_KEY (its sub keys are another section), or None."""
    start = None
    for i, line in enumerate(lines):
        if line.startswith("["):
            if start is not None:
                return start, i
            start = i + 1 if line[1:].startswith(MARKER_KEY + "]") else None
    return (start, len(lines)) if start is not None else None


def read_markers(path):
    """{name: its lines, continuation lines included} of the maple_* values in user.reg."""
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        lines = f.readlines()
    span = _marker_span(lines)
    got = {}
    if span:
        i = span[0]
        while i < span[1]:
            m = MARKER_RE.match(lines[i])
            if m:
                j = i
                while lines[j].rstrip("\n").endswith("\\") and j + 1 < span[1]:
                    j += 1
                got[m.group(1)] = lines[i:j + 1]
                i = j
            i += 1
    return got


def write_markers(path, markers):
    """user.reg with exactly these maple_* values in MARKER_KEY (the others, and every other key, as they were); the key made, at the end,
    when it isn't there yet (a prefix where the game never ran) and there is something to put in it."""
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        lines = f.readlines()
    span = _marker_span(lines)
    if not span:
        if not markers:
            return True
        now = time.time()
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines += ["\n", f"[{MARKER_KEY}] {int(now)}\n", "#time=%x\n" % int((now + 11644473600) * 10 ** 7)]
        span = (len(lines), len(lines))
    body, kept, i, at = lines[span[0]:span[1]], [], 0, None
    while i < len(body):
        if MARKER_RE.match(body[i]):
            at = len(kept) if at is None else at   # (put back where the first one was: the same file when the set is the same)
            while body[i].rstrip("\n").endswith("\\") and i + 1 < len(body):
                i += 1
        else:
            kept.append(body[i])
        i += 1
    if at is None:
        at = len(kept)
        while at > 0 and not kept[at - 1].strip():
            at -= 1
    lines[span[0]:span[1]] = kept[:at] + [ln for name in sorted(markers) for ln in markers[name]] + kept[at:]
    with open(path + ".markers-tmp", "w", encoding="utf-8", errors="surrogateescape") as f:
        f.writelines(lines)
    os.replace(path + ".markers-tmp", path)
    return True


def _save_json(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path + ".tmp", "w") as out:
        json.dump(data, out, indent=1)
    os.replace(path + ".tmp", path)


def own_markers(state, me, markers):
    """markers without the values another account on this PC has too: every other account folder of this display (STATE/id/*) and of
    every display next to it (../maple-sandbox-*/id/*). The device stamp counts as the same when it names the same account number."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import display_walls as dw
    files = set(glob.glob(os.path.join(state, "id", "*", "markers.json")))
    files |= set(glob.glob(os.path.join(os.path.dirname(os.path.abspath(state)), "maple-sandbox-*", "id", "*", "markers.json")))
    others = []
    for f in sorted(os.path.realpath(x) for x in files):
        if os.path.basename(os.path.dirname(f)) == me:
            continue   # (the same account on another display of this PC: its own values)
        try:
            others.append(dw.marks_from_lines(json.load(open(f))))
        except (OSError, ValueError):
            pass
    values = dw.marks_from_lines(markers)
    keep = {}
    for name, lines in markers.items():
        b = values.get(name, b"")
        if name in dw.MARKS and len(b) >= 4 and any(o.get(name) == b for o in others):
            continue
        acct = dw.stamp_account(b) if name == "maple_hf2" else None
        if acct and any(dw.stamp_account(o.get("maple_hf2", b"")) == acct for o in others):
            continue
        keep[name] = lines
    return keep


def save_markers(state, prefix):
    """The prefix's maple_* values saved to the folder of the account that ran last (STATE/marker-owner); that account's name, or None."""
    path, owner_file = os.path.join(prefix, "user.reg"), os.path.join(state, "marker-owner")
    if not (os.path.exists(path) and os.path.exists(owner_file)):
        return None
    owner, have = open(owner_file).read().strip(), read_markers(path)
    if owner and have:
        _save_json(os.path.join(state, "id", owner, "markers.json"), have)
    return owner or None


def switch_markers(state, account, prefix):
    """The registry's maple_* values for the account that starts now (no wineserver of the prefix running): the account that ran last
    has the prefix's set saved to its folder; a different one gets its own saved set, or none; a prefix with marks no account of this
    display made has them set aside; one with none gets the account's saved set. What is put in leaves out other accounts' values."""
    path = os.path.join(prefix, "user.reg")
    if not os.path.exists(path):
        return
    me, owner_file = slug(account), os.path.join(state, "marker-owner")
    owner = open(owner_file).read().strip() if os.path.exists(owner_file) else None
    mine = lambda a: os.path.join(state, "id", a, "markers.json")
    saved = lambda: own_markers(state, me, json.load(open(mine(me)))) if os.path.exists(mine(me)) else {}
    have = read_markers(path)
    if owner is None and have:   # (a copy of another display's prefix, or one from before switch_markers: not this account's)
        _save_json(os.path.join(state, "foreign-marks-%s.json" % time.strftime("%Y%m%d-%H%M%S")), have)
        if not os.path.exists(path + ".before-marker-split"):
            shutil.copy2(path, path + ".before-marker-split")
        write_markers(path, saved())
    else:
        if have:
            _save_json(mine(owner), have)
        if owner != me or not have:
            if have and not os.path.exists(path + ".before-marker-split"):
                shutil.copy2(path, path + ".before-marker-split")   # (once: the registry as the accounts shared it)
            write_markers(path, saved())
    with open(owner_file, "w") as out:
        out.write(me + "\n")


def ensure(state, account, prefix):
    """The account's identity folder (made, or taken over from the identity in use before, the first time), its values
    written into the prefix's registry."""
    ids = os.path.join(state, "id")
    d = os.path.join(ids, slug(account))
    reg = os.path.join(prefix, "system.reg")
    f = os.path.join(d, "identity.json")
    if os.path.exists(f):
        ident = json.load(open(f))
        before = json.dumps(ident)
        ident.setdefault("dmi", new_dmi())   # (an identity from before 2026-11-21 / 22: added once, then kept)
        ident.setdefault("gateway_mac", new_gateway_mac())
        ident.setdefault("hw", new_hw())
        ident.setdefault("install_date", new_install_date())   # (an identity from before 2026-11-24: given one once, then kept)
        if ident["hw"].get("cpu") in MADE_UP_CPUS:   # (the made-up CPU name of before 2026-11-22: cleared once; the real one is shown)
            ident["hw"]["cpu"] = ""
        if json.dumps(ident) != before:
            with open(f + ".tmp", "w") as out:
                json.dump(ident, out, indent=1)
            os.replace(f + ".tmp", f)
    else:
        legacy = os.path.join(state, "machine-id")
        first = not os.path.isdir(ids) or not os.listdir(ids)
        if first and os.path.exists(legacy) and os.path.exists(reg):
            r = read_reg(reg)
            ident = {
                "machine_id": open(legacy).read().strip(),
                "mac": open(os.path.join(state, "mac")).read().strip(),
                "hostname": "maple",
                "machine_guid": r.get(("Software\\\\Microsoft\\\\Cryptography", "MachineGuid"), "").strip('"') or str(uuid.uuid4()),
                "dmi": new_dmi(),
                "gateway_mac": new_gateway_mac(),
                "hw": new_hw(),
                "install_date": new_install_date(),
                "migrated": "the identity in use before the protocol (2026-11-16)",
            }
        else:
            ident = new_identity()
        ident["account"] = account
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(f + ".tmp", "w") as out:
            json.dump(ident, out, indent=1)
        os.replace(f + ".tmp", f)
        for legacy_file in ("machine-id", "mac"):   # (now the account's; not left to look like a shared one)
            p = os.path.join(state, legacy_file)
            if os.path.exists(p) and ident.get("migrated"):
                os.remove(p)
    for name, key in (("machine-id", "machine_id"), ("mac", "mac"), ("hostname", "hostname"), ("gateway-mac", "gateway_mac")):
        with open(os.path.join(d, name), "w") as out:
            out.write(ident[key] + ("\n" if name not in ("mac", "gateway-mac") else ""))
    os.makedirs(os.path.join(d, "dmi"), exist_ok=True)   # (bound at /sys/class/dmi/id inside; linux/sandbox.sh)
    for name, value in ident["dmi"].items():
        with open(os.path.join(d, "dmi", name), "w") as out:
            out.write(value + "\n")
    if os.path.exists(reg):
        write_reg(reg, ident)
        put_values(reg, WINDOWS_KEYS, {**WINDOWS_VALUES, **install_values(ident)})
    switch_markers(state, account, prefix)
    return d


# Where the sandbox says it is: the time zone and country of its LIVE VPN exit (linux/sandbox_exit.py asks the exit itself at every start;
# owner, 2026-11-22: "fix the region and time zone to follow the live exit"). The launcher's web beacon and Chrome sent this PC's real zone
# (America/Regina, UTC-6) next to a Calgary/Ottawa exit IP, and NGS sent Wine's default country US while the analytics said CA.
# Zones are the ones Wine can name: tested 2026-11-22 on a throwaway prefix (Wine 11.0, TZ=<zone>, TimeZoneInformation): Edmonton, Vancouver,
# Winnipeg and Yellowknife give Windows an EMPTY zone name, so Alberta and the Northwest Territories use Denver, British Columbia Los_Angeles,
# Manitoba Chicago (the same clocks); Regina, Toronto, Halifax, St_Johns, New_York, Chicago, Denver, Phoenix, Los_Angeles, Anchorage,
# Honolulu, London and Berlin each give a real name (Whitehorse and Phoenix: "Mountain Standard Time (Mexico)", the same clock).
# shortcut: a US state or Canadian territory that spans two zones (FL IN KY MI TN TX KS NE ND SD OR ID, NU) gets its larger one; another country has no
# zone until it is added to COUNTRY_ZONES / COUNTRY_GEO (and CA / US by state): the start is then refused, not sent to UTC.
WINE_EMPTY_ZONES = ("America/Edmonton", "America/Vancouver", "America/Winnipeg", "America/Yellowknife")
ZONE_STATES = {
    "CA": {"America/Toronto": "ON QC NU", "America/Denver": "AB NT", "America/Los_Angeles": "BC", "America/Chicago": "MB",
           "America/Regina": "SK", "America/Halifax": "NS NB PE", "America/St_Johns": "NL", "America/Whitehorse": "YT"},
    "US": {"America/New_York": "CT DE DC FL GA IN KY ME MD MA MI NH NJ NY NC OH PA RI SC VT VA WV",
           "America/Chicago": "AL AR IL IA KS LA MN MS MO NE ND OK SD TN TX WI",
           "America/Denver": "CO ID MT NM UT WY", "America/Phoenix": "AZ", "America/Los_Angeles": "CA NV OR WA",
           "America/Anchorage": "AK", "Pacific/Honolulu": "HI"},
}
STATE_ZONES = {(cc, st): zone for cc, zs in ZONE_STATES.items() for zone, sts in zs.items() for st in sts.split()}
COUNTRY_ZONES = {"GB": "Europe/London", "DE": "Europe/Berlin"}   # (one zone for the whole country)
COUNTRY_GEO = {"CA": 39, "US": 244, "GB": 242, "DE": 94}   # (Windows GeoIDs)


def zone_for(country, state):
    """The IANA zone for the exit's country and province / state (OneTrust's codes: CA ON, US NY); None when none is known."""
    cc = (country or "").upper()
    return STATE_ZONES.get((cc, (state or "").upper())) or COUNTRY_ZONES.get(cc)


def write_geo(path, country):
    """The country into user.reg's Control Panel\\International\\Geo (Name and Nation); False when the key or country isn't there."""
    country = (country or "").upper()
    if country not in COUNTRY_GEO or not os.path.exists(path):
        return False
    out, in_geo, done = [], False, 0
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        for line in f:
            if line.startswith("["):
                in_geo = line.startswith("[Control Panel\\\\International\\\\Geo]")
            elif in_geo and line.startswith('"Name"='):
                line, done = f'"Name"="{country}"\n', done + 1
            elif in_geo and line.startswith('"Nation"='):
                line, done = f'"Nation"="{COUNTRY_GEO[country]}"\n', done + 1
            out.append(line)
    if done != 2:
        return False
    with open(path + ".region-tmp", "w", encoding="utf-8", errors="surrogateescape") as f:
        f.writelines(out)
    os.replace(path + ".region-tmp", path)
    return True


def region(state, prefix, country, province):
    """The exit's time zone into STATE/timezone (bound at /etc/timezone inside; TZ is set from it), its country into the prefix.
    ValueError when there is no zone or no Wine country for it: no fall back to UTC (the start is refused)."""
    zone = zone_for(country, province)
    if not zone or (country or "").upper() not in COUNTRY_GEO:
        raise ValueError(f"no time zone or Wine country known for exit {country or '?'} {province or '?'}: "
                         "add it to ZONE_STATES / COUNTRY_ZONES / COUNTRY_GEO in linux/sandbox_identity.py (test the zone with Wine first)")
    with open(os.path.join(state, "timezone"), "w") as f:
        f.write(zone + "\n")
    write_geo(os.path.join(prefix, "user.reg"), country)
    return zone


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "region":
        print(region(*sys.argv[2:]))
    elif len(sys.argv) == 4 and sys.argv[1] == "save-marks":
        print(save_markers(*sys.argv[2:]) or "")
    elif len(sys.argv) == 4:
        print(ensure(*sys.argv[1:]))
    else:
        sys.exit("usage: sandbox_identity.py STATE_DIR ACCOUNT PREFIX | sandbox_identity.py region STATE_DIR PREFIX COUNTRY PROVINCE")

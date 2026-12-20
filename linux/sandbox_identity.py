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
put back when it starts (switch_markers), without any value another account on this PC has too. The Windows user name is the account's
own too since 2026-12-05 (win_user: new identities; sandbox.sh gives it to every program inside).

    python3 linux/sandbox_identity.py save-marks STATE_DIR PREFIX  the prefix's marks saved to the folder of the account that ran
                                                                    last (linux/new_display.sh, before it sets a prefix aside)
    python3 linux/sandbox_identity.py rehardware STATE_DIR ACCOUNT PREFIX [--force] [--all]
                                                                    an existing account's board, BIOS, graphics name, RAM, install
                                                                    date, Windows user name and LAN address made right for this PC:
                                                                    what doesn't fit or is missing (--all: every one); only on the
                                                                    owner's word; refused once the game has run in the prefix unless
                                                                    --force (then its profile folder renamed too)
    python3 linux/sandbox_identity.py misfits STATE_DIR ACCOUNT    what of the account's identity doesn't fit this PC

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


# What this PC really is, read outside the sandbox when an identity is made, and the made-up hardware that fits it (owner,
# 2026-12-05: "investigate if the sandbox can be a little more comprehensive regarding the non-private identities", then "implement
# the agreed on work from home2"). Until then one graphics name ("Intel(R) UHD Graphics 730") and three LGA1700 B760 boards were
# made for every account on every PC, because both were written for one i5-14400 PC whose iGPU is the A782, a real UHD 730. On
# mini-5 (an i5-6600T, HD Graphics 530, PCI 8086:1912) the game was told a 2024 B760 board and a UHD 730 next to a 2015 Skylake
# CPU and the Skylake card's own PCI id, and Wine's registry showed "HD Graphics 530" anyway: Wine names a card from its PCI id
# first (win32u.so holds the table), the Vulkan layer renames only deviceName. HOME-2's review (Arrow Lake, 8086:7D67, the made-up
# name reaching its registry only because Wine has no name for so new an id) agreed: the CPU is the one thing that can't be
# made up (the anti-cheat runs `cpuid` itself and hashes the real brand string into its hardware id; owner, 2026-11-22: "Use real
# CPU name"), so everything else follows it:
#   - the board, BIOS and install date are an era of the real CPU's generation (cpu_era, BOARDS_BY_ERA, INSTALL_DATES_BY_ERA);
#   - the graphics name is the real card's own Windows name by its real PCI id (GPU_NAMES, real_gpu): the card model isn't unique
#     to a PC (uniqueness is the board serial, MACs, machine-id and MachineGuid), and the name then agrees with the id Vulkan,
#     DXGI, WMI and the registry report, which are left real. The Vulkan layer only turns Mesa's Linux spelling
#     ("Intel(R) HD Graphics 530 (SKL GT2)") into the Windows one. An id with no name here: no rename (the real name stays), said.
# Only identities made from now on: an existing account's board and card stay as they were (the same account must look like the
# same machine); an owner who wants one redone clears its "dmi", "hw" and "install_date" in identity.json (rehardware below).
# A CPU with no era here (a mobile or older one, AMD): the LGA1700 boards as before, said on stderr.
# No CPU name in the identity: an empty hw.cpu leaves Wine's cpuid code and /proc/cpuinfo alone (linux/sandbox_hardware.py).
# shortcut: board strings are as these makers usually fill them, not copied from a real board's dmidecode; the card names are the
# Windows driver's, from memory, and the audit's `gpu` check compares each with what Wine's registry shows.
RAM_KB = (16_250_000, 16_720_000)   # (a 16 GB PC as Windows shows it, 15.5 to 15.95 GiB; NGS rounds it to 16)
MADE_UP_CPUS = ("13th Gen Intel(R) Core(TM) i5-13400",)   # (what identities made 2026-11-22 before the change carry: cleared once)


def host_cpu_model(cpuinfo="/proc/cpuinfo"):
    try:
        with open(cpuinfo, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return ""


# generation -> the boards' era (the socket and chipset family a desktop part of it sits on)
ERA_OF_GEN = {6: "lga1151a", 7: "lga1151a", 8: "lga1151b", 9: "lga1151b", 10: "lga1200", 11: "lga1200",
              12: "lga1700", 13: "lga1700", 14: "lga1700"}
MOBILE_SUFFIX = re.compile(r"^(U|Y|H|HX|HQ|HK|HS|P|G\d|GRE|V|C)$")   # (a laptop or mini-PC part: no desktop board has it)


def cpu_era(model=None):
    """The board era of the CPU model (as /proc/cpuinfo says it): "lga1151a" (6th and 7th generation), "lga1151b" (8th, 9th),
    "lga1200" (10th, 11th), "lga1700" (12th to 14th), "lga1851" (Core Ultra 200 series); None for what has none here: a mobile
    part (U, H, P, G7 ...), an older or non-Intel one, a Core Ultra series 1."""
    m = host_cpu_model() if model is None else model
    ultra = re.search(r"Core\(TM\) Ultra \d+ (\d)\d\d([A-Z]*)\b", m)
    if ultra:
        return "lga1851" if ultra.group(1) == "2" and not MOBILE_SUFFIX.match(ultra.group(2)) else None
    n = re.search(r"\bi[3579]-(\d{4,5})([A-Z]*\d?)\b", m)
    if not n or MOBILE_SUFFIX.match(n.group(2)):
        return None
    return ERA_OF_GEN.get(int(n.group(1)[:-3]))


# Windows' own names for the integrated cards by PCI id (vendor 0x8086), as its driver writes them. An id Wine names itself shows
# Wine's name in the registry (the audit's `gpu` compares), so a name here must be the same one.
GPU_NAMES = {
    (0x8086, 0x1902): "Intel(R) HD Graphics 510", (0x8086, 0x1906): "Intel(R) HD Graphics 510",
    (0x8086, 0x190B): "Intel(R) HD Graphics 510", (0x8086, 0x191E): "Intel(R) HD Graphics 515",
    (0x8086, 0x1916): "Intel(R) HD Graphics 520", (0x8086, 0x1912): "Intel(R) HD Graphics 530",
    (0x8086, 0x191B): "Intel(R) HD Graphics 530",
    (0x8086, 0x5902): "Intel(R) HD Graphics 610", (0x8086, 0x5906): "Intel(R) HD Graphics 610",
    (0x8086, 0x5912): "Intel(R) HD Graphics 630", (0x8086, 0x591B): "Intel(R) HD Graphics 630",
    (0x8086, 0x5916): "Intel(R) HD Graphics 620", (0x8086, 0x5917): "Intel(R) UHD Graphics 620",
    (0x8086, 0x3E90): "Intel(R) UHD Graphics 610", (0x8086, 0x3E91): "Intel(R) UHD Graphics 630",
    (0x8086, 0x3E92): "Intel(R) UHD Graphics 630", (0x8086, 0x3E98): "Intel(R) UHD Graphics 630",
    (0x8086, 0x3E9B): "Intel(R) UHD Graphics 630",
    (0x8086, 0x9BA8): "Intel(R) UHD Graphics 610", (0x8086, 0x9BC5): "Intel(R) UHD Graphics 630",
    (0x8086, 0x9BC8): "Intel(R) UHD Graphics 630",
    (0x8086, 0x4C8A): "Intel(R) UHD Graphics 750", (0x8086, 0x4C8B): "Intel(R) UHD Graphics 730",
    (0x8086, 0x4680): "Intel(R) UHD Graphics 770", (0x8086, 0x4688): "Intel(R) UHD Graphics 770",
    (0x8086, 0x4690): "Intel(R) UHD Graphics 770", (0x8086, 0x4692): "Intel(R) UHD Graphics 730",
    (0x8086, 0xA780): "Intel(R) UHD Graphics 770", (0x8086, 0xA788): "Intel(R) UHD Graphics 770",
    (0x8086, 0xA782): "Intel(R) UHD Graphics 730",
    (0x8086, 0x7D67): "Intel(R) Graphics",   # (Arrow Lake-S desktop; HOME-2, 2026-12-05)
}


def _hex(path):
    try:
        with open(path) as f:
            return int(f.read().strip(), 16)
    except (OSError, ValueError):
        return None


def real_gpu(drm="/sys/class/drm"):
    """(vendor, device) of this PC's display card, from /sys outside the sandbox: the card the machine boots on (boot_vga), else
    the first one (the nodes are card0, card1 ...: not the connectors under them); None when there is none."""
    cards = []
    for d in sorted(glob.glob(os.path.join(drm, "card[0-9]*"))):
        if not re.fullmatch(r"card\d+", os.path.basename(d)):
            continue
        dev = os.path.join(d, "device")
        vendor, device, cls = _hex(dev + "/vendor"), _hex(dev + "/device"), _hex(dev + "/class")
        if vendor is not None and device is not None and (cls is None or cls >> 16 == 3):
            cards.append(((_hex(dev + "/boot_vga") or 0) == 1, vendor, device))
    cards.sort(key=lambda c: not c[0])
    return (cards[0][1], cards[0][2]) if cards else None


def gpu_name(gpu=None, log=None):
    """The Windows name of the real card ('' for one this table has no name for: the real name stays, said)."""
    gpu = real_gpu() if gpu is None else gpu
    if gpu is None:
        return ""
    name = GPU_NAMES.get(gpu)
    if name is None:
        (log or (lambda m: print(m, file=sys.stderr)))(
            f"sandbox_identity: no Windows name for this PC's graphics card {gpu[0]:04x}:{gpu[1]:04x}: its real name stays "
            "(add it to GPU_NAMES)")
    return name or ""


def new_hw(gpu=None):
    return {"cpu": "", "gpu": gpu_name(gpu), "ram_kb": secrets.randbelow(RAM_KB[1] - RAM_KB[0]) // 4 * 4 + RAM_KB[0]}


# The Windows user name, one per account (owner, 2026-12-05: "i want to adjust the own windows username a new one. that should be in
# the sandbox"). Until then every account on a PC was the PC's own login name: C:\\users\\mini-5, USERNAME, USERPROFILE (Wine takes
# them from the USER variable first, tested: USER=kellan alone gives C:\\users\\kellan; passwd's name is the same), so every account
# on mini-5 was one user to the game, and the PC's name was in it. The account's own is a first name like a person's Windows
# account has, made once with the identity and kept in STATE/id/<account>/win_user; sandbox.sh gives it to every program inside
# (USER, LOGNAME, the passwd line of this uid). Not on an identity made before: an existing account's prefix has its profile under
# the old name and the game has run there. Still the PC's: the paths /home/<login>/... (HOME, WINEPREFIX, Wine's Z: drive).
WIN_USERS = ("liam", "noah", "mason", "ethan", "lucas", "logan", "jacob", "owen", "caleb", "dylan", "aiden", "evan", "ryan", "nolan",
             "cole", "jason", "kevin", "brian", "derek", "trevor", "tyler", "connor", "hunter", "austin", "jordan", "chris", "mike",
             "alex", "sam", "ben", "dan", "matt", "nick", "josh", "andy", "tom", "jake", "luke", "adam", "eric", "emma", "olivia",
             "ava", "mia", "chloe", "grace", "emily", "hannah", "sarah", "jessica", "amy", "laura", "kate", "anna", "lily", "zoe",
             "nora", "ruby", "ella", "leah", "carter", "wyatt", "isaac", "miles", "ian", "seth", "paul", "kyle", "dean", "neil")


def real_login():
    return os.environ.get("USER") or os.environ.get("LOGNAME") or os.path.basename(os.path.expanduser("~"))


def taken_win_users(state):
    """The Windows user names the identities on this PC (every display's STATE folder beside this one) have, and the PC's own."""
    out = {real_login()}
    for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(state)), "maple-sandbox-*", "id", "*", "identity.json")):
        try:
            with open(f) as fh:
                out.add(json.load(fh).get("win_user") or "")
        except (OSError, ValueError):
            pass
    return out - {""}


def new_win_user(taken=()):
    free = [n for n in WIN_USERS if n not in taken]
    return secrets.choice(free) if free else secrets.choice(WIN_USERS) + str(secrets.randbelow(90) + 10)


# The LAN address the account's programs see, one per account (owner, 2026-12-05: "iovation can this be adjusted for each wayland sandbox
# to be unique?", "Yes, build it"). Nexon's sign-up runs iovation's device fingerprint in the launcher's browser; it reads the WebRTC
# addresses among other things, and read the same on every display: 10.0.2.15, pasta's -a, the default of VirtualBox's and QEMU's NAT.
# Now a made-up one per account, kept with the identity: an address in a home router's usual range and the router's .1, which is also
# the DNS forwarder (a home router answers DNS there too); sandbox.sh gives them to pasta (-a, -g, --dns-forward), resolv.conf and
# packet_redirect.sh's fence. Like the board, only identities made from now on (or rehardware): an account that has run keeps what it
# showed. (A screen size of its own too, from 2026-12-05 11:07 until the owner's "revert ... wayland window sizing thing" the same day:
# every display 1440x900 again; an identity made in between keeps a "screen" nothing reads.)
LAN_NETS = ("192.168.0", "192.168.1", "192.168.2", "192.168.50", "192.168.86", "10.0.0")


def new_lan():
    net = secrets.choice(LAN_NETS)
    return {"addr": f"{net}.{secrets.randbelow(180) + 20}", "gw": f"{net}.1"}


def new_identity(era=None, taken=()):
    alnum = string.ascii_lowercase + string.digits
    era = cpu_era() if era is None else era
    return {
        "win_user": new_win_user(taken),
        "lan": new_lan(),
        "machine_id": secrets.token_hex(16),
        "mac": "02:" + ":".join(f"{b:02x}" for b in secrets.token_bytes(5)),   # (locally administered, unicast)
        "hostname": "desktop-" + "".join(secrets.choice(alnum) for _ in range(7)),
        "machine_guid": str(uuid.uuid4()),
        "dmi": new_dmi(era),
        "gateway_mac": new_gateway_mac(),
        "hw": new_hw(),
        "install_date": new_install_date(era),
    }


# The PC's make, model, BIOS and board serial as Wine reads them from /sys/class/dmi/id (Windows' SMBIOS: WMI's
# Win32_BaseBoard, Win32_ComputerSystem, Win32_BIOS; the analytics SDK's mid2 hashes the board's model and serial).
# Hidden, every account sent the same blanks (owner, 2026-11-21: "include in the sandbox CPU and graphics card", "Yes,
# do that"). Retail desktop boards of the CPU's own era, each with a BIOS of that era; '#' a digit, '@' a capital letter.
COMMON = {"product_version": "System Version", "product_serial": "System Serial Number", "product_sku": "SKU",
          "product_family": "To be filled by O.E.M.", "board_asset_tag": "Default string", "chassis_type": "3",
          "chassis_vendor": "Default string", "chassis_version": "Default string", "chassis_serial": "Default string",
          "chassis_tag": "Default string", "chassis_asset_tag": "Default string"}
_AMI, _AMII = "American Megatrends Inc.", "American Megatrends International, LLC."
_ASUS, _MSI, _GIGA = ("ASUSTeK COMPUTER INC.", "Micro-Star International Co., Ltd.", "Gigabyte Technology Co., Ltd.")
BOARDS_BY_ERA = {
    "lga1151a": (   # 100 and 200 series, 2015-2018 boards; BIOS of 2018-2019
        {"sys_vendor": "System manufacturer", "product_name": "System Product Name", "board_vendor": _ASUS,
         "board_name": "PRIME B250M-K", "board_version": "Rev X.0x", "board_serial": "18#############",
         "bios_vendor": _AMI, "bios_version": "1606", "bios_date": "10/16/2018"},
        {"sys_vendor": "MSI", "product_name": "MS-7A70", "product_version": "1.0", "board_vendor": "MSI",
         "board_name": "B250M PRO-VDH (MS-7A70)", "board_version": "1.0", "board_serial": "07A7011_N@1E######",
         "bios_vendor": _AMI, "bios_version": "1.J0", "bios_date": "07/11/2018"},
        {"sys_vendor": _GIGA, "product_name": "H110M-S2H", "product_version": "Default string", "board_vendor": _GIGA,
         "board_name": "H110M-S2H-CF", "board_version": "x.x", "board_serial": "SN#######@###",
         "bios_vendor": _AMI, "bios_version": "F23", "bios_date": "09/25/2018"},
    ),
    "lga1151b": (   # 300 series, 2018-2019 boards; BIOS of 2020-2021
        {"sys_vendor": "System manufacturer", "product_name": "System Product Name", "board_vendor": _ASUS,
         "board_name": "PRIME B360M-A", "board_version": "Rev X.0x", "board_serial": "19#############",
         "bios_vendor": _AMI, "bios_version": "3003", "bios_date": "03/04/2021"},
        {"sys_vendor": "MSI", "product_name": "MS-7B24", "product_version": "1.0", "board_vendor": "MSI",
         "board_name": "B360M PRO-VDH (MS-7B24)", "board_version": "1.0", "board_serial": "07B2411_N@1E######",
         "bios_vendor": _AMI, "bios_version": "1.E0", "bios_date": "11/17/2020"},
        {"sys_vendor": _GIGA, "product_name": "B360M DS3H-CF", "product_version": "Default string", "board_vendor": _GIGA,
         "board_name": "B360M DS3H-CF", "board_version": "x.x", "board_serial": "SN#######@###",
         "bios_vendor": _AMI, "bios_version": "F13", "bios_date": "12/10/2020"},
    ),
    "lga1200": (   # 400 and 500 series, 2020-2021 boards; BIOS of 2022-2023
        {"sys_vendor": "ASUS", "product_name": "System Product Name", "board_vendor": _ASUS,
         "board_name": "PRIME B560M-A", "board_version": "Rev X.0x", "board_serial": "21#############",
         "bios_vendor": _AMI, "bios_version": "1801", "bios_date": "07/20/2022"},
        {"sys_vendor": _MSI, "product_name": "MS-7D22", "product_version": "1.0", "board_vendor": _MSI,
         "board_name": "H510M-A PRO (MS-7D22)", "board_version": "1.0", "board_serial": "07D2211_N@1E######",
         "bios_vendor": _AMII, "bios_version": "1.E0", "bios_date": "10/18/2022"},
        {"sys_vendor": _GIGA, "product_name": "B560M DS3H", "product_version": "Default string", "board_vendor": _GIGA,
         "board_name": "B560M DS3H", "board_version": "x.x", "board_serial": "SN#######@###",
         "bios_vendor": _AMII, "bios_version": "F19", "bios_date": "03/16/2023"},
    ),
    "lga1700": (   # 600 and 700 series, 2022-2023 boards; BIOS of 2024
        {"sys_vendor": "ASUS", "product_name": "System Product Name", "board_vendor": _ASUS,
         "board_name": "PRIME B760M-A D4", "board_version": "Rev 1.xx", "board_serial": "23#############",
         "bios_vendor": _AMI, "bios_version": "1820", "bios_date": "03/20/2024"},
        {"sys_vendor": _MSI, "product_name": "MS-7D98", "product_version": "1.0", "board_vendor": _MSI,
         "board_name": "PRO B760M-A WIFI DDR4 (MS-7D98)", "board_version": "1.0", "board_serial": "07D9811_N@1E######",
         "bios_vendor": _AMII, "bios_version": "1.H0", "bios_date": "05/14/2024"},
        {"sys_vendor": _GIGA, "product_name": "B760M DS3H DDR4", "product_version": "Default string", "board_vendor": _GIGA,
         "board_name": "B760M DS3H DDR4", "board_version": "x.x", "board_serial": "SN#######@###",
         "bios_vendor": _AMII, "bios_version": "F15", "bios_date": "04/11/2024"},
    ),
    "lga1851": (   # 800 series, 2024-2025 boards; BIOS of 2025-2026
        {"sys_vendor": "ASUS", "product_name": "System Product Name", "board_vendor": _ASUS,
         "board_name": "PRIME B860M-A WIFI", "board_version": "Rev 1.xx", "board_serial": "25#############",
         "bios_vendor": _AMII, "bios_version": "1402", "bios_date": "09/10/2025"},
        {"sys_vendor": _MSI, "product_name": "MS-7E26", "product_version": "1.0", "board_vendor": _MSI,
         "board_name": "PRO B860M-A WIFI (MS-7E26)", "board_version": "1.0", "board_serial": "07E2611_N@1E######",
         "bios_vendor": _AMII, "bios_version": "1.30", "bios_date": "10/27/2025"},
        {"sys_vendor": _GIGA, "product_name": "B860M D3HP", "product_version": "Default string", "board_vendor": _GIGA,
         "board_name": "B860M D3HP", "board_version": "x.x", "board_serial": "SN#######@###",
         "bios_vendor": _AMII, "bios_version": "F6", "bios_date": "01/08/2026"},
    ),
}
BOARDS = BOARDS_BY_ERA["lga1700"]   # (the one list there was; what a CPU with no era gets)


def new_dmi(era=None):
    era = cpu_era() if era is None else era
    if era not in BOARDS_BY_ERA:
        print(f"sandbox_identity: no board era for this PC's CPU ('{host_cpu_model()}'): the 12th-14th generation boards "
              "(add its era to BOARDS_BY_ERA and cpu_era)", file=sys.stderr)
    d = {**COMMON, **secrets.choice(BOARDS_BY_ERA.get(era) or BOARDS)}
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


# ... and not before the board's own time: a Raptor Lake PC was not installed in 2021, nor an Arrow Lake one in 2023 (Core Ultra 200
# boards came out in October 2024). Older eras keep the one window: a reinstall of an old PC can be any time since 21H1.
INSTALL_DATES_BY_ERA = {"lga1700": (1654041600, INSTALL_DATES[1]), "lga1851": (INSTALL_DATES[1], 1772323200)}


def new_install_date(era=None):
    lo, hi = INSTALL_DATES_BY_ERA.get(era, INSTALL_DATES)
    return lo + secrets.randbelow(hi - lo)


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


def game_has_run(prefix):
    """The game has run in this prefix: its marks (MARKER_KEY's maple_ur) are in user.reg."""
    try:
        with open(os.path.join(prefix, "user.reg"), encoding="utf-8", errors="replace") as f:
            return any('"maple_ur"' in line for line in f)
    except OSError:
        return False


def adopt_win_user(prefix, user, force=False):
    """The prefix's one profile folder (C:\\users\\<name>, made by wineboot under the PC's login name when the display was built)
    becomes C:\\users\\<user>, with the paths that name it in the three registry files (Wine doesn't rewrite them when the name
    changes: tested, the shell folders, TEMP and the profile list kept the old one); with no wineserver running, as write_reg.
    Only where the game has never run in the prefix (its marks, game_has_run): an old profile holds the launcher's and the game's
    own files and paths. Returns what happened, '' when nothing was to be done."""
    users = os.path.join(prefix, "drive_c", "users")
    if not os.path.isdir(users):
        return ""   # (no profile yet: Wine makes it under the new name)
    have = sorted(n for n in os.listdir(users) if n.lower() != "public")
    if user in have:
        return "" if have == [user] else f"its profile folder is there, and so is {', '.join(n for n in have if n != user)} (left)"
    if not have:
        return ""
    if len(have) != 1:
        return f"several profile folders ({', '.join(have)}): left as they are"
    if game_has_run(prefix) and not force:   # (force: rehardware --force, the owner's word; the launcher's paths rewritten)
        return f"the game has run here under '{have[0]}': that profile is left as it is"
    old = have[0]
    os.rename(os.path.join(users, old), os.path.join(users, user))
    pat = re.compile(r"(\\\\users\\\\)" + re.escape(old) + r'(?=\\\\|")', re.I)   # (as the registry spells it: C:\\users\\<name>\\...)
    for reg in ("user.reg", "system.reg", "userdef.reg"):
        path = os.path.join(prefix, reg)
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="surrogateescape") as f:
                text = f.read()
            new = pat.sub(lambda m: m.group(1) + user, text)
            if new != text:
                with open(path + ".tmp", "w", encoding="utf-8", errors="surrogateescape") as out:
                    out.write(new)
                os.replace(path + ".tmp", path)
    files = rewrite_profile_files(os.path.join(users, user), old, user)
    return f"profile folder '{old}' renamed, its paths in the registry changed" + (f" and in {files} file(s) of it" if files else "")


PROFILE_TEXT_MAX = 2 << 20   # (text files bigger than this aren't settings)


def rewrite_profile_files(profile, old, new):
    """Text files under a renamed profile that name its old path, as Windows (C:\\users\\old\\), JSON (C:\\\\users\\\\old) or
    with slashes, made to name the new one (mini-5 :10, 2026-12-05: the launcher, run before its profile was renamed, kept its
    download folder in apps-settings.db as C:\\users\\mini-5\\...\\Downloads, and Chromium's LOG files the old path). Binary files
    (a NUL byte) and big ones are left. Returns how many files changed."""
    pat = re.compile(r"(users(?:\\\\|\\|/))" + re.escape(old) + r'(?=[\\/"]|$)', re.I | re.M)
    changed = 0
    for top, _dirs, names in os.walk(profile):
        for name in names:
            path = os.path.join(top, name)
            try:
                if os.path.islink(path) or os.path.getsize(path) > PROFILE_TEXT_MAX:
                    continue
                with open(path, "rb") as f:
                    data = f.read()
                if b"\0" in data or old.encode().lower() not in data.lower():
                    continue
                text = data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            new_text = pat.sub(lambda m: m.group(1) + new, text)
            if new_text != text:
                with open(path + ".tmp", "wb") as out:
                    out.write(new_text.encode("utf-8"))
                os.replace(path + ".tmp", path)
                changed += 1
    return changed


def misfits(ident, era=None, gpu=None):
    """What of an identity doesn't fit this PC or is missing: "board" (a board not of this CPU's era, or an install date outside
    it), "gpu" (not the card's own Windows name), "ram" (outside RAM_KB), "win_user", "lan" (none: the PC's login name and pasta's
    10.0.2.15, the same in every sandbox made before 2026-12-05)."""
    era = cpu_era() if era is None else era
    boards = {b["board_name"] for b in BOARDS_BY_ERA.get(era) or BOARDS}
    lo, hi = INSTALL_DATES_BY_ERA.get(era, INSTALL_DATES)
    hw = ident.get("hw") or {}
    out = []
    if (ident.get("dmi") or {}).get("board_name") not in boards or not lo <= int(ident.get("install_date") or 0) < hi:
        out.append("board")
    if hw.get("gpu") != gpu_name(gpu):
        out.append("gpu")
    if not RAM_KB[0] <= int(hw.get("ram_kb") or 0) < RAM_KB[1]:
        out.append("ram")
    out += [k for k in ("win_user", "lan") if not ident.get(k)]
    return out


def rehardware(state, account, prefix, force=False, every=False):
    """An existing account's made-up hardware made right for this PC (owner's word): what doesn't fit or is missing (misfits:
    its board, BIOS and install date when the board isn't of this CPU's era; the graphics name; the RAM; a Windows user name and a
    LAN address of its own), the rest kept, so the account changes as little as it can (owner, 2026-12-10: "make sure all wayland
    sandbox are unique and different from each other but consistent ... all reasonable and consistent"); every: all of them made
    again. The machine-id, MAC, host name and MachineGuid stay (they are the account). The old identity.json kept beside it.
    Refused when the game has run in the prefix (the same account has already shown Nexon the old machine) unless force; with
    force, its profile folder is renamed to the new Windows user too (adopt_win_user: the registry and the launcher's settings).
    Returns the identity folder."""
    d = os.path.join(state, "id", slug(account))
    f = os.path.join(d, "identity.json")
    with open(f) as fh:
        ident = json.load(fh)
    if game_has_run(prefix) and not force:
        raise SystemExit(f"{account}: the game has run in {prefix}: the account has shown Nexon its old hardware (--force to make it again)")
    era = cpu_era()
    redo = ["board", "gpu", "ram", "win_user", "lan"] if every else misfits(ident, era)
    if not redo:
        return ensure(state, account, prefix, force_profile=force)
    shutil.copy2(f, f + time.strftime(".before-rehardware-%Y%m%d-%H%M%S"))
    if "board" in redo:
        ident.update(dmi=new_dmi(era), install_date=new_install_date(era))
    hw = dict(ident.get("hw") or {}, cpu="")
    if "gpu" in redo:
        hw["gpu"] = gpu_name()
    if "ram" in redo:
        hw["ram_kb"] = new_hw()["ram_kb"]
    ident["hw"] = hw
    if "win_user" in redo:
        ident["win_user"] = new_win_user(taken_win_users(state) - {ident.get("win_user") or ""})
    if "lan" in redo:
        ident["lan"] = new_lan()
    print(f"sandbox_identity: {account}: made again: {', '.join(redo)}", file=sys.stderr)
    with open(f + ".tmp", "w") as out:
        json.dump(ident, out, indent=1)
    os.replace(f + ".tmp", f)
    return ensure(state, account, prefix, force_profile=force)


def other_accounts(state, account):
    """The accounts other than `account` whose identity this display's sandbox already holds (STATE/id/<account>; "default",
    a display built before its account was known, is none). A display is one account's for good: its Wine prefix, Chrome
    folder, sandbox state and identity are never handed to a second account, which gets a display of its own built from
    nothing (linux/new_display.sh). Owner, 2026-12-10, when an idle scraper display was offered for a new account: "its for a
    new account so by the guideline for wayland sanboxes they should all be unique for all accounts. or did you forget. if
    you did put it in the code so you can't forget". linux/sandbox.sh refuses the start then (this file's command line).
    The one exception, the owner's explicit word only (owner, 2026-12-20: "only exception is if i ask for an override
    myself explicitly"): STATE/account_override.json {"account": the new one, "owner": their words and date} lets that
    account have the display; the earlier accounts' identity folders stay, unused."""
    me = slug(account)
    try:
        held = os.listdir(os.path.join(state, "id"))
    except OSError:
        return []
    try:
        o = json.load(open(os.path.join(state, "account_override.json")))
        if slug(o.get("account")) == me and str(o.get("owner", "")).strip():
            return []
    except (OSError, ValueError, AttributeError):
        pass
    return sorted(d for d in held if d not in (me, "default") and os.path.isdir(os.path.join(state, "id", d)))


def ensure(state, account, prefix, force_profile=False):
    """The account's identity folder (made, or taken over from the identity in use before, the first time), its values
    written into the prefix's registry."""
    ids = os.path.join(state, "id")
    d = os.path.join(ids, slug(account))
    reg = os.path.join(prefix, "system.reg")
    f = os.path.join(d, "identity.json")
    if os.path.exists(f):
        ident = json.load(open(f))
        before = json.dumps(ident)
        era = cpu_era()
        ident.setdefault("dmi", new_dmi(era))   # (an identity from before 2026-11-21 / 22: added once, then kept)
        ident.setdefault("gateway_mac", new_gateway_mac())
        ident.setdefault("hw", new_hw())
        ident.setdefault("install_date", new_install_date(era))   # (an identity from before 2026-11-24: given one once, then kept)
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
                "install_date": new_install_date(cpu_era()),
                "migrated": "the identity in use before the protocol (2026-11-16)",
            }
        else:
            ident = new_identity(taken=taken_win_users(state))
        ident["account"] = account
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(f + ".tmp", "w") as out:
            json.dump(ident, out, indent=1)
        os.replace(f + ".tmp", f)
        for legacy_file in ("machine-id", "mac"):   # (now the account's; not left to look like a shared one)
            p = os.path.join(state, legacy_file)
            if os.path.exists(p) and ident.get("migrated"):
                os.remove(p)
    win_user_file = os.path.join(d, "win_user")   # (sandbox.sh: USER, LOGNAME and the passwd name inside; none: the PC's own)
    if ident.get("win_user"):
        with open(win_user_file, "w") as out:
            out.write(ident["win_user"] + "\n")
        said = adopt_win_user(prefix, ident["win_user"], force=force_profile)
        if said:
            print(f"sandbox_identity: Windows user {ident['win_user']}: {said}", file=sys.stderr)
    elif os.path.exists(win_user_file):
        os.remove(win_user_file)
    lan_file = os.path.join(d, "lan")   # (sandbox.sh: pasta's address; none: 10.0.2.15 as before)
    if ident.get("lan"):
        with open(lan_file, "w") as out:
            out.write(f"{ident['lan']['addr']} {ident['lan']['gw']}\n")
    elif os.path.exists(lan_file):
        os.remove(lan_file)
    if os.path.exists(os.path.join(d, "screen")):   # (the screen size's file of 2026-12-05, read by nothing since its revert)
        os.remove(os.path.join(d, "screen"))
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
    elif len(sys.argv) >= 5 and sys.argv[1] == "rehardware" and set(sys.argv[5:]) <= {"--force", "--all"}:
        print(rehardware(*sys.argv[2:5], force="--force" in sys.argv[5:], every="--all" in sys.argv[5:]))
    elif len(sys.argv) == 4 and sys.argv[1] == "misfits":
        d = os.path.join(sys.argv[2], "id", slug(sys.argv[3]), "identity.json")
        print(", ".join(misfits(json.load(open(d)))) or "nothing: every piece fits this PC")
    elif len(sys.argv) == 4:
        held = other_accounts(sys.argv[1], sys.argv[2])
        if held:   # (one account a display, for good: other_accounts)
            sys.exit(f"sandbox_identity.py: this display's sandbox ({sys.argv[1]}) is {held[0]}'s"
                     + (f" (and {len(held) - 1} more)" if len(held) > 1 else "")
                     + f"; {slug(sys.argv[2])} is another account: a new account gets its own display, built from "
                     "nothing (linux/new_display.sh N --machine NAME --account EMAIL), never one that another account used")
        print(ensure(*sys.argv[1:]))
    else:
        sys.exit("usage: sandbox_identity.py STATE_DIR ACCOUNT PREFIX | sandbox_identity.py region STATE_DIR PREFIX COUNTRY PROVINCE")

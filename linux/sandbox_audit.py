#!/usr/bin/env python3
"""Audit a running game sandbox from outside, read-only (owner, 2026-11-18: "see if we are properly blocking all NGS
communications with outside programs and files and information"): what can a program inside it, the game's anti-cheat
(NGS) included, reach of this PC? Nothing is run inside and nothing is changed: the sandbox's own view is read through
/proc/<its first process>/root, its processes through /proc.

    python3 linux/sandbox_audit.py [:5]       one line per check, PASS / FAIL / SKIP; exit 1 if any FAIL

A Wine program sees the sandbox's whole root as its Z: drive, so "reachable" means any file below that root, as well as
the X servers' sockets, the files the sandbox shares with this PC, and the environment of every process in it.
Why each check (sandbox.sh's header says what it hides):
  x11     only this display's X socket: the others are the desktop's (cookie-protected, or gnome-shell's X1) and another
          game display's (started with -ac: no cookie at all), i.e. another account's screen, windows and keyboard.
  run     the sandbox is handed its request FIFO only: its pid file is what `sandbox.sh --stop` kills -9.
  opt     /opt shows the installed programs' names: only Wine and Chrome belong inside.
  etc     host configuration that says how this PC is set up (netplan, cups, ufw, openvpn, ...).
  proc    hardware lists (PCI ids, disks, interrupts, kernel modules, sound cards, swap files) and boot_id, a number
          unique to this boot, the same in every sandbox of this PC.
  env     account names in the environment of every program inside (anything inside can read its own environment), and
          any variable at all in the sandbox's first process (bwrap itself: it kept its starter's whole environment).
  ids     machine-id, host name: the sandbox's own.
  wmi     Wine's WMI (wbemprox.dll) without its Wine names ("Wine Audio Device", "Wine Disk Drive"): the patched copy.
  home    nothing of the real home folder (ssh keys, config.local.json and its token); of this checkout's linux/ only
          nexon-launcher and xdg-open (sandbox.sh names both accounts, other files this PC's real zone); of the
          desktop's programs only the nxl:// handler.
  net     the internet only: no route or neighbour of this PC's LAN, the fence's rules in place, a gateway MAC that is
          none of this PC's (NGS sends it).
  tz      a time zone that isn't this PC's (the VPN exit's).
  chrome  Chrome's policy file: statistics and crash reports off; its updater and field-trial hosts named to nowhere.
  cookies no cookie jar of the sandbox's Chrome or launcher, and no cached geolocation answer, names a region or time zone other than the exit's
          (OneTrust's `geolocation=CA;SK`), and no Chrome profile file holds this PC's time zone (linux/sandbox_cookies.py cleans at each start).
  exit    the exit this sandbox started under (STATE/exit-region.json: its IP and region, which gave the zone and Wine's country) is the exit
          that is live now, asked of the exit itself (linux/sandbox_exit.py). A running game can't change its zone: on a FAIL restart the display's
          sandbox (owner, 2026-11-22: "fix the region and time zone to follow the live exit"). SKIP when the live exit can't be read now.
  hw      the RAM size and graphics name are the account's own (Wine's ntdll.so without its sysinfo code, /proc/meminfo, the Vulkan
          layer that renames the graphics card, no Mesa software renderer) and the CPU model is this PC's real one everywhere
          (Wine's cpuid brand code untouched, /proc/cpuinfo's model name the host's): the anti-cheat runs cpuid itself, so a made-up
          name would disagree with the hash it reads (owner, 2026-11-22: "Use real CPU name").
  walls   the display's Wine prefix was built from nothing (linux/new_display.sh) and shares no install value with another prefix on
          this PC, its Chrome folder no install value with another's, and its accounts no game mark or identity value with another
          account here (owner, 2026-12-02: "so there is never any overlap"; linux/display_walls.py).
"""
import glob
import json
import os
import re
import socket
import subprocess
import sys

# /etc folders that describe this PC's setup; inside they are empty (linux/sandbox.sh masks them)
ETC_MASKED = ("netplan", "NetworkManager", "wpa_supplicant", "network", "networkd-dispatcher", "cups", "cupshelpers", "ufw",
              "openvpn", "bluetooth", "sudoers.d", "credstore.encrypted", "gdm3", "netns")
REPO_INSIDE = {"nexon-launcher", "xdg-open"}   # of the repo's linux/: the two scripts run inside (sandbox.sh names both accounts)
# /proc files and folders that list this PC's hardware or its swap files; inside they are empty
PROC_MASKED_FILES = ("modules", "partitions", "diskstats", "interrupts", "misc", "devices", "key-users", "swaps")
PROC_MASKED_DIRS = ("bus", "asound", "scsi", "acpi")
OPT_ALLOWED = {"wine-stable", "google"}
ENV_FORBIDDEN = ("MM_GOOGLE_ACCOUNT",)
HOME_FORBIDDEN = (".ssh", ".gnupg", "config.local.json", ".aws", ".netrc", ".bash_history")


def read(path, n=100000):
    try:
        with open(path, "rb") as f:
            return f.read(n)
    except OSError:
        return None


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def listdir(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return None


def check_x11(root, n):
    got = [e for e in (listdir(root + "/tmp/.X11-unix") or []) if e.startswith("X")]
    return got == [f"X{n}"], f"sockets inside: {', '.join(got) or 'none'}" + ("" if got == [f"X{n}"] else f" (want only X{n})")


def check_run(root):
    got = listdir(root + "/run/maple-sandbox")
    extra = sorted(set(got or []) - {"requests", "google_account"})
    return not extra, ("only the request FIFO" if not extra else f"also writable from inside: {', '.join(extra)}")


WINE_WMI_NAMES = ("Wine Audio Device", "Wine Disk Drive", "The Wine Project")


def check_wmi(root):
    dll = read(root + "/opt/wine-stable/lib/wine/x86_64-windows/wbemprox.dll", 1 << 24)
    if not dll:
        return None, "no Wine at /opt/wine-stable"
    left = [n for n in WINE_WMI_NAMES if n.encode("utf-16-le") in dll]
    return not left, ("Wine's WMI names replaced (linux/sandbox_wbemprox.py)" if not left else "Wine's WMI still says " + ", ".join(left))


def check_opt(root):
    got = set(listdir(root + "/opt") or [])
    extra = sorted(got - OPT_ALLOWED)
    return not extra, ("only " + ", ".join(sorted(got)) if not extra else f"shows installed programs: {', '.join(extra)}")


def check_etc(root, host="/etc"):
    open_ = [d for d in ETC_MASKED if os.path.isdir(f"{host}/{d}") and listdir(f"{host}/{d}") and listdir(f"{root}/etc/{d}")]
    open_ += ["passwd- (real names)"] if read(f"{root}/etc/passwd-", 64) else []
    return not open_, ("host setup folders empty inside" if not open_ else "readable inside: " + ", ".join(open_))


def check_proc(root, host_boot_id):
    bad = [f for f in PROC_MASKED_FILES if read(f"/proc/{f}", 64) and read(f"{root}/proc/{f}", 64)]
    bad += [d + "/" for d in PROC_MASKED_DIRS if os.path.isdir(f"/proc/{d}") and listdir(f"/proc/{d}") and listdir(f"{root}/proc/{d}")]
    boot = (read(f"{root}/proc/sys/kernel/random/boot_id", 64) or b"").strip()
    if boot and boot == host_boot_id:
        bad.append("sys/kernel/random/boot_id (this PC's)")
    return not bad, ("hardware lists empty, boot_id its own" if not bad else "readable inside: " + ", ".join(bad))


def check_env(pids, init=None):
    """pids: the sandbox's processes (host numbers). init: its first one, which must hold no variable at all: bwrap's
    --clearenv cleans what it starts, not bwrap itself, and anything inside reads /proc/1/environ (code review,
    2026-11-22: 104 of the starter's, the real host name among them)."""
    kept = [e for e in (read(f"/proc/{init}/environ") or b"").split(b"\0") if e] if init else []
    if kept:
        return False, f"the sandbox's first process holds {len(kept)} variables of the program that started it (linux/sandbox.sh: env -i bwrap)"
    bad = {}
    for p in pids:
        env = read(f"/proc/{p}/environ") or b""
        for k in ENV_FORBIDDEN:
            if any(e.startswith((k + "=").encode()) for e in env.split(b"\0")):
                bad.setdefault(k, set()).add(p)
    return not bad, (f"no {', '.join(ENV_FORBIDDEN)} in any of {len(pids)} processes" if not bad else
                     "; ".join(f"{k} in {len(v)} processes" for k, v in bad.items()))


def check_ids(root, host_machine_id, host_name):
    mid = (read(root + "/etc/machine-id", 64) or b"").strip().decode()
    name = (read(root + "/etc/hostname", 64) or b"").strip().decode()
    dbus = (read(root + "/var/lib/dbus/machine-id", 64) or b"").strip().decode()   # (Wine's system UUID)
    bad = [w for w, ok in (("machine-id", mid and mid != host_machine_id), ("hostname", name and name != host_name),
                           ("dbus machine-id (Wine's UUID)", dbus and dbus == mid)) if not ok]
    return not bad, ("own machine-id, host name and UUID" if not bad else "missing or this PC's: " + ", ".join(bad))


def check_home(root, user, repo=None):
    """repo: this checkout's folder; of its linux/ only REPO_INSIDE may show inside, and of the desktop's programs
    (~/.local/share/applications) only the one nxl:// handler."""
    got = listdir(f"{root}/home/{user}") or []
    bad = [e for e in got if e in HOME_FORBIDDEN]
    deep = [e for e in ("MapleMarket",) if os.path.exists(f"{root}/home/{user}/{e}/config.local.json")]
    more = sorted(set(listdir(f"{root}{repo}/linux") or []) - REPO_INSIDE) if repo else []
    # (programs only: a program inside writes its own empty mimeapps.list there, 2026-11-23)
    apps = [e for e in listdir(f"{root}/home/{user}/.local/share/applications") or [] if e.endswith(".desktop")]
    if more or len(apps) > 1:
        return False, "; ".join(w for w in (f"the repo's linux/ shows {len(more)} files beyond its two scripts" if more else "",
                                            f"{len(apps)} of the desktop's programs listed" if len(apps) > 1 else "") if w)
    return not bad and not deep, (f"home inside: {', '.join(got)}" if not (bad or deep) else f"real home content inside: {', '.join(bad + deep)}")


def check_net(pid, host_macs):
    """host_macs: this PC's own addresses (every adapter's and the LAN router's); one string or a collection. NGS sends the MAC
    of the gateway the sandbox sees (pasta's -M); before 2026-11-22 that was this PC's Wi-Fi adapter's."""
    arp = (read(f"/proc/{pid}/net/arp") or b"").decode().splitlines()[1:]
    macs = {ln.split()[3].lower() for ln in arp if len(ln.split()) >= 4}
    route = (read(f"/proc/{pid}/net/route") or b"").decode().splitlines()[1:]
    ifaces = {ln.split()[0] for ln in route}
    host = {host_macs.lower()} if isinstance(host_macs, str) else {m.lower() for m in host_macs or ()}
    leaked = bool(host & macs)
    return (not leaked and ifaces <= {"eth0"}), (f"interfaces {sorted(ifaces)}, gateway MAC " + ("this PC's own (an adapter's or the router's)" if leaked else "its own"))


def check_tz(root, host_zone, exit_zone=None):
    """The time zone the sandbox shows is not this PC's (the launcher's web beacon and Chrome send it). exit_zone: a no-VPN
    sandbox's ("vpn_netns": false: this PC's own address), whose zone must be its real exit's, most likely this PC's own."""
    zone = (read(root + "/etc/timezone", 64) or b"").decode().strip()
    if exit_zone is not None:
        return bool(zone) and zone == exit_zone, f"time zone {zone or 'unset'} (no VPN: the real exit's is {exit_zone})"
    return bool(zone) and zone != host_zone, (f"time zone {zone}" if zone and zone != host_zone else f"time zone is this PC's ({zone or 'unset'})")


CHROME_HOSTS = ("update.googleapis.com", "clients2.google.com", "clientservices.googleapis.com")   # (kernel, RAM, CPU features)


def check_chrome(root, chrome_dir=None):
    """Chrome's policy file turns usage statistics and crash reports off (they carried the real kernel and user name), and
    /etc/hosts names its component updater and field-trial hosts to nowhere (the kernel, RAM size and CPU features).
    chrome_dir: this display's Chrome folder, which lists no profile that isn't in it (linux/sandbox_cookies.py --chrome)."""
    listed = ((read_json(os.path.join(chrome_dir, "Local State")) or {}).get("profile", {}).get("info_cache", {})) if chrome_dir else {}
    stray = [k for k in listed if not os.path.isdir(os.path.join(chrome_dir, k))]
    if stray:
        return False, f"Chrome's folder lists {len(stray)} profiles that aren't in it (another account's name and e-mail)"
    pol = read(root + "/etc/opt/chrome/policies/managed/maple.json", 4096)
    hosts = (read(root + "/etc/hosts", 1 << 16) or b"").decode(errors="replace")
    open_ = [h for h in CHROME_HOSTS if f"0.0.0.0 {h}\n" not in hosts]
    ok = bool(pol) and b'"MetricsReportingEnabled": false' in pol and not open_
    if ok:
        return ok, "Chrome statistics and crash reports off, updater hosts null-routed"
    return ok, ("Chrome's policy file is missing" if not pol else "Chrome still reaches " + ", ".join(open_) if open_ else "Chrome's statistics are on")


# the code in Wine's ntdll.so that asks the CPU for its brand string (must stay: the CPU model is the real one) and the kernel for the RAM size (sandbox_hardware.py replaces the second)
NTDLL_BRAND = bytes.fromhex("0fa23d0300008076")
NTDLL_RAM = bytes.fromhex("8b45e8480faf45a0")


def first(text, key):
    """The first line of text starting with key, its value after the colon."""
    for ln in text.splitlines():
        if ln.startswith(key):
            return ln.split(":", 1)[1].strip()
    return None


def check_hw(root, pids, host_mem, host_cpu):
    """The RAM size and graphics name an account's programs see are not this PC's and its CPU model is: ntdll.so's sysinfo code gone
    and its cpuid brand code still Wine's own (so the registry, WMI and the game get the real brand, the one the anti-cheat's own
    cpuid reads), /proc/meminfo's MemTotal changed and cpuinfo's model name this PC's, the Vulkan renaming layer in place and on, and
    no lavapipe among the Vulkan drivers (it shows up as a second graphics card, "llvmpipe")."""
    ntdll = read(root + "/opt/wine-stable/lib/wine/x86_64-unix/ntdll.so", 1 << 24)
    if ntdll is None:
        return None, "no Wine at /opt/wine-stable"
    bad = []
    if NTDLL_RAM in ntdll:
        bad.append("Wine's own sysinfo code (RAM)")
    if NTDLL_BRAND not in ntdll:
        bad.append("a made-up CPU brand in ntdll.so")
    mem = (read(root + "/proc/meminfo", 1 << 16) or b"").decode()
    if not mem or first(mem, "MemTotal") == first(host_mem, "MemTotal"):
        bad.append("this PC's MemTotal")
    cpu = (read(root + "/proc/cpuinfo", 1 << 20) or b"").decode()
    if not first(host_cpu, "model name") or first(cpu, "model name") != first(host_cpu, "model name"):
        bad.append("a CPU model in /proc/cpuinfo that isn't this PC's")
    layer = read(root + "/etc/opt/vklayer/libVkLayer_mm_gpu_name.so", 1 << 20)
    name = (read(root + "/etc/opt/vklayer/name", 512) or b"").strip()
    if not layer or not name:
        bad.append("no Vulkan layer renaming the graphics card")
    env = [x for p in pids for x in (read(f"/proc/{p}/environ") or b"").split(b"\0")]
    if layer and b"VK_INSTANCE_LAYERS=VK_LAYER_MM_gpu_name" not in env:
        bad.append("the renaming layer isn't turned on (VK_INSTANCE_LAYERS)")
    vk = [x for x in env if x.startswith(b"VK_DRIVER_FILES=")]
    if not vk or any(b"lvp_icd" in v for v in vk):
        bad.append("Vulkan's software renderer (llvmpipe) is listed" if vk else "no VK_DRIVER_FILES (llvmpipe is a second graphics card)")
    return not bad, ("real CPU model, own RAM size and graphics name, no llvmpipe" if not bad else "wrong: " + ", ".join(bad))


def registry_gpu_names(system_reg_text):
    """The display adapter's names in a prefix's system.reg: the DriverDesc and HardwareInformation.AdapterString of the display class
    ({4D36E968-...}) keys, what the game reads from Wine's registry."""
    names, in_class = set(), False
    for line in system_reg_text.splitlines():
        if line.startswith("["):
            in_class = "{4D36E968-E325-11CE-BFC1-08002BE10318}" in line
        elif in_class:
            m = re.match(r'"(DriverDesc|HardwareInformation\.AdapterString)"="(.*)"$', line)
            if m and m.group(2):
                names.add(m.group(2))
    return names


def check_gpu(ident, system_reg_text, real_name):
    """The graphics name of the account's identity is this PC's real card's Windows name (linux/sandbox_identity.py: gpu_name), and
    Wine's registry says the same (Wine names a card from its PCI id first: a made-up name that differs shows in neither the
    registry nor next to the id Vulkan reports). SKIP for an identity with no name (the card's real one stays)."""
    name = (ident or {}).get("hw", {}).get("gpu", "")
    if not ident:
        return None, "no identity.json read"
    if not name:
        return None, "no graphics name in the identity: the real card's own name shows"
    bad = []
    if real_name and name != real_name:
        bad.append(f"the identity says '{name}', this PC's card is '{real_name}'")
    shown = registry_gpu_names(system_reg_text or "")
    if shown and shown != {name}:
        bad.append("Wine's registry says " + " and ".join(f"'{n}'" for n in sorted(shown)))
    return not bad, (f"'{name}': the card's own name, the same in Wine's registry" if not bad else "wrong: " + "; ".join(bad))


def check_board(ident, era, boards_by_era):
    """The identity's board is one of the CPU's own era (a B760 board can't hold a Skylake CPU), its install date not before it."""
    if not ident or "dmi" not in ident:
        return None, "no identity.json read"
    if era not in boards_by_era:
        return None, "no board era for this PC's CPU: the 12th-14th generation boards are used"
    board = ident["dmi"].get("board_name")
    if board not in {b["board_name"] for b in boards_by_era[era]}:
        return False, f"wrong: '{board}' is not a {era} board, this PC's CPU is one (rehardware, on the owner's word)"
    return True, f"'{board}' fits this PC's CPU ({era})"


def check_winuser(ident, env_users, profile_dirs, login):
    """The account's own Windows user name (identity win_user) is the USER of the programs inside and the one profile folder in the
    prefix (besides Public), and not this PC's login name. SKIP for an identity without one (made before 2026-12-05)."""
    if not ident:
        return None, "no identity.json read"
    user = ident.get("win_user")
    if not user:
        return None, f"no own Windows user name in this identity (made before it): '{login}' as before"
    bad = []
    if user == login:
        bad.append("it is this PC's login name")
    if env_users and env_users != {user}:
        bad.append("USER inside is " + " and ".join(sorted(env_users)))
    others = sorted(d for d in profile_dirs if d.lower() != "public" and d != user)
    if others:
        bad.append("profile folder " + ", ".join(others) + " in the prefix")
    return not bad, (f"'{user}': USER inside and the prefix's profile" if not bad else "wrong: " + "; ".join(bad))


def local_addrs(fib_trie_text):
    """The IPv4 addresses a network namespace holds, from its /proc/<pid>/net/fib_trie ("|-- a.b.c.d" then "/32 host LOCAL")."""
    out, last = [], None
    for line in (fib_trie_text or "").splitlines():
        m = re.match(r"\s*\|-- (\d+\.\d+\.\d+\.\d+)\s*$", line)
        if m:
            last = m.group(1)
        elif "/32 host LOCAL" in line and last and last not in out:
            out.append(last)
    return out


def check_lan(ident, addrs):
    """The account's own LAN address (identity lan) is the sandbox's eth0 address, not pasta's 10.0.2.15 shared by every display
    (what the launcher's WebRTC and Wine's adapter list say). SKIP for an identity made before 2026-12-05 (it keeps 10.0.2.15)."""
    if not ident:
        return None, "no identity.json read"
    lan = ident.get("lan")
    if not lan:
        return None, "no own LAN address in this identity (made before it): 10.0.2.15 as before"
    mine = [a for a in addrs if not a.startswith("127.")]
    ok = mine == [lan["addr"]]
    return ok, (f"{lan['addr']}: the sandbox's own address" if ok else f"wrong: the identity says {lan['addr']}, the sandbox has {', '.join(mine) or 'none'}")


def check_screen(ident, dims):
    """The account's own screen size (identity screen) is the display's now (xdpyinfo), set at the sandbox's start. SKIP for an
    identity made before 2026-12-05 (it keeps whatever the display was started with, 1440x900)."""
    if not ident:
        return None, "no identity.json read"
    want = ident.get("screen")
    if not want:
        return None, "no own screen size in this identity (made before it): the display's as started"
    if not dims:
        return None, "the display's size couldn't be read"
    return dims == want, (f"{want}: the display's size" if dims == want else f"wrong: the identity says {want}, the display is {dims}")


def check_cookies(state, host_zone):
    """state: what linux/sandbox_cookies.py wrote at the sandbox's start ({region, zone, jars, cache}), None for a sandbox from before it.
    The jars are read as they are now (a browser's later cookies count too)."""
    if not state:
        return None, "no exit-region.json: this sandbox started before linux/sandbox_cookies.py"
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sandbox_cookies as sc
    bad = []
    for jar in state["jars"]:
        try:
            bad += [f"{n} of {h}: {why}" for _, h, n, why in sc.jar_problems(jar, state["region"], state["zone"])]
        except Exception as e:
            bad.append(f"{jar}: {e}")
        profile = jar[:-len("/Network/Cookies")] if jar.endswith("/Network/Cookies") else os.path.dirname(jar)
        for f in (os.path.join(profile, "Preferences"), os.path.join(os.path.dirname(profile), "Local State")):
            if host_zone and host_zone.encode() in (read(f, 1 << 22) or b""):
                bad.append(f"{os.path.basename(f)} holds this PC's time zone")
    got = sc.cache_region(state["cache"]) if state.get("cache") else None
    if got not in (None, state["region"]):
        bad.append(f"cached geolocation answer {got}")
    return not bad, (f"no jar or cache names a region other than {state['region'] or '(unknown exit region: none at all)'}" if not bad else "; ".join(bad))


def check_exit(state, live, disp="N"):
    """state: STATE/exit-region.json (what linux/sandbox_exit.py recorded at the sandbox's start), None for a sandbox from before it.
    live: sandbox_exit.probe() now ({ip, country, state}, country None when only the region lookup failed), or the reason it can't be read."""
    if not state or not state.get("ip"):
        return None, "no exit IP recorded: this sandbox started before linux/sandbox_exit.py"
    if isinstance(live, str):
        return None, f"the live exit can't be read now ({live})"
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from sandbox_exit import mask
    was = f"{mask(state['ip'])} {state['region']}"
    now_region = None if live["country"] is None else f"{live['country']};{live['state']}"
    if live["ip"] == state["ip"] and now_region in (None, state["region"]):
        return True, f"live exit {was}, the one this sandbox started under (zone {state['zone']})" + ("" if now_region else "; region lookup failed, same IP")
    return False, (f"the exit changed since this sandbox started: it started under {was} (zone {state['zone']}), the live exit is "
                   f"{mask(live['ip'])} {now_region or '(region unknown)'}. A running game can't change its zone or country: restart the sandbox "
                   f"(stop the runner, `DISPLAY=:{disp} linux/sandbox.sh --stop`, start the runner again)")


def check_walls(disp, prefix):
    """linux/display_walls.py's check of this display: PASS walled off, FAIL anything shared or not built fresh."""
    if not prefix:
        return None, "no wine_prefix in this checkout's config.local.json"
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import display_walls
    code, lines = display_walls.check(disp, prefix)
    return code == 0 and len(lines) == 1, "; ".join(lines)


def sandbox_pids(init):
    ns = os.readlink(f"/proc/{init}/ns/pid")
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                if os.readlink(f"/proc/{d}/ns/pid") == ns:
                    out.append(int(d))
            except OSError:
                pass
    return out


def host_macs():
    """Every address that identifies this PC's network: each adapter's and the LAN router's."""
    macs = set()
    for a in glob.glob("/sys/class/net/*/address"):
        m = (read(a, 32) or b"").decode().strip().lower()
        if m and m != "00:00:00:00:00:00":
            macs.add(m)
    try:
        gw = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True, timeout=5).stdout.split()
        gw = gw[gw.index("via") + 1]
        out = subprocess.run(["ip", "neigh", "show", gw], capture_output=True, text=True, timeout=5).stdout.split()
        macs.add(out[out.index("lladdr") + 1].lower())
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return macs


def fence_rules(init):
    """nft rules of the sandbox's network (needs root: nsenter); None when it can't be read."""
    r = subprocess.run(["sudo", "-n", "nsenter", "-t", str(init), "-n", "nft", "list", "ruleset"], capture_output=True, text=True, timeout=15)
    return r.stdout if r.returncode == 0 else None


def live_exit(disp):
    """sandbox_exit.probe() of display disp, or the reason it failed (a string)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sandbox_exit
    try:
        return sandbox_exit.probe(disp)
    except sandbox_exit.Unavailable as e:
        return str(e)


def main(argv):
    disp = (argv[1] if len(argv) > 1 else os.environ.get("DISPLAY", ":5")).lstrip(":").split(".")[0]
    run = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}") + f"/maple-sandbox-{disp}"
    try:
        init = int(open(run + "/pid").read())
        os.kill(init, 0)
    except (OSError, ValueError):
        print(f"no sandbox running for :{disp} ({run}/pid)")
        return 2
    root, user = f"/proc/{init}/root", os.environ.get("USER", "")
    host_zone = (read("/etc/timezone") or b"").decode().strip()
    st = read_json(os.path.expanduser(f"~/.config/maple-sandbox-{disp}/exit-region.json"))
    no_vpn = bool(st and st.get("no_vpn"))   # (sandbox_exit.py notes it: this PC's own address, its own zone expected)
    if no_vpn:
        os.environ["MM_NO_VPN"] = "1"        # (live_exit asks from this PC's own network)
    results = [
        ("x11", check_x11(root, disp)),
        ("run", check_run(root)),
        ("opt", check_opt(root)),
        ("etc", check_etc(root)),
        ("proc", check_proc(root, (read("/proc/sys/kernel/random/boot_id") or b"").strip())),
        ("env", check_env(sandbox_pids(init), init)),
        ("wmi", check_wmi(root)),
        ("ids", check_ids(root, (read("/etc/machine-id") or b"").decode().strip(), socket.gethostname())),
        ("home", check_home(root, user, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
        ("net", check_net(init, host_macs())),
        ("tz", check_tz(root, host_zone, st.get("zone") if no_vpn else None)),
        ("chrome", check_chrome(root, os.path.expanduser("~/.config/google-chrome-maple" + ("" if disp == "5" else f"-{disp}")))),
        ("cookies", check_cookies(st, "" if no_vpn else host_zone)),
        ("exit", check_exit(st, live_exit(disp), disp)),
        ("hw", check_hw(root, sandbox_pids(init), (read("/proc/meminfo") or b"").decode(), (read("/proc/cpuinfo", 1 << 20) or b"").decode())),
    ]
    cfg = read_json(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.local.json")) or {}
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sandbox_identity as si
    state_dir = os.path.expanduser(f"~/.config/maple-sandbox-{disp}")
    account = (read(state_dir + "/google_account", 512) or b"").decode().strip()
    ident = read_json(os.path.join(state_dir, "id", si.slug(account), "identity.json")) if account else None
    prefix = os.path.expanduser(cfg["wine_prefix"]) if cfg.get("wine_prefix") else None
    sreg = (read(os.path.join(prefix, "system.reg"), 1 << 27) or b"").decode(errors="replace") if prefix else ""
    inside = {x.split(b"=", 1)[1].decode() for p in sandbox_pids(init) for x in (read(f"/proc/{p}/environ") or b"").split(b"\0")
              if x.startswith(b"USER=")}
    results.append(("gpu", check_gpu(ident, sreg, si.gpu_name(log=lambda m: None))))
    results.append(("board", check_board(ident, si.cpu_era(), si.BOARDS_BY_ERA)))
    results.append(("winuser", check_winuser(ident, inside, (listdir(os.path.join(prefix, "drive_c", "users")) or []) if prefix else [], si.real_login())))
    dims = ""
    try:
        dims = next(ln.split()[1] for ln in subprocess.run(["xdpyinfo", "-display", f":{disp}"], capture_output=True, text=True, timeout=10).stdout.splitlines()
                    if "dimensions:" in ln)
    except (StopIteration, IndexError, OSError, subprocess.SubprocessError):
        pass
    results.append(("lan", check_lan(ident, local_addrs((read(f"/proc/{init}/net/fib_trie", 1 << 20) or b"").decode(errors="replace")))))
    results.append(("screen", check_screen(ident, dims)))
    results.append(("walls", check_walls(disp, os.path.expanduser(cfg["wine_prefix"]) if cfg.get("wine_prefix") else None)))
    rules = fence_rules(init)
    results.append(("fence", (None, "needs sudo -n nsenter") if rules is None else
                    ("mm_fence" in rules and "mm_fence6" in rules, "LAN fence rules in place" if "mm_fence" in rules else "NO fence rules")))
    bad = 0
    for name, (ok, detail) in results:
        print(f"{'SKIP' if ok is None else 'PASS' if ok else 'FAIL'}  {name:6s} {detail}")
        bad += ok is False
    print(f"{bad} FAIL" if bad else "all checks pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

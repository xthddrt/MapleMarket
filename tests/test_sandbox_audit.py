"""linux/sandbox_audit.py's checks, on made-up sandbox roots (owner, 2026-11-18: "see if we are properly blocking all NGS
communications with outside programs and files and information"). Offline: no sandbox, no game.

    python tests/test_sandbox_audit.py      ends with FAILURES: n
"""
import importlib.util
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("sandbox_audit", os.path.join(ROOT, "linux", "sandbox_audit.py"))
sa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sa)

checks = []


def touch(root, *names, text=""):
    for n in names:
        p = os.path.join(root, n)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)


def case(name, got, want):
    checks.append((name, got, want))


with tempfile.TemporaryDirectory() as d:
    def tree(*files, dirs=()):
        r = tempfile.mkdtemp(dir=d)
        for x in dirs:
            os.makedirs(os.path.join(r, x), exist_ok=True)
        for f in files:
            touch(r, f)
        return r

    # X sockets: only this display's
    case("x11: only X5 inside: pass", sa.check_x11(tree("tmp/.X11-unix/X5"), "5")[0], True)
    case("x11: the desktop's X0 and gnome-shell's X1 inside: fail", sa.check_x11(tree("tmp/.X11-unix/X5", "tmp/.X11-unix/X0", "tmp/.X11-unix/X1"), "5")[0], False)
    case("x11: another game display inside: fail", sa.check_x11(tree("tmp/.X11-unix/X5", "tmp/.X11-unix/X6"), "5")[0], False)
    case("x11: none inside: fail", sa.check_x11(tree(dirs=["tmp"]), "5")[0], False)

    # the run folder: the request FIFO only (and the account file)
    case("run: requests and google_account: pass", sa.check_run(tree("run/maple-sandbox/requests", "run/maple-sandbox/google_account"))[0], True)
    case("run: its pid file is writable from inside: fail", sa.check_run(tree("run/maple-sandbox/requests", "run/maple-sandbox/pid"))[0], False)

    # /opt
    case("opt: wine and chrome only: pass", sa.check_opt(tree(dirs=["opt/wine-stable", "opt/google"]))[0], True)
    case("opt: a program named there: fail", sa.check_opt(tree(dirs=["opt/wine-stable", "opt/OpenCode"]))[0], False)

    # /etc folders that describe the PC: empty inside when the PC has them
    host = tree("netplan/01.yaml", "cups/printers.conf")
    case("etc: masked (empty) inside: pass", sa.check_etc(tree(dirs=["etc/netplan", "etc/cups"]), host)[0], True)
    case("etc: a copy of the PC's netplan inside: fail", sa.check_etc(tree("etc/netplan/01.yaml", dirs=["etc/cups"]), host)[0], False)
    case("etc: folders the PC doesn't have are not asked for: pass", sa.check_etc(tree(dirs=["etc"]), tree()) [0], True)
    case("etc: the user list's backup (passwd-, real names) readable inside: fail",
         (lambda r: (touch(r, "etc/passwd-", text="u:x:1000:1000:Real Name:/home/u:/bin/bash\n"), sa.check_etc(r, tree())[0])[1])(tree(dirs=["etc"])), False)

    # /proc: hardware lists empty, boot_id its own
    case("proc: everything empty and an own boot_id: pass",
         sa.check_proc(tree("proc/devices", "proc/sys/kernel/random/boot_id"), b"host-boot-id")[0], True)
    r = tree()
    touch(r, "proc/devices", text="Character devices:\n")
    case("proc: a hardware list readable (/proc/devices, never empty on a PC): fail", sa.check_proc(r, b"x")[0], False)
    r = tree()
    touch(r, "proc/sys/kernel/random/boot_id", text="host-boot-id\n")
    case("proc: the PC's boot_id inside: fail", sa.check_proc(r, b"host-boot-id")[0], False)

    # environment of the processes inside
    plain = subprocess.Popen(["sleep", "30"], env={"PATH": os.environ["PATH"]})
    leaky = subprocess.Popen(["sleep", "30"], env={"PATH": os.environ["PATH"], "MM_GOOGLE_ACCOUNT": "someone@example.invalid"})
    try:
        case("env: no account in the environment: pass", sa.check_env([plain.pid])[0], True)
        case("env: MM_GOOGLE_ACCOUNT in a process's environment: fail", sa.check_env([plain.pid, leaky.pid])[0], False)
        bare = subprocess.Popen(["/usr/bin/sleep", "30"], env={})
        case("env: the sandbox's first process with no variable at all: pass", sa.check_env([plain.pid], bare.pid)[0], True)
        case("env: the first process still holds its starter's variables: fail", sa.check_env([plain.pid], plain.pid)[0], False)
    finally:
        plain.kill(), leaky.kill(), bare.kill()

    # Wine's WMI: the patched copy (linux/sandbox_wbemprox.py)
    sys.path.insert(0, os.path.join(ROOT, "linux"))
    import sandbox_wbemprox as wb
    wine = b"MZ..." + "Wine Audio Device".encode("utf-16-le") + b"\0\0" + "Wine Disk Drive".encode("utf-16-le") + b"\0\0" + \
        "The Wine Project".encode("utf-16-le") + b"\0\0" + "IDE\\CDROMWINE_CD-ROM_____x".encode("utf-16-le") + b"..."
    r = tree(); dll = os.path.join(r, "opt/wine-stable/lib/wine/x86_64-windows/wbemprox.dll")
    touch(r, "opt/wine-stable/lib/wine/x86_64-windows/wbemprox.dll"); open(dll, "wb").write(wine)
    case("wmi: Wine's own wbemprox.dll: fail", sa.check_wmi(r)[0], False)
    patched, missing = wb.patch(wine, "ab" * 16)
    open(dll, "wb").write(patched)
    case("wmi: the patched copy: pass", sa.check_wmi(r)[0], True)
    case("wmi: same size, sound now Realtek(R) Audio", (len(patched) == len(wine), "Realtek(R) Audio".encode("utf-16-le") + b"\0\0\0\0" in patched), (True, True))
    case("wmi: CD-ROM id patched inside its string", "CDROMHL-DT-ST_DVD+-RW".encode("utf-16-le") in patched, True)
    case("wmi: each account its own disk serial", wb.replacements("ab" * 16)[2] != wb.replacements("cd" * 16)[2], True)
    case("wmi: no Wine at all: skip", sa.check_wmi(tree())[0], None)

    r = tree()
    case("tz: this PC's zone inside: fail", (touch(r, "etc/timezone", text="America/Regina\n"), sa.check_tz(r, "America/Regina")[0])[1], False)
    touch(r, "etc/timezone", text="America/Denver\n")
    case("tz: the exit's zone: pass", sa.check_tz(r, "America/Regina")[0], True)
    case("tz: no zone file: fail", sa.check_tz(tree(), "America/Regina")[0], False)
    r2 = tree()
    touch(r2, "etc/timezone", text="America/Regina\n")
    case("tz: no VPN, this PC's zone, the real exit's: pass", sa.check_tz(r2, "America/Regina", "America/Regina")[0], True)
    case("tz: no VPN, another zone than the real exit's: fail", sa.check_tz(r, "America/Regina", "America/Regina")[0], False)
    case("chrome: no policy file: fail", sa.check_chrome(tree())[0], False)
    touch(r, "etc/opt/chrome/policies/managed/maple.json", text='{"MetricsReportingEnabled": false}\n')
    case("chrome: policy file but Chrome's updater hosts open: fail", sa.check_chrome(r)[0], False)
    touch(r, "etc/hosts", text="127.0.0.1 localhost\n" + "".join(f"0.0.0.0 {h}\n:: {h}\n" for h in sa.CHROME_HOSTS))
    case("chrome: statistics and crash reports off, updater hosts null-routed: pass", sa.check_chrome(r)[0], True)
    c = tree(dirs=["Profile 2"])
    touch(c, "Local State", text='{"profile": {"info_cache": {"Profile 2": {}}}}')
    case("chrome: every listed profile is in the folder: pass", sa.check_chrome(r, c)[0], True)
    touch(c, "Local State", text='{"profile": {"info_cache": {"Default": {"user_name": "x@example.invalid"}, "Profile 2": {}}}}')
    case("chrome: a listed profile with no folder (another account's name and e-mail): fail", sa.check_chrome(r, c)[0], False)


    # cookies: the jars and the launcher cache name no other region than the exit's (linux/sandbox_cookies.py)
    import json as _json, sqlite3 as _sq
    r = tree()
    jarp = os.path.join(r, "Default/Cookies")
    os.makedirs(os.path.dirname(jarp))
    def mkjar(path, geo):
        con = _sq.connect(path)
        con.execute("create table cookies (host_key text, name text, value text, encrypted_value blob)")
        con.execute("insert into cookies values ('.nexon.com','OptanonConsent',?,x'')", ("a=1&geolocation=" + geo + "&b=2",))
        con.commit(); con.close()
    mkjar(jarp, "CA;ON")
    st = {"region": "CA;ON", "zone": "America/Toronto", "jars": [jarp], "cache": None}
    case("cookies: no state file (a sandbox from before): skip", sa.check_cookies(None, "America/Regina")[0], None)
    case("cookies: a jar with the exit's region: pass", sa.check_cookies(st, "America/Regina")[0], True)
    r2 = tree(); jar2 = os.path.join(r2, "Default/Cookies"); os.makedirs(os.path.dirname(jar2)); mkjar(jar2, "CA;SK")
    case("cookies: a jar with another province: fail", sa.check_cookies({**st, "jars": [jar2]}, "America/Regina")[0], False)
    case("cookies: exit region unknown, any geolocation fails", sa.check_cookies({**st, "region": ""}, "America/Regina")[0], False)
    open(os.path.join(r, "Preferences"), "w").write("{}")
    open(os.path.join(r, "Default/Preferences"), "w").write('{"tz": "America/Regina"}')
    case("cookies: this PC's time zone in the profile's Preferences: fail", sa.check_cookies(st, "America/Regina")[0], False)
    case("cookies: ...but not when the PC's zone is another one: pass", sa.check_cookies(st, "Europe/Oslo")[0], True)

    # CPU model, RAM size, graphics name (linux/sandbox_hardware.py)
    wine_ntdll = sa.NTDLL_BRAND + b"\x90" * 8 + sa.NTDLL_RAM   # (Wine's own: cpuid brand code and sysinfo code)
    own_ntdll = sa.NTDLL_BRAND + b"\x90" * 8 + b"movabs"       # (the brand code Wine's own, the RAM code replaced)
    host_mem, host_cpu = "MemTotal:       16056620 kB\n", "processor\t: 0\nmodel name\t: Intel(R) Core(TM) i5-14400\n"
    r = tree()
    nt = "opt/wine-stable/lib/wine/x86_64-unix/ntdll.so"
    case("hw: no Wine: skip", sa.check_hw(r, [], host_mem, host_cpu)[0], None)

    def hw(ntdll=own_ntdll, mem="MemTotal:       16500000 kB\n", cpu=host_cpu,
           layer=True, vk=b"VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json\0VK_INSTANCE_LAYERS=VK_LAYER_MM_gpu_name"):
        r = tree()
        os.makedirs(os.path.dirname(os.path.join(r, nt)))
        with open(os.path.join(r, nt), "wb") as f:
            f.write(ntdll)
        touch(r, "proc/meminfo", text=mem), touch(r, "proc/cpuinfo", text=cpu), (touch(r, "etc/opt/vklayer/libVkLayer_mm_gpu_name.so", text="elf"), touch(r, "etc/opt/vklayer/name", text="Intel(R) UHD Graphics 730\n")) if layer else None
        real = sa.read
        sa.read = lambda path, n=100000: vk if path.endswith("/environ") else real(path, n)
        try:
            return sa.check_hw(r, [1], host_mem, host_cpu)[0]
        finally:
            sa.read = real
    case("hw: real CPU model, own RAM, graphics name, no llvmpipe: pass", hw(), True)
    case("hw: Wine's own sysinfo code (this PC's RAM size): fail", hw(ntdll=wine_ntdll), False)
    case("hw: this PC's MemTotal: fail", hw(mem=host_mem), False)
    case("hw: a made-up CPU model in cpuinfo: fail", hw(cpu="model name\t: 13th Gen Intel(R) Core(TM) i5-13400\n"), False)
    case("hw: no cpuinfo inside: fail", hw(cpu=""), False)
    case("hw: a made-up CPU brand patched into ntdll.so (cpuid code gone): fail", hw(ntdll=b"\x90" * 8 + b"movabs"), False)
    case("hw: no Vulkan renaming layer: fail", hw(layer=False), False)
    case("hw: the layer is there but not turned on: fail", hw(vk=b"VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json"), False)
    case("hw: lavapipe among the Vulkan drivers: fail", hw(vk=b"VK_DRIVER_FILES=/usr/share/vulkan/icd.d/lvp_icd.json:/x/intel_icd.json"), False)
    case("hw: no VK_DRIVER_FILES at all (--clearenv dropped it): fail", hw(vk=b"HOME=/home/u"), False)

    # identity files, real home
    r = tree()
    touch(r, "etc/machine-id", text="made-up\n"), touch(r, "etc/hostname", text="desktop-abc\n")
    case("ids: no dbus machine-id (Wine's UUID is deaddead-...): fail", sa.check_ids(r, "real-id", "real-host")[0], False)
    touch(r, "var/lib/dbus/machine-id", text="made-up\n")
    case("ids: its own machine-id, host name and UUID: pass", sa.check_ids(r, "real-id", "real-host")[0], True)
    case("ids: the PC's machine-id: fail", sa.check_ids(r, "made-up", "real-host")[0], False)
    case("home: the prefix and Chrome only: pass", sa.check_home(tree(dirs=["home/u/.wine-nexon", "home/u/.config"]), "u")[0], True)
    case("home: an .ssh folder inside: fail", sa.check_home(tree(dirs=["home/u/.ssh"]), "u")[0], False)
    case("home: of the repo's linux/ only the two scripts run inside: pass",
         sa.check_home(tree("repo/linux/nexon-launcher", "repo/linux/xdg-open", "home/u/.local/share/applications/nxl.desktop",
                            "home/u/.local/share/applications/mimeapps.list"), "u", "/repo")[0], True)
    case("home: all of linux/ inside (sandbox.sh names both accounts): fail",
         sa.check_home(tree("repo/linux/nexon-launcher", "repo/linux/xdg-open", "repo/linux/sandbox.sh"), "u", "/repo")[0], False)
    case("home: the desktop's other programs listed inside: fail",
         sa.check_home(tree("home/u/.local/share/applications/nxl.desktop", "home/u/.local/share/applications/other.desktop"), "u", "/repo")[0], False)
    case("home: config.local.json (the token) inside: fail",
         sa.check_home(tree("home/u/MapleMarket/config.local.json"), "u")[0], False)

    # exit: the exit this sandbox started under is the live one (linux/sandbox_exit.py; owner, 2026-11-22: "follow the live exit")
    rec = {"ip": "38.135.12.34", "country": "CA", "state": "ON", "region": "CA;ON", "zone": "America/Toronto"}
    live = {"ip": "38.135.12.34", "country": "CA", "state": "ON"}
    case("exit: no recorded exit IP (a sandbox from before): skip", (sa.check_exit(None, live)[0], sa.check_exit({"region": "CA;ON"}, live)[0]), (None, None))
    case("exit: the live exit can't be read now: skip, with the reason", sa.check_exit(rec, "1.1.1.1: timed out"), (None, "the live exit can't be read now (1.1.1.1: timed out)"))
    ok_ = sa.check_exit(rec, live)
    case("exit: the same IP and region: pass, no full address shown", (ok_[0], "38.135.x.x CA;ON" in ok_[1], "12.34" in ok_[1]), (True, True, False))
    bad_ = sa.check_exit(rec, {"ip": "24.66.9.9", "country": "CA", "state": "BC"}, "6")
    case("exit: another IP and region: fail, says what to do, no full address",
         (bad_[0], "24.66.x.x CA;BC" in bad_[1], "restart the sandbox" in bad_[1], "DISPLAY=:6 linux/sandbox.sh --stop" in bad_[1], "9.9" in bad_[1]), (False, True, True, True, False))
    case("exit: the same region but another IP: fail (the account's address changed under a running game)", sa.check_exit(rec, {**live, "ip": "38.135.99.99"})[0], False)
    case("exit: the same IP but another region: fail", sa.check_exit(rec, {**live, "state": "QC"})[0], False)
    case("exit: the region lookup failed but the IP is the recorded one: pass, says so", (sa.check_exit(rec, {"ip": rec["ip"], "country": None, "state": None, "why": "x"})[0], "region lookup failed" in sa.check_exit(rec, {"ip": rec["ip"], "country": None, "state": None, "why": "x"})[1]), (True, True))
    case("exit: the region lookup failed and the IP changed: fail", sa.check_exit(rec, {"ip": "24.66.9.9", "country": None, "state": None, "why": "x"})[0], False)

    # network: pasta's own gateway, eth0 only
    arp = "IP address       HW type     Flags       HW address            Mask     Device\n10.0.2.2  0x1  0x2  00:72:ee:ff:55:0a  *  eth0\n"
    route = "Iface\tDestination\tGateway\neth0\t00000000\t0202000A\n"
    real = sa.read
    sa.read = lambda p, n=100000: (arp if p.endswith("/arp") else route).encode()
    try:
        case("net: pasta's gateway MAC, eth0 only: pass", sa.check_net(1, "dc:a6:33:a9:f0:b0")[0], True)
        case("net: the LAN router's MAC as the gateway: fail", sa.check_net(1, "00:72:EE:FF:55:0A")[0], False)
        case("net: any of this PC's adapters' MACs as the gateway: fail", sa.check_net(1, {"88:ae:dd:8e:6f:e3", "00:72:ee:ff:55:0a"})[0], False)
        case("net: none of this PC's MACs: pass", sa.check_net(1, {"88:ae:dd:8e:6f:e3", "aa:bb:cc:dd:ee:ff"})[0], True)
    finally:
        sa.read = real

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  (got {got!r}, want {want!r})"))
print(f"FAILURES: {fails}" if fails else f"all {len(checks)} checks pass; FAILURES: 0")
sys.exit(1 if fails else 0)

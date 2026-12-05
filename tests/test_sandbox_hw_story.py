"""The sandbox's made-up hardware fits the real PC, and each account has its own Windows user name (owner, 2026-12-05: "investigate
if the sandbox can be a little more comprehensive regarding the non-private identities"; HOME-2's review agreed: the board and BIOS
by the real CPU's generation, the graphics name the real card's own Windows name by its PCI id; then "i want to adjust the own
windows username a new one. that should be in the sandbox"). linux/sandbox_identity.py's cpu_era, real_gpu, gpu_name, new_dmi,
install dates, win_user, adopt_win_user and rehardware; linux/sandbox.sh's passwd and USER lines; linux/sandbox_audit.py's gpu,
board and winuser checks. Temp folders, a fake /sys; no Wine, no sandbox.

    python tests/test_sandbox_hw_story.py      ends with FAILURES: n
"""
import calendar
import shutil
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "linux"))
import sandbox_audit as sa  # noqa: E402
import sandbox_identity as si  # noqa: E402

checks = []
TMP = tempfile.mkdtemp(prefix="mm_hwstory_")

# -- the CPU's era: desktop parts by generation, Core Ultra 200; laptop and mini-PC parts, older and AMD ones none
ERAS = {"Intel(R) Core(TM) i5-6600T CPU @ 2.70GHz": "lga1151a", "Intel(R) Core(TM) i7-7700K CPU @ 4.20GHz": "lga1151a",
        "Intel(R) Core(TM) i7-8700 CPU @ 3.20GHz": "lga1151b", "Intel(R) Core(TM) i5-9400F CPU @ 2.90GHz": "lga1151b",
        "Intel(R) Core(TM) i3-10100 CPU @ 3.60GHz": "lga1200", "11th Gen Intel(R) Core(TM) i5-11400 @ 2.60GHz": "lga1200",
        "13th Gen Intel(R) Core(TM) i5-13400": "lga1700", "14th Gen Intel(R) Core(TM) i5-14400": "lga1700",
        "Intel(R) Core(TM) Ultra 7 265": "lga1851", "Intel(R) Core(TM) Ultra 5 245K": "lga1851",
        "12th Gen Intel(R) Core(TM) i5-1235U": None, "11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz": None,
        "Intel(R) Core(TM) i5-8250U CPU @ 1.60GHz": None, "13th Gen Intel(R) Core(TM) i7-13700HX": None,
        "Intel(R) Core(TM) Ultra 7 155H": None, "Intel(R) Core(TM) Ultra 7 258V": None,
        "AMD Ryzen 5 5600G with Radeon Graphics": None, "Intel(R) Core(TM) i7-4790 CPU @ 3.60GHz": None, "": None}
checks.append(("cpu_era: each model's era", {m: si.cpu_era(m) for m in ERAS}, ERAS))

# -- the real card from /sys: the card nodes, not their connectors; the one the PC boots on first; display class only
drm = os.path.join(TMP, "drm")


def card(name, **files):
    d = os.path.join(drm, name, "device")
    os.makedirs(d, exist_ok=True)
    for k, v in files.items():
        open(os.path.join(d, k), "w").write(v + "\n")


card("card0-DP-1")                                                       # (a connector: no ids)
card("card0", vendor="0x10de", device="0x1c82", **{"class": "0x030000", "boot_vga": "0"})
card("card1", vendor="0x8086", device="0x1912", **{"class": "0x030000", "boot_vga": "1"})
card("card2", vendor="0x8086", device="0x9999", **{"class": "0x048000"})   # (not a display card)
checks.append(("real_gpu: the boot card, not a connector or another class", si.real_gpu(drm), (0x8086, 0x1912)))
checks.append(("real_gpu: no cards at all", si.real_gpu(os.path.join(TMP, "none")), None))
said = []
checks.append(("gpu_name: Skylake's 1912 is HD Graphics 530, Arrow Lake's 7D67 Intel(R) Graphics, A782 UHD 730",
               [si.gpu_name(g) for g in ((0x8086, 0x1912), (0x8086, 0x7D67), (0x8086, 0xA782))],
               ["Intel(R) HD Graphics 530", "Intel(R) Graphics", "Intel(R) UHD Graphics 730"]))
checks.append(("gpu_name: an id with no name: none (the real name stays), and said",
               (si.gpu_name((0x1002, 0x1638), log=said.append), len(said)), ("", 1)))

# -- the board and install date by era; a CPU with no era: the old boards, said
for era in si.BOARDS_BY_ERA:
    names = {b["board_name"] for b in si.BOARDS_BY_ERA[era]}
    got = {si.new_dmi(era)["board_name"] for _ in range(30)}
    checks.append((f"new_dmi({era}): boards of that era only", got <= names and len(got) > 1, True))
d = si.new_dmi("lga1151a")
checks.append(("new_dmi: serial filled in, the common strings kept",
               ("#" not in d["board_serial"] and "@" not in d["board_serial"], d["chassis_type"]), (True, "3")))
ts = lambda y, m, dd: calendar.timegm((y, m, dd, 0, 0, 0))  # noqa: E731
dates = {era: [si.new_install_date(era) for _ in range(200)] for era in ("lga1151a", "lga1700", "lga1851")}
checks.append(("install dates: an Arrow Lake PC after Oct 2024, a Raptor Lake one after mid 2022, an old one since 21H1",
               (min(dates["lga1851"]) >= ts(2024, 11, 1), min(dates["lga1700"]) >= ts(2022, 6, 1),
                min(dates["lga1151a"]) >= ts(2021, 9, 1), max(dates["lga1151a"]) < ts(2024, 11, 1)), (True, True, True, True)))

# -- the Windows user name: one of the list, never the PC's login or another identity's on this PC
cfg = os.path.join(TMP, "cfg")
for n, user in ((8, "noah"), (9, "emma")):
    p = os.path.join(cfg, f"maple-sandbox-{n}", "id", f"acct{n}")
    os.makedirs(p)
    json.dump({"win_user": user}, open(os.path.join(p, "identity.json"), "w"))
os.environ["USER"] = "mini-5"
taken = si.taken_win_users(os.path.join(cfg, "maple-sandbox-10"))
checks.append(("taken_win_users: the other displays' and the PC's login", taken, {"noah", "emma", "mini-5"}))
got = {si.new_identity("lga1151a", taken)["win_user"] for _ in range(60)}
checks.append(("new identities: a user name of the list, none taken", (got <= set(si.WIN_USERS), bool(got & taken)), (True, False)))
checks.append(("every name taken: a name with digits, still not a taken one",
               si.new_win_user(set(si.WIN_USERS))[-2:].isdigit(), True))


# -- the prefix's profile: renamed with its registry paths; not where the game has run; nothing when done; several left
def prefix(name, users=("mini-5", "Public"), played=False):
    p = os.path.join(TMP, name)
    for u in users:
        os.makedirs(os.path.join(p, "drive_c", "users", u, "AppData"), exist_ok=True)
    open(os.path.join(p, "user.reg"), "w").write(
        '[Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\Explorer\\\\Shell Folders] 1\n'
        '"AppData"="C:\\\\users\\\\mini-5\\\\AppData\\\\Roaming"\n"Desktop"="C:\\\\users\\\\mini-5\\\\Desktop"\n'
        '"TEMP"="C:\\\\users\\\\mini-5\\\\AppData\\\\Local\\\\Temp"\n"Other"="C:\\\\users\\\\mini-50\\\\x"\n'
        + ('[Software\\\\Wizet\\\\MapleStoryClassic] 1\n"maple_ur"="abc"\n' if played else ""))
    open(os.path.join(p, "system.reg"), "w").write('"ProfileImagePath"="C:\\\\users\\\\mini-5"\n')
    open(os.path.join(p, "userdef.reg"), "w").write('"Personal"="C:\\\\users\\\\mini-5\\\\Documents"\n')
    return p


p = prefix("fresh")
app = os.path.join(p, "drive_c", "users", "mini-5", "AppData", "NexonLauncher")
os.makedirs(app)
open(os.path.join(app, "apps-settings.db"), "w").write(
    '{\r\n    "downloadPath": "C:\\\\users\\\\mini-5\\\\AppData\\\\Roaming\\\\Downloads",\r\n    "other": "C:\\\\users\\\\mini-50"\r\n}')
open(os.path.join(app, "LOG"), "w").write("Reusing MANIFEST C:\\users\\mini-5\\AppData\\x/MANIFEST\nC:/users/mini-5/y\n")
open(os.path.join(app, "000003.log"), "wb").write(b"\0\x01C:\\users\\mini-5\\AppData")   # (binary: left)
said = si.adopt_win_user(p, "liam")
app = os.path.join(p, "drive_c", "users", "liam", "AppData", "NexonLauncher")
checks.append(("... and the profile's text files: the launcher's JSON and Chromium's LOG name the new path, a binary file and a "
               "lookalike left",
               (open(os.path.join(app, "apps-settings.db")).read().count("users\\\\liam\\\\"), "mini-50" in open(os.path.join(app, "apps-settings.db")).read(),
                open(os.path.join(app, "LOG")).read().count("users\\liam\\") + open(os.path.join(app, "LOG")).read().count("users/liam/"),
                b"mini-5" in open(os.path.join(app, "000003.log"), "rb").read(), "2 file(s)" in said),
               (1, True, 2, True, True)))
text = open(os.path.join(p, "user.reg")).read() + open(os.path.join(p, "system.reg")).read() + open(os.path.join(p, "userdef.reg")).read()
checks.append(("a fresh prefix: the profile folder renamed, every registry path of it changed, a lookalike name left",
               (sorted(os.listdir(os.path.join(p, "drive_c", "users"))), "users\\\\mini-5\\\\" in text, '"C:\\\\users\\\\mini-5"' in text,
                text.count("users\\\\liam"), "users\\\\mini-50\\\\x" in text, bool(said)),
               (["Public", "liam"], False, False, 5, True, True)))
checks.append(("... again: nothing to do", si.adopt_win_user(p, "liam"), ""))
p = prefix("played", played=True)
said = si.adopt_win_user(p, "liam")
checks.append(("the game has run there: left as it is, said",
               (sorted(os.listdir(os.path.join(p, "drive_c", "users"))), "game has run" in said), (["Public", "mini-5"], True)))
p = prefix("two", users=("mini-5", "bob", "Public"))
checks.append(("several profile folders: left, said", "several" in si.adopt_win_user(p, "liam"), True))
checks.append(("no profile yet: nothing (Wine makes it under the new name)", si.adopt_win_user(os.path.join(TMP, "empty"), "liam"), ""))

# -- rehardware: the hardware and user name made again, the account's own ids kept, the old file kept; refused once played
state = os.path.join(cfg, "maple-sandbox-10")
idd = os.path.join(state, "id", si.slug("new@example.com"))
os.makedirs(idd)
old = {"machine_id": "a" * 32, "mac": "02:00:00:00:00:01", "hostname": "desktop-abc1234", "machine_guid": "g", "gateway_mac": "50:c7:bf:00:00:01",
       "dmi": {**si.COMMON, **si.BOARDS[0], "board_serial": "23000"}, "hw": {"cpu": "", "gpu": "Intel(R) UHD Graphics 730", "ram_kb": 16300000},
       "install_date": 1650000000, "account": "new@example.com"}
json.dump(old, open(os.path.join(idd, "identity.json"), "w"))
p = prefix("rehw")
real = (si.cpu_era, si.real_gpu)
si.cpu_era = lambda model=None: "lga1151a"
si.real_gpu = lambda drm="/sys/class/drm": (0x8086, 0x1912)
try:
    si.rehardware(state, "new@example.com", p)
    new = json.load(open(os.path.join(idd, "identity.json")))
    checks.append(("rehardware: a board of this CPU's era, the card's own name, a user name; machine-id, MAC, host name and GUID kept",
                   (new["dmi"]["board_name"] in {b["board_name"] for b in si.BOARDS_BY_ERA["lga1151a"]}, new["hw"]["gpu"],
                    new.get("win_user") in si.WIN_USERS, [new[k] == old[k] for k in ("machine_id", "mac", "hostname", "machine_guid")],
                    any(f.startswith("identity.json.before-rehardware-") for f in os.listdir(idd)),
                    open(os.path.join(idd, "win_user")).read().strip() == new["win_user"],
                    os.path.isdir(os.path.join(p, "drive_c", "users", new["win_user"]))),
                   (True, "Intel(R) HD Graphics 530", True, [True] * 4, True, True, True)))
    p2 = prefix("rehw-played", played=True)
    try:
        si.rehardware(state, "new@example.com", p2)
        refused = False
    except SystemExit:
        refused = True
    checks.append(("rehardware where the game has run: refused (the owner's --force)", refused, True))
finally:
    si.cpu_era, si.real_gpu = real

# -- linux/sandbox.sh: the passwd line and USER inside are the account's name; an identity without one keeps the PC's
src = open(os.path.join(ROOT, "linux", "sandbox.sh")).read()
line = next(ln for ln in src.splitlines() if "getent passwd | awk" in ln and "WINUSER" in ln)
awk = line.split("getent passwd | ", 1)[1].split(' > "$STATE/passwd"')[0]
fake = "root:x:0:0:root:/root:/bin/bash\nmini-5:x:1000:1000:Real Name,,,:/home/mini-5:/bin/bash\n"


def passwd(winuser):
    script = f'WINUSER={winuser}; id() {{ echo mini-5; }}; printf "%s" "$FAKE" | {awk}'
    return subprocess.run(["bash", "-c", script], env={**os.environ, "FAKE": fake}, capture_output=True, text=True).stdout


checks.append(("sandbox.sh passwd: this uid's line named for the account, no real names; none: the PC's login",
               (passwd("liam").splitlines()[1], passwd('""').splitlines()[1], passwd("liam").splitlines()[0]),
               ("liam:x:1000:1000::/home/mini-5:/bin/bash", "mini-5:x:1000:1000::/home/mini-5:/bin/bash", "root:x:0:0::/root:/bin/bash")))
checks.append(("sandbox.sh: USER and LOGNAME inside are the account's name when it has one",
               '--setenv USER "${WINUSER:-$USER}" --setenv LOGNAME "${WINUSER:-$USER}"' in src, True))


# -- the screen size and the LAN address, one per account (owner, 2026-12-05: "iovation can this be adjusted for each wayland sandbox to
#    be unique?", "Yes, build it")
import re  # noqa: E402
lans = [si.new_lan() for _ in range(300)]
checks.append(("new_lan: a home router's range, the router's .1, the host between .20 and .199, never pasta's 10.0.2.x",
               (all(re.fullmatch(r"(192\.168\.\d+|10\.0\.0)\.\d+", x["addr"]) for x in lans),
                all(x["gw"] == x["addr"].rsplit(".", 1)[0] + ".1" for x in lans),
                all(20 <= int(x["addr"].rsplit(".", 1)[1]) < 200 for x in lans), any(x["addr"].startswith("10.0.2.") for x in lans),
                len({x["addr"] for x in lans}) > 50), (True, True, True, False, True)))
checks.append(("new_screen: one of Xwayland's modes the game's window fits in, and the display's window under a 1080p monitor's top bar",
               {si.new_screen() for _ in range(200)} <= set(si.SCREEN_SIZES) and len(si.SCREEN_SIZES) >= 2
               and all(1374 <= int(s.split("x")[0]) <= 1600 and 800 <= int(s.split("x")[1]) <= 900 for s in si.SCREEN_SIZES), True))
ni = si.new_identity("lga1151a", set())
checks.append(("a new identity has a screen and a LAN address", (ni["screen"] in si.SCREEN_SIZES, sorted(ni["lan"])), (True, ["addr", "gw"])))
st2 = os.path.join(cfg, "maple-sandbox-11")
pre2 = prefix("lanprefix")
d2 = si.ensure(st2, "lan@example.com", pre2)
i2 = json.load(open(os.path.join(d2, "identity.json")))
checks.append(("ensure: the files sandbox.sh reads (screen, lan: 'addr gw', win_user), the same as the identity",
               (open(os.path.join(d2, "screen")).read().strip() == i2["screen"], open(os.path.join(d2, "lan")).read().split() == [i2["lan"]["addr"], i2["lan"]["gw"]],
                open(os.path.join(d2, "win_user")).read().strip() == i2["win_user"]), (True, True, True)))
old2 = dict(i2)
for k in ("screen", "lan"):
    del i2[k]
json.dump(i2, open(os.path.join(d2, "identity.json"), "w"))
si.ensure(st2, "lan@example.com", pre2)
checks.append(("an identity from before: no screen or lan made for it, no file (it keeps 1440x900 and 10.0.2.15)",
               (os.path.exists(os.path.join(d2, "screen")), os.path.exists(os.path.join(d2, "lan")),
                "screen" in json.load(open(os.path.join(d2, "identity.json")))), (False, False, False)))
si.cpu_era, si.real_gpu = (lambda model=None: "lga1151a"), (lambda drm="/sys/class/drm": (0x8086, 0x1912))
try:
    si.rehardware(st2, "lan@example.com", pre2)
finally:
    si.cpu_era, si.real_gpu = real
n2 = json.load(open(os.path.join(d2, "identity.json")))
checks.append(("rehardware gives it a screen size and a LAN address, written to their files",
               (n2["screen"] in si.SCREEN_SIZES, os.path.exists(os.path.join(d2, "lan")), open(os.path.join(d2, "screen")).read().strip() == n2["screen"]),
               (True, True, True)))

# -- sandbox.sh and packet_redirect.sh follow the identity's address: pasta's -a/-g/--dns-forward, resolv.conf, the fence's DNS address
checks.append(("sandbox.sh: pasta gets the account's address, gateway and DNS forwarder; resolv.conf and the fence's env follow it",
               ('-a "$LAN_ADDR" -n 24 -g "$LAN_GW"' in src, '--dns-forward "$LAN_DNS"' in src, "-a 10.0.2.15" in src,
                src.count('MM_DNS_ADDR="$LAN_DNS"'), "nameserver %s" in src and '"$LAN_DNS" > "$STATE/resolv.conf"' in src,
                src.index('read -r a g < "$ID/lan"') < src.index('"$LAN_DNS" > "$STATE/resolv.conf"') < src.index("pasta --config-net")),
               (True, True, False, 2, True, True)))
pr = open(os.path.join(ROOT, "linux", "packet_redirect.sh")).read()
checks.append(("packet_redirect.sh: the DNS address from MM_DNS_ADDR (10.0.2.3 when none), in both rule sets, no other 10.0.2.3",
               (pr.count("ip daddr $DNS accept"), pr.count("ip daddr != $DNS meta mark"), "<<'EOF' ||" in pr, "DNS=${MM_DNS_ADDR:-10.0.2.3}" in pr,
                [ln for ln in pr.splitlines() if "10.0.2.3" in ln and not ln.startswith("#") and "DNS=" not in ln]), (1, 1, False, True, [])))


def fence(dns):
    """The fence's first rule set as nft would read it, rendered by bash as the script does (no nft run)."""
    body = pr[pr.index("nft -f - <<EOF"):]
    body = body[body.index("\n") + 1:body.index("\nEOF\n")]
    out = subprocess.run(["bash", "-c", f'DNS={dns}\ncat <<EOF\n{body}\nEOF'], capture_output=True, text=True)
    return out.stdout


f1, f2 = fence("192.168.1.1"), fence("10.0.2.3")
checks.append(("the fence: DNS address accepted before the private ranges are dropped; nothing else of 192.168/16 let through",
               ("ip daddr 192.168.1.1 accept" in f1, f1.index("ip daddr 192.168.1.1 accept") < f1.index("192.168.0.0/16"), "ip daddr 10.0.2.3 accept" in f2,
                "192.168.0.0/16" in f1 and "10.0.0.0/8" in f1), (True, True, True, True)))
# QUIC refused by the fence itself, not only by client-server's recording (linux-B :7, 2026-12-05: Nexon's HTTP/3 never
# answered through its exit; pages hung; "way laggier than the other ones", whose PCs have client-server)
checks.append(("the fence: QUIC (UDP 443) refused on eth0, after DNS and loopback, before the private ranges; in both renderings",
               [('oifname "eth0" udp dport 443 reject' in f, f.index('oifname "lo" accept') < f.index("udp dport 443 reject") < f.index("10.0.0.0/8"))
                for f in (f1, f2)], [(True, True), (True, True)]))
if shutil.which("unshare") and shutil.which("nft"):
    with open(os.path.join(TMP, "fence.nft"), "w") as fh:
        fh.write(f1)
    probe = ("import socket\n"
             "def udp(a, p):\n"
             "    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0.5)\n"
             "    try:\n"
             "        s.connect((a, p)); s.send(b'x' * 1200); s.recv(10); return 'answered'\n"
             "    except (ConnectionRefusedError, PermissionError): return 'refused'\n"
             "    except OSError: return 'passed'\n"
             "print(udp('52.84.1.1', 443), udp('192.168.1.1', 53), udp('52.84.1.1', 3478))\n")
    live = subprocess.run(["unshare", "-rn", "sh", "-c",
                           "ip link add eth0 type dummy && ip addr add 192.168.1.37/24 dev eth0 && ip link set eth0 up && "
                           f"ip route add default via 192.168.1.1 && nft -f {os.path.join(TMP, 'fence.nft')} && python3 -c \"$P\""],
                          capture_output=True, text=True, env=dict(os.environ, P=probe))
    if live.returncode == 0:
        checks.append(("the fence, loaded in a throwaway namespace: QUIC out refused at once; DNS to the gateway and other UDP not",
                       live.stdout.split(), ["refused", "passed", "passed"]))

# -- the audit's lan and screen checks
FIB = ("Main:\n  +-- 0.0.0.0/0 3 0 5\n     |-- 0.0.0.0\n        /0 universe UNICAST\n     +-- 127.0.0.0/8 2 0 2\n        |-- 127.0.0.1\n"
       "           /32 host LOCAL\n     +-- 192.168.1.0/24 2 0 2\n        |-- 192.168.1.37\n           /32 host LOCAL\n        |-- 192.168.1.255\n"
       "           /32 link BROADCAST\nLocal:\n     |-- 192.168.1.37\n           /32 host LOCAL\n")
checks.append(("audit local_addrs: the namespace's addresses from fib_trie, once each", sa.local_addrs(FIB), ["127.0.0.1", "192.168.1.37"]))
lan_ident = {"lan": {"addr": "192.168.1.37", "gw": "192.168.1.1"}, "screen": "1600x900"}
checks.append(("audit lan: its own address PASS; pasta's 10.0.2.15 FAIL; an old identity SKIP",
               [sa.check_lan(lan_ident, ["127.0.0.1", "192.168.1.37"])[0], sa.check_lan(lan_ident, ["127.0.0.1", "10.0.2.15"])[0],
                sa.check_lan({}, ["10.0.2.15"])[0] if False else sa.check_lan({"hw": {}}, ["10.0.2.15"])[0]], [True, False, None]))
checks.append(("audit screen: the display at the identity's size PASS; another FAIL; an old identity SKIP; unreadable SKIP",
               [sa.check_screen(lan_ident, "1600x900")[0], sa.check_screen(lan_ident, "1440x900")[0], sa.check_screen({"hw": {}}, "1440x900")[0],
                sa.check_screen(lan_ident, "")[0]], [True, False, None, None]))


# -- the display's X server starts at the account's own size (a window the desktop restores goes back to its start size: mini-5 :10,
#    2026-12-05, 1680x1050 set at 11:06 was 1440x900 again by 11:12): screen_of, own_display.sh, account_recover_mac, new_display.sh
st3 = os.path.join(cfg, "maple-sandbox-12")
for acct, screen in (("sized@example.com", "1920x1080"), ("old@example.com", None), ("bad@example.com", "huge")):
    p3 = os.path.join(st3, "id", si.slug(acct))
    os.makedirs(p3, exist_ok=True)
    json.dump({"screen": screen} if screen else {"machine_id": "x"}, open(os.path.join(p3, "identity.json"), "w"))
checks.append(("screen_of: the identity's size; an old identity, no identity or a bad value: 1440x900",
               [si.screen_of(st3, a) for a in ("sized@example.com", "old@example.com", "nobody@example.com", "bad@example.com")],
               ["1920x1080", "1440x900", "1440x900", "1440x900"]))
od = open(os.path.join(ROOT, "linux", "own_display.sh")).read()
lines = od.splitlines()
a0 = next(i for i, ln in enumerate(lines) if ln.startswith("GEOM=$("))
a1 = next(i for i, ln in enumerate(lines) if ln.startswith("[[ \"$GEOM\" =~"))
snippet = "\n".join(lines[a0:a1 + 1])
work = os.path.join(TMP, "own12")
os.makedirs(work)


def own_geom(account):
    json.dump({"google_account": account}, open(os.path.join(work, "config.local.json"), "w"))
    script = f'MM={ROOT}; NESTED=:12; HOME={os.path.dirname(cfg)}\n{snippet}\necho "$GEOM"'
    return subprocess.run(["bash", "-c", script], cwd=work, capture_output=True, text=True).stdout.strip()


os.rename(cfg, os.path.join(TMP, ".config")) if not os.path.exists(os.path.join(TMP, ".config")) else None
cfg = os.path.join(TMP, ".config")
checks.append(("own_display.sh: the X server's -geometry is the account's size, 1440x900 without one",
               (own_geom("sized@example.com"), own_geom("old@example.com"), '-geometry "$GEOM"' in od, "-geometry 1440x900" in od),
               ("1920x1080", "1440x900", True, False)))
nd2 = open(os.path.join(ROOT, "linux", "new_display.sh")).read()
arm = open(os.path.join(ROOT, "account_recover_mac.py")).read()
checks.append(("new_display.sh and account_recover_mac start it at the account's size too, no fixed 1440x900 left",
               ('sandbox_identity.py" screen "$STATE"' in nd2, '"-geometry", _display_geometry(disp)' in arm,
                '"-geometry", "1440x900"' in arm, "-geometry 1440x900" in nd2), (True, True, False, False)))
try:
    sys.path.insert(0, ROOT)
    import account_recover_mac as arm_mod  # noqa: E402
    import sync_client  # noqa: E402
    saved_lc, saved_home = sync_client.load_config, os.environ.get("HOME")
    sync_client.load_config = lambda: {"google_account": "sized@example.com"}
    os.environ["HOME"] = TMP
    try:
        g = arm_mod._display_geometry(":12")
    finally:
        sync_client.load_config = saved_lc
        os.environ["HOME"] = saved_home
    checks.append(("account_recover_mac._display_geometry: the account's size", g, "1920x1080"))
except ImportError as e:   # (cv2 and friends: run this file with the project's .venv)
    checks.append(("account_recover_mac._display_geometry (needs the project's .venv)", str(e), ""))

# -- the audit's checks
REG = ('[System\\\\ControlSet001\\\\Control\\\\Class\\\\{4D36E968-E325-11CE-BFC1-08002BE10318}\\\\0000] 1\n'
       '"DriverDesc"="Intel(R) HD Graphics 530"\n"HardwareInformation.AdapterString"="Intel(R) HD Graphics 530"\n'
       '[System\\\\ControlSet001\\\\Control\\\\Class\\\\{4d36e96c-e325-11ce-bfc1-08002be10318}\\\\0000] 1\n"DriverDesc"="Sound"\n')
checks.append(("audit: the display class's names only", sa.registry_gpu_names(REG), {"Intel(R) HD Graphics 530"}))
good = {"hw": {"gpu": "Intel(R) HD Graphics 530"}, "dmi": {"board_name": "PRIME B250M-K"}, "win_user": "liam"}
legacy = {"hw": {"gpu": "Intel(R) UHD Graphics 730"}, "dmi": {"board_name": "PRIME B760M-A D4"}}
checks.append(("audit gpu: the card's own name and the registry's PASS; the old constant FAIL; no name SKIP",
               [sa.check_gpu(i, REG, "Intel(R) HD Graphics 530")[0] for i in (good, legacy, {"hw": {"gpu": ""}})], [True, False, None]))
checks.append(("audit board: an era's board PASS, a B760 on Skylake FAIL, no era SKIP",
               [sa.check_board(good, "lga1151a", si.BOARDS_BY_ERA)[0], sa.check_board(legacy, "lga1151a", si.BOARDS_BY_ERA)[0],
                sa.check_board(legacy, None, si.BOARDS_BY_ERA)[0]], [True, False, None]))
checks.append(("audit winuser: its own USER and profile PASS; the PC's login inside, a leftover profile FAIL; none SKIP",
               [sa.check_winuser(good, {"liam"}, ["Public", "liam"], "mini-5")[0],
                sa.check_winuser(good, {"mini-5"}, ["Public", "liam"], "mini-5")[0],
                sa.check_winuser(good, {"liam"}, ["Public", "liam", "mini-5"], "mini-5")[0],
                sa.check_winuser(legacy, {"mini-5"}, ["Public", "mini-5"], "mini-5")[0]], [True, False, False, None]))
for script in ("sandbox.sh",):
    r = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", script)], capture_output=True, text=True)
    checks.append((f"{script} parses (bash -n)", (r.returncode, r.stderr), (0, "")))

bad = 0
for name, got_, want in checks:
    good_ = got_ == want
    bad += not good_
    print(f"{'ok  ' if good_ else 'FAIL'} {name}" + ("" if good_ else f": got {got_!r}, want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

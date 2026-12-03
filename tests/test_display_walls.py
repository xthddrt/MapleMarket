"""linux/display_walls.py and linux/new_display.sh: every display walled off from every other (owner, 2026-12-02: "each new sandbox
and wayland display should have a full completely walled off and separate everything. so there is never any overlap"). Offline, in a
temporary home with made-up prefixes in Wine's format.

    python tests/test_display_walls.py      ends with FAILURES: n
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp()
os.environ["HOME"] = T
sys.path.insert(0, os.path.join(ROOT, "linux"))
import display_walls as dw  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def make_prefix(path):
    """A prefix with the four install values a new one gets, each random."""
    os.makedirs(os.path.join(path, "drive_c", "ProgramData"))
    open(os.path.join(path, "drive_c", "ProgramData", "mntemp"), "wb").write(os.urandom(16))
    ls = os.path.join(path, "drive_c", "users", "bob", "AppData", "Roaming", "NexonLauncher")
    os.makedirs(ls)
    json.dump({"os_crypt": {"encrypted_key": uuid.uuid4().hex}}, open(os.path.join(ls, "Local State"), "w"))
    open(os.path.join(path, "system.reg"), "w").write(
        "WINE REGISTRY Version 2\n\n[System\\\\ControlSet001\\\\Enum\\\\PCI\\\\VEN_8086&DEV_1912\\\\00000000\\\\Device Parameters] 1\n"
        f'"VideoID"="{{{uuid.uuid4()}}}"\n')
    g = ",".join("%02x" % b for b in os.urandom(16))
    open(os.path.join(path, "user.reg"), "w").write(
        f'WINE REGISTRY Version 2\n\n[Software\\\\Wine\\\\Drivers\\\\winealsa.drv\\\\devices\\\\0,default] 1\n"guid"=hex:{g}\n')


def display(n, prefix, account):
    co = os.path.join(T, f"MapleMarket-{n}")
    os.makedirs(co)
    json.dump({"wine_prefix": prefix, "google_account": account}, open(os.path.join(co, "config.local.json"), "w"))
    st = dw.state_folder(n)
    os.makedirs(os.path.join(st, "id", account))
    open(os.path.join(st, "google_account"), "w").write(account + "\n")
    open(os.path.join(st, "marker-owner"), "w").write(account + "\n")
    return st


def marks(st, account, ur=None, stamp=None, ident=None):
    d = os.path.join(st, "id", account)
    m = {}
    if ur:
        m["maple_ur"] = [f'"maple_ur"=hex:{ur}\n']
    if stamp:
        m["maple_hf2"] = [f'"maple_hf2"=hex:{",".join("%02x" % (ord(c) * 2) for c in stamp[::-1])}\n']
    json.dump(m, open(os.path.join(d, "markers.json"), "w"))
    json.dump(ident or {"machine_id": uuid.uuid4().hex, "mac": "02:" + uuid.uuid4().hex[:10]}, open(os.path.join(d, "identity.json"), "w"))


try:
    a, c, b = (os.path.join(T, x) for x in (".wine-nexon-5", ".wine-nexon-6", ".wine-nexon-7"))
    make_prefix(a)
    make_prefix(b)
    shutil.copytree(a, c, symlinks=True)   # (:6 made the old way: a copy of :5's prefix)
    s5, s6, s7 = display(5, "~/.wine-nexon-5", "five@x.com"), display(6, "~/.wine-nexon-6", "six@x.com"), display(7, "~/.wine-nexon-7", "seven@x.com")
    for st, acct in ((s5, "five@x.com"), (s6, "six@x.com"), (s7, "seven@x.com")):
        marks(st, acct)

    check("tokens: two prefixes made on their own share nothing", dw.shares(a, [b]), [])
    check("tokens: a copy shares all four install values", dw.shares(c, [a]), [(a, list(dw.TOKENS))])
    check("tokens: the launcher's key alone gives a copy away (the rest made again)",
          (shutil.copy(os.path.join(a, "drive_c/users/bob/AppData/Roaming/NexonLauncher/Local State"),
                       os.path.join(b, "drive_c/users/bob/AppData/Roaming/NexonLauncher/Local State.x")) and None,
           [t for t in dw.TOKENS if dw.install_tokens(a)[t] & dw.install_tokens(b)[t]]), (None, []))

    code, lines = dw.check(6, c)
    check("check: the copied :6, not built fresh: 3, with the prefix it shares with named",
          (code, any("isn't walled off" in ln for ln in lines), any(a in ln and "copy" in ln for ln in lines)), (3, True, True))
    dw.write_birth(7, b)
    code, lines = dw.check(7, b)
    check("check: :7 built fresh, sharing nothing: 0, one line", (code, len(lines)), (0, 1))
    dw.write_birth(6, c)
    code, lines = dw.check(6, c)
    check("check: a prefix recorded as fresh that shares install values (a copy since): 1, no start", (code, lines[0].startswith("no start")), (1, True))
    os.remove(os.path.join(s6, "prefix-birth.json"))
    old = open(os.path.join(b, "system.reg")).read()
    open(os.path.join(b, "system.reg"), "w").write(old.replace(old.split('"VideoID"="')[1].split('"')[0], "{%s}" % uuid.uuid4()))
    open(os.path.join(b, "user.reg"), "w").write("WINE REGISTRY Version 2\n")
    check("check: another prefix put where a fresh one was built (its Wine ids changed): not fresh", (dw.check(7, b)[0], dw.born_fresh(s7, b)[0]), (3, False))
    open(os.path.join(b, "system.reg"), "w").write(old)
    check("check: a birth record names its own prefix only", dw.born_fresh(s7, a)[0], False)

    code, lines = dw.report()
    check("report: the copy pair is SHARED, exit 1", (code, sum(ln.startswith("SHARED") and a in ln and c in ln for ln in lines)), (1, 1))
    aside = os.path.join(T, ".wine-nexon-6.set-aside-20261202-2300")
    os.rename(c, aside)
    make_prefix(c)   # (the rebuild: the copy set aside, a new prefix in its place)
    dw.write_birth(6, c)
    code, lines = dw.report()
    check("report: a copy set aside that shares with a live prefix still shows (lowercase: one not in use), no exit 1 for it",
          (code, [ln.split()[0] for ln in lines if aside in ln and ("SHARED" in ln or "shared" in ln)]), (0, ["shared"]))
    check("check: the rebuilt :6 walled off", dw.check(6, c)[0], 0)

    # the game's marks and the identities, per account
    marks(s6, "six@x.com", ur="28,48,56,56,47,57,2b,4c,53,53,70")
    marks(s7, "seven@x.com", ur="28,48,56,56,47,57,2b,4c,53,53,70")
    code, lines = dw.report()
    linked = [ln for ln in lines if ln.startswith("LINKED")]
    check("marks: the same maple_ur for two accounts: LINKED, exit 1", (code, len(linked), "maple_ur" in linked[0] if linked else None), (1, 1, True))
    code, lines = dw.check(7, b)
    check("marks: on two prefixes built fresh, the check says it came from this PC itself (exit stays 0: not a copy)",
          (code, any("from this PC itself" in ln for ln in lines)), (0, True))
    marks(s6, "six@x.com", stamp="20261124/212508|197935680|20-E01C38|")
    marks(s7, "seven@x.com", stamp="20261201/101010|197935680|20-AA|")
    check("marks: two device stamps issued to one account number: linked",
          [same for _, _, same in dw.account_links(dw.accounts())], [["maple_hf2 (a stamp issued to the same account number)"]])
    marks(s6, "six@x.com", ident={"mac": "02:aa:bb:cc:dd:ee"})
    marks(s7, "seven@x.com", ident={"mac": "02:aa:bb:cc:dd:ee"})
    check("identity: the same MAC for two accounts: linked", [same for _, _, same in dw.account_links(dw.accounts())], [["identity mac"]])
    marks(s6, "six@x.com")
    marks(s7, "seven@x.com")
    check("marks: one byte (maple_hf, 00 everywhere) is no link", dw.account_links([{"account": "x", "marks": {"maple_ur": b"\0"}, "identity": {}},
                                                                                    {"account": "y", "marks": {"maple_ur": b"\0"}, "identity": {}}]), [])

    # Chrome folders
    for n, v in ((6, "AA"), (7, "AA")):
        os.makedirs(dw.chrome_folder(n), exist_ok=True)
        json.dump({"user_experience_metrics": {"limited_entropy_randomization_source": v * 16}}, open(os.path.join(dw.chrome_folder(n), "Local State"), "w"))
    code, lines = dw.report()
    check("chrome: two Chrome folders with one install value: SHARED", sum(ln.startswith("SHARED  Chrome") for ln in lines), 1)
    check("chrome: and the check of either names it", any("Chrome folder" in ln for ln in dw.check(7, b)[1]), True)
    os.rename(dw.chrome_folder(6), dw.chrome_folder(6) + ".set-aside-20261202-2300")   # (:6 rebuilt: its copied Chrome set aside)
    os.makedirs(dw.chrome_folder(6))
    code, lines = dw.report()
    check("chrome: a set-aside copy counts for nothing (WORK, 2026-12-02): lowercase, no exit 1, :7's check doesn't name it, :7's not a copy",
          (code, [ln.split()[0] for ln in lines if "Chrome folders" in ln], any("Chrome folder" in ln for ln in dw.check(7, b)[1]),
           dw.chrome_shares(dw.chrome_folder(7))), (0, ["shared"], False, []))
    # the limit (owner, 2026-12-02: "all mini-pcs and work-pc can have at most 2 full sandbox displays. and home- can have atmost 4")
    code, lines = dw.space()
    check("space: three displays in use against the default 2 (the Minis and WORK): over, exit 1; the set-aside copy listed as unused",
          (dw.max_displays(), len(dw.displays_in_use()), code, "OVER THE LIMIT" in lines[0], any(ln.strip().startswith("unused") and aside in ln for ln in lines)),
          (2, 3, 1, True, True))
    os.makedirs(os.path.join(T, "MapleMarket"), exist_ok=True)
    json.dump({"max_displays": 4}, open(os.path.join(T, "MapleMarket", "config.local.json"), "w"))
    check("space: a HOME PC's max_displays 4: three is within it", (dw.max_displays(), dw.space()[0]), (4, 0))
finally:
    shutil.rmtree(T, ignore_errors=True)

# linux/remove_display.sh, in a home of its own: what it lists, what --yes deletes, what it refuses
R = tempfile.mkdtemp()
try:
    env = dict(os.environ, HOME=R, XDG_RUNTIME_DIR=os.path.join(R, "run"))
    rm = lambda *a: subprocess.run(["bash", os.path.join(ROOT, "linux", "remove_display.sh"), *a], env=env, capture_output=True, text=True)
    co = os.path.join(R, "MapleMarket")
    os.makedirs(co)
    json.dump({"wine_prefix": "~/.wine-nexon"}, open(os.path.join(co, "config.local.json"), "w"))
    made = [os.path.join(R, x) for x in (".wine-nexon/drive_c", ".wine-nexon.set-aside-20261202-2300/drive_c",
                                          ".config/google-chrome-maple/Default", ".config/maple-sandbox-5/id")]
    for d in made:
        os.makedirs(d)
    there = lambda: sorted(x for x in (".wine-nexon", ".wine-nexon.set-aside-20261202-2300", ".config/google-chrome-maple",
                                        ".config/maple-sandbox-5", "MapleMarket") if os.path.exists(os.path.join(R, x)))
    r = rm("5")
    check("remove: without --yes it lists the display's folders and deletes nothing", (r.returncode, "nothing deleted" in r.stdout, len(there())), (0, True, 5))
    r = rm("5", "--set-asides", "--yes")
    check("remove: --set-asides --yes deletes only what a rebuild set aside", there(),
          [".config/google-chrome-maple", ".config/maple-sandbox-5", ".wine-nexon", "MapleMarket"])
    r = rm("5", "--yes")
    check("remove: --yes deletes the prefix, Chrome folder and state; the main checkout stays", (r.returncode, there()), (0, ["MapleMarket"]))
    json.dump({"wine_prefix": "~"}, open(os.path.join(co, "config.local.json"), "w"))
    os.makedirs(os.path.join(R, "keep"))
    r = rm("5", "--yes")
    check("remove: a config naming ~ as the prefix deletes nothing", (r.returncode, os.path.isdir(os.path.join(R, "keep")), "refusing" in r.stderr), (1, True, True))
finally:
    shutil.rmtree(R, ignore_errors=True)

# the scripts
nd = open(os.path.join(ROOT, "linux", "new_display.sh")).read()
code_lines = [ln for ln in nd.splitlines() if not ln.lstrip().startswith("#")]
check("new_display.sh: no cp -a, rsync or copytree anywhere in its code (only the public installer is copied)",
      [ln.strip() for ln in code_lines if any(w in ln for w in ("cp -a", "rsync", "copytree", "cp -r"))], [])
check("new_display.sh: a new display stops at the PC's limit before anything is made (exit 5)",
      (nd.index("max_displays") < nd.index("# -- 2. checkout"), "is the owner's call" in nd or "Ask the owner which one to delete" in nd), (True, True))
check("remove_display.sh: bash -n", subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "remove_display.sh")]).returncode, 0)
check("new_display.sh: bash -n", subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "new_display.sh")]).returncode, 0)
check("new_display.sh: records the prefix as built fresh at its end, and refuses a running display",
      ("display_walls.py" in nd and '"$WALLS" birth' in nd, "is running" in nd), (True, True))
check("new_display.sh: a rebuild's dry run shows every step (the old prefix still in place would make them look done; HOME-2, 2026-12-02)",
      sum(ln.startswith("if [ -n \"$PLAN\" ] ||") for ln in nd.splitlines()), 5)
vn = open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()
check("new_display.sh: the VPN sign-in and the installer checked before the old prefix is set aside (Mini-1, 2026-12-02)",
      nd.index("# -- prerequisites") < nd.index('do_ mv "$PREFIX" "$aside"') and "vpn_signed_in; case" in nd[:nd.index("# -- 3.")], True)
check("new_display.sh: the sign-in asked of linux/vpn_netns.sh signed_in (which every PC's sudo allows), a plain sudo test only as a fallback",
      ('signed_in "$N"' in nd, 'signed_in) [ -d "$CONF/mystvpn" ] && echo yes || echo no ;;' in vn,
       [ln.strip()[:20] for ln in code_lines if "sudo -n test" in ln]), (True, True, ['sudo -n test -d "/ro']))
sb = open(os.path.join(ROOT, "linux", "sandbox.sh")).read()
check("sandbox.sh: the walls check runs before the identity is written, and exit 1 means no start",
      (sb.index("display_walls.py\" check") < sb.index("sandbox_identity.py\" \"$STATE\""), '[ $wrc = 1 ] && {' in sb), (True, True))
setup = open(os.path.join(ROOT, "linux", "NEW_PC_SETUP.md")).read()
check("NEW_PC_SETUP.md: no step copies a prefix any more", "cp -a ~/.wine-nexon" in setup, False)

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

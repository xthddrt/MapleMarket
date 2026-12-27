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
    keep = open(os.path.join(c, "drive_c", "ProgramData", "mntemp"), "rb").read()
    own = os.urandom(16)   # (the account's own mntemp, on its set-aside prefix and again on its new one)
    open(os.path.join(aside, "drive_c", "ProgramData", "mntemp"), "wb").write(own)
    open(os.path.join(c, "drive_c", "ProgramData", "mntemp"), "wb").write(own)
    check("check: the same mntemp as a set-aside prefix (the account's own, made again from its identity: HOME-2 :5, 2026-12-03): "
          "still walled off, exit 0", dw.check(6, c)[0], 0)
    shutil.copy(os.path.join(b, "drive_c", "ProgramData", "mntemp"), os.path.join(c, "drive_c", "ProgramData", "mntemp"))
    code, lines = dw.check(6, c)
    check("check: the same mntemp as another display's prefix in use: no start, exit 1, named", (code, any(b in ln for ln in lines)),
          (1, True))
    open(os.path.join(c, "drive_c", "ProgramData", "mntemp"), "wb").write(keep)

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

    # the installer each launcher came from (HOME-1 and HOME-2, rebuilt 2026-12-02 from one PC-wide copy)
    code, lines = dw.report()
    check("installer: displays built fresh with no installer on record: a note each (more than one display here), not SHARED",
          sorted(ln.split()[1] for ln in lines if ln.startswith("note") and "installer of its own" in ln), [":6", ":7"])
    inst1, inst2 = os.path.join(T, "one.exe"), os.path.join(T, "two.exe")
    open(inst1, "wb").write(b"MZ one")
    open(inst2, "wb").write(b"MZ two")
    dw.write_birth(6, c, installer=inst1)
    dw.write_birth(7, b, installer=inst1)
    code, lines = dw.report()
    check("installer: two displays installed from one file: SHARED, exit 1",
          (code, [ln for ln in lines if ln.startswith("SHARED") and "one installer file" in ln and ":6 and :7" in ln] != []), (1, True))
    dw.write_birth(7, b, installer=inst2)
    code, lines = dw.report()
    check("installer: each from its own download: nothing about installers, exit 0",
          (code, [ln for ln in lines if "installer" in ln and "PC-wide installer of" not in ln and "unused" not in ln]), (0, []))

    # the checkouts' configs (owner, 2026-12-03: "a full wall between the two that nothing is sharing any folders or data or access")
    shared, notes = dw.config_walls()
    check("configs: three displays with their own configs share nothing", shared, [])
    cfg6 = os.path.join(T, "MapleMarket-6", "config.local.json")
    json.dump({"wine_prefix": "~/.wine-nexon-6", "google_account": "six@x.com", "machine": "pc.1"}, open(cfg6, "w"))
    json.dump({"wine_prefix": "~/.wine-nexon-7", "google_account": "SIX@x.com", "machine": "pc.1"},
              open(os.path.join(T, "MapleMarket-7", "config.local.json"), "w"))
    shared, _ = dw.config_walls()
    check("configs: one machine name and one Google account (any case) in two checkouts: both SHARED",
          sorted(ln.split()[2] for ln in shared), ["Google", "machine"])
    json.dump({"wine_prefix": "~/.wine-nexon-7", "google_account": "seven@x.com", "machine": "pc.2"},
              open(os.path.join(T, "MapleMarket-7", "config.local.json"), "w"))
    os.remove(cfg6)
    os.symlink(os.path.join(T, "MapleMarket-5", "config.local.json"), cfg6)
    shared, _ = dw.config_walls()
    check("configs: a config that is a link to another checkout's: SHARED (setup_own_display.sh made such links until 2026-12-03)",
          [ln for ln in shared if "is a link to" in ln and "MapleMarket-6" in ln] != [], True)
    os.remove(cfg6)
    json.dump({"wine_prefix": "~/.wine-nexon-6", "google_account": "six@x.com", "machine": "pc.3"}, open(cfg6, "w"))
    os.makedirs(os.path.dirname(dw.LEGACY_INSTALLER))
    open(dw.LEGACY_INSTALLER, "wb").write(b"MZ")
    json.dump({"max_displays": 4, "wine_prefix": "~/.wine-nexon-5"}, open(os.path.join(T, "MapleMarket", "config.local.json"), "w"))
    shared, notes = dw.config_walls()
    check("configs: the PC's checkout also a live display's, and the PC-wide installer of before 2026-12-03: notes, not SHARED",
          (len(shared), sorted(ln.split()[0] for ln in notes)), (1, ["note", "unused"]))
    # (shared: :5 and the PC's checkout name one prefix, ~/.wine-nexon-5, in this made-up home)
    # (this PC's own displays kept out: on a PC with a real :5 up it read as running; HOME-2, 2026-12-03)
    _ps, _rt = dw._ps, os.environ.get("XDG_RUNTIME_DIR")
    os.environ["XDG_RUNTIME_DIR"] = os.path.join(T, "run")
    try:
        dw._ps = lambda: ["4242 /usr/bin/Xwayland :7 -rootless -terminate"]
        o = dw.others(6)
        check("others: the displays but :6, each with its account and whether it runs (:7's X server up, :5 stopped)",
              [(x["n"], x["account"], x["running"]) for x in o], [("5", "five@x.com", False), ("7", "seven@x.com", True)])
        dw._ps = lambda: ["4243 /usr/bin/Xwayland :75 -rootless"]
        check("... another display's X server (:75) isn't :7's", dw.running("7"), False)
    finally:
        dw._ps = _ps
        if _rt is None:
            os.environ.pop("XDG_RUNTIME_DIR", None)
        else:
            os.environ["XDG_RUNTIME_DIR"] = _rt
finally:
    shutil.rmtree(T, ignore_errors=True)

# linux/nexon_installer.py: what isn't Nexon's installer
import nexon_installer as ni  # noqa: E402
F = tempfile.mkdtemp()
try:
    small = os.path.join(F, "small.exe")
    open(small, "wb").write(b"MZ" + b"\0" * 100)
    big = os.path.join(F, "big.exe")
    open(big, "wb").write(b"MZ" + b"\0" * 2_000_000)
    check("installer: a small file (an error page) and a big file that isn't a PE are refused",
          (ni.check(small)[0], ni.check(big)[0], "too small" in ni.check(small)[1], "PE" in ni.check(big)[1]), (False, False, True, True))
    check("installer: its address is Nexon's own server, over HTTPS", ni.URL.startswith("https://download.nxfs.nexon.com/"), True)
finally:
    shutil.rmtree(F, ignore_errors=True)

# linux/new_display.sh in a made-up home: with other displays here and no answer, it lists them and stops (exit 6) before anything
# is made or asked of the server; an unknown display to delete stops it too
H = tempfile.mkdtemp()
try:
    main = os.path.join(H, "MapleMarket")
    os.makedirs(main)
    json.dump({"token": "t", "server": "https://example.invalid"}, open(os.path.join(main, "config.local.json"), "w"))
    os.makedirs(os.path.join(H, ".config", "maple-sandbox-16", "id"))
    open(os.path.join(H, ".config", "maple-sandbox-16", "google_account"), "w").write("old@x.com\n")
    env = dict(os.environ, HOME=H, XDG_RUNTIME_DIR=os.path.join(H, "run"), MM_MAIN=main)
    nd_run = lambda *a: subprocess.run(["bash", os.path.join(ROOT, "linux", "new_display.sh"), *a], env=env, capture_output=True,
                                       text=True, stdin=subprocess.DEVNULL)
    r = nd_run("17", "--machine", "pc-9", "--dry-run")
    check("new_display.sh: another display here and no answer: lists :16 and stops, exit 6, nothing made",
          (r.returncode, ":16  account old@x.com" in r.stdout, "--keep-others" in r.stdout, os.path.exists(os.path.join(H, "MapleMarket-17"))),
          (6, True, True, False))
    r = nd_run("17", "--machine", "pc-9", "--delete-others", "15", "--dry-run")
    check("new_display.sh: --delete-others of a display that isn't here: stops, nothing deleted", (r.returncode, "isn't one of" in r.stdout), (1, True))
    r = nd_run("17", "--machine", "pc-9", "--keep-others", "--dry-run")
    check("new_display.sh: --keep-others: past the question, then the server's word on the name (here: no .venv, so it stops)",
          (r.returncode, "kept: every other display" in r.stdout, "couldn't ask the server" in r.stdout), (1, True, True))
    r = nd_run("17", "--machine", "mini-4.1", "--keep-others", "--dry-run")
    check("new_display.sh: a machine name the server refuses (a dot: every upload a 400, mini-4 :8 2026-12-03): stopped",
          (r.returncode, "the server refuses it" in r.stdout), (1, True))
    r = nd_run("17", "--machine", "pc-9", "--checkout", main, "--keep-others", "--dry-run")
    check("new_display.sh: never a new display in the PC's own checkout", (r.returncode, "never runs in the PC's own checkout" in r.stdout), (1, True))
finally:
    shutil.rmtree(H, ignore_errors=True)

# linux/remove_display.sh, in a home of its own: what it lists, what --yes deletes, what it refuses
R = tempfile.mkdtemp()
try:
    env = dict(os.environ, HOME=R, XDG_RUNTIME_DIR=os.path.join(R, "run"))
    rm = lambda *a: subprocess.run(["bash", os.path.join(ROOT, "linux", "remove_display.sh"), *a], env=env, capture_output=True, text=True)
    co = os.path.join(R, "MapleMarket")
    os.makedirs(co)
    json.dump({"wine_prefix": "~/.wine-nexon", "token": "t", "server": "s", "machine": "old-5", "google_account": "old@x.com"},
              open(os.path.join(co, "config.local.json"), "w"))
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
    check("remove: a display deleted from the PC's own checkout: its keys out of the PC's config, the PC's kept (mini-4, 2026-12-03)",
          json.load(open(os.path.join(co, "config.local.json"))), {"token": "t", "server": "s"})
    json.dump({"wine_prefix": "~"}, open(os.path.join(co, "config.local.json"), "w"))
    os.makedirs(os.path.join(R, "keep"))
    r = rm("5", "--yes")
    check("remove: a config naming ~ as the prefix deletes nothing", (r.returncode, os.path.isdir(os.path.join(R, "keep")), "refusing" in r.stderr), (1, True, True))
finally:
    shutil.rmtree(R, ignore_errors=True)

# A display's checkout found by its prefix, not its number (HOME-2, 2026-12-03: :5 in the PC's own ~/MapleMarket, and
# ~/MapleMarket-5 :9's): the builder and the remover take :5's own and refuse another display's; linux/move_display.sh moves :5
# out of the PC's checkout into one of its own (owner, 2026-12-03: "Yes, close them")
M = tempfile.mkdtemp()
try:
    git = lambda *a, cwd=None: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@x", "-c", "init.defaultBranch=main", *a],
                                              cwd=cwd, capture_output=True, text=True, check=True)
    main = os.path.join(M, "MapleMarket")
    nine = os.path.join(M, "MapleMarket-5")
    os.makedirs(os.path.join(main, "templates"))
    shutil.copy(os.path.join(ROOT, ".gitignore"), main)
    open(os.path.join(main, "templates", "dots.json"), "w").write("{}\n")
    git("init", "-q", main)
    git("add", "-A", cwd=main)
    git("commit", "-qm", "x", cwd=main)
    git("init", "-q", "--bare", os.path.join(M, "origin.git"))
    git("remote", "add", "origin", os.path.join(M, "origin.git"), cwd=main)
    git("push", "-q", "origin", "main", cwd=main)
    git("fetch", "-q", "origin", cwd=main)
    TOKEN = "tok-" + uuid.uuid4().hex
    cfg5 = {"server": "https://example.invalid", "token": TOKEN, "max_displays": 4, "machine": "home-x", "google_account": "five@x.com",
            "wine_prefix": "~/.wine-nexon", "scrape_only": True}
    json.dump(cfg5, open(os.path.join(main, "config.local.json"), "w"))
    git("worktree", "add", "-q", "-b", "display-2", nine, "origin/main", cwd=main)
    json.dump({"token": TOKEN, "machine": "home-x-e", "google_account": "nine@x.com", "wine_prefix": "~/.wine-nexon-5"},
              open(os.path.join(nine, "config.local.json"), "w"))
    for n, p, a in (("5", ".wine-nexon", "five@x.com"), ("9", ".wine-nexon-5", "nine@x.com")):
        st = os.path.join(M, ".config", f"maple-sandbox-{n}")
        os.makedirs(os.path.join(st, "id", a))
        open(os.path.join(st, "prefix"), "w").write(os.path.join(M, p) + "\n")
        open(os.path.join(st, "google_account"), "w").write(a + "\n")
        os.makedirs(os.path.join(M, p, "drive_c"))
    os.makedirs(os.path.join(main, ".venv"))
    for f in ("market.db", "market.db-wal", "sync_state.db", "room_views.json", "stop_now.txt"):
        open(os.path.join(main, f), "w").write(f)
    for d in ("logs", "captures"):
        os.makedirs(os.path.join(main, d))
        open(os.path.join(main, d, "a.txt"), "w").write(d)
    open(os.path.join(main, "templates", "dots.json"), "w").write('{"learned": 1}\n')
    # (:8 a buyer reading the scrapers' databases directly, HOME-1 2026-12-03: one gone, :9's, and the PC's checkout's :5's)
    eight = os.path.join(M, "MapleMarket-8")
    os.makedirs(eight)
    crawl = ["~/MapleMarket-3/market.db", "~/MapleMarket-5/market.db", "~/MapleMarket/market.db"]
    json.dump({"machine": "home-x-d", "google_account": "eight@x.com", "wine_prefix": "~/.wine-nexon-8", "crawl_db": crawl},
              open(os.path.join(eight, "config.local.json"), "w"))
    open(os.path.join(nine, "market.db"), "w").write("nine")
    env = dict(os.environ, HOME=M, XDG_RUNTIME_DIR=os.path.join(M, "run"), MM_MAIN=main)
    sh = lambda script, *a: subprocess.run(["bash", os.path.join(ROOT, "linux", script), *a], env=env, capture_output=True, text=True,
                                           stdin=subprocess.DEVNULL)
    walls = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "linux", "display_walls.py"), *a], env=env, capture_output=True,
                                      text=True).stdout.strip()
    check("checkout N: found by the display's prefix (:5 in the PC's checkout, :9 in ~/MapleMarket-5), not by its number",
          (walls("checkout", "5"), walls("checkout", "9"), walls("whose", nine)), (main, nine, "9"))
    r = sh("remove_display.sh", "5")
    check("remove: :5 is the PC's checkout's display here, not ~/MapleMarket-5's (:9's), and nothing is deleted",
          (r.returncode, f"checkout {main}" in r.stdout, ".wine-nexon-5" in r.stdout), (0, True, False))
    r = sh("remove_display.sh", "5", "--checkout", nine, "--set-asides", "--yes")
    check("remove: --checkout naming another display's checkout: refused, nothing deleted", (r.returncode, "is :9's checkout" in r.stderr), (1, True))
    r = sh("new_display.sh", "5", "--rebuild", "--checkout", nine, "--dry-run")
    check("new_display.sh: a rebuild of :5 given :9's checkout: refused before anything is set aside", (r.returncode, "is :9's checkout" in r.stdout), (1, True))
    r = sh("move_display.sh", "5", "--dry-run")
    check("move: the default ~/MapleMarket-5 is :9's here: refused, nothing moved", (r.returncode, "isn't :5's" in r.stdout), (1, True))
    for n in ("5", "9"):   # (two displays last on one VPN exit: allowed, owner 2026-12-03)
        json.dump({"ip": "203.0.113.7", "region": "QC"}, open(os.path.join(M, ".config", f"maple-sandbox-{n}", "exit-region.json"), "w"))
    rep = walls().splitlines()
    check("walls: a buyer's crawl_db into another display's checkout or the PC's checkout's database: an allowed note each, not SHARED; "
          "one gone: a note; one VPN exit for two: a note; nothing shared",
          (sorted(ln.split("reads ")[1].split(":")[0] for ln in rep if ln.startswith("note") and "crawl_db reads" in ln and "(allowed)" in ln),
           [ln for ln in rep if ln.startswith("note") and "MapleMarket-3/market.db, which isn't there" in ln] != [],
           [ln for ln in rep if ln.startswith("note") and "same VPN exit (allowed)" in ln] != [], rep[-1]),
          (["~/MapleMarket-5/market.db", "~/MapleMarket/market.db"], True, True, "nothing shared"))
    cfg8 = json.load(open(os.path.join(eight, "config.local.json")))
    json.dump(dict(cfg8, captures_from="~/MapleMarket-5/captures"), open(os.path.join(eight, "config.local.json"), "w"))
    check("walls: any other config path into another display's checkout: SHARED",
          [ln for ln in walls().splitlines() if ln.startswith("SHARED") and "captures_from reads" in ln] != [], True)
    json.dump(cfg8, open(os.path.join(eight, "config.local.json"), "w"))
    r = sh("move_display.sh", "9", "--dry-run")
    rp = [ln.strip() for ln in r.stdout.splitlines() if "repoint" in ln]
    check("move: a dry run names each config path it would repoint, nothing else on the line (HOME-1: '1' and empty lines, 2026-12-03)",
          (r.returncode, rp, os.path.exists(nine)),
          (0, [f"would repoint: {os.path.join(eight, 'config.local.json')}: crawl_db ~/MapleMarket-5/market.db -> ~/MapleMarket-9/market.db"], True))
    holder = subprocess.Popen([sys.executable, "-c", "import sys, time; f = open(sys.argv[1]); print('open', flush=True); time.sleep(60)",
                               os.path.join(nine, "market.db")], stdout=subprocess.PIPE, text=True, cwd=M)
    holder.stdout.readline()
    r = sh("move_display.sh", "9")
    holder.kill()
    holder.wait()
    check("move: refused while a program holds a file of it open (another display's buyer reading its database); nothing moved",
          (r.returncode, "programs use" in r.stdout, f"pid {holder.pid}" in r.stdout, os.path.exists(nine)), (1, True, True, True))
    r = sh("move_display.sh", "9")
    nine_now = os.path.join(M, "MapleMarket-9")
    check("move: :9, in a checkout of its own named after another number, renamed to ~/MapleMarket-9 with everything in it",
          (r.returncode, os.path.exists(nine), json.load(open(os.path.join(nine_now, "config.local.json")))["machine"], walls("checkout", "9")),
          (0, False, "home-x-e", nine_now))
    check("move: the buyer's crawl_db path into the renamed checkout names the new one (~/ kept, the list's order kept), the move says so",
          (json.load(open(os.path.join(eight, "config.local.json")))["crawl_db"], "repointed" in r.stdout),
          (["~/MapleMarket-3/market.db", "~/MapleMarket-9/market.db", "~/MapleMarket/market.db"], True))
    own = os.path.join(M, "MapleMarket-5")
    r = sh("move_display.sh", "5", "--dry-run")
    check("move: a dry run changes nothing", (r.returncode, os.path.exists(own), json.load(open(os.path.join(main, "config.local.json"))) == cfg5,
                                              os.path.exists(os.path.join(main, "market.db"))), (0, False, True, True))
    open(os.path.join(main, "logs", "b.log"), "w").write("b")
    pc_job = subprocess.Popen([sys.executable, "-c", "import sys, time; f = open(sys.argv[1], 'a'); print('open', flush=True); time.sleep(60)",
                               os.path.join(main, "logs", "refit_watch.out")], stdout=subprocess.PIPE, text=True, cwd=main)
    pc_job.stdout.readline()
    r = sh("move_display.sh", "5")
    pc_job.kill()
    pc_job.wait()
    moved = ("market.db", "market.db-wal", "sync_state.db", "room_views.json", "stop_now.txt", "logs/a.txt", "logs/b.log", "captures/a.txt")
    check("move: its data in its own checkout, none left in the PC's",
          (r.returncode, [f for f in moved if not os.path.exists(os.path.join(own, f))], [f for f in moved if os.path.exists(os.path.join(main, f))]),
          (0, [], []))
    check("move: a log the PC's own job holds open (WORK's 13-day refit watcher, 2026-12-03) stays in the PC's logs/, said so; the rest moves",
          (os.path.exists(os.path.join(main, "logs", "refit_watch.out")), os.path.exists(os.path.join(own, "logs", "refit_watch.out")),
           "stay in" in r.stdout), (True, False, True))
    oc = os.path.join(own, "config.local.json")
    check("move: its own config (not a link, mode 600): every key but max_displays; the PC's config keeps the PC's keys only",
          (os.path.islink(oc), oct(os.stat(oc).st_mode & 0o777), json.load(open(oc)) == {k: v for k, v in cfg5.items() if k != "max_displays"},
           json.load(open(os.path.join(main, "config.local.json")))), (False, "0o600", True, {"server": cfg5["server"], "token": TOKEN, "max_displays": 4}))
    kept = [os.path.join(M, ".config", "maple-sandbox-5", f) for f in os.listdir(os.path.join(M, ".config", "maple-sandbox-5")) if f.startswith("config-before-move-")]
    check("move: the whole old config kept in the display's sandbox state, mode 600",
          (len(kept), kept and json.load(open(kept[0])) == cfg5, kept and oct(os.stat(kept[0]).st_mode & 0o777)), (1, True, "0o600"))
    check("move: a worktree of main with the PC's .venv linked; the token never printed; the PC's local edit named, not moved",
          (os.path.exists(os.path.join(own, ".git")), os.path.realpath(os.path.join(own, ".venv")) == os.path.realpath(os.path.join(main, ".venv")),
           TOKEN in r.stdout + r.stderr, "templates/dots.json" in r.stdout), (True, True, False, True))
    check("move: :5's checkout reads as its own now, and the walls report has no 'PC's own' note",
          (walls("checkout", "5"), walls("whose", own), "is a display's checkout and the PC's own" in walls()), (own, "5", False))
    check("move: :5's database read by the buyer from the PC's checkout: its path names :5's own checkout now",
          json.load(open(os.path.join(eight, "config.local.json")))["crawl_db"][2], "~/MapleMarket-5/market.db")
    r = sh("move_display.sh", "5")
    check("move: run again once done: nothing to do", (r.returncode, "already" in r.stdout), (0, True))
finally:
    shutil.rmtree(M, ignore_errors=True)

# a display's systemd timers in what moves (HOME-1's :8 buyer report, 2026-12-03): which are the display's, and the line that
# makes one again in the new place (systemctl's own output read back: checked by hand on mini-4 with a throwaway timer)
H1 = "/h"
fake = [{"unit": "mm-refresh-tabs.service", "timer": "mm-refresh-tabs.timer", "active": "inactive", "cwd": f"{H1}/MapleMarket",
         "argv": ["/bin/bash", "refresh_tabs.sh"], "calendar": "hourly", "memory_max": "", "transient": True},
        {"unit": "run-r1.service", "timer": "run-r1.timer", "active": "inactive", "cwd": f"{H1}/MapleMarket",
         "argv": [f"{H1}/MapleMarket/.venv/bin/python", "buyer_report.py"], "calendar": "*-*-* *:00/5:00", "memory_max": "", "transient": True},
        {"unit": "mm5-x.service", "timer": "", "active": "active", "cwd": f"{H1}/MapleMarket", "argv": ["/bin/true"], "calendar": "",
         "memory_max": "", "transient": True}]
real_units = dw.units
dw.units = lambda paths: fake
try:
    check("units: in the PC's checkout only the display's own (named for it, or a display's program); the PC's tab refresh stays",
          [u["unit"] for u in dw.display_units("5", f"{H1}/MapleMarket", main=True)], ["run-r1.service", "mm5-x.service"])
finally:
    dw.units = real_units
b8 = {"unit": "mm-buyer-report-8.service", "timer": "mm-buyer-report-8.timer", "active": "inactive", "cwd": f"{H1}/MapleMarket-4",
      "argv": [f"{H1}/MapleMarket-4/.venv/bin/python", "buyer_report.py"], "calendar": "*-*-* *:00/5:00", "memory_max": "838860800", "transient": True}
check("units: the buyer report's timer made again from the new checkout, its schedule and memory limit kept",
      dw.restart_command(b8, f"{H1}/MapleMarket-4", f"{H1}/MapleMarket-8"),
      f"systemd-run --user --unit=mm-buyer-report-8 '--on-calendar=*-*-* *:00/5:00' -p MemoryMax=838860800 --working-directory={H1}/MapleMarket-8 "
      f"{H1}/MapleMarket-8/.venv/bin/python buyer_report.py")
sbx = open(os.path.join(ROOT, "linux", "sandbox.sh")).read()
check("sandbox.sh: the nxl handler file inside is the display's own, written from its state, not the PC's (HOME-2's named :5's prefix)",
      ('"$STATE/nexon-launcher-nxl.desktop" "$nxl"' in sbx, "xdg-mime query default" in sbx), (True, False))

# the scripts
nd = open(os.path.join(ROOT, "linux", "new_display.sh")).read()
code_lines = [ln for ln in nd.splitlines() if not ln.lstrip().startswith("#")]
check("new_display.sh: no cp -a, rsync or copytree anywhere in its code (only the public installer is copied)",
      [ln.strip() for ln in code_lines if any(w in ln for w in ("cp -a", "rsync", "copytree", "cp -r"))], [])
check("new_display.sh: a new display stops at the PC's limit before anything is made (exit 5)",
      (nd.index("max_displays") < nd.index("# -- 5. checkout"), "is the owner's call" in nd or "Ask the owner which one to delete" in nd), (True, True))
check("new_display.sh: the other displays asked about (delete fully, or keep) before the limit and before anything is made",
      nd.index("# -- 2. the other displays") < nd.index("# -- 3. this PC's limit") < nd.index("# -- 5. checkout"), True)
check("new_display.sh: no PC-wide installer, no installer looked for in another display's prefix; its own download through its tunnel",
      (".cache/maple-market" in "\n".join(code_lines), ".wine-nexon*/drive_c" in nd, 'vpn fetch "$N"' in nd), (False, False, True))
check("new_display.sh: its config never a link (ln -s only for the PC's .venv)",
      [ln.split("#")[0].strip() for ln in code_lines if "ln -s" in ln], ['do_ ln -s "$MAIN/.venv" "$CHECKOUT/.venv"'])
check("new_display.sh: the machine name asked of the server before the checkout is made",
      nd.index('"/api/status"') < nd.index("# -- 5. checkout"), True)
so = open(os.path.join(ROOT, "linux", "setup_own_display.sh")).read()
check("setup_own_display.sh: never links another checkout's config into a display's", "ln -s" in so and "config.local.json linked" in so, False)
check("vpn_netns.sh: fetch runs curl as the user in the namespace; take refuses a tunnel signed in already",
      ('setpriv --reuid "$USERID"' in open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read().split("\nfetch)")[1].split("\ntake)")[0],
       "is signed in already" in open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()), (True, True))
check("remove_display.sh: bash -n", subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "remove_display.sh")]).returncode, 0)
check("new_display.sh: bash -n", subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "new_display.sh")]).returncode, 0)
check("new_display.sh: records the prefix as built fresh at its end, and refuses a running display",
      ("display_walls.py" in nd and '"$WALLS" birth' in nd, "is running" in nd), (True, True))
check("new_display.sh: a rebuild's dry run shows every step (the old prefix still in place would make them look done; HOME-2, 2026-12-02)",
      sum(ln.startswith("if [ -n \"$PLAN\" ] ||") for ln in nd.splitlines()), 5)
vn = open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()
check("new_display.sh: the VPN sign-in and the installer's download checked before the old prefix is set aside (Mini-1, 2026-12-02)",
      nd.index("# -- 6. the launcher's prerequisites") < nd.index('do_ mv "$PREFIX" "$aside"') and "vpn_signed_in; r=$?" in nd[:nd.index("# -- 7.")]
      and nd.index('vpn fetch "$N"') < nd.index("# -- 7."), True)
check("new_display.sh: a tunnel with no sign-in takes a stopped display's here, then joins its shift group, before asking the owner (owner, 2026-12-27: \"you shift the 2 mysterium VPN across displays\")",
      ("borrow_sign_in && r=0" in nd[:nd.index("# -- 7.")], '[ "$run" = stopped ]' in nd, 'vpn take "$N" "$m"' in nd.split("borrow_sign_in() {")[1],
       "add_to_shift_group\n" in nd.split("# -- 11.")[1]), (True, True, True, True))
check("shift_follow.sh: a starting display may take the sign-in of a down one the server names no shift for (a new display's borrowed one)",
      'grep -q "^$m [^ ]* [^ ]* [0-] " <<< "$PLAN"' in open(os.path.join(ROOT, "linux", "shift_follow.sh")).read(), True)
check("new_display.sh: the sign-in asked of linux/vpn_netns.sh signed_in (which every PC's sudo allows), no plain sudo test",
      ('signed_in "$N"' in nd, 'signed_in) [ -s "$CONF/mystvpn/$TOKEN" ] && echo yes || echo no ;;' in vn,
       [ln.strip()[:20] for ln in code_lines if "sudo -n test" in ln]), (True, True, []))
sb = open(os.path.join(ROOT, "linux", "sandbox.sh")).read()
check("sandbox.sh, account_recover_mac.py, remove_display.sh: linux/vpn_netns.sh through sudo is the checkout's copy, else the PC's "
      "(Mini-1, 2026-12-03: its sudo allows only ~/MapleMarket's, and a moved display got no sandbox)",
      ('sudo -n "$MM/linux/vpn_netns.sh"' in sb, 'm=${MM_MAIN:-$HOME/MapleMarket}/linux/vpn_netns.sh' in sb,
       '"sudo", "-n", os.path.join(ROOT' in open(os.path.join(ROOT, "account_recover_mac.py")).read(),
       '|| vpn=$MAIN/linux/vpn_netns.sh' in open(os.path.join(ROOT, "linux", "remove_display.sh")).read()), (False, True, False, True))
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

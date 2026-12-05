"""linux/sandbox_cookies.py: location cookies and cached geolocation answers taken out at the sandbox's start (owner, 2026-11-22).
Offline, on made-up cookie jars and a made-up Chromium block-file cache.

    python tests/test_sandbox_cookies.py      ends with FAILURES: n
"""
import gzip
import hashlib
import json
import os
import sqlite3
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux"))
import sandbox_cookies as sc  # noqa: E402

checks = []


def chrome_value(host, text):
    """What Chrome 130+ on Linux stores: v10 + AES-128-CBC(key from 'peanuts') of sha256(host) + the value."""
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    pad = padding.PKCS7(128).padder()
    data = pad.update(hashlib.sha256(host.encode()).digest() + text.encode()) + pad.finalize()
    e = Cipher(algorithms.AES(hashlib.pbkdf2_hmac("sha1", b"peanuts", b"saltysalt", 1, 16)), modes.CBC(b" " * 16)).encryptor()
    return b"v10" + e.update(data) + e.finalize()


def jar(path, rows):
    con = sqlite3.connect(path)
    con.execute("create table cookies (host_key text, name text, value text, encrypted_value blob)")
    con.executemany("insert into cookies values (?,?,?,?)", rows)
    con.commit()
    con.close()


def names(path):
    con = sqlite3.connect(path)
    got = sorted(r[0] for r in con.execute("select name from cookies"))
    con.close()
    return got


def consent(geo):
    return "isGpcEnabled=0&datestamp=Sun+Nov+22+2026+18:09:20+GMT-0500&groups=C0001:1" + (f"&geolocation={geo}" if geo else "") + "&AwaitingReconsent=false"


def cache(folder, region_json, compress=True):
    """A block-file cache with one entry for the geolocation URL: header 8 KB, a 256-byte entry in data_1 whose stream 1 is a 256-byte block in data_1 too."""
    key = b"1/0/https://" + sc.GEO_KEY
    body = json.dumps(region_json).encode()
    body = gzip.compress(body) if compress else body
    d1 = bytearray(8192 + 256 * 4)
    entry = bytearray(256)
    struct.pack_into("<IIIIIIQII", entry, 0, 1, 0, 0, 1, 0, 0, 0, len(key), 0)
    struct.pack_into("<4i", entry, 40, 100, len(body), 0, 0)
    addr = 0x80000000 | (2 << 28) | (1 << 16) | 2   # block-file type 2 (256-byte blocks), file data_1, block 2
    struct.pack_into("<4I", entry, 56, 0, addr, 0, 0)
    entry[96:96 + len(key)] = key
    d1[8192 + 256:8192 + 512] = entry   # entry in block 1
    d1[8192 + 2 * 256:8192 + 2 * 256 + len(body)] = body   # body in block 2
    os.makedirs(folder)
    open(os.path.join(folder, "data_1"), "wb").write(bytes(d1))


with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    H = ".nexon.com"
    # a launcher jar (plain values)
    jar(p("launcher"), [(H, "OptanonConsent", consent("CA;SK"), b""), (H, "OptanonAlertBoxClosed", "2026-11-04T14:23:28.468Z", b""),
                        ("www.nexon.com", "session", "abc", b"")])
    got = sc.strip_jar(p("launcher"), "CA;ON", "America/Toronto")
    checks.append(("launcher jar: the cookie with another province is deleted, the others stay", (names(p("launcher")), [(n, w[:20]) for _, n, w in got]),
                   (["OptanonAlertBoxClosed", "session"], [("OptanonConsent", "geolocation=CA;SK (e")])))
    # the exit's own region stays
    jar(p("same"), [(H, "OptanonConsent", consent("CA;ON"), b"")])
    checks.append(("a cookie with the exit's region stays", (sc.strip_jar(p("same"), "CA;ON", "America/Toronto"), names(p("same"))), ([], ["OptanonConsent"])))
    # no geolocation parameter: nothing to remove
    jar(p("none"), [(H, "OptanonConsent", consent(None), b"")])
    checks.append(("a cookie without a geolocation parameter stays", (sc.strip_jar(p("none"), "CA;ON", "America/Toronto"), names(p("none"))), ([], ["OptanonConsent"])))
    # URL-encoded value (the launcher's jar writes CA%3BSK in some versions)
    jar(p("enc"), [(H, "OptanonConsent", consent("CA%3BSK"), b"")])
    checks.append(("an encoded semicolon is seen too", len(sc.jar_problems(p("enc"), "CA;ON", "America/Toronto")) , 1))
    # unknown exit region: any geolocation goes
    jar(p("unk"), [(H, "OptanonConsent", consent("CA;ON"), b"")])
    checks.append(("exit region unknown: even CA;ON is removed", len(sc.strip_jar(p("unk"), "", "America/Toronto")), 1))
    # another IANA zone in any cookie
    jar(p("zone"), [(H, "tz", "America/Regina", b""), (H, "tz2", "America/Toronto", b""), (H, "x", "Europe is nice", b"")])
    checks.append(("a cookie naming another zone goes, the sandbox's own stays", (sorted(n for _, n, _ in sc.strip_jar(p("zone"), "CA;ON", "America/Toronto")), names(p("zone"))), (["tz"], ["tz2", "x"])))

    # a Chrome jar (encrypted values)
    try:
        jar(p("chrome"), [(H, "OptanonConsent", "", chrome_value(H, consent("CA;SK"))), (H, "keep", "", chrome_value(H, "fine")),
                          (H, "OptanonConsentBad", "", b"v10garbage")])
        checks.append(("chrome jar: the encrypted cookie with another province is read and deleted", [n for _, n, _ in sc.strip_jar(p("chrome"), "CA;ON", "America/Toronto")], ["OptanonConsent"]))
        checks.append(("chrome jar: the others stay (an unreadable one that isn't OptanonConsent too)", names(p("chrome")), ["OptanonConsentBad", "keep"]))
        jar(p("chrome2"), [(H, "OptanonConsent", "", b"v10garbage")])
        checks.append(("chrome jar: an OptanonConsent that can't be read is deleted", len(sc.strip_jar(p("chrome2"), "CA;ON", "America/Toronto")), 1))
    except ImportError:
        checks.append(("chrome jar tests need the cryptography package", "missing", "present"))

    # the launcher's HTTP cache
    cache(p("c_sk"), {"country": "CA", "state": "SK", "stateName": "Saskatchewan"})
    cache(p("c_on"), {"country": "CA", "state": "ON", "stateName": "Ontario"})
    cache(p("c_plain"), {"country": "CA", "state": "SK"}, compress=False)
    os.makedirs(p("c_empty"))
    open(os.path.join(p("c_empty"), "data_1"), "wb").write(b"\0" * 9000)
    checks.append(("cache: the region of a stored answer is read (gzip or plain)", (sc.cache_region(p("c_sk")), sc.cache_region(p("c_on")), sc.cache_region(p("c_plain"))), ("CA;SK", "CA;ON", "CA;SK")))
    checks.append(("cache: no geolocation entry means nothing to do", (sc.cache_region(p("c_empty")), sc.cache_region(p("nowhere"))), (None, None)))
    checks.append(("cache: another region removes the whole folder", (sc.strip_cache(p("c_sk"), "CA;ON"), os.path.exists(p("c_sk"))), (True, False)))
    checks.append(("cache: the exit's region keeps it", (sc.strip_cache(p("c_on"), "CA;ON"), os.path.exists(p("c_on"))), (False, True)))

    # the command line: cleans, writes what the audit reads, refuses (status 1) on a jar it can't open
    jar(p("j1"), [(H, "OptanonConsent", consent("CA;SK"), b"")])
    cache(p("c1"), {"country": "CA", "state": "SK"})
    out = p("state.json")
    json.dump({"ip": "38.135.1.2", "country": "CA", "state": "ON", "region": "CA;ON", "zone": "America/Toronto"}, open(out, "w"))   # (what sandbox_exit.py recorded)
    rc = sc.main(["CA;ON", "America/Toronto", "--jar", p("j1"), "--jar", p("missing"), "--cache", p("c1"), "--state", out])
    st = json.load(open(out))
    checks.append(("main: cleans the jar and the cache, writes the state for the audit, keeps the exit IP sandbox_exit.py recorded",
                   (rc, names(p("j1")), os.path.exists(p("c1")), st["region"], st["zone"], st["jars"], st["ip"]), (0, [], False, "CA;ON", "America/Toronto", [p("j1")], "38.135.1.2")))
    jar(p("j2"), [(H, "OptanonConsent", consent("CA;ON"), b"")])
    sc.main(["CA;BC", "America/Los_Angeles", "--jar", p("j2")])
    checks.append(("main: the region it is given is the live exit's: an Ontario answer goes under a British Columbia exit", names(p("j2")), []))
    open(p("notadb"), "w").write("this is not a database")
    try:
        sc.main(["CA;ON", "America/Toronto", "--jar", p("notadb")])
        checks.append(("main: a jar that can't be read is an error (the start is refused)", "no error", "error"))
    except Exception:
        checks.append(("main: a jar that can't be read is an error (the start is refused)", "error", "error"))
    cd = p("chrome-folder")
    os.makedirs(os.path.join(cd, "Profile 2"))
    json.dump({"profile": {"info_cache": {"Default": {"user_name": "a@example.invalid"}, "Profile 2": {"user_name": "g@example.invalid"}},
                           "profiles_order": ["Default", "Profile 2"], "last_used": "Profile 2"}, "other": 1},
              open(os.path.join(cd, "Local State"), "w"))
    open(os.path.join(cd, ".com.google.Chrome.Local State.abc"), "w").write("a@example.invalid")
    sc.main(["CA;ON", "America/Toronto", "--chrome", cd])
    ls = json.load(open(os.path.join(cd, "Local State")))
    checks.append(("profiles: one listed with no folder goes; the one with a folder and the rest of the file stay; Chrome's leftover copy goes",
                   (list(ls["profile"]["info_cache"]), ls["profile"]["profiles_order"], ls["other"], sorted(os.listdir(cd))),
                   (["Profile 2"], ["Profile 2"], 1, ["Local State", "Profile 2"])))

    # until the account has signed in once: the whole cache and iovation's cookies go at every start (owner, 2026-12-05)
    def launcher_jar(name):
        jar(p(name), [(".iesnare.com", "__cf_bm", "x", b""), ("mpsnare.iesnare.com", "io_token_7c6a", "x", b""),
                      ("www.nexon.com", "fp_token_7c6a", "x", b""), (".nexon.com", "arenaSid", "x", b""),
                      (H, "OptanonConsent", consent("CA;BC"), b"")])
    signed = p("signed_in_exits.json")
    json.dump({"old@example.invalid": {"1.2.3.4": "2026-12-01"}, "empty@example.invalid": {}}, open(signed, "w"))
    checks.append(("signed in before: an account with a sign-in only; none, an empty entry, no file or no account: not",
                   (sc.signed_in_before(signed, "old@example.invalid"), sc.signed_in_before(signed, "new@example.invalid"),
                    sc.signed_in_before(signed, "empty@example.invalid"), sc.signed_in_before(p("nofile"), "old@example.invalid"),
                    sc.signed_in_before(signed, "")), (True, False, False, False, False)))
    for acct, name, cname, want_jar, want_cache in (
            ("new@example.invalid", "jn", "cn", ["OptanonConsent", "arenaSid"], False),
            ("old@example.invalid", "jo", "co", ["OptanonConsent", "__cf_bm", "arenaSid", "fp_token_7c6a", "io_token_7c6a"], True)):
        launcher_jar(name)
        cache(p(cname), {"country": "CA", "state": "BC"})   # (the exit's own region: kept by the region check alone)
        sc.main(["CA;BC", "America/Los_Angeles", "--jar", p(name), "--cache", p(cname), "--account", acct, "--signed", signed])
        checks.append((f"main, {acct.split('@')[0]} account: " + ("not signed in yet: cache and iovation's cookies removed, the rest kept"
                       if not want_cache else "signed in before: cache and cookies kept"),
                       (names(p(name)), os.path.exists(p(cname))), (want_jar, want_cache)))
    launcher_jar("jx")
    cache(p("cx"), {"country": "CA", "state": "BC"})
    sc.main(["CA;BC", "America/Los_Angeles", "--jar", p("jx"), "--cache", p("cx")])
    checks.append(("main without --signed: as before (nothing removed for the exit's own region)",
                   (len(names(p("jx"))), os.path.exists(p("cx"))), (5, True)))

    # --launcher: all its browser storage and caches go until the account has signed in; its settings and a game's download stay
    def launcher_dir(name):
        root = p(os.path.join(name, "drive_c", "users", "u", "AppData", "Roaming", "NexonLauncher"))
        for d in ("Cache/Cache_Data", "Code Cache", "GPUCache", "Local Storage/leveldb", "Session Storage", "Network", "sentry",
                  "WebStorage", "IndexedDB", "Dictionaries", "NexonLauncher/Downloads"):
            os.makedirs(os.path.join(root, d), exist_ok=True)
        for f in ("apps-settings.db", "installed-apps.db", "Preferences", "Local State", "window-state.json",
                  "Local Storage/leveldb/000003.log", "sentry/scope_v2.json"):
            open(os.path.join(root, f), "w").write("x")
        launcher_jar(os.path.join(root, "Network", "Cookies"))
        return root
    kept = ["Dictionaries", "Local State", "NexonLauncher", "Preferences", "apps-settings.db", "installed-apps.db", "window-state.json"]
    for acct, name, want in (("new@example.invalid", "pn", kept),
                             ("old@example.invalid", "po", sorted(kept + ["Cache", "Code Cache", "GPUCache", "IndexedDB",
                                                                         "Local Storage", "Network", "Session Storage",
                                                                         "WebStorage", "sentry"]))):
        root = launcher_dir(name)
        sc.main(["CA;BC", "America/Los_Angeles", "--jar", os.path.join(root, "Network", "Cookies"),
                 "--launcher", root, "--account", acct, "--signed", signed])
        checks.append((f"launcher, {acct.split('@')[0]} account: " + ("not signed in yet: storage and caches gone, settings and download kept"
                       if acct.startswith("new") else "signed in before: all kept"), sorted(os.listdir(root)), sorted(want)))
    root = launcher_dir("pr")
    saved_running = sc.launcher_running
    sc.launcher_running = lambda d: True
    try:
        checks.append(("launcher running: nothing of its storage touched", sc.wipe_launcher(root), None))
    finally:
        sc.launcher_running = saved_running
    checks.append(("launcher running: its folder as it was", "Network" in os.listdir(root), True))
    checks.append(("launcher_running: no process of a made-up prefix", sc.launcher_running(root), False))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  (got {got!r}, want {want!r})"))
print(f"FAILURES: {fails}" if fails else f"all {len(checks)} checks pass; FAILURES: 0")
sys.exit(1 if fails else 0)

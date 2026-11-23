"""Location a browser keeps from an earlier visit, taken out of the sandbox's cookie jars and launcher cache at every start
(owner, 2026-11-22: "fix the optanonconsent issue. make sure it doesnt happen again in the future").

The launcher's and Chrome's OneTrust cookie `OptanonConsent` carried `geolocation=CA;SK`, this PC's real province, under a VPN
exit that the sandbox says is in Ontario. OneTrust's script asks geolocation.onetrust.com (an IP-based answer
{"country","state","stateName"}), stores it in that cookie, and the browser caches the answer for days: the launcher's cache held
the one from 2026-11-04 (this PC's own address) and the 17:02 start used it without asking again. Nothing of this comes from the browser itself.

    python3 sandbox_cookies.py REGION ZONE [--jar PATH]... [--cache DIR] [--state FILE] [--chrome DIR]

Before the browsers start (linux/sandbox.sh, after the VPN check and linux/sandbox_exit.py): REGION is the LIVE VPN exit's `CC;STATE`
(OneTrust's own form: CA;ON), ZONE the sandbox's time zone. In each jar every cookie whose value names another region (`geolocation=...` not the exit's) or another IANA
zone is deleted, and so is any OptanonConsent whose value can't be read; a launcher cache that holds a geolocation answer for another
region is removed whole. A jar or cache that can't be cleaned ends the run with exit status 1 (the start is refused). FILE gets
what the audit (linux/sandbox_audit.py `cookies`) needs, added to what sandbox_exit.py recorded there. Empty REGION: any geolocation is wrong.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import struct
import sys
import urllib.parse

ZONE_RE = re.compile(r"\b(?:America|Europe|Asia|Africa|Australia|Pacific|Atlantic|Indian)/[A-Za-z_]+")
GEO_KEY = b"geolocation.onetrust.com/cookieconsentpub/v1/geo/location"


def decrypt(host, enc):
    """A Chrome 'v10' cookie value (Linux, basic password store: the key from 'peanuts'); None when it isn't one or doesn't decrypt."""
    if enc[:3] != b"v10":
        return None
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        d = Cipher(algorithms.AES(hashlib.pbkdf2_hmac("sha1", b"peanuts", b"saltysalt", 1, 16)), modes.CBC(b" " * 16)).decryptor()
        p = d.update(enc[3:]) + d.finalize()
        p = p[:-p[-1]]
        if p[:32] == hashlib.sha256(host.encode()).digest():   # (Chrome 130 and later put a hash of the host in front)
            p = p[32:]
        return p.decode("utf-8", "replace")
    except Exception:
        return None


def problem(name, value, region, zone):
    """Why this cookie names a location other than the exit's, or ''. value None: it couldn't be read."""
    if value is None:
        return "unreadable OptanonConsent" if name == "OptanonConsent" else ""
    v = urllib.parse.unquote(value)
    m = re.search(r"(?:^|&)geolocation=([^&]*)", v)
    if m and m.group(1) != region:
        return f"geolocation={m.group(1)} (exit {region or 'unknown'})"
    z = ZONE_RE.search(v)
    if z and z.group() != zone:
        return f"zone {z.group()} (sandbox {zone})"
    return ""


def jar_problems(path, region, zone):
    """[(rowid, host, name, why)] of a Chrome or launcher cookie jar."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        out = []
        for rowid, host, name, val, enc in con.execute("select rowid, host_key, name, value, encrypted_value from cookies"):
            why = problem(name, val or (decrypt(host, enc) if enc else ""), region, zone)
            if why:
                out.append((rowid, host, name, why))
        return out
    finally:
        con.close()


def strip_jar(path, region, zone):
    bad = jar_problems(path, region, zone)
    if bad:
        con = sqlite3.connect(path)
        with con:
            con.executemany("delete from cookies where rowid = ?", [(b[0],) for b in bad])
        con.close()
    return [(h, n, why) for _, h, n, why in bad]


def cache_region(cache_dir):
    """The region of the geolocation answer in a Chromium block-file cache (data_1 entries, data_N bodies): 'CC;STATE', None if there is
    none, '?' if there is one that can't be read."""
    try:
        d1 = open(os.path.join(cache_dir, "data_1"), "rb").read()
    except OSError:
        return None
    i = d1.find(GEO_KEY)
    if i < 0:
        return None
    try:
        e = 8192 + (i - 8192) // 256 * 256   # (an entry is one 256-byte block after the 8 KB header; its key starts at +96)
        addr = struct.unpack_from("<4I", d1, e + 56)[1]
        size = struct.unpack_from("<4i", d1, e + 40)[1]
        kind, number, block = (addr >> 28) & 7, (addr >> 16) & 0xFF, addr & 0xFFFF
        body = open(os.path.join(cache_dir, f"data_{number}"), "rb").read()[8192 + block * {2: 256, 3: 1024, 4: 4096}[kind]:][:size]
        j = json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
        return f"{j['country']};{j['state']}"
    except Exception:
        return "?"


def strip_cache(cache_dir, region):
    """True when the cache (the whole folder) was removed because it held a geolocation answer for another region."""
    got = cache_region(cache_dir)
    if got is None or got == region:
        return False
    shutil.rmtree(cache_dir)
    return True


def strip_profiles(chrome_dir):
    """The profiles Chrome's `Local State` lists that have no folder here, taken off its list: their names. :5's folder
    began as a copy of the desktop's Chrome and still listed two of the owner's own Google accounts, e-mail and name,
    readable inside (code review, 2026-11-22). Chrome's leftover copies of the file (.com.google.Chrome.*) go too. Only
    with no Chrome of this folder running (linux/sandbox.sh passes --chrome then)."""
    path = os.path.join(chrome_dir, "Local State")
    if not os.path.exists(path):
        return []
    for f in os.listdir(chrome_dir):
        if f.startswith(".com.google.Chrome.") and os.path.isfile(os.path.join(chrome_dir, f)):
            os.remove(os.path.join(chrome_dir, f))
    with open(path) as f:
        state = json.load(f)
    prof = state.get("profile", {})
    gone = [k for k in prof.get("info_cache", {}) if not os.path.isdir(os.path.join(chrome_dir, k))]
    if gone:
        for k in gone:
            del prof["info_cache"][k]
        for name in ("profiles_order", "last_active_profiles"):
            if isinstance(prof.get(name), list):
                prof[name] = [k for k in prof[name] if k not in gone]
        with open(path + ".mm", "w") as f:
            json.dump(state, f)
        os.chmod(path + ".mm", os.stat(path).st_mode & 0o777)
        os.replace(path + ".mm", path)
    return gone


def main(argv):
    region, zone, *rest = argv
    jars = [rest[i + 1] for i in range(len(rest)) if rest[i] == "--jar"]
    cache = next((rest[i + 1] for i in range(len(rest)) if rest[i] == "--cache"), None)
    state = next((rest[i + 1] for i in range(len(rest)) if rest[i] == "--state"), None)
    chrome = next((rest[i + 1] for i in range(len(rest)) if rest[i] == "--chrome"), None)
    if chrome and os.path.isdir(chrome):
        for name in strip_profiles(chrome):
            print(f"took profile {name!r} off the list of {chrome}: it has no folder here (another account's)")
    for jar in jars:
        if os.path.exists(jar):
            for host, name, why in strip_jar(jar, region, zone):
                print(f"removed cookie {name} of {host} from {jar}: {why}")
    if cache and os.path.isdir(cache) and strip_cache(cache, region):
        print(f"removed the cache {cache}: a geolocation answer for another region")
    if state:
        try:
            old = json.load(open(state))   # (sandbox_exit.py's exit IP and region stay)
        except (OSError, ValueError):
            old = {}
        with open(state, "w") as f:
            json.dump({**old, "region": region, "zone": zone, "jars": [j for j in jars if os.path.exists(j)], "cache": cache}, f)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:   # a jar or cache that can't be cleaned: the sandbox doesn't start
        print(f"sandbox_cookies.py: {e}", file=sys.stderr)
        sys.exit(1)

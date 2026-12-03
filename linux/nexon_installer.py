#!/usr/bin/env python3
"""Nexon's launcher installer as each display downloads it for itself (linux/new_display.sh, through the display's own VPN:
linux/vpn_netns.sh fetch), and whether a file is it. One copy kept for every display is gone (owner, 2026-12-03: "a full wall
between the two that nothing is sharing any folders or data or access"): two downloads that morning were the same size,
7,880,968 bytes, and differed in their bytes, so one display's copy may hold something of its own download.

A file is taken for it when it is a Windows program (MZ, PE) that is an NSIS installer (the "Nullsoft" self-extractor) and
carries an Authenticode certificate issued to NEXON Korea Corporation (read with openssl). A sanity check of what came from
Nexon's own server over HTTPS, not a full signature verification.

    python3 linux/nexon_installer.py url            the download address
    python3 linux/nexon_installer.py check FILE     exit 0: it is (one line: size, sha256, signer); 1: it isn't (why)
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

URL = "https://download.nxfs.nexon.com/download-launcher?file=NexonLauncherSetup.exe"
SIGNER = "NEXON Korea Corporation"
MIN_BYTES = 1_000_000


def check(path):
    """(ok, one line) for the file at path."""
    try:
        b = open(path, "rb").read()
    except OSError as e:
        return False, f"can't read {path}: {e}"
    if len(b) < MIN_BYTES:
        return False, f"{len(b)} bytes: too small for the installer (an error page?)"
    if b[:2] != b"MZ":
        return False, "not a Windows program (no MZ)"
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        return False, "not a Windows program (no PE header)"
    if b"Nullsoft" not in b:
        return False, "not an NSIS installer"
    opt = pe + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    dirs = opt + (96 if magic == 0x10B else 112)
    off, size = struct.unpack_from("<II", b, dirs + 4 * 8)   # (data directory 4: the certificate table)
    if not size or off + size > len(b):
        return False, "not signed (no certificate table)"
    with tempfile.NamedTemporaryFile(suffix=".p7") as f:
        f.write(b[off + 8:off + size])   # (the WIN_CERTIFICATE header, 8 bytes, then the PKCS#7 signature)
        f.flush()
        try:
            out = subprocess.run(["openssl", "pkcs7", "-inform", "DER", "-in", f.name, "-print_certs", "-noout"],
                                 capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.SubprocessError) as e:
            return False, f"its certificate can't be read (openssl: {e})"
    subjects = [line for line in out.splitlines() if line.startswith("subject")]
    if not any(f"O = {SIGNER}" in s or f"O = \"{SIGNER}\"" in s for s in subjects):
        return False, f"not signed by {SIGNER} (certificates: {'; '.join(s[8:80] for s in subjects) or 'none'})"
    return True, f"{len(b)} bytes, sha256 {hashlib.sha256(b).hexdigest()[:16]}, signed by {SIGNER}"


def main(argv):
    if argv[1:] == ["url"]:
        print(URL)
        return 0
    if len(argv) == 3 and argv[1] == "check":
        ok, line = check(argv[2])
        print(line if ok else f"NOT Nexon's installer: {line}")
        return 0 if ok else 1
    print(__doc__.rsplit("\n\n", 1)[-1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

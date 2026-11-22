"""The account's own copy of Wine's wbemprox.dll (Windows' WMI), without the names that say Wine.

usage: sandbox_wbemprox.py <wine's wbemprox.dll> <output dll> <the account's machine-id>

Wine's WMI answers with fixed strings: sound "Wine Audio Device", disk "Wine Disk Drive" serial "WINEHDISK", BIOS version
"WINE   - 1", manufacturer "The Wine Project", a "Wine CD_ROM" drive. The analytics SDK sends the sound name in plain text and
hashes the disk model into `mid2` (client-server docs/reference/fields/tls12.md, section 10; owner, 2026-11-22: "Yes, do it").
Each is replaced in place by a same-length or shorter UTF-16 string (NUL-padded), so the DLL's code and layout stay as they
are. The disk model and serial are the account's own (chosen from its machine-id), like its made-up board.
linux/sandbox.sh binds the result over Wine's copy inside the sandbox only.
"""
import hashlib
import os
import sys

DISKS = ["WDC WDS500G2B0A", "CT500MX500SSD1"]   # real retail SATA SSD model strings, at most 15 characters


def replacements(machine_id):
    h = hashlib.sha256(("wbemprox:" + machine_id).encode()).digest()
    serial = "".join("0123456789ABCDEFGHJKLMNPRSTUVWXYZ"[b % 33] for b in h[1:10])
    return [
        ("Wine Audio Device", "Realtek(R) Audio"),
        ("Wine Disk Drive", DISKS[h[0] % len(DISKS)]),
        ("WINEHDISK", serial),
        ("Wine disk", "Windows"),
        ("IDE\\Disk\\VEN_WINE", "SCSI\\Disk&Ven_ATA"),
        ("Wine CD_ROM ATA Device", "HL-DT-ST DVD+-RW GHB0N"),
        ("CDROMWINE_CD-ROM_____", "CDROMHL-DT-ST_DVD+-RW", False),   # (inside the drive's PNP id)
        ("The Wine Project", "Microsoft"),
        ("WINE   - 1", "ALASKA - 1"),
    ]


def patch(data, machine_id):
    """(patched bytes, [old strings not found])"""
    missing = []
    for old, new, *whole in replacements(machine_id):
        assert len(new) <= len(old), (old, new)
        o = old.encode("utf-16-le") + (b"\0\0" if whole != [False] else b"")
        n = new.encode("utf-16-le").ljust(len(o), b"\0")
        if o not in data:
            missing.append(old)
        data = data.replace(o, n)
    return data, missing


def main():
    src, out, machine_id = sys.argv[1:4]
    data, missing = patch(open(src, "rb").read(), machine_id)
    if missing:   # (a newer Wine may word them differently: patch what is there, say what isn't)
        print(f"sandbox_wbemprox.py: not in {src}: {', '.join(missing)}", file=sys.stderr)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, out)


if __name__ == "__main__":
    main()

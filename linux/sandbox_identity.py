"""The game sandbox's identity for the account that signs in (linux/sandbox.sh; the identity protocol in
linux/RUN_ON_OWN_DISPLAY.md, owner, 2026-11-16: "one identity per account"): each account its own made-up machine-id,
MAC, host name (Windows' ComputerName with it) and Windows MachineGuid, made once and kept in
STATE/id/<account>/; never shared between accounts, never new per login.

    python3 linux/sandbox_identity.py STATE_DIR ACCOUNT PREFIX     prints the account's identity folder

Before Wine starts (no wineserver of the prefix running), the account's MachineGuid and ComputerName are written into
the prefix's system.reg. ProductId, DigitalProductId and InstallDate stay as they are: Wine's defaults, the same on
every Wine install (wine.inf: InstallDate 1273299354, 2010-05-08), so not identifying; a random one would stand out.
The user name isn't part of it yet (the protocol's status).

Migration: the identity in use before this protocol (STATE/machine-id and STATE/mac, host name "maple", the prefix's
own MachineGuid) only ever went with one account in the sandbox; it becomes the identity of the account given the
first time this runs, so that account doesn't look like a new device.
"""
import json
import os
import re
import secrets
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


def new_identity():
    alnum = string.ascii_lowercase + string.digits
    return {
        "machine_id": secrets.token_hex(16),
        "mac": "02:" + ":".join(f"{b:02x}" for b in secrets.token_bytes(5)),   # (locally administered, unicast)
        "hostname": "desktop-" + "".join(secrets.choice(alnum) for _ in range(7)),
        "machine_guid": str(uuid.uuid4()),
    }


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


def ensure(state, account, prefix):
    """The account's identity folder (made, or taken over from the identity in use before, the first time), its values
    written into the prefix's registry."""
    ids = os.path.join(state, "id")
    d = os.path.join(ids, slug(account))
    reg = os.path.join(prefix, "system.reg")
    f = os.path.join(d, "identity.json")
    if os.path.exists(f):
        ident = json.load(open(f))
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
                "migrated": "the identity in use before the protocol (2026-11-16)",
            }
        else:
            ident = new_identity()
        ident["account"] = account
        os.makedirs(d, mode=0o700, exist_ok=True)
        with open(f + ".tmp", "w") as out:
            json.dump(ident, out, indent=1)
        os.replace(f + ".tmp", f)
        for legacy_file in ("machine-id", "mac"):   # (now the account's; not left to look like a shared one)
            p = os.path.join(state, legacy_file)
            if os.path.exists(p) and ident.get("migrated"):
                os.remove(p)
    for name, key in (("machine-id", "machine_id"), ("mac", "mac"), ("hostname", "hostname")):
        with open(os.path.join(d, name), "w") as out:
            out.write(ident[key] + ("\n" if name != "mac" else ""))
    if os.path.exists(reg):
        write_reg(reg, ident)
    return d


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: sandbox_identity.py STATE_DIR ACCOUNT PREFIX")
    print(ensure(*sys.argv[1:]))

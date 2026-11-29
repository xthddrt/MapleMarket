"""Every game display's account, role, VPN exit and sandbox identity on this PC, as one JSON document, for comparing all
PCs (owner, 2026-11-28: "get all their vpn and sandbox stats per account. i want to make sure there is no overlaps.
overlaps in ip is ok if its not between buyer/seller acc and the scrapers"). Read-only: the sandboxes' state folders
(~/.config/maple-sandbox-<N>: linux/sandbox.sh, linux/sandbox_identity.py) and the checkouts' config.local.json.
Identity values are given as short hashes (the same value on two PCs gives the same hash); the exit IP and the account
as they are.

    python3 tools/sandbox_report.py        (from anywhere; no checkout change needed:
                                            git show origin/main:tools/sandbox_report.py > /tmp/sr.py && python3 /tmp/sr.py)
"""
import glob
import hashlib
import json
import os
import socket

HOME = os.path.expanduser("~")
H = lambda v: None if v in (None, "", {}) else hashlib.sha1(json.dumps(v, sort_keys=True).encode()).hexdigest()[:10]   # noqa: E731


def read(path, as_json=False):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f) if as_json else f.read().strip()
    except (OSError, ValueError):
        return None


def roles():
    """{account: {checkout, machine, roles}} from every checkout's config.local.json."""
    out = {}
    for cfg in sorted(glob.glob(os.path.join(HOME, "*", "config.local.json"))):
        c = read(cfg, True) or {}
        acct = (c.get("google_account") or "").lower()
        role = [k for k in ("money_account", "scrape_only", "buy_live", "send_buy_orders") if c.get(k)]
        out.setdefault(acct, []).append({"checkout": os.path.dirname(cfg), "machine": c.get("machine"), "roles": role,
                                         "vpn_netns": c.get("vpn_netns")})
    return out


def identity(state, acct):
    """The account's identity folder in this display's state (sandbox_identity.slug), hashed field by field."""
    folder = os.path.join(state, "id", acct)
    d = read(os.path.join(folder, "identity.json"), True) or {}
    marks = read(os.path.join(folder, "markers.json"), True) or {}
    hw = d.get("hw") or {}
    return {"machine_id": H(d.get("machine_id")), "mac": H(d.get("mac")), "hostname": H(d.get("hostname")),
            "machine_guid": H(d.get("machine_guid")), "gateway_mac": H(d.get("gateway_mac")), "dmi": H(d.get("dmi")),
            "board_serial": H((d.get("dmi") or {}).get("board_serial")), "product_uuid": H((d.get("dmi") or {}).get("product_uuid")),
            "install_date": H(d.get("install_date")), "gpu": hw.get("gpu"), "ram_kb": hw.get("ram_kb"),
            "device_stamp": H(marks.get("maple_hf2")), "game_marks": H(marks)} if d else None


def main():
    who = roles()
    displays = []
    for state in sorted(glob.glob(os.path.join(HOME, ".config", "maple-sandbox-*"))):
        n = state.rsplit("-", 1)[-1]
        acct = (read(os.path.join(state, "google_account")) or "").lower()
        ex = read(os.path.join(state, "exit-region.json"), True) or {}
        ids = sorted(os.path.basename(p) for p in glob.glob(os.path.join(state, "id", "*")))
        displays.append({"display": f":{n}", "account": acct, "config": who.get(acct),
                         "exit_ip": ex.get("ip"), "exit_region": ex.get("region"), "no_vpn": ex.get("no_vpn"),
                         "exit_read_at": ex.get("at"), "identity": identity(state, acct) if acct else None,
                         "other_accounts_ever_here": [a for a in ids if a != acct]})
    print(json.dumps({"pc": socket.gethostname(), "displays": displays,
                      "accounts_without_a_sandbox": sorted(a for a in who if a and a not in {d["account"] for d in displays})}, indent=1))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Every game display's sandbox identity on every PC, checked for repeats across PCs (owner, 2026-12-20: "I want to double
check that all Wayland's sandbox is unique and not repeated for all mini pc, work pc and home pc for all's scrapers. check
that"). linux/display_walls.py checks one PC's displays against each other; this compares them across PCs.

Read only. Each PC prints its digest: per display, the values that must be its own, as short hashes (sha1, 10 hex), so no
machine-id, MAC, serial or account travels, only whether two are equal:
  identity   machine_id, mac, hostname, machine_guid, gateway_mac, install_date, win_user, lan address, and the made-up
             serials (product_serial, board_serial, chassis_serial, chassis_asset_tag, board_asset_tag)
  install    the Wine prefix's values made once at its first start (display_walls.TOKENS: mntemp, launcher_key, video_id,
             audio_id) and the Chrome folder's install key (chrome_key)
  marks      the game's own marks in user.reg (display_walls.MARKS)
  account    the Google account (hashed): one account on two displays is a repeat too
Models (board name, BIOS, CPU, graphics) are left out: two PCs of one make share them honestly.

    python3 tools/identity_digest.py                       this PC's digest, one JSON line (send it to the comparing session)
    python3 tools/identity_digest.py compare FILE [...]    every digest (one JSON line each, any number per file): each value
                                                           seen on two displays, with where; exit 1 if any
"""
import json
import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux"))
import display_walls as dw  # noqa: E402

SERIALS = ("product_serial", "board_serial", "chassis_serial", "chassis_asset_tag", "board_asset_tag")
BLANK = {"", "none", "default string", "to be filled by o.e.m.", "not specified", "0", "system serial number"}


def _h(v):
    return dw.short(v if isinstance(v, (bytes, str)) else json.dumps(v, sort_keys=True))


def digest():
    pc = socket.gethostname()
    shown = []
    accts = dw.accounts()
    for n, d in sorted(dw.displays().items(), key=lambda x: int(x[0])):
        vals = {}
        if d["account"]:
            vals["account"] = [_h(d["account"].lower())]
        if d["prefix"] and os.path.isdir(d["prefix"]):
            for t, hs in dw.install_tokens(d["prefix"]).items():
                if hs:
                    vals[t] = sorted(hs)
        k = dw.chrome_key(d["chrome"]) if os.path.isdir(d["chrome"]) else None
        if k:
            vals["chrome_key"] = [k]
        for a in (a for a in accts if a["display"] == n):
            ident = a["identity"]
            for f in dw.IDENTITY + ("win_user",):
                if ident.get(f) not in (None, ""):
                    vals.setdefault(f, []).append(_h(str(ident[f]).lower()))
            if (ident.get("lan") or {}).get("addr"):
                vals.setdefault("lan_addr", []).append(_h(ident["lan"]["addr"]))
            for f in SERIALS:
                v = str((ident.get("dmi") or {}).get(f) or "").strip()
                if v.lower() not in BLANK:
                    vals.setdefault(f, []).append(_h(v.lower()))
            for m, v in a["marks"].items():
                if m in dw.MARKS and len(v) >= 4:
                    vals.setdefault(m, []).append(_h(v))
        shown.append({"display": n, "machine": d["machine"], "values": {f: sorted(set(v)) for f, v in vals.items()}})
    return {"pc": pc, "displays": shown}


def compare(paths):
    seen = {}   # (field, hash) -> [where]
    pcs = []
    for p in paths:
        for line in open(p, errors="replace"):
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            pcs.append(d["pc"])
            for disp in d["displays"]:
                where = f"{d['pc']}:{disp['display']} ({disp['machine'] or '?'})"
                for f, hs in disp["values"].items():
                    for h in hs:
                        seen.setdefault((f, h), []).append(where)
    rep = {k: w for k, w in seen.items() if len(set(w)) > 1}
    n_disp = len({w for ws in seen.values() for w in ws})
    lines = [f"{len(pcs)} PCs ({', '.join(sorted(pcs))}), {n_disp} displays, {len(seen)} values compared"]
    for (f, h), w in sorted(rep.items()):
        lines.append(f"REPEAT {f} {h}: {', '.join(sorted(set(w)))}")
    lines.append("every value is one display's own" if not rep else f"{len(rep)} values repeated")
    return (1 if rep else 0), lines


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "compare":
        code, out = compare(sys.argv[2:])
        print("\n".join(out))
        sys.exit(code)
    print(json.dumps(digest(), sort_keys=True))

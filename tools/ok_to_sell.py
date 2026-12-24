"""The owner's OK to sell something got at a fair of 5,000,000 or more each (sell_ok.py; OWNER_DECISIONS 324). ONLY ON THE OWNER'S WORD
for that very thing (owner, 2026-12-24: "all items that are 5mil fair or higher require my explicit approval to sell").

    .venv/bin/python tools/ok_to_sell.py 11                          what display 11's account holds that waits for an OK
    .venv/bin/python tools/ok_to_sell.py 11 --ok d57a01000c --why "the owner's words"      that equipment copy (its serial)
    .venv/bin/python tools/ok_to_sell.py 8 --ok 1702326 --why "..."                        that item, the units held now
    .venv/bin/python tools/ok_to_sell.py 11 --undo d57a01000c        held again

The list is the server's Buyers tab (Held, Others), serials from the account's own buys. An OK is taken at the store's next
set-up: out of storage and listed as anything else, by the usual price; no relist is asked for (tools/relist.py does). The
account's report is sent at once, so the Buyers tab has it in Stock (or under Others again, --undo) within seconds."""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import relist  # noqa: E402
import sell_ok  # noqa: E402


def bought(co, item_id=None):
    """The checkout's own buys (of an item), oldest first."""
    out = []
    try:
        with open(os.path.join(co, "logs", "buys.jsonl"), encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r.get("outcome") == "bought" and r.get("item_id") in ((item_id,) if item_id else (r.get("item_id"),)):
                    out.append(r)
    except (OSError, ValueError):
        pass
    return out


def show(co):
    """What the account holds under Held, Others, by the server's page: a line each."""
    import equip_feed
    import sync_client
    cfg = json.load(open(os.path.join(co, "config.local.json"), encoding="utf-8"))
    d = sync_client.get(cfg, "/api/buyers?hours=1", timeout=60)
    n = 0
    for a in d["accounts"]:
        if a.get("machine") != cfg.get("machine"):
            continue
        for r in (a.get("holdings") or {}).get("items") or []:
            if not r.get("others"):
                continue
            n += 1
            paid = {(b["at"][:16], round(b["cost"] / b["units"])): equip_feed.serial_key(b.get("serial")) for b in bought(co, r["item_id"])}
            ids = [paid[k] for lot in r["lots"] for k in paid
                   if k[1] == round(lot[1]) and abs(time.mktime(time.strptime(k[0], "%Y-%m-%dT%H:%M")) - _utc(lot[2])) < 120]
            print(f"  {r['name']}  {r.get('variant') or ''}  fair {r['fair']:,.0f}  units {r['units']}  "
                  + (f"serial {', '.join(x for x in ids if x) or 'not known'}" if r["item_id"] // 1_000_000 == 1 and r.get("variant")
                     is not None else f"item {r['item_id']}"))
    if not n:
        print("  nothing waits for an OK")


def _utc(t):
    from datetime import datetime
    return datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()


def tell(co):
    """The checkout's report to the server started now (its 2-minute timer sends it anyway)."""
    import subprocess
    import buyer_report
    try:
        unit = buyer_report.report_unit(co)
        done = unit and subprocess.run(["systemctl", "--user", "start", unit], capture_output=True, timeout=90).returncode == 0
    except (OSError, subprocess.SubprocessError):
        done = False
    print("the Buyers tab told" if done else "the Buyers tab has it with the account's next report (2 minutes)")


def main(argv):
    ap = argparse.ArgumentParser(description="the owner's OK to sell something got at 5M or more")
    ap.add_argument("display")
    ap.add_argument("--ok", help="a copy's serial (10 digits or whole) or an item id")
    ap.add_argument("--undo", help="the same, held again")
    ap.add_argument("--why", help="the owner's words")
    a = ap.parse_args(argv)
    co = relist.checkout(a.display)
    if co is None:
        print(f"{a.display}: no checkout found")
        return 1
    path = os.path.join(co, os.path.basename(sell_ok.PATH))
    rows = sell_ok.read(path)
    if a.undo:
        import equip_feed
        keep = [r for r in rows if a.undo not in (r.get("serial"), str(r["item_id"])) and equip_feed.serial_key(a.undo) != r.get("serial")]
        sell_ok.write(keep, path)
        print(f"{a.display}: {len(rows) - len(keep)} OK(s) taken back")
        tell(co)
    elif a.ok:
        import equip_feed
        if not a.why:
            print("give the owner's words: --why")
            return 1
        mine = [r for r in bought(co) if r.get("serial") and equip_feed.serial_key(r["serial"]) == equip_feed.serial_key(a.ok)]
        if not mine and not (a.ok.isdigit() and len(a.ok) == 7 and bought(co, int(a.ok))):
            print(f"{a.display}: no buy of {a.ok} there: nothing written")
            return 1
        r = mine[-1] if mine else bought(co, int(a.ok))[-1]
        row = {"item_id": r["item_id"], "serial": equip_feed.serial_key(r["serial"]) if mine else None, "name": r.get("name"),
               "at": time.time(), "why": a.why}
        sell_ok.write([x for x in rows if (x["item_id"], x.get("serial")) != (row["item_id"], row["serial"])] + [row], path)
        print(f"{a.display}: OK to sell {row['name']} ({row['serial'] or 'the units held now'}), from its next store set-up on")
        tell(co)
    else:
        for r in rows:
            print(f"  OK'd {time.strftime('%m-%d %H:%M', time.localtime(r['at']))}: {r['name']} {r.get('serial') or ''} ({r.get('why')})")
        show(co)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

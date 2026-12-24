"""What we got at a fair of trade_items.SELL_OK_FAIR (5,000,000) or more each is sold only with the owner's OK (owner,
2026-12-24: "all items that are 5mil fair or higher require my explicit approval to sell. So just group them in held list and
under others"; "once they enter others they stay there. The only check is if at time of got item it was 5m+";
OWNER_DECISIONS 324). waits(): never listed, stored and never taken out (store.on_hold), under Others in the Buyers tab's Held.

The check is on the buy's own record alone (logs/buys.jsonl): the fair of then, the higher of the page's ("blend", the
smoothed fair, from the server's word on the order since that day) and the careful one the buy was judged on ("fair"). What it's worth
later changes nothing, either way. Equipment by the copy (its serial); anything else by the item, its units can't be told
apart: one got at 5M or more since SELL_OK_FROM and all the item's units wait. No buy on record: no wait.

A runner checkout's sell_ok.json (written by tools/ok_to_sell.py, ONLY ON THE OWNER'S WORD, never by hand) holds the OKs:
    {"item_id": 1102008, "serial": "d57a01000c" or None, "name": ..., "at": epoch s, "why": "the owner's words"}
An item's OK is for the units held then: one got at 5M or more after it waits again. A file that can't be read is no OK."""
import json
import os
from datetime import datetime

import trade_items

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "sell_ok.json")
_BIG = {"mtime": None, "copies": set(), "items": {}}


def read(path=None):
    """The OKs on file ([] with no file or one that can't be read)."""
    try:
        with open(path or PATH, encoding="utf-8") as f:
            return [r for r in json.load(f).get("ok") or [] if isinstance(r, dict)]
    except (OSError, ValueError, AttributeError):
        return []


def write(rows, path=None):
    path = path or PATH
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"ok": rows}, f, indent=1)
    os.replace(path + ".tmp", path)


def got_big(buy):
    """True for a buy of a fair of SELL_OK_FAIR or more a unit then."""
    return max(buy.get("blend") or 0, buy.get("fair") or 0) >= trade_items.SELL_OK_FAIR


def _big():
    """The buys of got_big, read again when the log changes: {"copies": {(item id, serial key)}, "items": {item id: when last}}."""
    import equip_feed
    import store_policy
    try:
        mtime = os.path.getmtime(store_policy.BUY_LOG)
    except OSError:
        mtime = None
    if mtime != _BIG["mtime"]:
        copies, items = set(), {}
        for r in store_policy._buys() if mtime else ():
            if r.get("outcome") == "bought" and r.get("item_id") is not None and got_big(r):
                if r.get("serial"):
                    copies.add((r["item_id"], equip_feed.serial_key(r["serial"])))
                at = datetime.fromisoformat(r["at"]).timestamp() if r.get("at") else 0
                if at >= trade_items.SELL_OK_FROM:
                    items[r["item_id"]] = max(items.get(r["item_id"], 0), at)
        _BIG.update(mtime=mtime, copies=copies, items=items)
    return _BIG


def waits(item_id, serial=None):
    """True for what waits for the owner's OK to be sold: the copy of this serial, or (no serial: not an Equip tab's) the item."""
    import equip_feed
    iid, big = int(item_id), _big()
    if serial:
        key = equip_feed.serial_key(serial)
        return (iid, key) in big["copies"] and not any(r.get("item_id") == iid and r.get("serial") == key for r in read())
    at = big["items"].get(iid)
    return at is not None and not any(r.get("item_id") == iid and not r.get("serial") and (r.get("at") or 0) >= at for r in read())


def okd(item_id, serial=None):
    """True when there is an OK for it and it doesn't wait: the stock record's "ok" (the Buyers tab: in Stock, not Others)."""
    return any(r.get("item_id") == int(item_id) for r in read()) and not waits(item_id, serial)

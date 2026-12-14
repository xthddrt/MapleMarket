"""NX items that become untradable once bought (owner, 2026-10-13: "it just tried to buy safety charm ... that nx item is
untradable after transaction. so we can't actually buy any items that is like that or we won't be able to sell it ...
make sure we have a very accurate way of figuring out what is that. not guess work"; "if you hover the tool tip over that
nx item it will say that it is untradable after transaction ... hover atleast once to get the data then we don't have to
hover anymore in the future").

The game's item data doesn't say it (only 4 of its 4,958 cash items carry tradeBlock; the Safety Charm isn't one): the
game shows it in the item's tooltip, an orange line centred just under the name, "Untradable after transaction" (seen
live 2026-10-13 on Safety Charm and Founder's Mystery Fashion Crate; NX items that stay tradable, e.g. Hearts Tights,
have no such line: the icon comes straight after the name). So each NX item's tooltip is read once
(shop_reader hovers an NX item whose status isn't known yet), the answer kept per item id in logs/nx_trade.json, and
buyer.py never buys an NX item marked untradable (and reads one not read yet at the deal). The labels are shared
between the PCs through the server (below).
"""
import json
import os
import re
import threading
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(ROOT, "logs", "nx_trade.json")
TAG_ROWS = (12, 60)    # the tooltip's rows where the tag line under the name sits (box px from its top)
_data = {}
_lock = threading.Lock()   # (the labels dict: changed and saved by the main thread and the sender thread)


def _load():
    if "d" not in _data:
        try:
            _data["d"] = json.load(open(FILE, encoding="utf-8"))
        except (OSError, ValueError):
            _data["d"] = {}
    return _data["d"]


# Shared between the PCs through the server (owner, 2026-10-13: "share the nx tradable labels between all pcs through
# the server"): every label learned here is sent (POST /api/nx_trade, in the background; one not sent yet is tried again
# with the next), and the server's labels (GET /api/nx_trade: untradable if any PC's reading said so) are used for an
# item this PC hasn't read itself, refreshed every SERVER_EVERY_S.
SERVER_EVERY_S = 120
SHARE = True          # (tests turn it off: nothing sent to or read from the server)
_server = {"labels": None, "at": 0.0, "busy": False}


def _cfg():
    import sync_client
    return sync_client, sync_client.load_config()


def _fetch():
    try:
        sc, cfg = _cfg()
        _server["labels"] = sc.get(cfg, "/api/nx_trade", timeout=10).get("labels") or {}
    except Exception:   # noqa: BLE001  (the server out of reach: the labels as last fetched)
        pass
    _server["at"], _server["busy"] = time.time(), False


def _server_labels():
    """The server's labels: fetched now the first time (so a fresh start doesn't hover what other PCs read), then
    refreshed in the background every SERVER_EVERY_S."""
    if not SHARE:
        return {}
    if _server["labels"] is None and not _server["busy"]:
        _server["busy"] = True
        _fetch()
        _send_unsent()
    elif time.time() - _server["at"] > SERVER_EVERY_S and not _server["busy"]:
        _server["busy"] = True
        import threading
        threading.Thread(target=_fetch, daemon=True).start()
    return _server["labels"] or {}


def _send_unsent():
    """This PC's labels the server hasn't had yet, sent in the background."""
    if not SHARE:
        return
    d = _load()
    todo = [(k, v) for k, v in d.items() if not v.get("sent")]
    if not todo:
        return

    def send():
        try:
            sc, cfg = _cfg()
            sc.post(cfg, "/api/nx_trade", {"machine": cfg.get("machine"), "labels": [
                {"item_id": int(k), "name": v.get("name"), "untradable": v.get("untradable"), "tag": v.get("tag"),
                 "at": v.get("at")} for k, v in todo]}, timeout=20)
            with _lock:
                for k, v in todo:
                    if d.get(k) is v:   # (not replaced by a newer reading meanwhile: that one is still to send)
                        v["sent"] = True
                _save(d)
        except Exception:   # noqa: BLE001  (tried again with the next label learned, or the next start)
            pass
    import threading
    threading.Thread(target=send, daemon=True).start()


# The shop packet's record of the item (owner, 2026-11-26: "can you not also use the packet data to log if an item is nx
# tradable?"): the game server sends every NX item in one of three records, and over the 383 NX items whose tooltips the
# PCs had read by then, the record told the answer every time: all 331 NX equipment (record 1) and all 6 pets (3) had no
# "Untradable" line, all 25 untradable ones were bundles (2: coupons, slot films, boxes), and no bundle read tradable
# (4 recordings of 2026-11-24..26, 77,000 rows; client-server docs/reference/fields/s-shops.md). The tooltip stays the
# answer once read; the record decides only an item whose tooltip couldn't be read. Kept per item in RECORD_FILE (this
# PC's: every PC sees the record itself), not sent to the server's tooltip labels.
RECORD_FILE = os.path.join(ROOT, "logs", "nx_record.json")
RECORD_UNTRADABLE = {1: False, 2: True, 3: False}   # record kind -> untradable
# An equipment record's own flags (packet_shop: the record's second flag word, bit 2's u16) say more (owner, 2026-12-13:
# "we are suppose to never trade any untradable after a trade item ... how did we even trade it in the first place ...
# find in the packets of shop list if you can see if its untradable and block it from a packet level"): in every
# recorded shop list (11-29..12-13, 91,527 NX equipment records) the NX equipment we trade carries 0x210 (376 items,
# 171 of them resold by our stores) and 16 items carry 0x10 alone: the 8 pet equipment pieces (1802000-1802007) and 8
# NX clothes (Red Rain Boots, Red Loose Sox, ...), never both; both of those we ever bought (Red Ribbon 12-13 01:12, Sky
# Blue Laced Cap 12-12 07:32, tooltips read tradable) the game refused to list after ("This item is unavailable to trade
# with others."). 0x200: can be traded on; NX equipment without it is untradable once bought.
FLAG_TRADE_AGAIN = 0x200


def record_untradable(kind, flags=None):
    """Untradable after a trade by the shop packet's record: its kind (RECORD_UNTRADABLE), equipment by its own flags when
    the record has them (no FLAG_TRADE_AGAIN: untradable). None: a kind not known."""
    if kind == 1 and flags is not None:
        return not flags & FLAG_TRADE_AGAIN
    return RECORD_UNTRADABLE.get(kind)
_records = {}


def _load_records():
    if "d" not in _records:
        try:
            _records["d"] = json.load(open(RECORD_FILE, encoding="utf-8"))
        except (OSError, ValueError):
            _records["d"] = {}
    return _records["d"]


def note_record(item_id, kind, name=None, where="", flags=None):
    """The shop packet's record kind (1 equipment, 2 bundle, 3 pet) of an NX item seen in a shop, and an equipment
    record's flags (record_untradable): kept the first time, again when flags come to a record kept without them, and
    once untradable by its flags it stays so (a copy without FLAG_TRADE_AGAIN seen once is enough: never bought)."""
    d = _load_records()
    old = d.get(str(item_id))
    if kind not in RECORD_UNTRADABLE:
        return
    bad = record_untradable(kind, flags)
    if bad and kind == 1 and flags is not None and not (_load().get(str(item_id)) or {}).get("untradable"):
        # (labelled as a refusal is, sent to the server: every PC, a buyer sent an order for it that never saw it in a
        #  shop, and the Fair tab know it)
        refused(item_id, name, where, f"its shop record has no trade-again flag ({flags:#x}, no {FLAG_TRADE_AGAIN:#x})")
    if old is not None and (flags is None or (old.get("flags") is not None and (old["untradable"] or not bad))):
        return
    with _lock:
        d[str(item_id)] = {"name": name, "record": kind, "flags": flags, "untradable": bad,
                           "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "where": where}
        try:
            os.makedirs(os.path.dirname(RECORD_FILE), exist_ok=True)
            with open(RECORD_FILE + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
            os.replace(RECORD_FILE + ".tmp", RECORD_FILE)
        except OSError:   # (kept in memory all the same)
            pass


def record_status(item_id):
    """By the shop packet's record: True untradable, False tradable, None no record seen."""
    r = _load_records().get(str(item_id))
    return None if r is None else r["untradable"]


def refused(item_id, name, where="", tag="the game refused to list it after we bought it"):
    """The game refused to put this item in our store ("This item is unavailable to trade with others."): untradable once
    bought, whatever its record or tooltip said: labelled so (this PC's labels, sent to the server, so no PC buys it or
    sends an order for it again). tag: why (note_record: its shop record's flags)."""
    d = _load()
    with _lock:
        d[str(item_id)] = {"name": name, "untradable": True, "tag": tag,
                           "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "where": where}
        _save(d)
    _send_unsent()


def untradable(item_id):
    """status() with the shop packet's record first: True when a tooltip read showed "Untradable" (a veto) or the record
    says so; False when the record (else a tooltip) says tradable; None when neither is known."""
    st, rec = status(item_id), record_status(item_id)
    return True if st is True else (rec if rec is not None else st)


def status(item_id):
    """True: untradable after a transaction (never bought); False: its tooltip had no such line; None: not read yet by
    this PC nor any other (the server's labels). Untradable if this PC or any other read it so."""
    r = _load().get(str(item_id))
    srv = _server_labels().get(str(item_id))
    if (r is not None and r["untradable"]) or (srv is not None and srv.get("untradable")):
        return True
    if r is not None or srv is not None:
        return False
    return None


def _orange(img):
    b, g, r = (img[..., i].astype(int) for i in range(3))
    return (r > 190) & (g > 90) & (g < 185) & (b < 90) & (r - g > 50)


def tag_line(box):
    """(the orange tag line's text under the tooltip's name, or None if there's none) - read with OCR on the orange
    pixels only, so what shows through the see-through box doesn't get in (Founder's Mystery Fashion Crate over the
    chat: the whole-box OCR read 'Untradable atter transactione room')."""
    import shop_reader as sr
    m = _orange(box)
    y0, y1 = TAG_ROWS
    rows = m[:y1].sum(axis=1)
    ys = [y for y in range(y0, min(y1, len(rows))) if rows[y] >= 3]
    if not ys:
        return None
    a = b = ys[0]
    while b + 1 < min(y1, len(rows)) and rows[b + 1] >= 1:
        b += 1
    band = np.where(m[max(0, a - 2):b + 3], 0, 255).astype(np.uint8)
    return sr.ocr_text(cv2.cvtColor(band, cv2.COLOR_GRAY2BGR)) or ""


def says_untradable(text):
    """The tag line says it can't be traded: 'Untradable after transaction' (or 'Untradable' / 'Untradeable' alone)."""
    t = re.sub(r"[^a-z]", "", (text or "").lower())
    return "untrad" in t or ("trad" in t and "transac" in t)


def learn(item_ids, name, box, where=""):
    """Read an NX item's tooltip box and keep the answer for each of its ids. Returns True if untradable."""
    tag = tag_line(box)
    untradable = says_untradable(tag)
    d = _load()
    with _lock:
        for i in item_ids:
            d[str(i)] = {"name": name, "untradable": untradable, "tag": tag,
                         "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "where": where}
        _save(d)
    _send_unsent()
    return untradable


def _save(d):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = f"{FILE}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, FILE)

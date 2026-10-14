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
buyer.py never buys an NX item marked untradable, nor one not read yet (fail closed).
"""
import json
import os
import re
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(ROOT, "logs", "nx_trade.json")
TAG_ROWS = (12, 60)    # the tooltip's rows where the tag line under the name sits (box px from its top)
_data = {}


def _load():
    if "d" not in _data:
        try:
            _data["d"] = json.load(open(FILE, encoding="utf-8"))
        except (OSError, ValueError):
            _data["d"] = {}
    return _data["d"]


def status(item_id):
    """True: untradable after a transaction (never bought); False: its tooltip had no such line; None: not read yet."""
    r = _load().get(str(item_id))
    return None if r is None else bool(r["untradable"])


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
    for i in item_ids:
        d[str(i)] = {"name": name, "untradable": untradable, "tag": tag,
                     "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "where": where}
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, FILE)
    return untradable

"""The buy check (owner, 2026-10-10/11). While a shop is read, at the end of each page (its rows read, cut-off names
completed by hovering, the list still on that page), every offer is checked against the pricing feed
(research/optimize/export_feed.py, refreshed every 15 minutes on desk1, pulled from the server's /api/feed with this
PC's upload token). An offer at or below its item's buy limit (fair x 10^(-b x sigma), the settled rule) is a buy.

DRY RUN unless config.local.json says "buy_live": true: a would-buy is printed in the crawl log and written to
logs/would_buy.jsonl, nothing is clicked. Live there's no mesos limit (owner, 2026-10-11): it buys until the game says
there aren't enough mesos, then stops trying for the rest of the run, unless "buy_keep_trying": true (for watching the
logic: every buy is attempted, even one our mesos can't pay for: a stack then tries one bundle).

LIVE (the owner's steps, 2026-10-11): double-click the offer's row -> "Are you sure you want to buy it?" (a game
message box with O K / CANCEL) -> Enter -> either bought (the row turns grey: sold out) or a message box ("You do not
have enough Mesos.", or another one when the seller is changing the shop) -> Esc, or its OK if Esc doesn't close it
(room_crawler.dismiss_popup). After a buy attempt Esc no longer leaves the shop: room_crawler.leave_shop then clicks
LEAVE STORE (it tries Esc first, then LEAVE STORE). Every attempt and its outcome go to logs/buys.jsonl.

Only offers read exactly count (name, price and game item verified): a misread price could look like a bargain. A stack
offer is bought whole, every bundle (owner, 2026-10-11: "buy all you can if they all fall under the trigger price"), and
every equipment / NX piece at or under its limit: no cap on how many of an item (owner, 2026-10-11: "no cap on how many
we can buy"; the feed's stock_cap, strategy.PIECE_CAP / STACK_CAP_FRAC, is only logged).
"""
import json
import os
import re
import time
from datetime import datetime

import cv2
import numpy as np
import win32con

import shop_reader as sr
import sync_client

ROOT = os.path.dirname(os.path.abspath(__file__))
DRY_LOG = os.path.join(ROOT, "logs", "would_buy.jsonl")
BUY_LOG = os.path.join(ROOT, "logs", "buys.jsonl")
PULL_EVERY_S = 300        # the feed changes every 15 minutes: look for a newer one every 5
MAX_AGE_MIN = 45          # no decisions on a feed older than this (its snapshot), e.g. desk1 off
FEED_TIMEOUT_S = 10       # (pulled while a shop is open: a slow server mustn't hold the scan up)
POPUP_WAIT_S = 2.5        # for the confirmation box after the double-click
RESULT_WAIT_S = 1.5       # for a message box after Enter (none: bought)
_feed = {"items": {}, "meta": None, "pulled": 0.0, "warned": None}
_held = {}                # item_id -> units bought (or, dry, that would have been) this run
_broke = {"since": None}  # set when the game says there aren't enough mesos


def settings():
    """(live, keep trying after "not enough mesos") from config.local.json."""
    try:
        cfg = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return False, False
    return bool(cfg.get("buy_live")), bool(cfg.get("buy_keep_trying"))


def feed():
    """{item_id: row} of a fresh enough feed, or None (no feed, or too old: then nothing is decided)."""
    now = time.time()
    if now - _feed["pulled"] >= PULL_EVERY_S and sync_client.configured():
        _feed["pulled"] = now
        try:
            d = sync_client.get(sync_client.load_config(), "/api/feed", timeout=FEED_TIMEOUT_S)
            _feed["items"] = {r["item_id"]: r for r in d["items"]}
            _feed["meta"] = d["meta"]
        except Exception as e:   # keep the last one (its age decides)
            note(f"couldn't pull the pricing feed ({type(e).__name__}: {e})")
    m = _feed["meta"]
    if m is None:
        note("no pricing feed: buy check skipped")
        return None
    age = (now * 1000 - m["snapshot_ms"]) / 60000
    if age > MAX_AGE_MIN:
        note(f"the pricing feed is {age:.0f} min old (over {MAX_AGE_MIN}): buy check skipped")
        return None
    return _feed["items"]


def note(msg):
    """A warning, printed once until it changes."""
    if _feed["warned"] != msg:
        _feed["warned"] = msg
        print(f"      buy check: {msg}", flush=True)


def verified(it):
    """Read exactly enough to act on: name, price and game item verified (the buy rule uses the item's fair price,
    not a copy's stats)."""
    return bool(it.get("name_checked") and it.get("price_checked") and it.get("item_id_checked")
                and it.get("item_id") is not None)


def _log(path, rec):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


DIGIT_SLIPS = {"E": "6", "G": "6", "b": "6", "O": "0", "o": "0", "D": "0", "I": "1", "l": "1", "|": "1", "S": "5",
               "s": "5", "B": "8", "Z": "2", "z": "2", "g": "9"}   # OCR's letters for this box's digits ("90E" = 906)


def read_mesos(frame, anchor):
    """Our mesos, from the shop window's coin box (under the seller's name; it shows the visitor's own mesos: 2,355 ->
    956 after a 1,399 buy, 2026-10-11), by OCR: the box as drawn and cleaned to black on white, each at four sizes,
    letters OCR reads for digits mapped back; the first reading 3 of them agree on, else None. (A wrong
    reading only buys less, or gets the game's "not enough mesos"; the purchase box's total is checked anyway.)"""
    box = frame[anchor[1] + 73:anchor[1] + 88, anchor[0] - 4:anchor[0] + 77]
    clean = np.where((box.max(axis=2) < 110)[..., None], 0, 255).astype(np.uint8).repeat(3, axis=2)
    votes = {}
    for img in (box, clean):
        for scale in (3, 4, 5, 6):
            big = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            t = sr.ocr_text(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
            d = "".join(DIGIT_SLIPS.get(c, c) for c in re.sub(r"[,.\s]", "", t))
            if d.isdigit():
                votes[int(d)] = votes.get(int(d), 0) + 1
                if votes[int(d)] >= 3:
                    return int(d)
    return None


def on_page(page, first_slot, hwnd, anchor, seller, room):
    """shop_reader.BUY_HOOK: called at the end of each page of a shop being read. Returns the number of buy attempts
    made (live; 0 in a dry run): the page may have changed (shop_reader then looks at it again before turning it)."""
    items = feed()
    if items is None:
        return 0
    live, keep_trying = settings()
    mesos, mesos_read = None, False   # (read when an offer first qualifies; None: unknown, the game's message decides)
    n = attempts = 0
    for it in page:
        if it.get("sold") or not it.get("price") or not it.get("bundle_size") or not verified(it):
            continue
        row = items.get(it["item_id"])
        if row is None:
            continue   # the model can't price this item
        each = it["price"] / it["bundle_size"]
        if each > row["buy_limit"]:
            continue
        held = _held.get(it["item_id"], 0)
        if live and not mesos_read:
            mesos, mesos_read = read_mesos(sr.grab(hwnd), anchor), True
        available = (it.get("quantity") or 0) or it["bundle_size"]
        if row["kind"] == "stackable":   # the whole offer, or as much of it as our mesos pay for
            bundles = int(available // it["bundle_size"])
            if live and mesos is not None:
                bundles = min(bundles, int(mesos // it["price"]))
                if not bundles and keep_trying and available >= it["bundle_size"]:
                    bundles = 1   # can't pay for one: tried anyway, to meet the game's "not enough mesos" (owner, 2026-10-11)
        else:                            # a piece: every one (no cap on how many of the same item)
            bundles = 1
        units = bundles * it["bundle_size"]
        rec = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "channel": sr.CHANNEL, "room": room,
               "seller": seller, "slot": first_slot + it["position"] + 1, "item_id": it["item_id"], "name": it["item_name"],
               "kind": row["kind"], "price_each": round(each, 2), "bundle_size": it["bundle_size"], "available": available,
               "fair": row["fair"], "buy_limit": row["buy_limit"], "sell_at": row["sell_at"], "sigma_log10": row["sigma_log10"],
               "below_fair_pct": round(100 * (1 - each / row["fair"]), 1), "stock_cap": row["stock_cap"], "held_before": held,
               "units": units, "cost": round(units * each), "expected_profit": round(units * (0.97 * row["sell_at"] - each)),
               "feed_snapshot_ms": _feed["meta"]["snapshot_ms"], "mesos_before": mesos, "skipped": None}
        if not units:
            rec["skipped"] = "no whole bundle"
        elif live and _broke["since"] and not keep_trying:
            rec["skipped"] = f"out of mesos since {_broke['since']}"
        elif live and mesos is not None and it["price"] > mesos and not keep_trying:
            rec["skipped"] = f"not enough mesos ({mesos:,})"
        if not live:
            if units:
                _held[it["item_id"]] = held + units
            _log(DRY_LOG, rec)
            print(f"      WOULD BUY (dry run): {it['item_name']} slot {rec['slot']}: {units} x {each:,.0f} "
                  f"(fair {row['fair']:,.0f}, limit {row['buy_limit']:,.0f}, {rec['below_fair_pct']}% below fair)"
                  + (f" ; skipped: {rec['skipped']}" if rec["skipped"] else f" ; cost {rec['cost']:,}, expected profit "
                     f"{rec['expected_profit']:,} after the 3% fee"), flush=True)
            n += 1
            continue
        if rec["skipped"]:
            _log(BUY_LOG, rec)
            print(f"      buy skipped: {it['item_name']} slot {rec['slot']}: {rec['skipped']}", flush=True)
            continue
        try:
            rec["outcome"] = buy_row(hwnd, anchor, it["position"], bundles, it["price"], available - units)
        except Exception as e:   # a box may be left open: closed, so the shop's reading carries on
            import room_crawler as rc
            rc.dismiss_popup(hwnd)
            rec["outcome"] = f"error: {type(e).__name__}: {e}"
        attempts += 1
        if rec["outcome"] == "bought":
            _held[it["item_id"]] = held + units
            n += 1
            mesos = None if mesos is None else mesos - bundles * it["price"]   # (what's left, for the next offer)
            rec["mesos_after"] = mesos
        elif "meso" in rec["outcome"].lower():
            _broke["since"] = _broke["since"] or rec["at"]
        _log(BUY_LOG, rec)
        print(f"      BUY {rec['outcome']}: {it['item_name']} slot {rec['slot']}: {units} x {each:,.0f} "
              f"(fair {row['fair']:,.0f}, limit {row['buy_limit']:,.0f})", flush=True)
    return attempts if live else 0


def _box_text(frame, ok):
    """The text of the message box whose OK button is at ok (the box spans ~260 x 90 px above-left of its OK)."""
    x, y = ok
    return sr.ocr_text(frame[max(0, y - 75):y - 10, max(0, x - 210):x + 70]).strip()


def _type_number(n):
    for ch in str(int(n)):
        sr.press_key(ord(ch))   # (the digit keys' virtual-key codes are their characters)


def buy_row(hwnd, anchor, row, bundles=1, price=None, left=None):
    """The owner's buy steps on a row of the page shown (row 0-5). Returns "bought", "sold before the click",
    "no confirmation box", "unexpected box: <text>", "message: <text>" (e.g. not enough mesos; the box closed) or
    "not bought".
    A stack's quantity box (not seen yet; recognised by "how many" / "quantity" in its text): the number of bundles is
    typed and confirmed, then the confirmation box is expected as usual."""
    import room_crawler as rc   # (the message-box helpers)
    f = sr.grab(hwnd)   # sold to someone else since the page was read (the row grey now): not clicked
    rows = sr.row_images(f, sr.find_anchor(f) or anchor)
    if row < len(rows) and sr.row_is_sold(rows[row]):
        return "sold before the click"
    x = anchor[0] + sr.TEXT_X0 + 60
    y = anchor[1] + sr.ROW_TOP + row * sr.ROW_H + sr.ROW_H // 2
    sr.click(hwnd, x, y, double=True)
    rc.AFTER_BUY = True   # (leave_shop: LEAVE STORE's middle first)
    end, ok = time.time() + POPUP_WAIT_S, None
    while time.time() < end and ok is None:
        time.sleep(0.1)
        ok = rc.popup_ok_button(sr.grab(hwnd))
    if ok is None:
        return "no confirmation box"
    text = _box_text(sr.grab(hwnd), ok)
    if "how many" in text.lower():   # a stack's quantity box: "How many are you willing to buy?" (its field holds a
        # selected "1", 2026-10-11): cleared, then the number of bundles typed
        for _ in range(6):
            sr.press_key(win32con.VK_BACK)
        _type_number(bundles)
        sr.press_key(win32con.VK_RETURN)
        end, ok, first = time.time() + POPUP_WAIT_S, None, text
        while time.time() < end and ok is None:
            time.sleep(0.15)
            f = sr.grab(hwnd)
            ok = rc.popup_ok_button(f)
            if ok is not None:
                text = _box_text(f, ok)
                if text == first:
                    ok = None   # still the quantity box
        if ok is None:
            return f"no confirmation after the quantity box ({first})"
        # "The total price is 25 mesos. Will you make the purchase?": it must be the price expected for that many
        m = re.search(r"total price is ([\d,.\s]+?)\s*m", text, re.I)   # ("mes0s": OCR's 0 for o)
        total = int(re.sub(r"\D", "", m.group(1))) if m and re.sub(r"\D", "", m.group(1)) else None
        if price is not None and total != bundles * price:
            rc.dismiss_popup(hwnd)   # (Esc: cancelled)
            return f"cancelled: the total read ({total}) isn't {bundles} x {price} ({text})"
    if not any(w in text.lower() for w in ("buy", "purchase")):   # not a confirmation (the seller changing the shop): close it
        rc.dismiss_popup(hwnd)
        return f"unexpected box: {text}"
    sr.press_key(win32con.VK_RETURN)
    # a message box instead of the item ("You do not have enough Mesos." and the like), or the row grey (sold out) /
    # showing the quantity left (part of a stack bought): whichever shows first; neither within RESULT_WAIT_S: not bought
    end, confirm = time.time() + RESULT_WAIT_S, text
    while time.time() < end:
        time.sleep(0.1)
        f = sr.grab(hwnd)
        ok = rc.popup_ok_button(f)
        if ok is not None:
            text = _box_text(f, ok)
            if text == confirm:
                continue   # the confirmation box still closing
            rc.dismiss_popup(hwnd)
            return f"message: {text}"
        a = sr.find_anchor(f) or anchor
        rows = sr.row_images(f, a)
        if row < len(rows) and (sr.row_is_sold(rows[row]) or (left and sr.read_quantity(rows[row]) == left)):
            return "bought"
    return "not bought"

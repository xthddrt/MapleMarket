"""A shop's whole listing from the game server's own messages, instead of scrolling, OCR and hovering.

client-server (github.com/xthddrt/client-server) runs a proxy on this PC that decrypts the game's traffic and writes
every message to captures/proxy-<time>.jsonl (analysis/game-proxy.sh). When a shop is opened, the server sends:
  0x57a  the shop's header: its object id, title and the seller's name, as text
  0x57b  every slot: bundles left, items per bundle, price, and the item (game id, quantity, equipment stats)
and, when the room is entered, each player with a shop with the shop's sign (in 0x22d, after 0x1a9 "set field").

scan() builds the same scan as shop_reader.scan_live from those, with one screenshot of the shop window kept as
evidence. It returns None (and the caller reads the screen as before) whenever anything is unsure: no fresh recording,
no shop message after the click, two shops opened at once, an item, item type or stat this module doesn't know, the
seller read exactly on screen not the server's, or live buying (the buyer clicks rows on screen).

Checked on 535 shops (5,673 slots) of the 2026-11-15 13:40 recording against what the scraper read: every count,
price and bundle; quantities and sold 5,672 (the other: a quantity OCR misread); item ids 5,649 (the other 24: names
the game gives to two items, e.g. White Label Ring 1112100 / 1112222, where the scraper took the other one); sellers
602/602 of those read exactly; titles 551/616 (the 65 others: OCR, e.g. "1 23" for "123", "Iv50" for "lv50"). Stat
bits: 50 hovered tooltips, and on 3,853 equipment items each stat is present when the game's data has it.
"""
import difflib
import glob
import json
import os
import struct
import time
from datetime import datetime

import numpy as np

import sales
import shop_reader as sr

ROOT = os.path.dirname(os.path.abspath(__file__))
FRESH_S = 60          # a recording written to less than this long ago counts as the proxy running
WAIT_S = 1.5          # how long after the shop window opened its messages may still be on their way
TAIL_BYTES = 16 << 20  # on the first look at a recording: its last 16 MB (~30 min at ~30 MB an hour)
RECHARGEABLE = (207, 233)   # throwing stars and bullets: one slot is one stack, its size in the item itself
# The equipment stat flags (bit -> tooltip name); bit 8 was never seen, so a shop with it is read from the screen.
EQUIP_STATS = ["STR", "DEX", "INT", "LUK", "MaxHP", "MaxMP", "Speed", "Jump", None, "Magic Attack", "Weapon Def.",
               "Magic Def.", "Accuracy", "Evasion", "Critical Rate", "Critical Damage", "Weapon Attack"]
EXTRA_SIZES = {0: 1, 1: 1, 2: 1, 18: 1, 20: 4}   # the second flag word: 0 slots left, 1 upgrades done, others unknown
SAME_SELLER_MIN = 0.8   # a seller name not read exactly this alike the server's (room_crawler.SAME_SELLER_MIN)
SAME_TITLE_MIN = 0.8    # a title read "exactly" this alike the server's: the exact font reading still slips ("1 23" for
                        # "123", "Iv50" for "lv50": 65 of 657 on 2026-11-15)
BAD_LINE = (ValueError, KeyError, TypeError, IndexError, struct.error)   # a line or message not as expected


OPCODES = (b'"0x57a"', b'"0x57b"', b'"0x22d"', b'"0x22e"', b'"0x1a9"')


class Unknown(Exception):
    """A message in a form this module doesn't know: the shop is read from the screen instead."""


def _setting(key, default):
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f:
            return json.load(f).get(key, default)
    except (OSError, ValueError):
        return default


# ---------- the messages ----------

def _string(b, off):
    n = struct.unpack_from("<H", b, off)[0]
    raw = b[off + 2:off + 2 + n]
    if off + 2 + n > len(b):
        raise Unknown("string past the end")
    if any(c >= 0x80 for c in raw):   # (the game's encoding of those isn't known: not saved as exact)
        raise Unknown("text with characters beyond ASCII")
    return raw.decode("ascii"), off + 2 + n


def parse_header(b):
    """0x57a, action 2 (a shop entered): {object_id, title, seller}."""
    if len(b) < 40 or struct.unpack_from("<H", b, 0)[0] != 0x57A or b[2] != 2:
        raise Unknown("not a shop-entered header")
    kind, obj = struct.unpack_from("<II", b, 10)
    if kind != 3:
        raise Unknown(f"room kind {kind}")
    title, off = _string(b, 18)
    seller, _ = _string(b, off + 12)
    return {"object_id": obj, "title": title, "seller": seller}


def parse_items(b):
    """0x57b: the slots in order. Each: bundles (0: sold), per (items per bundle), price, item_id, kind (1 equipment,
    2 other, 3 pet), qty (the item's own quantity), stats {tooltip name: value}, slots_left, upgrades."""
    if len(b) < 8 or struct.unpack_from("<H", b, 0)[0] != 0x57B:
        raise Unknown("not an item list")
    n = struct.unpack_from("<H", b, 6)[0]
    off, slots = 8, []
    try:
        for _ in range(n):
            _tab, _slot, bundles, per, price = struct.unpack_from("<HHIIQ", b, off)
            kind, item_id, cash = b[off + 21], struct.unpack_from("<I", b, off + 22)[0], b[off + 26]
            off += 27 + (8 if cash else 0) + 8 + 4   # (header, kind, id, cash flag [+ serial], expiry, -1)
            it = {"bundles": bundles, "per": per, "price": price, "item_id": item_id, "kind": kind, "qty": None,
                  "stats": {}, "slots_left": 0, "upgrades": 0}
            if kind == 1:
                if b[off] != 1:
                    raise Unknown("equipment record")
                mask = struct.unpack_from("<I", b, off + 1)[0]
                off += 5
                for bit in range(32):
                    if mask >> bit & 1:
                        if bit >= len(EQUIP_STATS) or EQUIP_STATS[bit] is None:
                            raise Unknown(f"equipment stat bit {bit}")
                        it["stats"][EQUIP_STATS[bit]] = struct.unpack_from("<H", b, off)[0]
                        off += 2
                extra = struct.unpack_from("<I", b, off)[0]
                off += 4
                for bit in range(32):
                    if extra >> bit & 1:
                        if bit not in EXTRA_SIZES:
                            raise Unknown(f"equipment extra bit {bit}")
                        value = int.from_bytes(b[off:off + EXTRA_SIZES[bit]], "little")
                        off += EXTRA_SIZES[bit]
                        if bit == 0:
                            it["slots_left"] = value
                        elif bit == 1:
                            it["upgrades"] = value
                off += 92 if cash else 99
            elif kind == 2:
                if b[off] != 1:
                    raise Unknown("item record")
                it["qty"] = struct.unpack_from("<H", b, off + 1)[0]
                off += 3 + 20 + (8 if item_id // 10000 in RECHARGEABLE else 0)
            elif kind == 3:
                if b[off] != 1:
                    raise Unknown("pet record")
                off += 1 + 48
            else:
                raise Unknown(f"item kind {kind}")
            if off > len(b):
                raise Unknown("slot past the end")
            slots.append(it)
    except struct.error as e:
        raise Unknown(f"cut short: {e}")
    if off != len(b):   # every list read so far ends exactly after its last slot
        raise Unknown(f"{len(b) - off} bytes left after the last slot")
    return slots


def parse_sign(b):
    """The shop sign at the end of a 0x22d (a player in the room): its title, else None (no shop)."""
    if len(b) < 70 or b[-42:-39] != b"nN\x00":
        return None
    end = len(b) - 43
    for n in range(0, 81):
        s = end - n
        if s >= 14 and struct.unpack_from("<H", b, s - 2)[0] == n:
            kind, _obj, users = struct.unpack_from("<III", b, s - 14)
            if kind in (3, 4) and users < 10:
                return b[s:end].decode("latin1")
    return None


# ---------- the recording ----------

class Feed:
    """Follows the newest client-server recording: shops opened (header, list) and the current room's signs."""

    def __init__(self, folder):
        self.folder = folder
        self.path, self.handle, self.rest = None, None, b""
        self.opens = []            # (time_ns, header body, list body), newest last
        self.pending = {}          # per connection: a header waiting for its list
        self.room_at, self.signs = None, {}   # the last "set field" and the shops in it: {player id: title}

    def newest(self):
        files = [f for f in glob.glob(os.path.join(self.folder, "proxy-*.jsonl"))
                 if not f.endswith("-decoded.jsonl")]
        return max(files, key=os.path.getmtime) if files else None

    def fresh(self):
        path = self.newest()
        return path is not None and time.time() - os.path.getmtime(path) < FRESH_S

    def poll(self):
        path = self.newest()
        if path != self.path:   # (a new recording: the proxy was started again; read it from its start)
            if self.handle:
                self.handle.close()
            self.path, self.handle, self.rest = path, open(path, "rb") if path else None, b""
            if self.handle and self.room_at is None:
                # (on the first look, the last ~30 min: the room was entered before the crawl started, and its shops
                #  came then; the start of a recording days long isn't needed. The first line read may be cut: skipped.)
                size = os.path.getsize(path)
                if size > TAIL_BYTES:
                    self.handle.seek(size - TAIL_BYTES)
                    self.handle.readline()
        if not self.handle:
            return
        data = self.rest + self.handle.read()
        lines = data.split(b"\n")
        self.rest = lines.pop()
        for line in lines:
            if not any(op in line for op in OPCODES):   # (most lines are raw data: not parsed at all)
                continue
            try:
                self._take(json.loads(line))
            except BAD_LINE:
                continue   # (a line cut or garbled: never stops the crawl)

    def _take(self, r):
        if r.get("kind") != "message" or r.get("direction") != "server_to_client":
            return
        body, op, conn = bytes.fromhex(r["body_hex"]), r["opcode"], r.get("conn")
        if op == "0x1a9":
            self.room_at, self.signs = r["time_ns"], {}
        elif op == "0x22d":
            sign = parse_sign(body)
            if sign is not None:
                self.signs[struct.unpack_from("<I", body, 2)[0]] = sign
        elif op == "0x22e":
            self.signs.pop(struct.unpack_from("<I", body, 2)[0], None)
        elif op == "0x57a":
            self.pending[conn] = (r["time_ns"], body) if len(body) > 2 and body[2] == 2 else None
        elif op == "0x57b" and self.pending.get(conn):
            self.opens.append((self.pending[conn][0], self.pending[conn][1], body))
            self.pending[conn] = None
            del self.opens[:-20]

    def opened_since(self, since_ns, wait_s):
        """The shops opened after since_ns: waits up to wait_s for the first."""
        deadline = time.time() + wait_s
        while True:
            self.poll()
            found = [o for o in self.opens if o[0] >= since_ns]
            if found or time.time() >= deadline:
                return found
            time.sleep(0.05)


FEED = None


def start(log=print):
    """At the start of a crawl: follow the recording when packet reading is on and the proxy is running."""
    global FEED
    if not _setting("packet_shops", True):
        FEED = None
        return None
    folder = os.path.expanduser(_setting("packet_capture_dir", "~/client-server/captures"))
    try:
        feed = FEED if FEED is not None and FEED.folder == folder else Feed(folder)
        if not feed.fresh():
            log("  shops are read from the screen (no fresh client-server recording in " + folder + ")")
            FEED = None
            return None
        feed.poll()
    except OSError as e:
        log(f"  shops are read from the screen (the recording can't be read: {e})")
        FEED = None
        return None
    FEED = feed
    return FEED


def room_shops():
    """The shops the server listed in the current room (titles), or None when not known."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return None if FEED.room_at is None else list(FEED.signs.values())


# ---------- the scan ----------

_NAMES = {}


def item_name(item_id):
    if not _NAMES:
        for name, entries in sr.GAME_ITEMS.items():
            for e in entries:
                _NAMES[e[0]] = name
    return _NAMES.get(item_id)


def listing(slot, position):
    """A slot as a shop_reader item (what save_scan stores)."""
    name = item_name(slot["item_id"])
    if name is None:
        raise Unknown(f"item {slot['item_id']} isn't in game_items")
    inner = slot["qty"] if slot["item_id"] // 10000 in RECHARGEABLE and slot["qty"] else 1
    bundle = slot["per"] * inner
    it = {"position": position, "item_name": name, "item_id": slot["item_id"], "quantity": slot["bundles"] * bundle,
          "bundle_size": bundle, "price": slot["price"], "sold": slot["bundles"] == 0,
          "raw_price": f"{bundle} for {slot['price']} mesos (server data)", "name_checked": True,
          "price_checked": True, "item_id_checked": True, "stats": None, "stats_checked": None, "has_stats": False}
    if slot["kind"] == 1:
        stats = {}
        if sr.ITEM_TYPES.get(name):
            stats["Type"] = sr.ITEM_TYPES[name]
        base = sr.BASE_STATS.get(name) or {}
        for key, value in slot["stats"].items():
            b = base.get(sr.STAT_COLUMNS[key])
            # (as a tooltip shows it: the base beside a value that differs from the game's)
            stats[key] = {"value": value, "base": b} if b is not None and b != value else {"value": value}
        if sr.UPGRADE_SLOTS.get(name, 0) > 0 or slot["slots_left"]:
            stats["Remaining Enhancements"] = {"value": slot["slots_left"]}
        it["has_stats"] = any(isinstance(v, dict) for v in stats.values())
        if it["has_stats"]:
            it["stats"], it["stats_checked"] = stats, True
    return it


def _same_glyphs(name):
    """A name as the shop window's font shows it: a small L and a capital i are drawn alike, so the exact reading can't
    tell them apart ('langbamsg' read as 'Iangbamsg', 2026-11-15 15:48); the server's spelling is the true one."""
    return (name or "").replace("I", "l")


def _alike(a, b):
    return difflib.SequenceMatcher(None, sales._norm(a), sales._norm(b)).ratio()


def scan(hwnd, room, since, log=print):
    """The open shop from the server's messages (since: time.time() just before the click that opened it), as scan_live
    returns it; None when it has to be read from the screen (the reason is printed)."""
    try:
        return _scan(hwnd, room, since, log)
    except (OSError, *BAD_LINE) as e:   # (the recording gone, a message cut short: the screen, never a stopped crawl)
        log(f"      server data not usable ({type(e).__name__}: {e}); reading the screen")
        return None


def _scan(hwnd, room, since, log):
    if FEED is None or not FEED.fresh():
        return None
    import buyer
    if sr.BUY_HOOK is not None and (buyer.settings()[0] or getattr(buyer, "TEST_ORDERS", None)):
        return None   # (live buying, or its test: the buyer clicks rows on the screen as it reads them)
    sr._check_interrupt()
    opens = FEED.opened_since(int(since * 1e9), WAIT_S)
    if len(opens) != 1:
        log(f"      server data: {'no shop' if not opens else f'{len(opens)} shops'} opened since the click; "
            "reading the screen")
        return None
    _t_ns, head, body = opens[0]
    try:
        header, slots = parse_header(head), parse_items(body)
        items = [listing(s, k) for k, s in enumerate(slots)]
    except Unknown as e:
        log(f"      server data not understood ({e}); reading the screen")
        return None
    if sr.BUY_HOOK is not None:
        import nx_trade
        # (the dry-run buy check hovers an NX item whose tradability isn't known yet, at its row: only the first page's
        #  rows are on screen)
        unseen = [i["item_name"] for i in items[sr.VISIBLE_ROWS:]
                  if not i["sold"] and sr.ITEM_IS_CASH.get(i["item_id"]) and nx_trade.status(i["item_id"]) is None]
        if unseen:
            log(f"      NX items past the first page not checked for trading yet ({', '.join(unseen[:3])}): "
                "reading the screen")
            return None
    anchor = None
    for _ in range(45):   # (the window is open: wait_for_shop saw it)
        frame = sr.grab(hwnd)
        anchor = sr.find_anchor(frame)
        if anchor:
            break
        time.sleep(0.05)
    if anchor is None:
        return None
    # One screenshot as evidence, with the cursor off the list (as scan_live reads it); its header read exactly checks
    # that the server's shop is the one on screen.
    sr.park_cursor(hwnd, anchor)
    frame, anchor, _ = sr.parked_screen(hwnd, anchor)
    title, seller, title_checked, title_img, seller_checked, seller_img = sr.read_header(frame, anchor)
    if (seller_checked and _same_glyphs(seller) != _same_glyphs(header["seller"])
            or not seller_checked and _alike(seller, header["seller"]) < SAME_SELLER_MIN):
        log(f"      server data is {header['seller']!r}'s shop, the screen shows {seller!r}; reading the screen")
        return None
    if title_checked and _alike(title, header["title"]) < SAME_TITLE_MIN:
        log(f"      server data is the shop {header['title']!r}, the screen shows {title!r}; reading the screen")
        return None
    sr.CURRENT_TITLE = header["title"]   # (sent with buy orders: the money account finds the shop by it)
    if sr.BUY_HOOK is not None:
        try:   # (a dry run: prices and records orders; nothing is clicked)
            sr.BUY_HOOK(items, 0, hwnd, anchor, header["seller"], room)
        except Exception as e:   # a failed check never stops the shop being saved
            log(f"  warning: buy check failed: {type(e).__name__}: {e}")
    return {"title": header["title"], "title_checked": True, "title_img": title_img, "seller": header["seller"],
            "seller_checked": True, "seller_img": seller_img,
            "seller_box_img": sr.crop(frame, anchor, sr.SELLER_BOX).copy(), "room": room, "items": items,
            "rows_img": np.vstack(sr.row_images(frame, anchor)), "complete": True, "source": "server data",
            "started_at": datetime.fromtimestamp(since).astimezone().isoformat(timespec="seconds")}

"""A shop's whole listing from the game server's own messages, instead of scrolling, OCR and hovering.

packet_proxy.py (the bare minimum of client-server's proxy, github.com/xthddrt/client-server; on Linux started inside
the game's sandbox by linux/packet_redirect.sh) records the channel servers' messages to
captures/packets/proxy-<time>.jsonl ("packet_capture_dir": another folder, e.g. client-server's captures). When a
shop is opened, the server sends:
  0x578  the shop's header: its object id, title and the seller's name, as text
  0x579  every slot: bundles left, items per bundle, price, and the item (game id, quantity, equipment stats)
and, when the room is entered, each player with a shop with the shop's sign (in 0x229, after 0x1a5 "set field").
Those numbers are the 2026-11-18 build's: the numbers of each build are in packet_numbers.py, and the recording says
which build each connection had. A build whose numbers aren't known, or messages that don't fit them, turn packet
reading off until a set field of known numbers comes (Feed.numbers_ok): shops are read from the screen, and start()
raises the alert "packet_numbers" (2026-11-18: a game update renumbered them and the runner took a login with no map
for a cut connection every 11 s).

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
import collections
import difflib
import glob
import gzip
import json
import os
import re
import struct
import time
from datetime import datetime

import numpy as np

import alerts
import packet_numbers
import sales
import shop_reader as sr

ROOT = os.path.dirname(os.path.abspath(__file__))
FRESH_S = 60          # a recording written to less than this long ago counts as the proxy running
ACTIVE_S = 600        # recordings written to in this long are all followed (a draining old proxy's included)
WAIT_S = 1.5          # how long after the shop window opened its messages may still be on their way
LATE_S = 10.0         # no shop opened since the click: one opened this long before it, not taken by a scan, is the
                      # window an earlier click opened late (2026-11-19 06:03, a lagging game: shop 7's "didn't open",
                      # its window came after shop 10's click), used when the screen shows that same shop
TAIL_BYTES = 16 << 20  # on the first look at a recording: its last 16 MB (~30 min at ~30 MB an hour)
RECHARGEABLE = (207, 233)   # throwing stars and bullets: one slot is one stack, its size in the item itself
# The equipment stat flags (bit -> tooltip name); bit 8 was never seen, so a shop with it is read from the screen.
EQUIP_STATS = ["STR", "DEX", "INT", "LUK", "MaxHP", "MaxMP", "Speed", "Jump", None, "Magic Attack", "Weapon Def.",
               "Magic Def.", "Accuracy", "Evasion", "Critical Rate", "Critical Damage", "Weapon Attack"]
# The second flag word (bit -> bytes, from the client's reader 0x3647a0): 0 slots left, 1 upgrades done, 2 a u16 of
# flags (1 byte before 2026-11-18's fix: the fixed record length after it made up for it), others unknown.
EXTRA_SIZES = {0: 1, 1: 1, 2: 2, 18: 1, 20: 4}
OTHER_SELLER_MAX = 0.4  # a seller read loosely (3 letters or more) less alike than this is another shop's
LOOSE_MIN = 0.6         # nothing read exactly: the seller or the title read at least this alike the server's ('Sun' for
                        # 'Susxn' 0.75, 'Ne' for 'Netx' 0.67; two different names are mostly well under 0.5)
SAME_TITLE_MIN = 0.8    # a title read "exactly" this alike the server's: the exact font reading still slips ("1 23" for
                        # "123", "Iv50" for "lv50": 65 of 657 on 2026-11-15)
BAD_LINE = (ValueError, KeyError, TypeError, IndexError, struct.error)   # a line or message not as expected


def open_recording(path):
    """A recording to read line by line: sync_client.prune compresses finished ones (.jsonl.gz)."""
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


# The lines worth parsing: the proxy's own records, and the messages read here in any build's numbers.
LINE_KEYS, _MSG_NAMES = (), {}   # (_MSG_NAMES: per set, number -> name, the server's and the client's)


def _name_tables():
    """LINE_KEYS and _MSG_NAMES from packet_numbers.SETS: at import, and when a running display took new numbers."""
    global LINE_KEYS, _MSG_NAMES
    LINE_KEYS = (b'"login_server"', b'"build"', b'"numbers_unknown"') + tuple(sorted(
        {f'"0x{n:x}"'.encode() for s in packet_numbers.SETS for side in ("server", "client") for n in s[side].values()}))
    _MSG_NAMES = {s["name"]: ({n: k for k, n in s["server"].items()}, {n: k for k, n in s["client"].items()})
                  for s in packet_numbers.SETS}


_name_tables()


class Unknown(Exception):
    """A message in a form this module doesn't know: the shop is read from the screen instead."""


class UnknownItem(Unknown):
    """An item game_items hasn't (a game update's new item: refresh_items)."""

    def __init__(self, item_id):
        super().__init__(f"item {item_id} isn't in game_items")
        self.item_id = item_id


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
    """0x578, action 2 (a shop entered): {object_id, title, seller}."""
    if len(b) < 40 or struct.unpack_from("<H", b, 0)[0] not in packet_numbers.numbers("shop_header") or b[2] != 2:
        raise Unknown("not a shop-entered header")
    kind, obj = struct.unpack_from("<II", b, 10)
    if kind != 3:
        raise Unknown(f"room kind {kind}")
    title, off = _string(b, 18)
    seller_id = struct.unpack_from("<I", b, off + 8)[0]   # (the seller's account number, as the room's signs are kept)
    seller, _ = _string(b, off + 12)
    return {"object_id": obj, "title": title, "seller": seller, "seller_id": seller_id}


def shop_people(b):
    """How many of a shop's 4 visitor slots are taken when we enter it (the shop-entered header): its owner and we
    included, so 2 = nobody else (client-server docs/reference/fields/s-shops.md, "Visitor slot" and "Avatar look"; all
    97 of :8's entries 2026-11-27/28 read 4 slots with ours among them). Raises Unknown on a body not laid out so."""
    parse_header(b)
    try:
        n = struct.unpack_from("<H", b, 18)[0]
        off = 18 + 2 + n + 4 + 8                                # title, state, the owner's character and account
        off += 2 + struct.unpack_from("<H", b, off)[0] + 8      # the owner's name, permit, capacity
        taken, slots = 0, struct.unpack_from("<I", b, off)[0]
        off += 4
        for _ in range(slots):
            off += 8
            n = struct.unpack_from("<H", b, off)[0]
            name, off = b[off + 2:off + 2 + n], off + 2 + n
            off += 1
            if b[off - 1]:
                taken += 1
                off = _skip_look(b, off, name)
        return taken
    except (struct.error, IndexError) as e:
        raise Unknown(f"visitor slots: {e}") from None


def _skip_look(b, off, name):
    """The offset after a visitor's avatar look (_look)."""
    return _look(b, off, name)[1]


def _look(b, off, name):
    """A visitor's avatar look (client-server traffic/fields_s_shops.py _look): ({gender, job, items: every item id worn,
    the NX ones and the ones under them alike, pet: the pet out or None}, the offset after it). Its fixed fields
    (gender, skin, a u32, face, job, a u8, hair), the worn and the cash items (slot, id pairs ending at 0xFF), five flags
    since the 2026-11-18 build (found by the name copy that ends the look), the pet, 32 u64 values, a day and the
    13-byte name copy."""
    look = {"gender": "F" if b[off] else "M", "job": struct.unpack_from("<I", b, off + 10)[0], "items": []}
    off += 19
    for _ in range(2):
        while b[off] != 0xFF:
            look["items"].append(struct.unpack_from("<I", b, off + 1)[0])
            off += 5
        off += 1
    off += 25
    end, want = off + 264, (name + b"\0")[:13]
    if b[end + 5:end + 5 + len(want)] == want:
        off += 5
    elif b[end:end + len(want)] != want:
        raise Unknown("an avatar look's name copy isn't where expected")
    look["pet"] = struct.unpack_from("<I", b, off)[0] or None
    return look, off + 264 + 13


def entered_player(b):
    """(name, {character_id, level, guild, fame}) of a player in the room by S user_enter_field (client-server
    s-users.md: the account, the character (0 then the id when escaped), a u32, the level, the name, a second text,
    the guild's id, name and mark (u16 u8 u16 u8), gender, fame), or None when it doesn't read."""
    try:
        cid, off = struct.unpack_from("<I", b, 6)[0], 10
        if cid == 0:
            cid, off = struct.unpack_from("<I", b, 10)[0], 14
        level = struct.unpack_from("<I", b, off + 4)[0]
        name, off = _string(b, off + 8)
        _, off = _string(b, off)
        guild, off = _string(b, off + 4)
        return name, {"character_id": cid, "level": level, "guild": guild or None,
                      "fame": struct.unpack_from("<i", b, off + 7)[0]}
    except (Unknown, struct.error, IndexError):
        return None


def shop_members(b):
    """{name: {character_id, gender, job, items, pet}} of the people in the shop we're in (ours: whoever came in) by S
    mini_room_member action 0, its member list (u32 count, then each visitor slot: character, account, name, a look
    when taken). The account number isn't kept. Raises Unknown on a body not laid out so."""
    try:
        off, out = 10, {}
        for _ in range(struct.unpack_from("<I", b, 6)[0]):
            cid = struct.unpack_from("<I", b, off)[0]
            n = struct.unpack_from("<H", b, off + 8)[0]
            raw, off = b[off + 10:off + 10 + n], off + 10 + n
            off += 1
            if b[off - 1]:
                look, off = _look(b, off, raw)
                out[raw.decode("latin-1")] = dict(look, character_id=cid)
        return out
    except (struct.error, IndexError) as e:
        raise Unknown(f"member list: {e}") from None


PEOPLE_MAX = 2000   # players kept by name (Feed.people), the oldest dropped (a trip through full rooms: ~80 a room)
GONE_KEEP = 200     # shops gone in our sight kept (Feed.gone_shops): a room has at most ~40, one is asked of right after


def person(name):
    """What the game told us about this player since the feed started ({level, guild, fame, gender, job, items, pet,
    character_id, seen_at}, whichever came: level, guild and fame when they entered the room we're in, the rest when
    they came into our store), or None."""
    return None if FEED is None else FEED.people.get(name)


PERMANENT = 0x0217E646BB058000   # the expiry FILETIME of an item that never expires (year 2079)


def _expiry(filetime):
    """ISO date a time-limited item ends, None for a permanent one."""
    if filetime in (0, PERMANENT) or filetime > PERMANENT:
        return None
    return datetime.fromtimestamp((filetime - 116444736000000000) / 1e7).astimezone().isoformat(timespec="seconds")


def _text13(raw):
    """A name in a fixed 13-byte field (a tag on an item, a pet's name), None if empty or not plain text."""
    raw = raw.split(b"\0")[0]
    return raw.decode("ascii") if raw and all(32 <= c < 127 for c in raw) else None


def _item(b, off, strict=True):
    """One item's record at off, as a shop's slot carries it after its price and an inventory after its position: its
    kind (1 equipment, 2 other, 3 pet), id, and the rest by kind. (The item as parse_items gives it, the offset after
    it.) strict: the byte before the kind's record must be 1, as in every shop list (an inventory's own items have 0
    or 1 there). Raises Unknown / struct.error / IndexError on bytes that don't fit."""
    kind, item_id, cash = b[off], struct.unpack_from("<I", b, off + 1)[0], b[off + 5]
    off += 6
    cash_serial = b[off:off + 8].hex() if cash else None   # (an NX item's own serial number)
    off += 8 if cash else 0
    expires_at = _expiry(struct.unpack_from("<Q", b, off)[0])
    off += 8 + 4   # (expiry, -1)
    it = {"bundles": None, "per": None, "price": None, "item_id": item_id, "kind": kind, "qty": None,
          "stats": {}, "slots_left": 0, "upgrades": None, "serial": cash_serial, "expires_at": expires_at,
          "tag": None, "pet_name": None, "pet_level": None, "flags": None}
    if kind == 1:
        if strict and b[off] != 1:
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
        it["upgrades"] = 0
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
                elif bit == 2:   # (the copy's flags: NX equipment without 0x200 can't be traded on, nx_trade.record_untradable)
                    it["flags"] = value
        # The rest of the record, in the client's order (client-server traffic/fields_s_shops.py _equip, every
        # recorded list 2026-11-15..18): a name on the item (13 bytes), u8 u8 7 x u16, on regular equipment the
        # copy's own serial (NX equipment has it above), u64 u64 u32 3 x u32 u64 u32, u8 (+ u32 if set),
        # u32 3 x u16 u8 u8, a second stat block, u8 (+ a third if set).
        it["tag"] = _text13(b[off:off + 13])
        off += 13 + 2 + 14
        if not cash:
            it["serial"] = b[off:off + 8].hex()
            off += 8
        off += 44
        off += 1 + (4 if b[off] else 0)
        off += 4 + 6 + 2
        off = _stat_block(b, off, "second")
        more = b[off]
        off += 1
        if more:
            off = _stat_block(b, off, "third")
    elif kind == 2:
        if strict and b[off] != 1:
            raise Unknown("item record")
        # u8 1, u16 quantity, a name (13 bytes), u16 flags, u8, the stack's own serial on stars and bullets, u32
        it["qty"] = struct.unpack_from("<H", b, off + 1)[0]
        it["flags"] = struct.unpack_from("<H", b, off + 1 + 2 + 13)[0]
        off += 1 + 2 + 13 + 2 + 1
        if item_id // 10000 in RECHARGEABLE:
            it["serial"] = it["serial"] or b[off:off + 8].hex()
            off += 8
        off += 4
    elif kind == 3:
        if strict and b[off] != 1:
            raise Unknown("pet record")
        it["pet_name"], it["pet_level"] = _text13(b[off + 1:off + 14]), b[off + 14]
        off += 1 + 48
    else:
        raise Unknown(f"item kind {kind}")
    return it, off


def parse_items(b):
    """0x579: the slots in order. Each: bundles (0: sold), per (items per bundle), price, item_id, kind (1 equipment,
    2 other, 3 pet), qty (the item's own quantity: the items first put up in the slot), stats {tooltip name: value},
    slots_left, upgrades, serial (the copy's own id, hex), expires_at, tag, pet_name, pet_level."""
    if len(b) < 8 or struct.unpack_from("<H", b, 0)[0] not in packet_numbers.numbers("shop_item_list"):
        raise Unknown("not an item list")
    n = struct.unpack_from("<H", b, 6)[0]
    off, slots = 8, []
    try:
        for _ in range(n):
            _tab, _slot, bundles, per, price = struct.unpack_from("<HHIIQ", b, off)
            it, off = _item(b, off + 21)
            it.update(bundles=bundles, per=per, price=price)
            if off > len(b):
                raise Unknown("slot past the end")
            slots.append(it)
    except (struct.error, IndexError) as e:
        raise Unknown(f"cut short: {e}")
    if off != len(b):   # every list read so far ends exactly after its last slot
        raise Unknown(f"{len(b) - off} bytes left after the last slot")
    # A copy's serial is its own: serials repeated in one list mean they're read from the wrong place (a game update that
    # moved the record's fields; the stars' serial read 4 bytes late did this in 409 of 1,420 lists). A new character's
    # starter set repeats one (two of its items, or two of one item: 9 of ~38,000 recorded lists), so two repeated are.
    repeated = [k for k, n in collections.Counter(s["serial"] for s in slots if s["serial"]).items() if n > 1]
    if len(repeated) > 1:
        raise Unknown(f"{len(repeated)} serials each on two or more slots: has a game update moved the item record?")
    return slots


def _stat_block(b, off, which):
    """Skip an equipment stat block (u32 flags, a u16 per flag); the second and third were empty in every recorded list."""
    mask = struct.unpack_from("<I", b, off)[0]
    if mask >> len(EQUIP_STATS):
        raise Unknown(f"equipment {which} stat bits {mask:#x}")
    return off + 4 + 2 * bin(mask).count("1")


def parse_sign(b):
    """The shop sign at the end of a 0x229 (a player in the room): its title, else None (no shop)."""
    shop = parse_shop(b)
    return None if shop is None else shop["title"]


PET_IDS = (5000000, 5001000)   # pets' item ids (a pet out sits in a 0x229 between its owner's place and the sign)


def parse_shop(b):
    """A shop owner's 0x229: {"title", "shop_id" (the shop's own number: a relisted shop gets a new one), "users"
    (visitors in it), "x", "y" (where its owner stands in the room; None when the message's layout isn't known),
    "permit" (its store permit's item id: sign_kind)}, else
    None (no shop). Checked on 2026-11-15's recording against 363 signs found on screen: the owner's x is the sign's
    click point + the room view's offset, within 1 px; y within 8 px (the screen finder's own steps)."""
    if len(b) < 70 or b[-42:-39] != b"nN\x00":
        return None
    end = len(b) - 43
    for n in range(0, 81):
        s = end - n
        if s >= 14 and struct.unpack_from("<H", b, s - 2)[0] == n:
            kind, obj, users = struct.unpack_from("<III", b, s - 14)
            if kind in (3, 4) and users < 10:
                xy = _owner_xy(b, s - 14)
                return {"title": b[s:end].decode("latin1"), "shop_id": obj, "users": users,
                        "x": xy[0] if xy else None, "y": xy[1] if xy else None,
                        "permit": struct.unpack_from("<I", b, end)[0]}
    return None


# The store permit (the item id right after the sign's title) decides how the shop looks (2026-11-23's 862 signs found
# on screen, a booth's counter seen under 11 of 608 Regular ones and 223 of 254 of the others, the rest hidden):
BALLOON_PERMITS = (5140000, 5140006)            # Regular Store Permit: a speech balloon over its owner
BOOTH_PERMITS = (5140002, 5140003, 5140005,     # Pink, Fall, Special: a booth (pink, wooden, yellow) with a counter
                 5140007)                       # Holiday (since the 2026-12-09 update): a red booth, candy-cane posts


def sign_kind(shop):
    """"balloon", "booth", or None (a permit not seen yet: Summer 5140001, Spring 5140004) for a parse_shop."""
    p = shop.get("permit")
    return "balloon" if p in BALLOON_PERMITS else "booth" if p in BOOTH_PERMITS else None


def _owner_xy(b, sign_at):
    """The owner's (x, y) before the sign block at sign_at: x, y (int16), stance, foothold, then with no pet out
    01 01 ?? 00 00 (?? 01: sitting on a chair, 2026-11-15) and 17 bytes to the sign; with a pet out, 8 flag bytes
    (01 01 ?? 01 00 00 00 00) and the pet (its item id, name, serial, place, ...). None if neither."""
    p = sign_at - 29
    if p >= 0 and b[p + 7:p + 9] == b"\x01\x01" and b[p + 10:p + 12] == b"\x00\x00":
        return struct.unpack_from("<hh", b, p)
    for p in range(sign_at - 40, max(-1, sign_at - 400), -1):
        if b[p + 7:p + 9] != b"\x01\x01" or b[p + 11:p + 15] != b"\x00\x00\x00\x00":
            continue
        pet = struct.unpack_from("<I", b, p + 15)[0]
        n = struct.unpack_from("<H", b, p + 19)[0]
        if PET_IDS[0] <= pet < PET_IDS[1] and 1 <= n <= 13 and p + 21 + n <= sign_at \
                and all(32 <= c < 127 for c in b[p + 21:p + 21 + n]):
            return struct.unpack_from("<hh", b, p)
    return None


FM_MAP = 80002000   # the Free Market Entrance's map id; room n is FM_MAP + n (95 of 95 crawls, 2026-11-15)


def channel_of(b):
    """The channel a "set field" (0x1a5) is on: its byte 10 is channel - 1, in both forms (1,524 of 1,524 set fields
    of 2026-11-15 against the crawls' channels, the Change Channel window's reads). None if it isn't there."""
    try:
        ch = struct.unpack_from("<H", b, 10)[0] + 1
    except struct.error:
        return None
    return ch if 1 <= ch <= 40 else None


def map_id(b):
    """The map a "set field" (0x1a5) goes to: at 36 in the short form (a map change), at 247 in the long one (a
    channel's first)."""
    return struct.unpack_from("<I", b, 36 if len(b) == 103 else 247)[0]


# ---------- the recording ----------

NO_DATE = bytes.fromhex("0040e0fd3b374f01")   # the game's "no date" (a FILETIME): the 8 bytes before our mesos


def _mesos_at(b):
    """Where our mesos stand in a set field that carries the character (a login or a channel change: over 1,000
    bytes; a room's is 103), by client-server's layout of the character's data (traffic/fields_s_maps.py): after the
    stats, at 272, three texts that may be there (each a flag, then u16 length and the text), a u16 and a date, an
    i32, a list of 16-byte rows and 3 more of them, the last ending in a "no date". None when the bytes don't fit."""
    if len(b) < 1000:
        return None
    try:
        off = 272
        for _ in range(3):
            off += 1 + (2 + struct.unpack_from("<H", b, off + 1)[0] if b[off] else 0)
        off += 10 + 4
        off += 4 + 16 * (max(struct.unpack_from("<i", b, off)[0], 0) + 3)
    except (struct.error, IndexError):
        return None
    return off if b[off - 8:off] == NO_DATE and len(b) >= off + 8 else None


def own_character(b):
    """(character id, name) from a set field that carries the character (over 1,000 bytes), else None: its stats start
    at 158 (the id twice, the world, the 13-byte name; :7 and :8, 2026-11-26; client-server traffic/fields_s_maps.py
    character_stat)."""
    if len(b) < 1000:
        return None
    cid, cid2 = struct.unpack_from("<II", b, 158)
    name = b[170:183].split(b"\0")[0]
    return (cid, name.decode()) if cid == cid2 and name and name.isascii() and name.isalnum() else None


def put_since(since, wait_s=0.0):
    """(tab, slot, bundles, each, price) of the first item the client put into our store after `since` (time.time()):
    its own message at the TO SELL box's OK, exactly what was listed; waits up to wait_s. None: none, or not known (no
    fresh recording, or one without the client's side)."""
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        found = [p for p in FEED.puts if p[0] / 1e9 > since]
        if found:
            return found[0][1:]
        if time.time() >= deadline:
            return None
        time.sleep(0.02)


def takeouts_since(since):
    """[(time_ns, place)] of the items the client took back out of our store after `since` (time.time()), oldest
    first: its own message, sent the moment one leaves (the server sends our store's list again only with the next item
    put in). None when not known (no fresh recording, or one without the client's side)."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return [o for o in FEED.takeouts if o[0] / 1e9 > since] if FEED.client_seen else None


MESOS_ANSWER_S = 2.0   # a buy request's mesos message within this, or the game didn't make the buy (buy_result_since)


def buy_result_since(since, wait_s=0.0):
    """Our buy on a try started at since (time.time() before the row's double-click) by the game's own messages: True
    when our client asked a shop to buy (shop_buy, u32 3) and the server's next word on our mesos was lower (every one
    of the 2,695 real buys in the traders' recordings, 11-29..12-14, had it: 0.04 s after the request at the median,
    1.3 s at most); False when the client's side is recorded and no request came by since + wait_s (2026-12-14 05:39,
    orders 5039 and 5036: the seller's shop closed under the double-click, no box, and the screen read as our mesos
    spent), or a request came and no lower mesos within MESOS_ANSWER_S of it (none of the 25 requests the game refused
    had one); None: not known (no fresh recording, the client's side or our mesos not in it): the screen decides."""
    end = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        if not FEED.client_seen:
            return None
        asks = [t for t, *_ in FEED.buys if t >= since * 1e9]
        if asks:
            log = FEED.mesos_log
            told = [v for t, v in log if t <= asks[0]][-1:] + [v for t, v in log if t > asks[0]]
            if any(b < a for a, b in zip(told, told[1:])):
                return True
            if not told:
                return None   # (our mesos never told: nothing to compare)
            if time.time() >= max(end, asks[0] / 1e9 + MESOS_ANSWER_S):
                return False
        elif time.time() >= end:
            return False
        time.sleep(0.02)


def client_recorded():
    """Whether the fresh recording keeps the client's side (a client message read): its put-in-store messages then
    tell what each OK listed."""
    try:
        return FEED is not None and FEED.fresh() and FEED.client_seen
    except OSError:
        return False


def own_store_sign():
    """Our own store by its sign in the room (shop_in_field) since the latest map load: "set up", "opened" or "gone";
    None when not known (no fresh recording, or no sign of ours seen since: the screen decides)."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return None if FEED.own_sign is None else ("gone", "set up", "opened")[FEED.own_sign[1]]


def field_mesos(b):
    """Our mesos in a set field that carries the character (_mesos_at), else None: then they aren't known from it.
    Checked 2026-11-24 on :8's 10 loads against the mesos its buys left (own stat changes), and on :6's 23."""
    off = _mesos_at(b)
    if off is None:
        return None
    m = struct.unpack_from("<q", b, off)[0]
    return m if 0 <= m < 10 ** 12 else None


INVENTORY_TABS = ("equip", "use", "setup", "etc", "cash")   # (the game's inventory kinds 1-5)
DECO_AT = -7   # the Deco tab's list among field_lists' (the second of the second group; its changes come as the
              # inventory's kind 6): :8's NX items (Chained Princess Coat, Cat Lolita Cape) there, 2026-11-26/27


def _position_list(b, off):
    """u16 position then an item, until position 0: ({position: item}, the offset after)."""
    out = {}
    while True:
        pos = struct.unpack_from("<H", b, off)[0]
        off += 2
        if not pos:
            return out, off
        out[pos], off = _item(b, off, strict=False)


def field_inventory(b):
    """Our inventory in a set field that carries the character: {"equip" | "use" | "setup" | "etc" | "cash" | "deco":
    {position (1 the first slot): [item_id, quantity]}, an Equip tab's item with its record as a third (its stats, for
    its price)}; without what's worn (the first list). The Equip tab's list: EQUIP_LIST, else EQUIP_GUESS; the Deco
    tab's: DECO_AT. None when the lists don't parse."""
    lists = field_lists(b)
    if lists is None or len(lists) < 7:
        return None
    k = EQUIP_LIST[0] if EQUIP_LIST[0] is not None else EQUIP_GUESS[0]
    out = {tab: {pos: [it["item_id"], it["qty"] or 1] for pos, it in one.items()}
           for tab, one in zip(INVENTORY_TABS[1:] + ("deco",), lists[-4:] + [lists[DECO_AT]])}
    out["equip"] = {pos: [it["item_id"], 1, it] for pos, it in lists[k].items()} if 1 <= k < len(lists) - 4 else {}
    return out


def copy_stats(it):
    """An equipment item's record (an inventory's or a shop's) as the stats the shop reader keeps for a listing
    (listing's: what equip_feed.copy_key reads), or None."""
    try:
        return listing(dict(it, bundles=1, per=1, price=0), 0)["stats"]
    except (UnknownItem, KeyError, TypeError):
        return None



# ---------- the Storage Keeper's window (storage.py; owner, 2026-12-10: "use packet data whenever possible. only fall
# back on ocr if there is no packet data"). Read on Counterfeits' trips (:8, 2026-12-09 20:31-21:06, client-server's
# full recording): 12 openings and 61 answers, every list to its last byte, equipment and stacks alike.
STORAGE_TABS = ("equip", "use", "setup", "etc", "cash", "deco")   # its lists' order (an item's kind: 1 the first)
STORAGE_MODES = {0x18: "open", 0x0D: "put", 0x09: "take"}
STORAGE_OPEN_LISTS_AT = 120   # the opening's six lists (u8 count, then the items, as an inventory's)
STORAGE_ANSWER_FLAGS_AT = 6   # an answer's tab flags, a byte each from Equip: the tab whose list follows
STORAGE_ANSWER_LIST_AT = 104


def parse_storage(b):
    """The Storage Keeper's message: {"mode": "open" (his window opened: every tab's list), "put" / "take" (an item put
    in or taken out: that tab's new list), or the mode's number (a refusal, not seen yet), "slots": the storage's size,
    "npc": his id (open), "tabs": {tab: [item (_item's), ...] in the window's order}}. Raises Unknown."""
    if len(b) < 4 or struct.unpack_from("<H", b, 0)[0] not in packet_numbers.numbers("storage"):
        raise Unknown("not a storage message")
    mode = STORAGE_MODES.get(b[2], b[2])
    if mode == "open":
        out = {"mode": mode, "npc": struct.unpack_from("<I", b, 3)[0], "slots": b[11], "tabs": {}}
        off, tabs = STORAGE_OPEN_LISTS_AT, STORAGE_TABS
    elif mode in ("put", "take"):
        out = {"mode": mode, "slots": b[3], "tabs": {}}
        off = STORAGE_ANSWER_LIST_AT
        tabs = [t for i, t in enumerate(STORAGE_TABS) if b[STORAGE_ANSWER_FLAGS_AT + i]]
    else:
        return {"mode": mode, "slots": None, "tabs": {}}
    try:
        for tab in tabs:
            n, off = b[off], off + 1
            out["tabs"][tab] = []
            for _ in range(n):
                it, off = _item(b, off, strict=False)
                out["tabs"][tab].append(it)
    except (struct.error, IndexError) as e:
        raise Unknown(f"storage list cut short: {e}") from None
    if off != len(b):
        raise Unknown(f"{len(b) - off} bytes left after the storage's lists")
    return out


def parse_storage_request(b):
    """Ours to the Storage Keeper (C storage_request): {"mode": "put", "slot", "item_id", "units"} (an inventory slot
    put in), {"mode": "take", "tab", "index" (in that tab's stored list), "units"}, {"mode": "close"}, or {"mode": n}."""
    mode = b[2] if len(b) > 2 else None
    if mode == 5 and len(b) >= 11:
        slot, item_id, units = struct.unpack_from("<HIH", b, 3)
        return {"mode": "put", "slot": slot, "item_id": item_id, "units": units}
    if mode == 4 and len(b) >= 7:
        tab, index, units = struct.unpack_from("<BBH", b, 3)
        return {"mode": "take", "tab": STORAGE_TABS[tab - 1] if 1 <= tab <= len(STORAGE_TABS) else tab, "index": index,
                "units": units}
    if mode == 8:
        return {"mode": "close"}
    return {"mode": mode}


# ---------- an NPC's shop (npc_trip.py: Henesys's Weapon Store). Read on Illusionists' buy-back, :9 2026-12-10
# 19:33-19:36 (client-server's full recording): its opening (the shop's 24 items, then 9 Buy Back rows: what we had sold
# it at 18:17 and 19:17) to its last byte, and 5 buys with their answers (tests/fixtures/npc_buyback_20261210.json).
NPC_SHOP_COUNT_AT = 21   # u16: the entries, the shop's own items first, then its Buy Back rows (the client's index order)
NPC_SHOP_ID_AT = 8       # an entry: u32 u32, the item id (u32), ...
NPC_SHOP_PRICE_AT = 36   # ... its price (u32), ...
NPC_SHOP_FLAG_AT = 156   # ... u8 1 when the item's own record follows (a Buy Back row: the copy we sold), else 0; stars
                         # and bullets (RECHARGEABLE) carry a unit price (f64) for the u16 quantity: 6 bytes later


def parse_npc_shop(b):
    """S npc_shop, an NPC's shop as it opens: [{"index": the client's number for it (a buy's request names it),
    "item_id", "price", "item": the copy's own record as _item reads it (a Buy Back row: what we sold the NPC), None for
    the shop's own items}], in the client's order: the shop's own items, then the Buy Back rows top to bottom. Raises
    Unknown on bytes that don't fit or don't end after the last entry."""
    if len(b) < NPC_SHOP_COUNT_AT + 2 or struct.unpack_from("<H", b, 0)[0] not in packet_numbers.numbers("npc_shop"):
        raise Unknown("not an NPC shop")
    n = struct.unpack_from("<H", b, NPC_SHOP_COUNT_AT)[0]
    off, out = NPC_SHOP_COUNT_AT + 2, []
    try:
        for i in range(n):
            item_id = struct.unpack_from("<I", b, off + NPC_SHOP_ID_AT)[0]
            price = struct.unpack_from("<I", b, off + NPC_SHOP_PRICE_AT)[0]
            flag = off + NPC_SHOP_FLAG_AT + (6 if item_id // 10000 in RECHARGEABLE else 0)
            off, item = flag + 1, None
            if b[flag] == 1:
                item, off = _item(b, off)
                if item["item_id"] != item_id:
                    raise Unknown(f"entry {i}: its record is item {item['item_id']}, not {item_id}")
            elif b[flag] != 0:
                raise Unknown(f"entry {i}: {b[flag]} where a record's flag is")
            out.append({"index": i, "item_id": item_id, "price": price, "item": item})
    except (struct.error, IndexError) as e:
        raise Unknown(f"NPC shop cut short: {e}") from None
    if off != len(b):
        raise Unknown(f"{len(b) - off} bytes left after the NPC shop's {n} entries")
    return out


def parse_npc_shop_request(b):
    """Ours to an NPC's shop (C npc_shop_request): {"mode": "buy", "index" (parse_npc_shop's), "item_id", "units"},
    {"mode": "sell", "position" (the inventory's, from 1), "item_id", "units"}, {"mode": "leave"}, or {"mode": n}."""
    mode = b[2] if len(b) > 2 else None
    if mode in (0, 1) and len(b) >= 11:
        at, item_id, units = struct.unpack_from("<HIH", b, 3)
        return {"mode": "buy" if mode == 0 else "sell", "index" if mode == 0 else "position": at, "item_id": item_id,
                "units": units}
    if mode == 3:
        return {"mode": "leave"}
    return {"mode": mode}

def apply_inventory_ops(inv, b):
    """An inventory message's changes made to inv (field_inventory's dict), in place: after the header (9 bytes: the
    count of changes an i32 at 4) each change is u8 type, u8 tab (1 Equip .. 5 Cash, 6 Deco), u16 position, then: type 0 (a
    new slot) the item's record; type 1 (a stack's new count) u16; type 2 (moved) i16 its new position; type 3 (the slot
    emptied) nothing. Seen 2026-11-24/25:
    12 buys, 7 new slots and 5 counts; 11 slots emptied as their stacks went into our store. The Equip tab (tab 1) is
    read the same; none seen yet (equipment bought since 2026-11-25). True when every change was understood and made;
    False (another type, bytes left over): the inventory isn't known until the next set field with the character."""
    try:
        n, off = struct.unpack_from("<i", b, 4)[0], 9
        for _ in range(n):
            kind, tab, pos = b[off], b[off + 1], struct.unpack_from("<H", b, off + 2)[0]
            off += 4
            if not 1 <= tab <= 6:
                return False
            slots = inv[(INVENTORY_TABS + ("deco",))[tab - 1]]
            if kind == 0:
                it, off = _item(b, off, strict=False)
                slots[pos] = [it["item_id"], it["qty"] or 1] + ([it] if tab == 1 else [])   # (equipment: its record too)
            elif kind == 1:
                slots[pos][1] = struct.unpack_from("<H", b, off)[0]
                off += 2
            elif kind == 3:
                del slots[pos]
            elif kind == 2:   # (moved within the tab, i16 its new position: what was there swaps into the old one; to
                new = struct.unpack_from("<h", b, off)[0]   #  or from a worn place, < 1: not followed. 2026-11-28 08:47, an
                off += 2                                     #  item put back after a store drop that missed)
                if not 1 <= pos < 0x8000 or new < 1:
                    return False
                here, there = slots.pop(pos, None), slots.pop(new, None)
                if here is not None:
                    slots[new] = here
                if there is not None:
                    slots[pos] = there
    except (Unknown, struct.error, IndexError, KeyError):
        return False
    return off == len(b)


def field_lists(b):
    """Every item list of the character's data, in the message's order (after the mesos: a list of 20-byte rows, the
    6 slot limits, 2 bytes; what's worn: a flag, a list, one more when the flag is 0, then 3 lists; the same again
    with 2 lists; then the Use, Setup, Etc and Cash tabs). None when the bytes don't fit."""
    off = _mesos_at(b)
    if off is None:
        return None
    try:
        off += 8
        off += 4 + 20 * max(struct.unpack_from("<i", b, off)[0], 0)
        off += 12 + 2
        lists = []
        for more in (3, 2):
            flag = b[off]
            off += 1
            for _ in range(1 + (not flag) + more):
                one, off = _position_list(b, off)
                lists.append(one)
        for _ in range(4):
            one, off = _position_list(b, off)
            lists.append(one)
    except (Unknown, struct.error, IndexError):
        return None
    return lists


EQUIP_GUESS = [1]     # the Equip tab's list among field_lists': the one after what's worn (:8, 2026-11-25 10:53: its
                      # first piece bought, Red China Pants, into the Equip tab's first slot, was in that list at the
                      # next channel change; the first list is what's worn: positions 5, 6, 7, 11 on :7 and :8)
EQUIP_LIST = [None]   # ... where it was found instead, should a piece we were sent show up in another list
                      # (Feed._take; None: EQUIP_GUESS. It found the list above from a first guess of the third.)


def learn_equip_list(lists, held):
    """The index of the list (after what's worn, before the Use tab's) holding every equipment item of held
    ({position: [item_id, ...]}: what the inventory's own messages put in the Equip tab) at its position; None when no
    list does, or held is empty."""
    for k in range(1, len(lists) - 4):
        if held and all(pos in lists[k] and lists[k][pos]["item_id"] == v[0] for pos, v in held.items()):
            return k
    return None


def stat_mesos(b):
    """Our mesos in an own stat change that changes only them (the stats' flags, u32 at 5: 0x40000; then the mesos,
    i64): the server sends one after every buy, sale, gift or drop. None for any other stat change."""
    if len(b) >= 17 and struct.unpack_from("<I", b, 5)[0] == 0x40000:
        return struct.unpack_from("<q", b, 9)[0]
    return None


class Feed:
    """Follows the client-server recordings: shops opened (header, list) and the current room's signs.

    Every recording written to in the last ACTIVE_S is followed, each from where it was left: when the capture is
    restarted while the game is connected, the old proxy keeps the game's open connections (and writes them to its
    file) until they close while the new one takes the new connections (2026-11-15 20:49: following only the newest
    file, every shop of the room was read from the screen until the next channel change, and a switch back to the
    older file read it again from its start). A recording first seen is read from its start when small (a new
    capture), else from its last TAIL_BYTES."""

    def __init__(self, folder):
        self.folder = folder
        self.files = {}            # path -> [handle, rest of a cut line]
        self.opens = []            # (time_ns, header body, list body), oldest first
        self.used = set()          # the time_ns of the opens a scan took (a late window is never one of them)
        self.pending = {}          # per (recording, connection): a header waiting for its list
        self.room_at, self.signs = None, {}   # the last "set field" and the shops in it: {owner's account: parse_shop}
        self.left = (None, {})     # the map before it and its shops up to our leaving it (left_room_shops)
        self.sign_of = {}                     # {owner's character id: account} of those, for the player leaving
        self.gone_shops = []       # shops that went while we were in their room (their sign gone, or their owner left the
                                   # map): (time_ns, owner's account, shop number), oldest first, the last GONE_KEEP
        self.map = None            # that set field's map id (None: not read)
        self.channel = None        # ... and the channel it's on (its byte 10: channel - 1)
        self.player_at = None      # when the last player in the room came (0x229), time_ns
        self.refused_at = None     # the last "can't change channel now" (0x1b4, ~5 ms after the request), time_ns
        self.login_at = None       # the last connection to the login server (packet_proxy's "login_server"), time_ns
        self.portal_at, self.portal = None, None   # the client's last "enter portal" (C 0xd3), time_ns, and its name
        self.moved = None          # (time_ns, x, y, foothold) of our last move message (C 0xdb) on this map: own_move
        self.visits = []           # the client's shop visits (C 0x181 action 2): (time_ns, object id), oldest first
        self.visits_seen = False   # one recorded: the recording has the client's visits (else no visit says nothing)
        self.leaves = []           # the client's leaving a shop (C 0x181 action 3: sent as its window closes), time_ns
        self.mesos = None          # (time_ns, our mesos) as the server last told them: field_mesos, stat_mesos
        self.mesos_log = []        # (time_ns, our mesos) each time told, the last 50: a buy's drop (buy_result_since)
        self.inventory = None      # our inventory by the server (field_inventory, then every change made to it:
                                   # apply_inventory_ops); None: not known
        self.inventory_op_at = None   # the last inventory message of any kind (an empty one comes every minute): while
                                      # they come, the recording has the changes and the inventory is current
        self.buys = []             # the client's buys in a shop (C shop_buy): (time_ns, slot index, quantity, price)
        self.puts = []             # the client's items put into our store (C shop_buy action 2, at the TO SELL box's OK):
                                   # (time_ns, tab, slot, bundles, each, price)
        self.client_seen = False   # a client message read: the recording keeps the client's side
        self.takeouts = []         # the client's items taken back out of our store (C shop_buy action 1, at once): (time_ns,
                                   # its place in the store's list, 0 the first)
        self.item_list = None      # (time_ns, body) of the newest shop item list (a shop opened, or our own store's)
        self.sold_list = None      # (time_ns, body) of our own store's newest SOLD ITEMS list
        self.gains = []            # the server's inventory messages: (time_ns, body); after a buy the item bought is in
                                   # it (54 bytes, its id inside); an empty one (9 bytes) comes every minute
        self.closes = []           # the server's closing it (the mini-room result, action 3), time_ns: until then the
                                   # game ignores a click on another shop (2026-11-23: 0.18-0.91 s after the leave)
        self.me = None             # (character id, name) of ours, from the character's data (own_character)
        self.own_sign = None       # (time_ns, 0 gone / 1 set up / 2 open) of our own store's sign since the latest map
                                   # load (shop_in_field); None: none seen since (not known)
        self.entered = None        # (time_ns, others in it) of the last shop we entered: shop_people less its owner
                                   # and us; None others: not read
        self.joins = []            # someone coming into the shop we're in (mini_room_member action 0), time_ns
        self.visitors = None       # (time_ns, how many are in the shop we're in besides its slot 0 (in ours: the
                                   # visitors) by its member list, less one at each leaving; None: not read)
        self.people = {}           # name -> what the game said about that player (person: buyer profiles)
        self.refusals = []         # the server's refusal of a visit (the mini-room result, action 2, result not 0; no
                                   # item list follows): (time_ns, code); FULL is "the room is full"
        self.storage = None        # the Storage Keeper's lists as he last told them: {"slots", "tabs": {tab: [item]},
                                   # "opened_at", "at"} (time_ns; an answer replaces its tab's list); None: not told
        self.storage_msgs = []     # his messages (parse_storage): (time_ns, message), oldest first
        self.storage_requests = [] # ours to him (parse_storage_request): (time_ns, request), oldest first
        self.npc_shop = None       # (time_ns, parse_npc_shop) of the last NPC shop opened; None: none read
        self.npc_requests = []     # ours to an NPC's shop (parse_npc_shop_request): (time_ns, request), oldest first
        self.npc_results = []      # its answers (S npc_shop_result): (time_ns, the body after the number, hex)
        self.numbers = None        # the latest connection's build's set (packet_numbers.SETS); None: by the time
        self.unknown_at, self.unknown_why = None, None   # the last "numbers not known" (an unknown build, or messages
                                                         # that don't fit), time_ns, and why

    def active(self):
        """The recordings written to in the last ACTIVE_S, newest last."""
        now, out = time.time(), []
        for f in glob.glob(os.path.join(self.folder, "proxy-*.jsonl")):
            if f.endswith("-decoded.jsonl"):
                continue
            try:
                mtime = os.path.getmtime(f)
            except OSError:
                continue   # (renamed or removed meanwhile)
            if now - mtime < ACTIVE_S:
                out.append((mtime, f))
        return [f for _, f in sorted(out)]

    def newest(self):
        files = self.active()
        return files[-1] if files else None

    def fresh(self):
        """The proxy is recording, and the numbers its messages are read by are known (numbers_ok)."""
        path = self.newest()
        if path is None or time.time() - os.path.getmtime(path) >= FRESH_S:
            return False
        if self.unknown_at is not None:
            self.poll()   # (the readers poll only when fresh: a set field of known numbers may have come since)
            if self is FEED and not self.numbers_ok():
                packet_numbers.follow(lambda: not self.numbers_ok())   # (a buyer/seller between two orders too)
        return self.numbers_ok()

    def numbers_ok(self):
        """False after a "numbers not known" with no set field of known numbers since."""
        return self.unknown_at is None or (self.room_at is not None and self.room_at > self.unknown_at)

    def poll(self):
        paths = self.active()
        for path in list(self.files):
            if path not in paths:   # (quiet for ACTIVE_S, or gone: let it go)
                self.files.pop(path)[0].close()
        for path in paths:
            if path not in self.files:
                handle = open(path, "rb")
                size = os.path.getsize(path)
                if size > TAIL_BYTES:
                    handle.seek(size - TAIL_BYTES)
                    handle.readline()   # (the first line read may be cut: skipped)
                self.files[path] = [handle, b""]
        for path, entry in self.files.items():
            data = entry[1] + entry[0].read()
            lines = data.split(b"\n")
            entry[1] = lines.pop()
            for line in lines:
                if not any(k in line for k in LINE_KEYS):   # (most lines are raw data: not parsed at all)
                    continue
                try:
                    self._take(json.loads(line), path)
                except BAD_LINE:
                    continue   # (a line cut or garbled: never stops the crawl)

    def _unknown(self, t, why):
        if t >= (self.unknown_at or 0):
            self.unknown_at, self.unknown_why = t, why

    def _take(self, r, path=None):
        kind = r.get("kind")
        if kind == "login_server":
            self.login_at = max(r["time_ns"], self.login_at or 0)
            return
        if kind == "build":
            packet_numbers.refresh()   # (the proxy may have taken new numbers while we run)
            _name_tables()
            known = r.get("known") and r.get("numbers") in _MSG_NAMES
            self.numbers = next(s for s in packet_numbers.SETS if s["name"] == r["numbers"]) if known else None
            # (no build at all: the game's file wasn't there or was being written, the launcher's connection while it
            #  downloads the game; nothing known either way. A display's first start after its install raised the alert
            #  "build None" on Mini-2 :6 and HOME-1 :5, 2026-12-03, while the game's own connections had the known build)
            if not known and r.get("build") is not None:
                self._unknown(r["time_ns"], f"the game's build {r.get('build')} isn't in packet_numbers.py (a game "
                                            "update renumbers the messages)")
            return
        if kind == "numbers_unknown":
            self._unknown(r["time_ns"], r.get("why") or "the messages don't fit the build's numbers")
            return
        if kind != "message":
            return
        t = r["time_ns"]
        server_names, client_names = _MSG_NAMES[(self.numbers or packet_numbers.for_time(t))["name"]]
        if r.get("direction") == "client_to_server":
            self.client_seen = True
            cname = client_names.get(int(r["opcode"], 16))
            if cname == "mini_room_action":
                b = bytes.fromhex(r["body_hex"])   # (the wire opcode, u32 action, u32 the shop's object id)
                if len(b) >= 10 and struct.unpack_from("<I", b, 2)[0] == 2:
                    self.visits.append((t, struct.unpack_from("<I", b, 6)[0]))
                    del self.visits[:-50]
                    self.visits_seen = True
                elif len(b) >= 6 and struct.unpack_from("<I", b, 2)[0] == 3:
                    self.leaves.append(t)
                    del self.leaves[:-50]
                return
            if cname == "shop_buy":
                b = bytes.fromhex(r["body_hex"])   # (the wire opcode, u32 3, u8 slot index, u16 quantity, i64 price, u32)
                # (the same message with u32 2 puts an item into our own store: u8 tab, u16 position, u16 bundles, u16
                #  each, i64 price; with u32 0, 6 bytes, opens it: our store's set-up on :8, 2026-11-25)
                if len(b) >= 17 and struct.unpack_from("<I", b, 2)[0] == 3:
                    self.buys.append((t,) + struct.unpack_from("<BHq", b, 6))
                    del self.buys[:-20]
                elif len(b) >= 21 and struct.unpack_from("<I", b, 2)[0] == 2:   # (checked on :8's 11 listings, 07:06)
                    self.puts.append((t,) + struct.unpack_from("<BHHHq", b, 6))
                    del self.puts[:-50]
                elif len(b) >= 8 and struct.unpack_from("<I", b, 2)[0] == 1:   # (u16 the place: 11, the 12th, :8 08:47:45)
                    self.takeouts.append((t, struct.unpack_from("<H", b, 6)[0]))
                    del self.takeouts[:-50]
                return
            if cname == "storage_request":
                self.storage_requests.append((t, parse_storage_request(bytes.fromhex(r["body_hex"]))))
                del self.storage_requests[:-100]
                return
            if cname == "npc_shop_request":
                self.npc_requests.append((t, parse_npc_shop_request(bytes.fromhex(r["body_hex"]))))
                del self.npc_requests[:-100]
                return
            if cname == "move":
                b = bytes.fromhex(r["body_hex"])
                if len(b) >= 26 and (self.room_at is None or t > self.room_at):
                    self.moved = (t,) + own_move(b)
                return
            if cname == "enter_portal":
                name = portal_name(bytes.fromhex(r["body_hex"]))
                if name is not None and t > (self.portal_at or 0):
                    self.portal_at, self.portal = t, name
            return
        if r.get("direction") != "server_to_client":
            return
        body, op, conn = bytes.fromhex(r["body_hex"]), server_names.get(int(r["opcode"], 16)), (path, r.get("conn"))
        layout = (self.numbers or packet_numbers.for_time(t))["layout"]
        if op == "npc_shop":
            try:
                self.npc_shop = (t, parse_npc_shop(body))
            except Unknown:
                pass
            return
        if op == "npc_shop_result":
            self.npc_results.append((t, body[2:].hex()))
            del self.npc_results[:-100]
            return
        if op == "storage":
            try:
                m = parse_storage(body)
            except Unknown:
                return
            self.storage_msgs.append((t, m))
            del self.storage_msgs[:-100]
            if m["mode"] == "open":
                self.storage = {"slots": m["slots"], "tabs": m["tabs"], "opened_at": t, "at": t}
            elif m["tabs"] and self.storage is not None and t >= self.storage["at"]:
                self.storage["tabs"].update(m["tabs"])
                self.storage.update(slots=m["slots"], at=t)
            return
        if op == "set_field":
            if self.room_at is not None and t < self.room_at:
                return   # (an older map load, from another recording read after: not the current room)
            self.left = (self.map, self.signs)
            self.room_at, self.signs, self.sign_of, self.moved, self.own_sign = t, {}, {}, None, None
            self.me = own_character(body) or self.me
            try:
                self.map = map_id(body)
            except struct.error:
                self.map = None
            self.channel = channel_of(body)
            self._mesos(t, field_mesos(body))
            if len(body) >= 1000:   # (the character's data: the inventory whole, as it stands now)
                held = (self.inventory or {}).get("equip") or {}
                self.inventory = field_inventory(body)
                # (the Equip tab's list is a guess until an equipment item we hold, known from the inventory's own
                #  messages, is found in the character's data: in another list, that list from then on)
                if held and self.inventory is not None and any(
                        (self.inventory["equip"].get(pos) or [None])[0] != v[0] for pos, v in held.items()):
                    k = learn_equip_list(field_lists(body), held)
                    if k is not None and k != (EQUIP_LIST[0] if EQUIP_LIST[0] is not None else EQUIP_GUESS[0]):
                        EQUIP_LIST[0] = k
                        self.inventory = field_inventory(body)
        elif op in ("user_enter_field", "user_leave_field") and self.room_at is not None and t < self.room_at:
            return   # (a player of a room left before)
        elif op == "user_enter_field":
            self.player_at = t
            got = entered_player(body)
            if got:
                self._note_person(got[0], got[1], t)
            shop = parse_shop(body)
            if shop is not None:
                # (kept by the owner's account number, which the shop's header has as seller_id: known_shops and the
                #  scan's check of whose sign it is compare the two; the player leaving names only the character)
                account = struct.unpack_from("<I", body, layout["enter_account_at"])[0]
                self.signs[account] = shop
                self.sign_of[struct.unpack_from("<I", body, layout["enter_character_at"])[0]] = account
        elif op == "user_leave_field":
            account = self.sign_of.pop(struct.unpack_from("<I", body, layout["leave_character_at"])[0], None)
            gone = self.signs.pop(account, None)
            if gone is not None:   # (a shop's owner leaving the map takes the shop: gone)
                self._shop_gone(t, account, gone)
        elif op == "shop_in_field" and len(body) >= 24 and (self.room_at is None or t >= self.room_at):
            # (a sign set up, opened, changed or gone while we're in the room: u32 character id, room kind 3 or 0 (gone,
            #  all zero after), the shop's number, its state 1 set up / 2 open; client-server s-shops.md)
            char, kind, obj, state = struct.unpack_from("<IIII", body, 2)
            if kind not in (0, 3) or state > 2:
                return   # (not the layout known: ignored)
            if self.me and char == self.me[0]:
                self.own_sign = (t, state if kind else 0)
            account = self.sign_of.get(char)
            if account in self.signs:
                if kind:
                    self.signs[account] = dict(self.signs[account], shop_id=obj, users=state)
                else:
                    self._shop_gone(t, account, self.signs.pop(account))
        elif op == "change_channel_refused":
            self.refused_at = max(t, self.refused_at or 0)
        elif op == "own_stat_changed":
            self._mesos(t, stat_mesos(body))
        elif op == "inventory_operation":
            self.gains.append((t, body))
            self.inventory_op_at = t
            if len(body) > 9 and self.inventory is not None and not apply_inventory_ops(self.inventory, body):
                self.inventory = None
            del self.gains[:-20]
        elif op == "shop_header":
            refused = len(body) >= 10 and body[2] == 2 and struct.unpack_from("<I", body, 6)[0] != 0
            self.pending[conn] = (t, body) if len(body) > 2 and body[2] == 2 and not refused else None
            if self.pending[conn] and t >= (self.entered or (0,))[0]:
                try:
                    self.entered = (t, shop_people(body) - 2)   # (the others in it: its owner and we not counted)
                except Unknown:
                    self.entered = (t, None)
            if refused:
                self.refusals.append((t, struct.unpack_from("<I", body, 6)[0]))
                del self.refusals[:-50]
            if len(body) > 2 and body[2] == 3:   # (the server's close of the shop the client left: action 3)
                self.closes.append(t)
                del self.closes[:-50]
        elif op == "mini_room_member" and len(body) >= 6 and body[2:6] == bytes(4):
            self.joins.append(t)   # (action 0, the member list: someone came into the shop we're in; s-shops.md)
            del self.joins[:-50]
            try:
                members = shop_members(body)
                for name, p in members.items():
                    self._note_person(name, p, t)
                self.visitors = (t, len(members) - 1)
            except Unknown:
                self.visitors = (t, None)
        elif op == "mini_room_member" and len(body) >= 10 and struct.unpack_from("<I", body, 2)[0] == 3:
            n = (self.visitors or (t, 0))[1]   # (action 3, u32 its slot: one left; :8's store 2026-12-05 06:19-06:20)
            self.visitors = (t, None if n is None else max(0, n - 1))
        elif op == "shop_item_list":
            # (the newest list, a visited shop's or our own store's: the server sends ours whole again after each item
            #  put in; u32 0 after the opcode: with u32 1 it is another message, 24 bytes when a store is set up)
            if len(body) >= 6 and body[2:6] == bytes(4) and t >= (self.item_list or (0,))[0]:
                self.item_list = (t, body)
            if len(body) >= 24 and body[2:6] == b"\x01\x00\x00\x00" and t >= (self.sold_list or (0,))[0]:
                self.sold_list = (t, body)   # (our own store's SOLD ITEMS list: parse_sold)
            if self.pending.get(conn):
                self.opens.append((self.pending[conn][0], self.pending[conn][1], body))
                self.pending[conn] = None
                self.opens.sort(key=lambda o: o[0])
                del self.opens[:-20]

    def _mesos(self, t, value):
        if value is not None and (self.mesos is None or t >= self.mesos[0]):
            self.mesos = (t, value)
            self.mesos_log.append((t, value))
            del self.mesos_log[:-50]

    def alone_in_shop(self):
        """True when the shop we entered last held nobody but its owner and us, and nobody has come in since; False
        when someone was or came in, or it isn't known (owner, 2026-11-28: a buy order's buy a touch slower only
        then)."""
        self.poll()
        return bool(self.entered and self.entered[1] == 0 and not any(j >= self.entered[0] for j in self.joins))

    def visit_since(self, since_ns, wait_s):
        """The client's shop visits (C 0x181 action 2) sent after since_ns: waits up to wait_s for the first. A double-click
        that reaches a shop's sign sends one within a frame; none means the click missed it (2026-11-23: top-row signs
        with a 2-3 px strip showing)."""
        deadline = time.time() + wait_s
        while True:
            self.poll()
            found = [v for v in self.visits if v[0] >= since_ns]
            if found or time.time() >= deadline:
                return found
            time.sleep(0.02)

    def _note_person(self, name, fields, t):
        p = self.people.pop(name, {})
        p.update(fields, seen_at=t)
        self.people[name] = p   # (the newest last: the oldest dropped first)
        while len(self.people) > PEOPLE_MAX:
            self.people.pop(next(iter(self.people)))

    def _shop_gone(self, t, account, shop):
        self.gone_shops.append((t, account, (shop or {}).get("shop_id")))
        del self.gone_shops[:-GONE_KEEP]

    def gone_since(self, account, since_ns):
        """When the shop of this owner's account went from the room we were in at or after since_ns (time_ns; the
        packets: its sign gone, or its owner left the map), else None. Only while we were in its room: once we leave,
        nothing more is heard of it."""
        self.poll()
        return min((t for t, a, _ in self.gone_shops if a == account and t >= since_ns), default=None)

    def left_since(self, since_ns, wait_s):
        """The client's leaving a shop (C 0x181 action 3) after since_ns: waits up to wait_s. The client sends it as the
        shop's window closes (Esc), so it confirms the close without a screenshot."""
        deadline = time.time() + wait_s
        while True:
            self.poll()
            found = [t for t in self.leaves if t >= since_ns]
            if found or time.time() >= deadline:
                return found
            time.sleep(0.01)

    def closed_since(self, since_ns, wait_s):
        """The server's closing of a shop (the mini-room result, action 3) after since_ns: waits up to wait_s."""
        deadline = time.time() + wait_s
        while True:
            self.poll()
            found = [t for t in self.closes if t >= since_ns]
            if found or time.time() >= deadline:
                return found
            time.sleep(0.01)

    def opened_since(self, since_ns, wait_s):
        """The shops opened after since_ns: waits up to wait_s for the first, or for the server's refusal of a visit
        (refused_since: then no shop opens)."""
        deadline = time.time() + wait_s
        while True:
            self.poll()
            found = [o for o in self.opens if o[0] >= since_ns]
            if found or time.time() >= deadline or self.refused_since(since_ns):
                return found
            time.sleep(0.05)

    def refused_since(self, since_ns):
        """The codes of the server's refusals of a visit after since_ns (no waiting). FULL: the shop is full; 27: the
        same both tries, like full; 7: a visit sent while a shop was already open; 8: once, then it opened (packet
        recordings 2026-11-18..26: 58, 8, 59, 6)."""
        return [c for t, c in self.refusals if t >= since_ns]


FULL = 18   # the mini-room result's code for "The room is full." (2026-11-26 05:41:02, logged "full" from its box)
FEED = None


def start(log=print):
    """At the start of a crawl: follow the recording when packet reading is on and the proxy is running."""
    global FEED
    if not _setting("packet_shops", True):
        FEED = None
        return None
    folder = os.path.expanduser(_setting("packet_capture_dir", os.path.join(ROOT, "captures", "packets")))
    try:
        feed = FEED if FEED is not None and FEED.folder == folder else Feed(folder)
        if feed.newest() is None or time.time() - os.path.getmtime(feed.newest()) >= FRESH_S:
            log("  shops are read from the screen (no fresh client-server recording in " + folder + ")")
            FEED = None
            return None
        feed.poll()
        if not feed.numbers_ok():
            why = f"{feed.unknown_why}: shops, rooms and channels are read from the screen; tools/remap_packets.py " \
                  "finds the new numbers, packet_numbers.py takes them"
            log(f"  {why}")
            alerts.record("packet_numbers", why)
            packet_numbers.follow(lambda: not feed.numbers_ok())   # (GitHub's numbers, once it has them: no restart)
            FEED = feed   # (kept: its readers say "not known" until a set field of known numbers comes)
            return None
    except OSError as e:
        log(f"  shops are read from the screen (the recording can't be read: {e})")
        FEED = None
        return None
    FEED = feed
    return FEED



CS_CAPTURES = os.path.join(os.path.expanduser(os.environ.get("MM_CS_DIR") or "~/client-server"), "captures")


class DisplayFeed(Feed):
    """client-server's full recording of this display (linux/packet_redirect.sh: every message both ways, in the same
    line format): the messages MapleMarket's own recording doesn't keep, e.g. the Storage Keeper's while its proxy runs
    from before their numbers were named (a proxy keeps the numbers it started with)."""

    def __init__(self, display):
        super().__init__(CS_CAPTURES)
        self.display = display

    def active(self):
        now, out = time.time(), []
        for f in glob.glob(os.path.join(self.folder, f"sandbox-{self.display}-*.jsonl")):
            try:
                mtime = os.path.getmtime(f)
            except OSError:
                continue
            if now - mtime < ACTIVE_S:
                out.append((mtime, f))
        return [f for _, f in sorted(out)]


_display_feed = {}


def display_feed():
    """This display's client-server recording (DisplayFeed), or None: none written to lately (no client-server here,
    MM_NO_CS_CAPTURE, or not on a nested display)."""
    d = (os.environ.get("MM_DISPLAY") or os.environ.get("DISPLAY") or "").lstrip(":").split(".")[0]
    if not d.isdigit():
        return None
    f = _display_feed.get(d) or _display_feed.setdefault(d, DisplayFeed(d))
    return f if f.newest() else None

def npc_shop_since(since_ns):
    """(feed, time_ns, parse_npc_shop) of the NPC shop opened at or after since_ns, from MapleMarket's recording or
    client-server's full one of this display (a proxy keeps the numbers it started with: one from before they were named
    has none of it), the newest; None: none read. Its feed then has our requests to it and its answers."""
    if FEED is None:
        start(lambda *_: None)
    best = None
    for f in (FEED, display_feed()):
        if f is None:
            continue
        try:
            if f.fresh():
                f.poll()
        except OSError:
            continue
        if f.npc_shop and f.npc_shop[0] >= since_ns and (best is None or f.npc_shop[0] > best[1]):
            best = (f, f.npc_shop[0], f.npc_shop[1])
    return best


def mesos_now():
    """(time_ns, our mesos) as the game server last told them (the character's data at a login or channel change, and
    every change after), or None: no fresh recording, or not told in what it holds."""
    if FEED is None:
        start(lambda *_: None)
    if FEED is None or not FEED.fresh():
        return None
    try:
        FEED.poll()
    except OSError:
        return None
    return FEED.mesos


INVENTORY_LIVE_S = 150   # the inventory is current while its messages are recorded: the minute's empty one this recent


def inventory_now():
    """Our inventory as the game server told it (Feed.inventory: the character's data at the last login or channel
    change and every change since), or None: no fresh recording, not parsed, or the recording doesn't keep the
    inventory's messages (a proxy started before 2026-11-25's numbers: then it can't be told current)."""
    if FEED is None:
        start(lambda *_: None)
    if FEED is None or not FEED.fresh():
        return None
    try:
        FEED.poll()
    except OSError:
        return None
    if FEED.inventory is None or FEED.inventory_op_at is None or time.time() - FEED.inventory_op_at / 1e9 > INVENTORY_LIVE_S:
        return None
    return FEED.inventory


def parse_sold(b):
    """Our own store's SOLD ITEMS list (the item list's message with u32 1 after the opcode; sent when the store is set
    up, 24 bytes with nothing sold, and whole again at every sale; :8's first store, 2026-11-25, 5 sales):
    [{buyer, slot, item_id, units, paid, fee}], the oldest sale first. After the opcode and the u32: i64 mesos paid in
    all, i64 the fee in all, u16 the sales, then a sale: the buyer's name, u16 the listing's place in the store (from
    0), u32 item id, u16 units, i64 paid, i64 the fee (the seller gets paid less the fee, at once)."""
    n, off, rows = struct.unpack_from("<H", b, 22)[0], 24, []
    for _ in range(n):
        buyer, off = _string(b, off)
        slot, item_id, units, paid, fee = struct.unpack_from("<HIHqq", b, off)
        off += 24
        rows.append({"buyer": buyer, "slot": slot, "item_id": item_id, "units": units, "paid": paid, "fee": fee})
    if off != len(b):
        raise Unknown("the sold list's bytes don't fit")
    return rows


def store_sold():
    """(time_ns, parse_sold's rows) of our own store's newest SOLD ITEMS list in the recording, or None (none recorded,
    or it doesn't read)."""
    f = FEED
    if f is None:
        return None
    f.poll()
    if f.sold_list is None:
        return None
    try:
        return f.sold_list[0], parse_sold(f.sold_list[1])
    except (Unknown, struct.error, IndexError):
        return None


def store_empty_since(since):
    """Since when (time.time()) our own store, set up at `since`, has had nobody in it, by the game server's member
    messages (a list as someone comes in, its slot as one leaves); None while someone is in it, or not known (no fresh
    recording, a list that doesn't read)."""
    f = FEED
    if f is None or not f.fresh():
        return None
    f.poll()
    if f.visitors is None or f.visitors[0] < since * 1e9:
        return since
    return f.visitors[0] / 1e9 if f.visitors[1] == 0 else None


def store_crowded_since(since):
    """Since when (time.time()) our own store, set up at `since`, has been full (3 visitors, every spot taken) with nobody
    coming, going or buying (a sale resends its list): None when it isn't full, or not known. Owner, 2026-12-18: "if 3
    people are in the store and they stay in the store and don't buy anything for 5min or longer ... you close the store
    and go somewhere else"."""
    f = FEED
    if f is None or not f.fresh():
        return None
    f.poll()
    if f.visitors is None or f.visitors[1] is None or f.visitors[1] < 3 or f.visitors[0] < since * 1e9:
        return None
    return max(f.visitors[0], (f.item_list or (0,))[0]) / 1e9


def store_list(since):
    """Our own store's listings as the game server last listed them at or after `since` (it sends the whole list again
    after each item put in): [(item_id, units, price each)], or None (no such message recorded, or it doesn't read:
    the screen decides)."""
    f = FEED
    if f is None:
        return None
    f.poll()
    if f.item_list is None or f.item_list[0] < since * 1e9:
        return None
    try:
        return [(it["item_id"], it["bundles"] * it["per"], it["price"]) for it in parse_items(f.item_list[1])]
    except (Unknown, struct.error, IndexError):
        return None


def store_slots(since):
    """Our own store's slots as the game server last listed them at or after `since`, in its order (a sale's slot in
    the SOLD ITEMS list is its place here): [(item_id, price each, the copy's serial or None)], or None (no such
    message recorded, or it doesn't read)."""
    f = FEED
    if f is None:
        return None
    f.poll()
    if f.item_list is None or f.item_list[0] < since * 1e9:
        return None
    try:
        return [(it["item_id"], it["price"], it.get("serial")) for it in parse_items(f.item_list[1])]
    except (Unknown, struct.error, IndexError):
        return None


def order_slot(since, order, newest=False):
    """A buy order's offer in the shop opened since (time.time() before the click on its sign), by the server's list:
    (slot index, items left there): the order's slot while it holds the offer with items left, else another slot that
    does (never for equipment: another slot is another copy), else the sold one (0 left); False: another seller's shop, or no such offer in it; None: no server data (no
    fresh recording, no single shop opened, an item not known): the screen decides. newest: by the server's newest list
    of the shop open now, sent at or after since (it sends it whole again after every change, a buy included), no
    waiting."""
    if FEED is None or not FEED.fresh():
        return None
    try:
        if newest:
            FEED.poll()
            if FEED.item_list is None or FEED.item_list[0] < since * 1e9:
                return None
            slots = parse_items(FEED.item_list[1])
        else:
            opens = FEED.opened_since(int(since * 1e9), WAIT_S)
            if len(opens) != 1:
                return None
            header, slots = parse_header(opens[0][1]), parse_items(opens[0][2])
            if header["seller"] != order["seller"]:
                return False
        its = [listing(slots[k], k) for k in [order["slot"] - 1] + list(range(len(slots)))
               if 0 <= k < len(slots) and (slots[k]["item_id"], slots[k]["price"]) == (order["item_id"], order["price"])]
    except (OSError, Unknown, *BAD_LINE):
        return None
    its = [it for it in its if it["bundle_size"] == order["bundle_size"]]
    if any(slots[it["position"]]["kind"] == 1 for it in its):
        # (equipment: each copy has its own stats, and the order is for the one in its slot: never another copy of the
        #  item at that price; owner, 2026-11-25: equipment bought)
        its = [it for it in its if it["position"] == order["slot"] - 1]
        if order.get("serial"):   # (and that copy: another one put in its slot at its price is another copy)
            its = [it for it in its if it.get("serial") in (None, order["serial"])]
    if not its:
        return False
    it = next((i for i in its if not i["sold"]), its[0])
    return it["position"], it["quantity"]


def left_in_shop(order):
    """Items left of a buy order's offer in the shop open now, by the server's newest list of it; None: not known (no
    fresh recording, another seller's shop). For the quantity about to be typed (buyer.Stock)."""
    if FEED is None or not FEED.fresh():
        return None
    try:
        FEED.poll()
        if not FEED.opens or parse_header(FEED.opens[-1][1])["seller"] != order["seller"]:
            return None
    except (OSError, Unknown, *BAD_LINE):
        return None
    got = order_slot((FEED.opens[-1][0] - 1000) / 1e9, order, newest=True)   # (its lists come after its header)
    return None if got is None else got[1] if got else 0


def opened_seller(since):
    """The seller of the one shop opened since (time.time() before the click on its sign), by the server's list; None
    when not known (no fresh recording, not exactly one shop opened). Tells order_slot's False apart: another seller's
    shop, or the order's own shop without the offer."""
    if FEED is None or not FEED.fresh():
        return None
    try:
        opens = FEED.opened_since(int(since * 1e9), 0)
        return parse_header(opens[0][1])["seller"] if len(opens) == 1 else None
    except (OSError, Unknown, *BAD_LINE):
        return None


def bought_since(since, item_id, wait_s=0.0):
    """Our buy in the open shop by the game's own messages (since: time.time() before the row's double-click): the
    client's buy request and, after it, the server's inventory message with that item in it (2026-11-24, test orders
    70 and 71: 50 ms after the request): the request's {"slot": index, "quantity", "price"}. None: not (yet), or
    nothing recorded (no fresh recording, a build without these two numbers): the screen decides."""
    if FEED is None or not FEED.fresh() or not item_id:
        return None
    end, key = time.time() + wait_s, struct.pack("<I", item_id)
    while True:
        try:
            FEED.poll()
        except OSError:
            return None
        for t, slot, qty, price in reversed(FEED.buys):
            if t >= since * 1e9 and any(g >= t and key in body for g, body in FEED.gains):
                return {"slot": slot, "quantity": qty, "price": price}
        if time.time() >= end:
            return None
        time.sleep(0.02)


def room_shops(room=None):
    """The shops the server listed in the current room: {owner's account number: parse_shop}, or None when not known.
    room: only if the current map is Free Market room `room` (else None)."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return None if FEED.room_at is None or (room is not None and not _here(room)) else dict(FEED.signs)


def left_room_shops(room):
    """The shops the server listed in Free Market room `room` up to our leaving it, when that room is the map just left
    (the newest map another), else None. (owner, 2026-11-26: shops whose players came while we walked out were missed:
    "can you just update it as they come")"""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    m, signs = FEED.left
    return dict(signs) if m == FM_MAP + room and not _here(room) else None


def channel_now(since=0.0, wait_s=0.0):
    """The channel the game is on by the recording's latest "set field" (every map load, a channel change and a login
    included, sends one), when the recording is fresh and that set field came after `since` (time.time()); waits up to
    wait_s for one. None if not known: the Change Channel window is read instead (owner, 2026-11-15: "from the packet
    we should also know what channel we are on ... to speed up maplemarket")."""
    global FEED
    if FEED is None:
        start(log=lambda *a: None)
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        if FEED.room_at is not None and FEED.room_at / 1e9 > since and FEED.channel is not None:
            return FEED.channel
        if time.time() >= deadline:
            return None
        time.sleep(0.05)


def channel_refused(since):
    """True when the game server refused a channel change after `since` (time.time()): its "can't change channel now"
    (S 0x1b4, full or busy) comes ~5 ms after the request (owner, 2026-11-15: "you get immediate packet of channel fail
    right. you can just try as soon as possible"). None when the recording isn't running (not known)."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return FEED.refused_at is not None and FEED.refused_at / 1e9 > since


def portal_name(body):
    """The portal a client "enter portal" (C 0xd3) names: 'in05' (room 5's door in the Entrance), 'out00' (a room's
    exit), or None. Its u16 length at byte 22, the name after it (4,133 of 4,133 on 2026-11-17)."""
    if len(body) < 24:
        return None
    n = struct.unpack_from("<H", body, 22)[0]
    name = body[24:24 + n]
    return name.decode() if 0 < n <= 16 and len(name) == n and name.isalnum() and name.isascii() else None


def portal_since(since):
    """The portal the client entered after `since` (time.time()): its "enter portal" (C 0xd3) goes out the moment Up
    takes one, ~0.17 s before the server's new map (1 s once: 2026-11-17 20:52, room 5) and before the screen fades.
    None if none, or not known (no fresh recording, or a proxy that doesn't read the client's side)."""
    global FEED
    if FEED is None:
        start(log=lambda *a: None)
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return FEED.portal if FEED.portal_at is not None and FEED.portal_at / 1e9 > since else None


def portal_unanswered(wait_s=0.0):
    """The portal the client entered whose new map the server hasn't sent (no "set field" since its "enter portal")
    within wait_s of it (awaited till then), else None; None too when not known (no fresh recording). Till that map
    comes the client takes no other portal: Up sends nothing (59 of 59 requests the server took 3 s+ to answer on
    richard-linux-6, 2026-11-25..29: no 2nd request before the answer; 2026-11-29 20:41 on :6, in11 never answered over
    a stalling VPN exit, Up at room 12's spot 7 times for nothing, then a restart)."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
        while FEED.portal_at is not None and FEED.portal_at > (FEED.room_at or 0):
            if time.time() >= FEED.portal_at / 1e9 + wait_s:
                return FEED.portal
            time.sleep(0.05)
            FEED.poll()
    except OSError:
        return None
    return None


def back_at_login():
    """True when the game went back to the login server after its latest map load: its channel server cut it off and it
    shows "Unable to connect to the game server" (a channel change never goes through the login server). None when the
    recording isn't running (not known)."""
    try:
        if FEED is None or not FEED.fresh():
            return None
        FEED.poll()
    except OSError:
        return None
    return FEED.login_at is not None and (FEED.room_at is None or FEED.login_at > FEED.room_at)


LOGIN_RECENT_S = 180   # a login-server connection this recent, with no map load since: the game is on its login screens


def at_login_server():
    """True when the recording shows the game's latest login-server connection under LOGIN_RECENT_S ago with no map load
    since: it's on its login screens, not in the game (login._login_try then skips the status-bar check, 4-6 s of OCR
    a look on a busy PC; 2026-11-17 14:06-14:07: 13-15 s between two login steps). False after a map load since;
    None when not known (no recording, or no login-server connection that recent)."""
    if FEED is None:
        start(log=lambda *a: None)
    try:
        if FEED is None:
            return None
        FEED.poll()
    except OSError:
        return None
    if not FEED.numbers_ok() or FEED.login_at is None or time.time() - FEED.login_at / 1e9 > LOGIN_RECENT_S:
        return None
    return FEED.room_at is None or FEED.room_at < FEED.login_at


NO_FOOTHOLD = 65532   # a move fragment's foothold on a ladder or rope (or in the air): there only Up and Down move us


def own_move(b):
    """(x, y, foothold) where our client's move message (C 0xdb, the wire opcode and all) ends: its last plain fragment
    (command 0, 21 bytes: x, y, vx, vy, foothold, ...), else where its path starts (foothold None). Layout:
    client-server docs/reference/fields/c-move.md; the foothold read on the owner's NPC trip, 2026-11-25 (65532 on
    Henesys' ladder, 107-118 on its ground)."""
    x, y = struct.unpack_from("<hh", b, 16)
    fh, off = None, 26
    for _ in range(struct.unpack_from("<H", b, 24)[0]):
        if off + 21 > len(b) or b[off] != 0:
            break
        x, y, fh = struct.unpack_from("<hh", b, off + 1) + struct.unpack_from("<H", b, off + 9)
        off += 21
    return x, y, fh


def position(wait_s=0.0, since=0.0):
    """(x, y, foothold) of our character on this map by its own last move message (the client sends one each ~0.5 s
    while it moves, one as it stops, and one on entering a map), or None: not moved on this map yet (since `since`,
    time.time()), or the recording doesn't keep them (a recorder started before 2026-11-25's numbers)."""
    global FEED
    if FEED is None:
        start(log=lambda *a: None)
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is not None and FEED.fresh():
                FEED.poll()
                if FEED.moved is not None and (not since or FEED.moved[0] / 1e9 > since):
                    return FEED.moved[1:]
        except OSError:
            return None
        if time.time() >= deadline:
            return None
        time.sleep(0.05)


def map_now(since=0.0, wait_s=0.0):
    """The map the game is on by the recording's latest "set field", when the recording is fresh and that set field came
    after `since` (time.time()); waits up to wait_s for one. None if not known (owner, 2026-11-15: the step back from a
    room to the Free Market map was slow: the map's name was read twice off the screen)."""
    global FEED
    if FEED is None:
        start(log=lambda *a: None)
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        if FEED.room_at is not None and FEED.room_at / 1e9 > since and FEED.map is not None:
            return FEED.map
        if time.time() >= deadline:
            return None
        time.sleep(0.05)


VIEW_SETTLE_S = 1.2   # the room's players come in batches after its "set field": in one entry to room 3 on 2026-11-15,
                      # 4 at once and 17 more 0.46-0.92 s later (code review): read the list this long after at least
VIEW_QUIET_S = 0.4    # ... and this long after the last player came


def room_view(room, wait_s=2.5):
    """The shops the server listed in Free Market room `room`, {owner's account number: parse_shop}, once the recording's
    latest "set field" is that room's (map FM_MAP + room), VIEW_SETTLE_S old and no player came in VIEW_QUIET_S; waits
    up to wait_s for it. None when there's no fresh recording, or it shows another map (still on the way, or the room
    not known)."""
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        if _here(room) and _settled():
            return dict(FEED.signs)
        if time.time() >= deadline:
            return None
        time.sleep(0.05)


def _here(room):
    return FEED.room_at is not None and FEED.map == FM_MAP + room


def _settled():
    now = time.time()
    return now - FEED.room_at / 1e9 >= VIEW_SETTLE_S and now - (FEED.player_at or 0) / 1e9 >= VIEW_QUIET_S


TOP_ROW_Y = 1100   # the rock layout's rooms (7-12, 17-20): shop owners stand at y 960-980 (the top row, seen only after a
                   # jump), 1180-1200, 1420-1440 and 1500-1520 (2026-11-15's recording)


def room_list_state(room, top_y=None, wait_s=2.5, needs=None):
    """On entering Free Market room `room`: "top" the moment the server lists a shop on its top row (an owner above
    top_y; with top_y None, any shop) that needs(owner id, shop) accepts (all, without needs), "shops" once the list has
    settled with shops but none such there, "empty" once it has settled with none, None when not known (no fresh
    recording, or the latest map isn't this room's). (owner, 2026-11-15: "if there is no shops in the top most row,
    don't jump. just scrape. or exit if empty")"""
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        if _here(room):
            top = {o: s for o, s in FEED.signs.items() if top_y is None or (s.get("y") is not None and s["y"] < top_y)}
            if top and (needs is None or needs(top)):
                return "top"
            if _settled():
                return "shops" if FEED.signs else "empty"
        if time.time() >= deadline:
            return None
        time.sleep(0.03)


def room_has_shops(room, wait_s=2.5):
    """On entering Free Market room `room` (owner, 2026-11-15: "if no shops immediately leave"): True the moment the
    server lists a shop there, False once its list has settled (room_view's rule) with none, None when not known (no
    fresh recording, or the recording's latest map isn't this room's). A True or False also confirms the room."""
    deadline = time.time() + wait_s
    while True:
        try:
            if FEED is None or not FEED.fresh():
                return None
            FEED.poll()
        except OSError:
            return None
        if _here(room):
            if FEED.signs:
                return True
            if _settled():
                return False
        if time.time() >= deadline:
            return None
        time.sleep(0.03)


# ---------- the scan ----------

_NAMES = {}


def item_name(item_id):
    if not _NAMES:
        for name, entries in sr.GAME_ITEMS.items():
            for e in entries:
                _NAMES[e[0]] = name
    return _NAMES.get(item_id)


_ITEMS_BUILT_FOR = [None]   # the game data's stamp game_items was last rebuilt from by this process


def refresh_items(item_id, log=print):
    """A shop holds an item game_items hasn't: rebuild game_items from the game's data files and read it again
    everywhere (owner, 2026-11-18: "if there is a newer item that our game_items table didn't include that should
    just trigger a scan of the build_game_items.py and update"; that day's patch added 220 items, and 13 of 495 shops
    were read from the screen for 5 of them). Once per change of the data files: an item the data hasn't either isn't
    rebuilt for again. True when the item is in it now."""
    import build_game_items
    stamp = build_game_items.data_stamp()
    if stamp is None or stamp == _ITEMS_BUILT_FOR[0]:
        return False
    _ITEMS_BUILT_FOR[0] = stamp
    if sr.GAME_ITEMS_FROM[0] == build_game_items.stamp_text(stamp):
        return False   # (what was read in is built from this data already: the data hasn't the item)
    log(f"      item {item_id} isn't in game_items: building it again from the game's data (build_game_items.py)")
    t0 = time.time()
    n = build_game_items.refresh(sr.DB_PATH)
    sr.reload_game_items()
    _NAMES.clear()
    name = item_name(item_id)
    log(f"      game_items: {n} items ({time.time() - t0:.1f}s); item {item_id} "
        + (f"is {name!r}" if name else "isn't in the game's data either"))
    return name is not None


def listing(slot, position):
    """A slot as a shop_reader item (what save_scan stores)."""
    name = item_name(slot["item_id"])
    if name is None:
        raise UnknownItem(slot["item_id"])
    # (a star or bullet set is one item at its price, its charge (slot["qty"]) left out: owner, 2026-11-19, sales.one_set;
    #  was its bundle, a Kumbi set at 600,000 read as 857 a star)
    bundle = 1 if slot["item_id"] // 10000 in RECHARGEABLE else slot["per"]
    it = {"position": position, "item_name": name, "item_id": slot["item_id"], "quantity": slot["bundles"] * bundle,
          "bundle_size": bundle, "price": slot["price"], "sold": slot["bundles"] == 0,
          "raw_price": f"{bundle} for {slot['price']} mesos (server data)", "name_checked": True,
          "price_checked": True, "item_id_checked": True, "stats": None, "stats_checked": None, "has_stats": False,
          # (what only the server's data has: schema.ensure explains each)
          # (a star or bullet slot is one set, 1 put up, 0 or 1 left: exact; NULL before 2026-12-15 made every star sale
          #  "quantity assumed": owner, "we have packet data. nothing should be assumed")
          "listed_quantity": (1 if slot["item_id"] // 10000 in RECHARGEABLE else
                              slot["qty"] if slot["kind"] == 2 else slot["per"]),
          "serial": slot["serial"], "upgrades": slot["upgrades"], "expires_at": slot["expires_at"], "tag": slot["tag"],
          "pet_name": slot["pet_name"], "pet_level": slot["pet_level"]}
    if sr.ITEM_IS_CASH.get(slot["item_id"]):   # (its record: whether it can be traded on, nx_trade.note_record)
        import nx_trade
        nx_trade.note_record(slot["item_id"], slot["kind"], name, f"ch{sr.CHANNEL}", flags=slot.get("flags"))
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


def _exact_form(text):
    """Text as the shop window's font draws it: a small L and a capital i look alike, as do ';' and ':', so an exact
    reading can't tell them apart ('langbamsg' read as 'Iangbamsg', 'KnifeIssues' as 'Knifelssues', 2026-11-15)."""
    return (text or "").replace("I", "l").replace(";", ":")


def _loose_form(text):
    """A reading that isn't exact: also 0/O and 1/l mixed up ('Esp0irC1' for 'EspoirCity'), case and spaces ignored."""
    return re.sub(r"\s+", "", _exact_form(text).lower().replace("0", "o").replace("1", "l").replace("|", "l"))


def _seller_slip(screen, server):
    """A seller "read exactly" that is the server's seller as the font reading slips: "W" for "V", or up to 2 letters cut
    off its ends (2026-11-16/17, 11 of 11 sent to the screen, all the server's seller, the misspelt name saved:
    'SnowWixen' for 'SnowVixen', 'LACKP4NTHE' for 'BLACKP4NTHER', 'NOZUONODIE' for 'iNOZUONODIEi')."""
    a, b = (_exact_form(t).replace("W", "V").replace("w", "v") for t in (screen or "", server or ""))
    return a == b or (len(a) >= 3 and a in b and len(b) - len(a) <= 2)


def _alike(a, b):
    return difflib.SequenceMatcher(None, _loose_form(a), _loose_form(b)).ratio()


def same_shop(header, title, seller, title_checked, seller_checked):
    """Is the server's shop the one on screen? (True, "") or (False, why). The click and the one shop opened right after
    it already tie them; the screen only has to not contradict that. A seller read exactly decides (one shop per
    character). Else a seller read loosely must not be clearly another name, and a title read exactly must agree (when
    the window cuts it with "…", its visible end or start, at least 3 letters); with neither exact, the seller or the
    title read loosely alike. 2026-11-15 15:48-16:10: 18 of 399 shops went to the screen on this check, every one a font
    look-alike, a cut title or a half-read name; none was another shop."""
    if seller_checked:
        if _exact_form(seller) == _exact_form(header["seller"]):
            return True, ""
        if not _seller_slip(seller, header["seller"]):
            return False, f"the screen shows the seller {seller!r}"
        # (the exact font reading slipped: the title decides, as below)

    if len(_loose_form(seller)) >= 3 and _alike(seller, header["seller"]) < OTHER_SELLER_MAX:
        return False, f"the screen shows the seller {seller!r}"
    shown, server_title = _loose_form(title), _loose_form(header["title"])
    if title_checked and "…" not in (title or ""):
        if _alike(title, header["title"]) >= SAME_TITLE_MIN:
            return True, ""
        return False, f"the screen shows the shop {title!r}"
    visible = shown.strip("…")
    if title_checked and len(visible) >= 3 and "…" not in visible:   # (cut at one end)
        if (shown.startswith("…") and server_title.endswith(visible)) or (
                shown.endswith("…") and server_title.startswith(visible)):
            return True, ""
        return False, f"the screen shows the shop {title!r}"
    if max(_alike(seller, header["seller"]), _alike(title, header["title"])) >= LOOSE_MIN:
        return True, ""
    return False, f"the screen shows {seller!r}'s shop {title!r}"


def scan(hwnd, room, since, log=print, shot=True):
    """The open shop from the server's messages (since: time.time() just before the click that opened it), as scan_live
    returns it; None when it has to be read from the screen (the reason is printed). shot False (the crawl's packet-
    driven visits, owner 2026-11-23: "minimize that to zero if possible"): no screenshot of the window, so no images
    and no on-screen header check (the server's data wins anyway, owner 2026-11-17), unless the shop opened before the
    click (late), which is checked on screen as before."""
    try:
        return _scan(hwnd, room, since, log, shot)
    except (OSError, *BAD_LINE) as e:   # (the recording gone, a message cut short: the screen, never a stopped crawl)
        log(f"      server data not usable ({type(e).__name__}: {e}); reading the screen")
        return None


def _scan(hwnd, room, since, log, shot=True):
    if FEED is None or not FEED.fresh():
        return None
    import buyer
    if sr.BUY_HOOK is not None and (getattr(buyer, "TEST_ORDERS", None) or getattr(buyer, "ORDERS", None)):
        return None   # (an order trip's careful way: the buyer clicks rows on the screen, page by page, as it reads them.
        #  A scrape never buys since 9400317, so a buy-order runner's scraping reads the server's data too; owner,
        #  2026-11-25: ":8 packet style")
    sr._check_interrupt()
    opens = FEED.opened_since(int(since * 1e9), WAIT_S)
    late = False
    if not opens:
        opens = [o for o in FEED.opens if since * 1e9 - LATE_S * 1e9 <= o[0] < since * 1e9 and o[0] not in FEED.used]
        late = len(opens) == 1
    if len(opens) != 1:
        log(f"      server data: {'no shop' if not opens else f'{len(opens)} shops'} opened since the click; "
            "reading the screen")
        return None
    _t_ns, head, body = opens[0]
    for again in (False, True):
        try:
            header, slots = parse_header(head), parse_items(body)
            items = [listing(s, k) for k, s in enumerate(slots)]
            break
        except UnknownItem as e:
            if again or not refresh_items(e.item_id, log):
                log(f"      server data not understood ({e}); reading the screen")
                return None
        except Unknown as e:
            log(f"      server data not understood ({e}); reading the screen")
            return None
    if not shot and not late:
        FEED.used.add(_t_ns)
        sr.CURRENT_TITLE = header["title"]
        sr.CURRENT_SELLER_ID = header["seller_id"]
        if sr.BUY_HOOK is not None:
            # (a dry run: the buy check uses the window only for an offer that qualifies; the window opens where it
            #  always does, else one screenshot finds it)
            anchor = sr._LAST_ANCHOR[0]
            if anchor is None:
                anchor = sr.find_anchor(sr.grab(hwnd))
            try:
                sr.BUY_HOOK(items, 0, hwnd, anchor, header["seller"], room)
            except Exception as e:   # a failed check never stops the shop being saved
                log(f"  warning: buy check failed: {type(e).__name__}: {e}")
        return {"title": header["title"], "title_checked": True, "title_img": None, "seller": header["seller"],
                "seller_checked": True, "seller_img": None, "seller_box_img": None, "room": room, "items": items,
                "rows_img": None, "complete": True, "source": "server", "seller_id": header["seller_id"],
                "shop_id": header["object_id"], "started_at": datetime.fromtimestamp(since).astimezone().isoformat(
                    timespec="seconds"), "list_at_ns": _t_ns}
    anchor = None
    for _ in range(45):   # (the window is open: wait_for_shop saw it)
        frame = sr.grab(hwnd)
        anchor = sr.find_anchor(frame)
        if anchor:
            break
        time.sleep(0.05)
    if anchor is None:
        return None
    # One screenshot as evidence, as the window opened: nothing is read from its rows, so the cursor isn't moved off
    # them (owner, 2026-11-15: no mouse move to the scrollbar). Its header checks the server's shop is the one on screen.
    title, seller, title_checked, title_img, seller_checked, seller_img = sr.read_header(frame, anchor)
    same, why = same_shop(header, title, seller, title_checked, seller_checked)
    if late:
        if not same:
            log(f"      server data: no shop opened since the click, and the one opened before it ({header['seller']!r}'s "
                f"{header['title']!r}) isn't the one on screen ({why}); reading the screen")
            return None
        log(f"      server data: {header['seller']!r}'s shop opened {(since * 1e9 - _t_ns) / 1e9:.1f} s before the click "
            "(an earlier click's window, late) and is the one on screen: used")
    elif not same:
        # (the server's data always wins over the screen's reading, owner 2026-11-17: "we should trust packet
        #  information vs ocr. always": the one shop opened right after the click is the one on screen; every such
        #  disagreement checked was the screen's misreading, 11 of 11 on 2026-11-16/17)
        log(f"      note: server data is {header['seller']!r}'s shop {header['title']!r}, but {why}; the server's data "
            "is used")
    FEED.used.add(_t_ns)
    sr.CURRENT_TITLE = header["title"]   # (sent with buy orders: the money account finds the shop by it)
    sr.CURRENT_SELLER_ID = header["seller_id"]   # (... by its owner's account number first: room_crawler.order_click)
    if sr.BUY_HOOK is not None:
        import nx_trade
        # The dry-run buy check hovers an NX item whose tooltip isn't known yet, at its row: only the first page is on
        # screen, so such an item further down is decided by its shop record (nx_trade.record_status), or left out of
        # it when there's none (saved all the same; it's learnt on a first page).
        hover_safe = [i for i in items if i["position"] < sr.VISIBLE_ROWS or i["sold"]
                      or not sr.ITEM_IS_CASH.get(i["item_id"]) or nx_trade.status(i["item_id"]) is not None
                      or nx_trade.record_status(i["item_id"]) is not None]
        if len(hover_safe) < len(items):
            log(f"      buy check: {len(items) - len(hover_safe)} NX item(s) past the first page not checked for "
                "trading yet left out of it")
        try:   # (a dry run: prices and records orders; nothing is clicked)
            sr.BUY_HOOK(hover_safe, 0, hwnd, anchor, header["seller"], room)
        except Exception as e:   # a failed check never stops the shop being saved
            log(f"  warning: buy check failed: {type(e).__name__}: {e}")
    return {"title": header["title"], "title_checked": True, "title_img": title_img, "seller": header["seller"],
            "seller_checked": True, "seller_img": seller_img,
            "seller_box_img": sr.crop(frame, anchor, sr.SELLER_BOX).copy(), "room": room, "items": items,
            "rows_img": np.vstack(sr.row_images(frame, anchor)), "complete": True, "source": "server",
            "seller_id": header["seller_id"], "shop_id": header["object_id"],
            "started_at": datetime.fromtimestamp(since).astimezone().isoformat(timespec="seconds")}

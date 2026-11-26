"""packet_shop: a shop read from the game server's messages (client-server's recording) instead of the screen.
Messages are built here in the layout read from the 2026-11-15 recording (see packet_shop's docstring for how it was
checked); the scan's screen parts are faked. Offline: no game, no clicks.

    python tests/test_packet_shop.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402

import buyer  # noqa: E402
import packet_shop as ps  # noqa: E402
import shop_reader as sr  # noqa: E402
import nx_trade  # noqa: E402

nx_trade.RECORD_FILE = os.path.join(tempfile.mkdtemp(), "nx_record.json")   # (not this PC's record of NX items)
nx_trade._records.clear()
checks = []


def check(name, got, want):
    checks.append((name, got, want))


def s(text):
    raw = text.encode("latin1")
    return struct.pack("<H", len(raw)) + raw


EXPIRY = bytes.fromhex("008005bb46e61702")


SERIALS = iter(range(0x0102030405060700, 0x0102030405060800))   # (each copy its own serial, as the game's are)


def slot(item_id, kind, bundles=1, per=1, price=1000, qty=1, stats=None, extra=None, cash=False, expiry=EXPIRY,
         tag=b"", serial=None):
    """One slot in the client's layout (client-server traffic/fields_s_shops.py, every list of 2026-11-15..18)."""
    serial = serial if serial is not None else struct.pack("<Q", next(SERIALS))
    out = struct.pack("<HHIIQ", kind, 1, bundles, per, price) + bytes([1, kind]) + struct.pack("<I", item_id)
    out += bytes([1 if cash else 0]) + (serial if cash else b"") + expiry + b"\xff\xff\xff\xff"
    if kind == 1:
        mask, values = 0, b""
        for name, v in (stats or {}).items():
            mask |= 1 << ps.EQUIP_STATS.index(name)
        for bit, name in enumerate(ps.EQUIP_STATS):
            if name in (stats or {}):
                values += struct.pack("<H", stats[name])
        out += b"\x01" + struct.pack("<I", mask) + values
        emask, evalues = 0, b""
        for bit, v in sorted((extra or {}).items()):
            emask |= 1 << bit
            evalues += v.to_bytes(ps.EXTRA_SIZES[bit], "little")
        # tag (13), u8 u8 7 x u16, the serial (regular equipment), u64 u64 u32 3 x u32 u64 u32, u8 0, u32 3 x u16 u8 u8,
        # an empty stat block, u8 0
        out += struct.pack("<I", emask) + evalues + tag.ljust(13, b"\0") + bytes(16) + (b"" if cash else serial)
        out += bytes(44) + b"\0" + bytes(12) + bytes(4) + b"\0"
    elif kind == 2:
        out += b"\x01" + struct.pack("<H", qty) + bytes(16) + (serial if item_id // 10000 in ps.RECHARGEABLE else b"")
        out += bytes(4)
    else:
        out += b"\x01" + b"Brown Puppy".ljust(13, b"\0") + bytes(35)
    return out


def item_list(*slots):
    return struct.pack("<HIH", 0x579, 0, len(slots)) + b"".join(slots)


def header(title, seller, obj=0x5231):
    body = struct.pack("<HB", 0x578, 2) + bytes(7) + struct.pack("<II", 3, obj) + s(title)
    return body + struct.pack("<III", 2, 0x0A455C, 0x0B9E71FC) + s(seller) + b" nN\x00" + bytes(40)


def player(pid, title=None):
    """A player entering: account number pid at 2, character id pid + 1000 at 6 (the player leaving names that one)."""
    body = struct.pack("<HII", 0x229, pid, pid + 1000) + bytes(56)
    if title is not None:
        body += struct.pack("<III", 3, 0x5231, 2) + s(title) + b" " + b"nN\x00" + bytes(39)
    return body + (b"" if title is not None else bytes(42))


# --- the fake game data: Pan Lid (equipment, 7 slots), Arrows, Wolbi Throwing Stars, a pet ---
sr.GAME_ITEMS.clear()
sr.GAME_ITEMS.update({"Pan Lid": [(1092002, 1, 0, 0)], "Arrows for Bows": [(2060000, 0, 0, 1)],
                      "Wolbi Throwing Stars": [(2070001, 0, 0, 1)], "Brown Puppy": [(5000001, 0, 1, 0)]})
ps._NAMES.clear()
sr.ITEM_TYPES["Pan Lid"] = "Shield"
sr.BASE_STATS["Pan Lid"] = {"weapon_def": 44}
sr.UPGRADE_SLOTS["Pan Lid"] = 7

LIST = item_list(slot(1092002, 1, price=339999, stats={"Weapon Def.": 48, "Accuracy": 2}, extra={0: 7, 18: 255},
                      tag=b"XiaoMeng", serial=bytes.fromhex("25e387eb5ab81e05")),
                 slot(1092002, 1, bundles=0, price=99999, stats={"Weapon Def.": 44}, extra={1: 7, 18: 255}),
                 slot(2060000, 2, bundles=3, per=441, price=220, qty=1323),
                 slot(2070001, 2, bundles=1, per=1, price=500000, qty=500),
                 slot(5000001, 3, price=79999, cash=True, serial=bytes.fromhex("0b3fcf0000000000"),
                      expiry=struct.pack("<Q", 116444736000000000 + 1796000000 * 10_000_000)))

slots = ps.parse_items(LIST)
check("five slots", len(slots), 5)
check("equipment stats", slots[0]["stats"], {"Weapon Def.": 48, "Accuracy": 2})
check("slots left / upgrades", (slots[0]["slots_left"], slots[1]["slots_left"], slots[1]["upgrades"]), (7, 0, 7))
items = [ps.listing(x, k) for k, x in enumerate(slots)]
check("price and sold", [(i["price"], i["sold"]) for i in items],
      [(339999, False), (99999, True), (220, False), (500000, False), (79999, False)])
check("arrows: 3 bundles of 441", (items[2]["quantity"], items[2]["bundle_size"]), (1323, 441))
check("stars: one slot is one set, one item at its price (owner 2026-11-19)", (items[3]["quantity"], items[3]["bundle_size"]), (1, 1))
check("stats as a tooltip shows them", items[0]["stats"],
      {"Type": "Shield", "Weapon Def.": {"value": 48, "base": 44}, "Accuracy": {"value": 2},
       "Remaining Enhancements": {"value": 7}})
check("scrolled copy: 0 slots left", items[1]["stats"]["Remaining Enhancements"], {"value": 0})
check("exact: names, ids, prices, stats", {(i["name_checked"], i["item_id_checked"], i["price_checked"]) for i in items},
      {(True, True, True)})
check("pet: no stats", (items[4]["item_name"], items[4]["stats"], items[4]["has_stats"]), ("Brown Puppy", None, False))
check("what only the server's data has: equipment",
      {k: items[0][k] for k in ("listed_quantity", "serial", "upgrades", "expires_at", "tag")},
      {"listed_quantity": 1, "serial": "25e387eb5ab81e05", "upgrades": 0, "expires_at": None, "tag": "XiaoMeng"})
check("... a scrolled copy: 7 upgrades", items[1]["upgrades"], 7)
check("... a stack: put up 1323, stars: not known (one stack per slot)",
      (items[2]["listed_quantity"], items[3]["listed_quantity"]), (1323, None))
check("... a time-limited pet: its NX serial, end date, name and level",
      (items[4]["serial"], items[4]["expires_at"][:10], items[4]["pet_name"], items[4]["pet_level"]),
      ("0b3fcf0000000000", time.strftime("%Y-%m-%d", time.localtime(1796000000)), "Brown Puppy", 0))


def unknown_header(body):
    try:
        ps.parse_header(body)
    except ps.Unknown as e:
        return str(e)
    return None


def unknown(body):
    try:
        ps.parse_items(body)
    except ps.Unknown as e:
        return str(e)
    return None


check("bytes left after the last slot: not understood", unknown(LIST + b"\0") is not None, True)

# The 2026-11-18 fixes (client-server's field-level reading of every recorded list): the stack's serial 4 bytes earlier
# (it was read with 4 bytes of the next field: 3,632 stacks under 206 values), the regular equipment's at its own
# place (3 bytes early before), flag bit 2 two bytes (a tag after it was read one byte early)
STAR = bytes.fromhex("1122334455667788")
got = ps.parse_items(item_list(slot(2070001, 2, price=7, qty=800, serial=STAR)))[0]
check("stars: the stack's own serial", (got["serial"], got["qty"]), (STAR.hex(), 800))
got = ps.parse_items(item_list(slot(1092002, 1, serial=bytes.fromhex("a1a2a3a4a5a6a7a8"))))[0]
check("equipment: the copy's own serial", got["serial"], "a1a2a3a4a5a6a7a8")
got = ps.parse_items(item_list(slot(1002186, 1, cash=True, extra={2: 0x0105, 20: 9}, tag=b"Mapler",
                                    serial=bytes.fromhex("b1b2b3b4b5b6b7b8"))))[0]
check("NX equipment with flag bit 2 (two bytes) and a tag", (got["serial"], got["tag"]), ("b1b2b3b4b5b6b7b8", "Mapler"))
same, again = bytes.fromhex("c1c2c3c4c5c6c7c8"), bytes.fromhex("d1d2d3d4d5d6d7d8")
check("two serials each on two slots: not understood (a game update moved the record?)",
      unknown(item_list(slot(2070001, 2, serial=same), slot(2070001, 2, serial=same),
                        slot(2070002, 2, serial=again), slot(2070002, 2, serial=again))) is not None, True)
check("... one serial on two slots (a new character's starter set: two items, or two of one): read",
      (len(ps.parse_items(item_list(slot(1040002, 1, serial=same), slot(1060002, 1, serial=same)))),
       len(ps.parse_items(item_list(slot(1322000, 1, serial=same), slot(1322000, 1, serial=same))))), (2, 2))
odd = bytearray(item_list(slot(1092002, 1)))
odd[-5:-4] = b"\x01"   # (the second stat block's flags: one stat, but no value after them)
check("a stat block where every recorded one was empty, cut short: not understood", unknown(bytes(odd)) is not None, True)
odd = bytearray(slot(1092002, 1, stats={"Weapon Def.": 48}))
struct.pack_into("<I", odd, 40, (1 << 8) | (1 << 10))   # stat bit 8: never seen (the flags follow 39 bytes and a 1)
check("an unknown stat bit: not understood", unknown(item_list(bytes(odd))), "equipment stat bit 8")
check("an unknown item kind: not understood", unknown(item_list(slot(1092002, 4))), "item kind 4")
try:
    ps.listing(dict(slots[0], item_id=9999999), 0)
    check("an item not in game_items: not understood", False, True)
except ps.Unknown:
    check("an item not in game_items: not understood", True, True)

check("header", ps.parse_header(header("123", "NotAmy")),
      {"object_id": 0x5231, "title": "123", "seller": "NotAmy", "seller_id": 0x0B9E71FC})
check("sign", (ps.parse_sign(player(7, "S> Spot 20k")), ps.parse_sign(player(8))), ("S> Spot 20k", None))


# --- the shop on screen vs the server's: the 18 cases sent to the screen on 2026-11-15 15:48-16:10, all the same shop ---
cases = [  # (server seller, server title, screen seller, its exact?, screen title, its exact?)
    ("langbamsg", "trash", "Iangbamsg", True, "trash", True),
    ("KnifeIssues", "x", "Knifelssues", True, "x", True),
    ("WorkGIoves", "x", "WorkGloves", True, "x", True),
    ("lishy", "x", "Iishy", True, "x", True),
    ("Seller", ";", "Seller", True, ":", True),
    ("Susxn", "stuff", "Sun", False, "stuff", False),
    ("RRaZz", "stuff", "RRa", False, "stuff", False),
    ("Netx", "stuff", "Ne", False, "stuff", False),
    ("EspoirCity", "stuff", "Esp0irC1", False, "stuff", False),
    ("Someone", "Shinkita&EQ40-50&Scroll", "S0me", False, "…&EQ40-50&Scroll", True),
    ("Someone", "best you need", "S0me", False, "…u need", True),
    ("Someone", "Equips", "S0me", False, "…", True),
    # (2026-11-16/17: an exact-read seller alike but not equal, every one the server's; the screen's name was saved)
    ("SnowVixen", "Etc and more!", "SnowWixen", True, "Etc and more!", True),
    ("ShadowVv", "0 0", "ShadowWv", True, "0 0", True),
    ("HollowVoiD", "AP Res, Gear, Pet, Scrolls", "HollowWoiD", True, "AP Res, Gear, Pet, Scrolls", True),
    ("iNOZUONODIEi", "S>full Assassin gear set", "NOZUONODIE", True, "S>full Assassin gear set", True),
    ("BLACKP4NTHER", "nx and more cheap", "LACKP4NTHE", True, "nx and more cheap", True),
]
for sv_seller, sv_title, seller, s_ok, title, t_ok in cases:
    check(f"same shop: server {sv_seller!r} {sv_title!r}, screen {seller!r} {title!r}",
          ps.same_shop({"seller": sv_seller, "title": sv_title}, title, seller, t_ok, s_ok)[0], True)
for sv_seller, sv_title, seller, s_ok, title, t_ok in [
        ("NotAmy", "NX", "Daddy69", True, "NX", True),            # another seller read exactly
        ("SnowVixen", "Etc and more!", "SnowWixen", True, "Cheap NX", True),   # an alike seller, but another title
        ("NotAmy", "NX", "N0tAmy", False, "Cheap scrolls", True),  # another title read exactly
        ("NotAmy", "NX", "Zx", False, "…scrolls", True),           # a cut title that isn't this one
        ("NotAmy", "NX", "Daddy69", False, "Cheap", False),        # nothing alike
        ("NotAmy", "stuff", "Daddy69", False, "stuff", True),      # a common title, but clearly another seller
        ("NotAmy", "cheap stuff", "Zx", False, "…s", True),        # a cut title's 1 letter: no evidence, nor the seller
        ("NotAmy", "cheap stuff", "Zx", False, "…apo", True)]:     # a cut title's end not this title's end
    check(f"another shop: server {sv_seller!r} {sv_title!r}, screen {seller!r} {title!r}",
          ps.same_shop({"seller": sv_seller, "title": sv_title}, title, seller, t_ok, s_ok)[0], False)


# --- the recording ---
def line(op, body, t_ns, direction="server_to_client"):
    return json.dumps({"kind": "message", "direction": direction, "opcode": op, "time_ns": t_ns,
                       "body_hex": body.hex()}) + "\n"


tmp = tempfile.mkdtemp()
rec = os.path.join(tmp, "proxy-20261115-140000.jsonl")
t0 = time.time_ns()
MS = 1_000_000   # (offsets in ms: a click time is a float of seconds, ~0.2 us precise)
with open(rec, "w") as f:
    f.write(line("0x1a5", b"\xa5\x01", t0))
    f.write(line("0x229", player(1, "NX"), t0 + 1 * MS))
    f.write(line("0x229", player(2, "cheap"), t0 + 2 * MS))
    f.write(line("0x229", player(3), t0 + 3 * MS))
    f.write(json.dumps({"kind": "data", "direction": "server_to_client", "hex": "00"}) + "\n")
feed = ps.Feed(tmp)
feed.numbers = ps.packet_numbers.for_build(0x6AFD0604)   # (these bodies carry 2026-11-18's numbers; by today's time they'd be read as 2026-11-24's)
ps.FEED = feed
titles = lambda d: {k: v["title"] for k, v in d.items()}
check("room signs: owner -> title", titles(ps.room_shops()), {1: "NX", 2: "cheap"})
with open(rec, "a") as f:
    f.write(line("0x22a", struct.pack("<HI", 0x22A, 2), t0 + 4 * MS))
check("a player whose character id is another owner's account number left: no shop gone", titles(ps.room_shops()),
      {1: "NX", 2: "cheap"})
with open(rec, "a") as f:
    f.write(line("0x22a", struct.pack("<HI", 0x22A, 2 + 1000), t0 + 5 * MS))
check("a shop owner left (by the character id): their shop gone", titles(ps.room_shops()), {1: "NX"})
with open(rec, "a") as f:
    f.write(line("0x578", header("NX", "NotAmy"), t0 + 10 * MS))
    f.write(line("0x579", LIST, t0 + 11 * MS)[:40])   # (half a line: the proxy is still writing it)
check("half a line isn't read", feed.opened_since(t0, 0), [])
with open(rec, "a") as f:
    f.write(line("0x579", LIST, t0 + 11 * MS)[40:])
check("the shop opened", len(feed.opened_since(t0, 0)), 1)
check("not before the click", feed.opened_since(t0 + 12 * MS, 0), [])
with open(rec, "a") as f:   # (the server refuses a visit: u32 action 2, u32 code 18, nothing more)
    f.write(line("0x578", struct.pack("<HII", 0x578, 2, ps.FULL), t0 + 20 * MS))
    f.write(line("0x579", LIST, t0 + 21 * MS))   # (a list after it, e.g. our own store's: not this visit's)
t_wait = time.time()
check("a refused visit: no shop opened, and not waited for",
      (feed.opened_since(t0 + 12 * MS, 2.0), time.time() - t_wait < 1.0), ([], True))
check("a refused visit: its code (full)", feed.refused_since(t0 + 12 * MS), [ps.FULL])
check("a refused visit: nothing before the click", feed.refused_since(t0 + 22 * MS), [])

# --- scan(): the screen parts faked ---
import nx_trade  # noqa: E402

FRAME = np.zeros((768, 1366, 3), np.uint8)
saved = (sr.grab, sr.find_anchor, sr.read_header, sr.row_images, sr.crop, sr.park_cursor, sr.parked_screen,
         sr.BUY_HOOK, buyer.settings, nx_trade.status)
sr.grab = lambda hwnd: FRAME
sr.find_anchor = lambda frame: (100, 100)
moved = []   # (owner, 2026-11-15: no mouse move to the scrollbar for a shop read from the server's data)
sr.park_cursor = lambda hwnd, anchor: moved.append("park")
sr.parked_screen = lambda hwnd, anchor: moved.append("parked") or (FRAME, anchor, True)
screen = {"seller": ("NotAmy", True), "title": ("NX", True)}
sr.read_header = lambda frame, anchor: (screen["title"][0], screen["seller"][0], screen["title"][1], FRAME[:10],
                                        screen["seller"][1], FRAME[:10])
sr.row_images = lambda frame, anchor: [FRAME[:40, :200]] * 6
sr.crop = lambda frame, anchor, box: FRAME[:20, :100]
hooked = []
sr.BUY_HOOK = lambda page, first, hwnd, anchor, seller, room: hooked.append((len(page), first, seller, sr.CURRENT_TITLE))
buyer.settings = lambda: (False, False)
logs = []
since = t0 / 1e9
try:
    sr.CURRENT_TITLE = "the previous shop's"
    got = ps.scan(None, 17, since, log=logs.append)
    check("scan: seller, title, exact", (got["seller"], got["title"], got["seller_checked"], got["title_checked"],
                                         got["complete"]), ("NotAmy", "NX", True, True, True))
    check("scan: every slot", [i["position"] for i in got["items"]], [0, 1, 2, 3, 4])
    check("scan: the buy check sees the whole list once (dry run), with this shop's title", list(hooked),
          [(5, 0, "NotAmy", "NX")])
    grabs, n_hooked = [], len(hooked)
    sr.grab = lambda hwnd: grabs.append(1) or FRAME
    sr._LAST_ANCHOR[0] = (100, 100)
    got = ps.scan(None, 17, since, log=logs.append, shot=False)
    check("scan shot=False (the crawl's packet-driven visits): the server's data, no screenshot, no images, the buy "
          "check run", (got["seller"], got["title"], len(got["items"]), got["rows_img"], got["title_img"], len(grabs),
                        len(hooked) - n_hooked), ("NotAmy", "NX", 5, None, None, 0, 1))
    del hooked[n_hooked:]
    sr.grab = lambda hwnd: FRAME
    screen["seller"] = ("NotAmi", True)
    check("scan: another seller on screen (read exactly): the server's data all the same (packets win, 2026-11-17)",
          (ps.scan(None, 17, since, log=logs.append)["seller"], "the server's data is used" in logs[-1]), ("NotAmy", True))
    real = ps.parse_header
    ps.parse_header = lambda b: dict(real(b), seller="langbamsg")
    screen["seller"] = ("Iangbamsg", True)
    check("scan: a capital i read for a small L (the font draws them alike): the server's spelling",
          ps.scan(None, 17, since, log=logs.append)["seller"], "langbamsg")
    ps.parse_header = real
    screen["seller"] = ("N0tAmy", False)
    check("scan: a seller not read exactly, alike: the server's", ps.scan(None, 17, since, log=logs.append)["seller"],
          "NotAmy")
    screen["seller"], screen["title"] = ("Zx", False), ("Scr", False)
    check("scan: nothing read exactly, nothing alike: the server's data", ps.scan(None, 17, since, log=logs.append)["source"],
          "server")
    screen["title"] = ("NX", True)
    screen["seller"] = ("N0tAmy", False)
    screen["title"] = ("Scrolls 4 sale", True)
    check("scan: seller not exact, another title on screen (read exactly): the server's data",
          ps.scan(None, 17, since, log=logs.append)["title"], "NX")
    screen["title"] = ("N X", True)
    check("scan: the exact font's slips in a title ('N X'): the server's", ps.scan(None, 17, since, log=logs.append)["title"],
          "NX")
    screen["seller"] = ("NotAmy", True)
    screen["title"] = ("Scrolls 4 sale", True)
    check("scan: the seller read exactly decides (a title misread doesn't send it to the screen)",
          ps.scan(None, 17, since, log=logs.append)["title"], "NX")
    screen["title"] = ("NX", True)
    buyer.settings = lambda: (True, False)
    check("scan: a buy-order runner (live) scraping: the server's data (a scrape never buys)",
          ps.scan(None, 17, since, log=logs.append)["title"], "NX")
    buyer.settings = lambda: (False, False)
    buyer.TEST_ORDERS[:] = [{"id": 1}]
    check("scan: a test order's trip: the screen is read (the buyer clicks its row)", ps.scan(None, 17, since, log=logs.append), None)
    buyer.TEST_ORDERS.clear()
    buyer.ORDERS[:] = [{"id": 124}]
    check("scan: a real order's careful way (order 124): the screen is read (the buyer clicks its row)",
          ps.scan(None, 17, since, log=logs.append), None)
    buyer.ORDERS.clear()
    check("scan: nothing opened since the click: the screen is read",
          ps.scan(None, 17, (t0 + 12 * MS) / 1e9 + 1, log=logs.append), None)   # (the shop before it: taken by a scan)
    ps.FEED.used.clear()                       # (as if the shop that opened 1 s before the click was never read)
    late = (t0 + 12 * MS) / 1e9 + 1
    screen["seller"], screen["title"] = ("Someone", True), ("Else", True)
    check("scan: an earlier click's late window that isn't the one on screen: the screen is read",
          ps.scan(None, 17, late, log=logs.append), None)
    screen["seller"], screen["title"] = ("NotAmy", True), ("NX", True)
    got = ps.scan(None, 17, late, log=logs.append)
    check("scan: an earlier click's late window, the one on screen: the server's data (2026-11-19 06:03)",
          (got and got["source"], "late" in logs[-1]), ("server", True))
    check("scan: ... and never taken twice", ps.scan(None, 17, late, log=logs.append), None)
    check("scan: a shop opened more than LATE_S before the click: the screen is read",
          (ps.FEED.used.clear(), ps.scan(None, 17, late + ps.LATE_S, log=logs.append))[1], None)

    # NX items past the first page whose tradability isn't known: the buy check would hover rows not on screen
    sr.GAME_ITEMS["Item Megaphone"] = [(5070026, 0, 1, 1)]
    ps._NAMES.clear()
    sr.ITEM_IS_CASH[5070026] = True
    nx_list = item_list(*[slot(2060000, 2, qty=1)] * 6 + [slot(5070026, 2, qty=1)])
    with open(rec, "a") as f:
        f.write(line("0x578", header("NX", "NotAmy"), t0 + 30 * MS))
        f.write(line("0x579", nx_list, t0 + 31 * MS))
    nx_trade.status = lambda item_id: None
    hooked.clear()
    got = ps.scan(None, 17, (t0 + 29 * MS) / 1e9, log=logs.append)
    check("scan: an NX item not yet checked, on page 2: saved, and in the buy check by its record in the packet",
          (len(got["items"]), [h[0] for h in hooked]), (7, [7]))
    nx_trade.status = lambda item_id: True
    hooked.clear()
    ps.scan(None, 17, (t0 + 29 * MS) / 1e9, log=logs.append)
    check("scan: ... once known: in the buy check", [h[0] for h in hooked], [7])

    # garbled and cut-short lines never stop a crawl
    with open(rec, "a") as f:
        f.write('{"kind":"message","opcode":"0x578" garbled\n')
        f.write(line("0x22a", b"\x2a\x02", t0 + 40 * MS))   # (too short for a player id)
        f.write(line("0x578", header("NX", "NotAmy"), t0 + 41 * MS))
        f.write(line("0x579", nx_list[:30], t0 + 42 * MS))     # (a list cut short)
    check("scan: a list cut short: the screen is read, no exception",
          ps.scan(None, 17, (t0 + 39 * MS) / 1e9, log=logs.append), None)
    check("scan: non-ASCII text isn't taken as exact", unknown_header(header("caf\xe9", "NotAmy")) is not None, True)

    with open(rec, "a") as f:
        f.write(line("0x578", header("cheap", "Other"), t0 + 50 * MS))
        f.write(line("0x579", LIST, t0 + 51 * MS))
        f.write(line("0x578", header("cheap2", "Other2"), t0 + 52 * MS))
        f.write(line("0x579", LIST, t0 + 53 * MS))
    check("scan: two shops opened since the click: the screen is read",
          ps.scan(None, 17, (t0 + 49 * MS) / 1e9, log=logs.append), None)

    # a new recording (the proxy started again) is followed from its start
    rec2 = os.path.join(tmp, "proxy-20261115-150000.jsonl")
    with open(rec2, "w") as f:
        f.write(line("0x578", header("NX", "NotAmy"), t0 + 60 * MS))
        f.write(line("0x579", LIST, t0 + 61 * MS))
    os.utime(rec2, (time.time() + 5, time.time() + 5))
    check("scan: a new recording is followed", len(ps.scan(None, 17, (t0 + 59 * MS) / 1e9, log=logs.append)["items"]), 5)

    # stale recordings: packet reading turns itself off (no 1.5 s wait per shop)
    for f in (rec, rec2):
        os.utime(f, (time.time() - 3600, time.time() - 3600))
    t = time.time()
    check("scan: a stale recording: the screen is read at once",
          (ps.scan(None, 17, since, log=logs.append), time.time() - t < 0.5), (None, True))
    real_setting = ps._setting
    ps._setting = lambda key, default: tmp if key == "packet_capture_dir" else default
    try:
        check("start: a stale recording: off", (ps.start(log=logs.append), ps.FEED), (None, None))
    finally:
        ps._setting = real_setting
    ps.FEED = None
    check("scan: no recording: the screen is read", ps.scan(None, 17, since, log=logs.append), None)
    check("scan: the mouse is never moved to the scrollbar", moved, [])
finally:
    (sr.grab, sr.find_anchor, sr.read_header, sr.row_images, sr.crop, sr.park_cursor, sr.parked_screen, sr.BUY_HOOK,
     buyer.settings, nx_trade.status) = saved

# the first look at a long recording: its last TAIL_BYTES, from a whole line
big = tempfile.mkdtemp()
with open(os.path.join(big, "proxy-20261115-160000.jsonl"), "w") as f:
    f.write(line("0x1a5", b"\xa5\x01", t0) * 2000)   # (an old room, long before)
    f.write(line("0x1a5", b"\xa5\x01", t0 + 70 * MS))
    f.write(line("0x229", player(9, "late shop"), t0 + 71 * MS))
saved_tail, ps.TAIL_BYTES = ps.TAIL_BYTES, 4096
try:
    tail_feed = ps.Feed(big)
    tail_feed.numbers = feed.numbers
    tail_feed.poll()
    check("first look: only the end of a long recording, cut at a whole line",
          (tail_feed.room_at, [v["title"] for v in tail_feed.signs.values()]), (t0 + 70 * MS, ["late shop"]))
finally:
    ps.TAIL_BYTES = saved_tail

# the capture restarted while the game is connected (2026-11-15 20:49): the old proxy keeps the game's connection and
# writes it to its file, the new one has the new connections; both files are followed, each from where it was left
two = tempfile.mkdtemp()
old_rec = os.path.join(two, "proxy-20261115-134015.jsonl")
new_rec = os.path.join(two, "proxy-20261115-204932.jsonl")
with open(old_rec, "w") as f:
    f.write(line("0x1a5", b"\xa5\x01", t0) * 50)            # (hours of an older recording)
    f.write(line("0x1a5", b"\xa5\x01", t0 + 100 * MS))
    f.write(line("0x229", player(5, "old room shop"), t0 + 101 * MS))
two_feed = ps.Feed(two)
two_feed.numbers = feed.numbers
two_feed.poll()
with open(new_rec, "w") as f:                                # (the new proxy: its own connection 1 too)
    f.write(json.dumps({"kind": "proxy_start", "time_ns": t0 + 102 * MS}) + "\n")
with open(old_rec, "a") as f:                                # (the game's connection, still on the old proxy)
    f.write(line("0x578", header("NX", "NotAmy"), t0 + 110 * MS))
with open(new_rec, "a") as f:
    f.write(line("0x578", header("other", "Other"), t0 + 111 * MS))   # (same connection number, another file)
    f.write(line("0x1a5", b"\xa5\x01", t0 + 90 * MS))     # (an older map load seen late: not the room now)
os.utime(new_rec)                                             # (the new file is the newest)
with open(old_rec, "a") as f:
    f.write(line("0x579", LIST, t0 + 112 * MS))
two_feed.poll()
check("restart: a shop opened through the old proxy is found while the new file is newest",
      [o[1] == header("NX", "NotAmy") for o in two_feed.opened_since(t0 + 105 * MS, 0)], [True])
check("restart: an older map load from the other file doesn't replace the room", two_feed.room_at, t0 + 100 * MS)
check("restart: both files followed", sorted(os.path.basename(p) for p in two_feed.files),
      ["proxy-20261115-134015.jsonl", "proxy-20261115-204932.jsonl"])
before = len(two_feed.opens)
two_feed.poll(); two_feed.poll()
check("restart: nothing is read twice", len(two_feed.opens), before)
os.utime(old_rec, (time.time() - 2 * ps.ACTIVE_S, time.time() - 2 * ps.ACTIVE_S))
two_feed.poll()
check("restart: a recording quiet for ACTIVE_S is let go", [os.path.basename(p) for p in two_feed.files],
      ["proxy-20261115-204932.jsonl"])

# The careful way buys a real order's offer (order 124, 2026-11-25: read in its shop, "WOULD BUY (dry run)", not bought)
import buyer  # noqa: E402
bought = []
saved = buyer.buy_order_now, buyer.verified, buyer.clear_box, buyer.feed
buyer.buy_order_now = lambda hwnd, anchor, o, row, q, room, checked=False: bought.append((o["id"], row, q)) or "bought"
buyer.verified, buyer.clear_box, buyer.feed = (lambda it: True), (lambda h: True), (lambda: None)
o124 = {"id": 124, "item_id": 2044101, "price": 20000, "bundle_size": 1, "seller": "NINANONA", "slot": 4, "units": 1,
        "item_name": "Two-handed Axe Attack Scroll: Intermediate"}
page = [{"item_id": 2044101, "price": 20000, "bundle_size": 1, "position": p, "quantity": 1, "sold": False}
        for p in (1, 3)]
buyer.ORDERS[:] = [o124]
checks.append(("careful way: another seller's shop, another slot: not bought",
               (buyer.on_page(page[:1], 0, None, None, "Someone", 9), list(bought)), (0, [])))
checks.append(("careful way: the order's shop: its offer bought at its row, once",
               (buyer.on_page(page, 0, None, None, "NINANONA", 9), bought, buyer.ORDERS), (1, [(124, 1, 1)], [])))
buyer.buy_order_now, buyer.verified, buyer.clear_box, buyer.feed = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)

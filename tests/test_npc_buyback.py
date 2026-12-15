"""Buying back from the NPC, and an equipment copy sold to him by its place (owner, 2026-12-10: "go back to the npc and
buy it back ... ocr and find the items or packet and the double click to get it back"; four Blue Sauna Robes of 115,000
had gone at 5,400 each, and a Black Napoleon of 270,000 went for the one of 100,000 the trip meant: it sold by name).
Offline: the shop's recorded messages (tests/fixtures/npc_buyback_20261210.json: Illusionists' buy-back on :9, 19:33-
19:36, client-server's full recording) parsed and followed, then a fake shop whose lists the mouse wheel turns one row a
notch, read as the OCR reads them (a name over its "5,400 Mesos").

    python tests/test_npc_buyback.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buyer  # noqa: E402
import npc_trip  # noqa: E402
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks = []
F = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, "tests", "fixtures", "npc_buyback_20261210.json"))).items()
     if k != "_"}
NAMES = {1032013: "Skull Earrings", 1072107: "Blue Pierre Shoes", 1050010: "Blue Sauna Robe", 1332016: "Sai",
         1082086: "Steel Pow", 1102008: "Black Napoleon", 1102004: "Green Napoleon", 1472018: "Steel Slain",
         1092002: "Pan Lid", 1382005: "Arc Staff"}
NPC = {1102004: 13_200, 1472018: 16_500, 1092002: 2_000, 1332016: 13_500, 1382005: 11_500, 1102008: 13_200,
       1050010: 5_400}

# -- the messages
SET = packet_numbers.for_build(0x6B18B39C)
checks.append(("the 2026-12-09 numbers: S npc_shop 0x553, npc_shop_result 0x554, C npc_shop_request 0xf6",
               (SET["server"]["npc_shop"], SET["server"]["npc_shop_result"], SET["client"]["npc_shop_request"]),
               (0x553, 0x554, 0xF6)))
shop = ps.parse_npc_shop(F["open"])
own = [e for e in shop if e["item"] is None]
bb = [e for e in shop if e["item"] is not None]
checks.append(("the opening: 33 entries, the shop's 24 (bows, crossbows, ..., 11 stars), then 9 Buy Back rows",
               (len(shop), len(own), len(bb), own[0]["item_id"], own[0]["price"], own[13]["item_id"],
                [e["index"] for e in shop] == list(range(33))), (33, 24, 9, 1452000, 5000, 2070000, True)))
checks.append(("Buy Back's rows top to bottom, each at what it was sold for",
               [(NAMES[e["item_id"]], e["price"]) for e in bb],
               [("Skull Earrings", 16500), ("Blue Pierre Shoes", 4200)] + [("Blue Sauna Robe", 5400)] * 4
               + [("Sai", 13500), ("Steel Pow", 18000), ("Black Napoleon", 13200)]))
checks.append(("each copy's own record: the robes clean (WDEF 75, 10 slots), 4 serials; the cape WDEF 23, 5 slots",
               (bb[2]["item"]["stats"], bb[2]["item"]["slots_left"], len({e["item"]["serial"] for e in bb[2:6]}),
                bb[8]["item"]["stats"], bb[8]["item"]["slots_left"]),
               ({"STR": 1, "DEX": 1, "INT": 1, "LUK": 1, "MaxHP": 10, "MaxMP": 10, "Weapon Def.": 75}, 10, 4,
                {"LUK": 3, "Weapon Def.": 23, "Accuracy": 4}, 5)))
got = []
for body in (F["open"][:-3], F["open"] + b"\0", F["buy_1"]):
    try:
        ps.parse_npc_shop(body)
        got.append("read")
    except ps.Unknown:
        got.append("Unknown")
checks.append(("cut short, a byte over, not the shop: Unknown (never a wrong list)", got, ["Unknown"] * 3))
checks.append(("ours to him: 4 buys of index 26 (the robes, each the third row as the one above goes), the cape at 28; "
               "a sale of place 4; leaving",
               [ps.parse_npc_shop_request(F[k]) for k in ("buy_1", "buy_4", "buy_5", "sell", "leave")],
               [{"mode": "buy", "index": 26, "item_id": 1050010, "units": 1}] * 2
               + [{"mode": "buy", "index": 28, "item_id": 1102008, "units": 1},
                  {"mode": "sell", "position": 4, "item_id": 1050010, "units": 1}, {"mode": "leave"}]))

feed = ps.Feed(tempfile.mkdtemp(prefix="mm_npc_feed_"))
t0 = 1796952784 * 10**9   # (2026-12-10 19:33:04 CST: the 12-09 numbers)
line = lambda t, d, b, op=None: {"kind": "message", "direction": d, "conn": 1, "time_ns": t,   # noqa: E731
                                 "opcode": op or f"0x{int.from_bytes(b[:2], 'little'):x}", "body_hex": b.hex()}
feed._take(line(t0, "server_to_client", F["open"]))
feed._take(line(t0 + 55 * 10**9, "client_to_server", F["buy_1"], "0xf6"))
feed._take(line(t0 + 55 * 10**9 + 1, "server_to_client", F["mesos_1"]))
feed._take(line(t0 + 55 * 10**9 + 2, "server_to_client", F["result_1"]))
checks.append(("the feed: the shop's opening, our buy, our mesos after it (14,092,906), its answer",
               (len(feed.npc_shop[1]), feed.npc_shop[0] == t0, feed.npc_requests[0][1]["index"], feed.mesos[1],
                feed.npc_results[0][1]), (33, True, 26, 14_092_906, "000102000000")))

# -- a fake shop: its two lists, the wheel, the OCR, the boxes, the game server's answers
time.sleep = lambda s: None
ps.item_name = NAMES.get
buyer.npc_price = lambda iid: NPC.get(iid, 0)


class Fake:
    def __init__(self, bb_rows, held, mesos=14_098_306):
        self.bb = list(bb_rows)                    # Buy Back's rows (parse_npc_shop's)
        self.held = dict(held)                     # our inventory's equipment {place: (item_id, 1, record)}
        self.tops = {"bb": 0, "equip": 0}
        self.box, self.clicked, self.notches, self.stuck, self.wrong_place = None, None, [], False, None
        self.npc_requests, self.mesos, self.npc_shop = [], (1, mesos), (1, shop)
        self.t = 10

    def poll(self):
        pass

    def which(self, at):
        return "bb" if at == npc_trip.BB_WHEEL_AT else "equip"

    def rows(self, lst):
        return ([(NAMES[e["item_id"]], e["price"]) for e in self.bb] if lst == "bb" else
                [(NAMES[v[0]], NPC[v[0]]) for _, v in sorted(self.held.items())])

    def wheel(self, hwnd, down, notches=1, at=npc_trip.WHEEL_AT):
        lst = self.which(at)
        self.notches.append((lst, notches if down else -notches))
        if not self.stuck:
            self.tops[lst] = max(0, min(self.tops[lst] + (notches if down else -notches),
                                        max(0, len(self.rows(lst)) - npc_trip.ROWS)))

    def words(self, hwnd, box):
        if box == npc_trip.BOX:
            return [(w, 700, 368) for w in self.box.split("|")] if self.box else []
        lst = "bb" if box == npc_trip.BB_LIST else "equip"
        rows, top, out = self.rows(lst), self.tops[lst], []
        for r in range(npc_trip.ROWS):
            if top + r < len(rows):
                name, price = rows[top + r]
                y = box[1] + r * npc_trip.ROW_H
                out += [(name, box[0] + 93, y + 14), (f"{price:,}", box[0] + 70, y + 32), ("Mesos", box[0] + 120, y + 32)]
        return out

    def click(self, hwnd, x, y, double=False, **kw):
        if double:
            self.clicked = (x, y)
            self.box = "Are you sure|you want to buy it?" if x < 680 else "Are you sure|you want to sell it?"

    def key(self, k):
        if k != "enter" or not self.box:
            return
        x, y = self.clicked
        lst = "bb" if x < 680 else "equip"
        i = self.tops[lst] + (y - npc_trip.LIST[1] - npc_trip.NAME_DY) // npc_trip.ROW_H
        self.t = max(self.t + 1, time.time_ns())   # (the clock: requests after the click)
        if lst == "bb":
            e = self.bb.pop(i)
            self.npc_requests.append((self.t, {"mode": "buy", "index": len(own) + i, "item_id": e["item_id"], "units": 1}))
            self.mesos = (self.t, self.mesos[1] - e["price"])
        else:
            place = sorted(self.held)[i]
            iid = self.held.pop(place)[0]
            self.npc_requests.append((self.t, {"mode": "sell", "position": self.wrong_place or place, "item_id": iid,
                                               "units": 1}))
            self.mesos = (self.t, self.mesos[1] + NPC[iid])
        self.box = None


def use(fake):
    npc_trip._words, npc_trip._wheel = fake.words, fake.wheel
    sr.click, sr.press_key = fake.click, fake.key
    ps.npc_shop_since = lambda since: (fake, 1, shop)
    ps.mesos_now = lambda: fake.mesos
    ps.inventory_now = lambda: {"equip": dict(fake.held)}
    npc_trip._OPENED[0] = time.time()
    return fake


# what the screen reads
fits = [npc_trip._fits(w, s) for w, s in (
    (("Blue Sauna Robe", 5400), ("robe", 5400)),          # (a highlighted row: "Robe" alone)
    (("Black Napoleon", 13200), ("blacknoleon", 13200)),
    (("Blue Sauna Robe", 5400), ("bluesaunarobe", 540)),   # (another price)
    (("Sai", 13500), ("bluesaunarobe", 5400)),
    (("Sai", 13500), ("", None)))]
checks.append(("a row read: a slip of the name or a part of it fits; another price or name doesn't; nothing read fits",
               fits, [True, True, False, False, True]))
class Words:
    def __init__(self, words):
        self.w = words

    def __call__(self, hwnd, box):
        return self.w


_w = npc_trip._words
npc_trip._words = Words([("Blue Starlight", 538, 372), ("12,600 Mes0s", 555, 390), ("Pansy Earrings", 543, 533),
                         ("13.500Mes0s", 555, 550), ("Work Gloves", 535, 332), ("1,200", 530, 351), ("0OS", 578, 351)])
checks.append(("prices as Brahma's Buy Back read them (19:57): the first number only, not the 0 of \"Mes0s\"",
               npc_trip._rows_seen(None, npc_trip.BB_LIST),
               {0: ("workgloves", 1200), 1: ("bluestarlight", 12600), 5: ("pansyearrings", 13500)}))
npc_trip._words = _w
f = use(Fake(bb, {}))
f.tops["bb"] = 2   # (turned before: back to the top first)
xy = npc_trip._show_row(None, npc_trip.BB_LIST, npc_trip.BB_WHEEL_AT, f.rows("bb"), 8, log=lambda m: None)
checks.append(("Buy Back's 9th row: wheeled to the top, 3 notches down, the 6th row on screen double-clicked at (549, 532)",
               (xy, f.notches, f.tops["bb"]), ((549, 532), [("bb", -5), ("bb", 3)], 3)))
f = use(Fake(bb, {}))
f.stuck = True
try:
    npc_trip._show_row(None, npc_trip.BB_LIST, npc_trip.BB_WHEEL_AT, f.rows("bb"), 8, log=lambda m: None)
    got = "clicked"
except npc_trip.Failed as e:
    got = str(e)[:60]
checks.append(("a list that didn't move as the wheel turned: the rows on screen aren't the server's: Failed, nothing clicked",
               (got.startswith("the list's rows 4-9 don't read"), f.clicked), (True, None)))

# buying back
logs = []
f = use(Fake(bb, {}))
done = npc_trip.buy_back(None, lambda r: r["item_id"] in (1050010, 1102008), logs.append)
checks.append(("buy_back: the 4 robes and the cape, our requests as the game's own (26 x4, 28), 34,800 paid; 4 rows left",
               ([NAMES[e["item_id"]] for e in done], [q["index"] for _, q in f.npc_requests], 14_098_306 - f.mesos[1],
                [NAMES[e["item_id"]] for e in f.bb]),
               (["Blue Sauna Robe"] * 4 + ["Black Napoleon"], [26, 26, 26, 26, 28], 34_800,
                ["Skull Earrings", "Blue Pierre Shoes", "Sai", "Steel Pow"])))
checks.append(("... each logged with its copy and what it cost", logs[-1],
               "  bought back Black Napoleon LUK 3, Weapon Def. 23, Accuracy 4, 5 slots: -13,200 mesos"))
f = use(Fake(bb, {}))
checks.append(("nothing wanted: nothing clicked, not even the tab", (npc_trip.buy_back(None, lambda r: False), f.clicked),
               ([], None)))

# what was sold by mistake: an equipment copy the NPC line no longer sends (its formula fair, by its own stats)
fairs = {1050010: {"fair": 49_999.0, "fair_formula": 115_000.0}, 1032013: {"fair": 39_998.0, "fair_formula": 40_909.0},
         1102008: {"fair": 270_000.0, "fair_formula": 270_000.0}}
store._equip_price = lambda iid, copy, ours=(): fairs.get(iid)
store.npc_sell = lambda tab, iid, copy=None, ours=(): False
checks.append(("sold_by_mistake: a copy not bought for the NPC whose formula fair is 60,000 or more (the robes, the cape);"
               " Skull Earrings (40,909), no price (Shoes, Sai, Pow), a stack: no",
               [npc_trip.sold_by_mistake(e) for e in bb] + [npc_trip.sold_by_mistake(dict(bb[0], item={"kind": 2}))],
               [False, False, True, True, True, True, False, False, True, False]))
_ep2 = store._equip_price
store._equip_price = lambda iid, copy, ours=(): {"fair": 9_999.0, "fair_formula": v}.copy() if (v := {0: 59_999.0, 1: 60_000.0}.get(copy.get("k"))) else None
checks.append(("... formula 59,999: no; 60,000: yes (a credible low of 9,999 doesn't count)",
               [npc_trip.sold_by_mistake(dict(bb[2], item={"kind": 1, "k": k}, price=5_000)) for k in (0, 1)], [False, True]))
store._equip_price = _ep2
store.npc_sell = lambda tab, iid, copy=None, ours=(): True
checks.append(("... a copy bought to sell to the NPC: never", npc_trip.sold_by_mistake(bb[2]), False))

# an equipment copy sold by its place (Illusionists' Equip tab at 19:33, its three Black Napoleons at 10, 12, 14)
held = {1: (1102004, 1, {}), 2: (1472018, 1, {}), 5: (1092002, 1, {}), 6: (1332016, 1, {}), 8: (1382005, 1, {}),
        10: (1102008, 1, {}), 12: (1102008, 1, {}), 14: (1102008, 1, {})}
f = use(Fake(bb, held))
checks.append(("_equip_row: place 10 is the 6th row (no wheel); place 12 the 7th: one notch, the 6th on screen",
               (npc_trip._equip_row(None, 9, "Black Napoleon"), f.notches[-1:],
                npc_trip._equip_row(None, 11, "Black Napoleon"), f.notches[-1], f.tops["equip"]),
               ((779, 532), [("equip", -4)], (779, 532), ("equip", 1), 1)))   # (8 rows: 2 out of view, 2 more to be sure)
try:
    npc_trip._equip_row(None, 2, "Black Napoleon")
    got = "found"
except npc_trip.Failed as e:
    got = str(e)
checks.append(("a place that doesn't hold it (3: empty): Failed, never another copy", got,
               "Black Napoleon: not in inventory place 3 by the game server"))
f = use(Fake(bb, held))
got = npc_trip.sell(None, "equip", "Black Napoleon", 1, 13_200, 11, log=lambda m: None)
checks.append(("sell by place 12: that copy sold (our request names place 12), +13,200; 10 and 14 kept",
               (got, f.npc_requests[-1][1]["position"], sorted(p for p, v in f.held.items() if v[0] == 1102008)),
               (13_200, 12, [10, 14])))
f = use(Fake(bb, held))
f.wrong_place = 10
try:
    npc_trip.sell(None, "equip", "Black Napoleon", 1, 13_200, 11, log=lambda m: None)
    got = "sold"
except npc_trip.Failed as e:
    got = str(e)[:55]
checks.append(("our request names another place: Failed (the trip stops; its Buy Back row says where it went)", got,
               "sold the copy in inventory place 10, not Black Napoleon"))
checks.append(("npc_bound: an equipment copy with its slot (its place - 1)",
               store.npc_bound.__doc__.split("]")[0], "[(tab, name, units, NPC price each, slot)"))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)

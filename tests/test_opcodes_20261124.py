"""The game server's message numbers after the 2026-11-24 game update (build 0x6b04bc71), on that day's recorded messages
(client-server's recording, :5, ch20 room 1, 11:29:53): the room's set field, a shop owner's sign (Seoulstice 'Spot'),
the client's visit, the shop's header and list (1 slot: 4000006 at 22,222, as the screen read it), the server's close
and the client's leave. tools/remap_packets.py on 11-23 -> 11-24: S 0x44e..0x62c all -1 (the shop header 0x578 ->
0x577, the list 0x579 -> 0x578), everything else MapleMarket reads +0. On that recording all 13 shops opened by the
screen read the same items and prices from these messages, and tools/check_shop_layout.py passed.

    python tests/test_opcodes_20261124.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402

B = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, "tests", "fixtures", "opcodes_20261124.json"))).items()}
op = lambda b: struct.unpack_from("<H", b)[0]   # noqa: E731  (a server message's number: its first two bytes)
SET = packet_numbers.for_build(0x6B04BC71)
SERVER = ("set_field", "shop_owner", "shop_header", "shop_list", "shop_closed")

OLD = packet_numbers.for_build(0x6AFD0604)["server"]
checks = [
    ("the numbers in the bodies", [hex(op(B[k])) for k in SERVER], ["0x1a5", "0x229", "0x577", "0x578", "0x577"]),
    ("packet_numbers: the 2026-11-24 build's set has them all", {op(B[k]) for k in SERVER} <= set(SET["server"].values()),
     True),
    ("... the header and list moved down one, the rest kept",
     ({k: SET["server"][k] - OLD[k] for k in SET["server"] if k in OLD}),   # (new-to-fm's messages: 11-24's only)
     {k: (-1 if k in ("shop_header", "shop_item_list") else 0) for k in SET["server"] if k in OLD}),
    ("... recordings from 2026-11-24 without a build record take it", packet_numbers.for_time(1795541393 * 10**9)["name"],
     "2026-11-24"),
    ("set field: room 1, ch20", (ps.map_id(B["set_field"]) - ps.FM_MAP, ps.channel_of(B["set_field"])), (1, 20)),
    ("the shop owner's sign", ps.parse_shop(B["shop_owner"]), {"title": "Spot", "shop_id": 1, "users": 2, "x": 672,
                                                              "y": 34, "permit": 5140000}),
    ("the shop's header", ps.parse_header(B["shop_header"]), {"object_id": 1, "title": "Spot", "seller": "Seoulstice",
                                                              "seller_id": 198117200}),
    ("the shop's list: 1 slot, 4000006 at 22,222", [(i["item_id"], i["price"]) for i in ps.parse_items(B["shop_list"])],
     [(4000006, 22222)]),
    ("the client's visit names the shop's object (action 2, id at 6); the leave is action 3",
     (B["client_visit"][2], struct.unpack_from("<I", B["client_visit"], 6)[0], B["client_leave"][2]), (2, 1, 3)),
]

# the Feed, as the proxy writes them: the room, its sign, the visit, the open shop paired, the close and the leave
feed = ps.Feed(os.path.join(ROOT, "captures", "packets"))
feed.numbers = SET
t0 = 1795541393000000000
seq = [("s", "set_field"), ("s", "shop_owner"), ("c", "client_visit"), ("s", "shop_header"), ("s", "shop_list"),
       ("c", "client_leave"), ("s", "shop_closed")]
for i, (d, k) in enumerate(seq):
    number = SET["client"]["mini_room_action"] if d == "c" else op(B[k])
    feed._take({"kind": "message", "direction": "client_to_server" if d == "c" else "server_to_client", "conn": 5,
                "time_ns": t0 + i * 1000, "opcode": hex(number), "body_hex": B[k].hex()}, "rec")
owner = struct.unpack_from("<I", B["shop_owner"], 2)[0]
checks += [
    ("Feed: the room and channel", (feed.map, feed.channel), (ps.FM_MAP + 1, 20)),
    ("Feed: the sign under its owner", feed.signs.get(owner, {}).get("title"), "Spot"),
    ("Feed: the visit (to object 1), the shop opened (header and list paired), the leave and the server's close",
     ([o for _, o in feed.visits], len(feed.opens), len(feed.leaves), len(feed.closes)), ([1], 1, 1, 1)),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

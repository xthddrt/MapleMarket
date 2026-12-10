"""The game server's message numbers after the 2026-12-09 game update (build 0x6b18b39c), on that day's recorded messages
(client-server's recording, :6, ch17 room 17, 13:12:34): the room's set field, a shop owner's sign (PandaaBurr 'ETC'),
the client's visit, the shop's header and list (1 slot: 1092002 at 220,000, as the screen read it), the server's close
and the client's leave. tools/remap_packets.py on 12-09 06:14 -> 12-09 13:08: S 0x1a5..0x239 -2, S 0x576..0x62b -10,
C 0x161..0x194 -5 (the client's shop visit and leave 0x181 -> 0x17c), the rest MapleMarket reads +0. On that recording
all 18 shops' lists read to their end (tools/check_shop_layout.py), and the 14 the screen saved read the same 69 slots
(item, price, quantity, bundle, sold) from these messages (tools/check_packet_shops.py).

    python tests/test_opcodes_20261209.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402

B = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, "tests", "fixtures", "opcodes_20261209.json"))).items()}
op = lambda b: struct.unpack_from("<H", b)[0]   # noqa: E731  (a server message's number: its first two bytes)
SET = packet_numbers.for_build(0x6B18B39C)
SERVER = ("set_field", "shop_owner", "shop_header", "shop_list", "shop_closed")

OLD = packet_numbers.for_build(0x6B04BC71)
# (new-to-fm's island numbers, in the set since 12-10: their shifts are tests/test_island_numbers.py's)
ISLAND = {"mob_enter", "mob_control", "mob_leave", "mob_move", "mob_hp", "drop_enter", "drop_leave", "quest", "npc_talk",
          "attack", "mob_control_move", "pick_up", "ap_up", "sp_up", "use_item"}
checks = [
    ("the numbers in the bodies", [hex(op(B[k])) for k in SERVER], ["0x1a3", "0x227", "0x56d", "0x56e", "0x56d"]),
    ("packet_numbers: the 2026-12-09 build's set has them all", {op(B[k]) for k in SERVER} <= set(SET["server"].values()),
     True),
    ("... moved from 11-24's: rooms and signs -2, the shop's messages -10, the client's visit and buy -5",
     ({k: SET["server"][k] - OLD["server"][k] for k in SET["server"] if k in OLD["server"] and k not in ISLAND},
      {k: SET["client"][k] - OLD["client"][k] for k in SET["client"] if k in OLD["client"] and k not in ISLAND}),
     ({k: -10 if k.startswith("shop_") and k != "shop_in_field" or k == "mini_room_member" else
       -2 if k in ("set_field", "user_enter_field", "user_leave_field", "change_channel_refused", "shop_in_field") else 0
       for k in SET["server"] if k in OLD["server"] and k not in ISLAND},
      {k: -5 if k in ("mini_room_action", "shop_buy") else 0 for k in SET["client"] if k in OLD["client"] and k not in ISLAND})),
    ("... recordings from 2026-12-09 13:10 CST without a build record take it",
     (packet_numbers.for_time(1796843399 * 10**9)["name"], packet_numbers.for_time(1796843554 * 10**9)["name"]),
     ("2026-11-24", "2026-12-09")),
    ("set field: room 17, ch17", (ps.map_id(B["set_field"]) - ps.FM_MAP, ps.channel_of(B["set_field"])), (17, 17)),
    ("the shop owner's sign", ps.parse_shop(B["shop_owner"]), {"title": "ETC", "shop_id": 13, "users": 2, "x": -49,
                                                              "y": 1425, "permit": 5140006}),
    ("the shop's header", ps.parse_header(B["shop_header"]), {"object_id": 13, "title": "ETC", "seller": "PandaaBurr",
                                                              "seller_id": 79479883}),
    ("the shop's list: 1 slot, 1092002 at 220,000", [(i["item_id"], i["price"]) for i in ps.parse_items(B["shop_list"])],
     [(1092002, 220000)]),
    ("the client's visit names the shop's object (action 2, id at 6); the leave is action 3",
     (B["client_visit"][2], struct.unpack_from("<I", B["client_visit"], 6)[0], B["client_leave"][2]), (2, 13, 3)),
]

# the Feed, as the proxy writes them: the room, its sign, the visit, the open shop paired, the close and the leave
feed = ps.Feed(os.path.join(ROOT, "captures", "packets"))
feed.numbers = SET
t0 = 1796843554000000000
seq = [("s", "set_field"), ("s", "shop_owner"), ("c", "client_visit"), ("s", "shop_header"), ("s", "shop_list"),
       ("c", "client_leave"), ("s", "shop_closed")]
for i, (d, k) in enumerate(seq):
    number = SET["client"]["mini_room_action"] if d == "c" else op(B[k])
    feed._take({"kind": "message", "direction": "client_to_server" if d == "c" else "server_to_client", "conn": 5,
                "time_ns": t0 + i * 1000, "opcode": hex(number), "body_hex": B[k].hex()}, "rec")
owner = struct.unpack_from("<I", B["shop_owner"], 2)[0]
checks += [
    ("Feed: the room and channel", (feed.map, feed.channel), (ps.FM_MAP + 17, 17)),
    ("Feed: the sign under its owner", feed.signs.get(owner, {}).get("title"), "ETC"),
    ("Feed: the visit (to object 13), the shop opened (header and list paired), the leave and the server's close",
     ([o for _, o in feed.visits], len(feed.opens), len(feed.leaves), len(feed.closes)), ([13], 1, 1, 1)),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

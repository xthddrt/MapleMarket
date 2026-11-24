"""The game server's message numbers after the 2026-11-18 game update, on that day's recorded messages (client-server's
recording, ch15): a set field (room 17), a shop owner entering (room 16), a player leaving, a shop's header and list
(Byung2 'chillin', 12:52:38: 3 slots, as the screen read them). Each read by packet_shop's parsers and its Feed, and
each in packet_numbers.py's set for that build. The next update: tools/remap_packets.py, a new set in
packet_numbers.py, and new bodies recorded here.

    python tests/test_opcodes_20261118.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402

B = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, "tests", "fixtures", "opcodes_20261118.json"))).items()}
op = lambda b: struct.unpack_from("<H", b)[0]   # noqa: E731  (a message's number: its first two bytes)

checks = [
    ("the numbers in the bodies", [hex(op(B[k])) for k in ("set_field", "shop_owner", "player_leaves", "shop_header",
                                                           "shop_list")], ["0x1a5", "0x229", "0x22a", "0x578", "0x579"]),
    ("packet_numbers: the 2026-11-18 build's set has them all",
     {op(b) for b in B.values()} <= set(packet_numbers.for_build(0x6AFD0604)["server"].values()), True),
    ("set field: room 17, ch15", (ps.map_id(B["set_field"]) - ps.FM_MAP, ps.channel_of(B["set_field"])), (17, 15)),
    ("the shop owner's sign", ps.parse_shop(B["shop_owner"]), {"title": "chillin", "shop_id": 45, "users": 2, "x": 652,
                                                              "y": -86, "permit": 5140000}),
    ("the shop's header", ps.parse_header(B["shop_header"]), {"object_id": 45, "title": "chillin", "seller": "Byung2",
                                                              "seller_id": 95211080}),
    ("the shop's list: 3 slots, the first 2043102 at 499,999", (len(ps.parse_items(B["shop_list"])),
     ps.parse_items(B["shop_list"])[0]["item_id"], ps.parse_items(B["shop_list"])[0]["price"]), (3, 2043102, 499999)),
]

# the Feed, as the proxy writes them: the room, its sign, the open shop paired
feed = ps.Feed(os.path.join(ROOT, "captures", "packets"))
t0 = 1795027905000000000
for i, k in enumerate(("set_field", "shop_owner", "shop_header", "shop_list")):
    feed._take({"kind": "message", "direction": "server_to_client", "conn": 5, "time_ns": t0 + i * 1000,
                "opcode": hex(op(B[k])), "body_hex": B[k].hex()}, "rec")
owner = struct.unpack_from("<I", B["shop_owner"], 2)[0]
checks += [
    ("Feed: the room and channel", (feed.map, feed.channel), (ps.FM_MAP + 17, 15)),
    ("Feed: the sign under its owner", feed.signs.get(owner, {}).get("title"), "chillin"),
    ("Feed: the shop opened (header and list paired)", len(feed.opens), 1),
]
feed._take({"kind": "message", "direction": "server_to_client", "conn": 5, "time_ns": t0 + 9000, "opcode": "0x22a",
            "body_hex": struct.pack("<HI", 0x22A, owner).hex()}, "rec")
checks.append(("Feed: a player whose character id is the owner's account number leaving: the sign stays",
               owner in feed.signs, True))
character = struct.unpack_from("<I", B["shop_owner"], 6)[0]   # (the player leaving names only the character)
feed._take({"kind": "message", "direction": "server_to_client", "conn": 5, "time_ns": t0 + 9500, "opcode": "0x22a",
            "body_hex": struct.pack("<HI", 0x22A, character).hex()}, "rec")
checks.append(("Feed: the owner leaving (by the character id) takes the sign away", owner in feed.signs, False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

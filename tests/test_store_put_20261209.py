"""The client's store message after the 2026-12-09 game update (build 0x6b18b39c): our store's puts, as Brahma (:11) listed
them at 13:21 CST in channel 6 room 4 (client-server's recording names them 0x17d, the set's shop_buy: its run 0x161..0x1a5
moved -5 like mini_room_action's). Four of its sixteen, each as the store's plan listed it: Steely Throwing Knives x1 at
17,699,999 (Use tab, place 4), Overall Armor LUK Scroll: Intermediate x2 at 831,999 (place 18), Earring LUK Scroll:
Lesser x4 at 38,199 (place 13), Black Sack: Mano x2 at 191,999 (place 20). The same message with action 3 is a buy in
another's shop (packet_shop.bought_since): none recorded yet on this build.

    python tests/test_store_put_20261209.py      ends with FAILURES: n
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402

FIX = json.load(open(os.path.join(ROOT, "tests", "fixtures", "store_put_20261209.json")))
SET = packet_numbers.for_build(0x6B18B39C)

feed = ps.Feed(os.path.join(ROOT, "captures", "packets"))
feed.numbers = SET
t0 = 1796844060000000000
for i, body in enumerate(FIX["puts"]):
    feed._take({"kind": "message", "direction": "client_to_server", "conn": 5, "time_ns": t0 + i * 1000,
                "opcode": hex(SET["client"]["shop_buy"]), "body_hex": body}, "rec")

checks = [
    ("the recording's number for these is the set's shop_buy", int(FIX["recorded_opcode"], 16), SET["client"]["shop_buy"]),
    ("Feed: each put (tab, place, bundles, each, price) as listed", [p[1:] for p in feed.puts],
     [(2, 4, 1, 1, 17_699_999), (2, 18, 2, 1, 831_999), (2, 13, 4, 1, 38_199), (2, 20, 2, 1, 191_999)]),
    ("Feed: no buy and no take-out read from them", (feed.buys, feed.takeouts), ([], [])),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)

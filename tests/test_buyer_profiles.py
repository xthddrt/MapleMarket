"""Buyer profiles (owner, 2026-11-29: "log it in terms of buyers who actually buy something. to get a list of buyer
profiles"): a player's level, guild and fame from S user_enter_field, their look (gender, job, every item worn, pet)
from S mini_room_member action 0, kept by name in the feed, and written with each sale of our store. Offline, on
made-up bodies laid out as client-server docs/reference/fields/s-users.md and s-shops.md say (checked on :8's
recording, 10 of 10 sales of 2026-11-29 profiled).

    python tests/test_buyer_profiles.py      ends with FAILURES: n
"""
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import store_policy  # noqa: E402

checks = []


def text(s):
    return struct.pack("<H", len(s)) + s.encode()


def enter(name, level, guild, fame, cid=1234):
    return (b"\x29\x02" + struct.pack("<III", 999, cid, 0) + struct.pack("<I", level) + text(name) + text("")
            + struct.pack("<I", 7) + text(guild) + bytes(6) + b"\x01" + struct.pack("<i", fame) + bytes(40))


def look(name, job, worn, nx, pet):
    b = b"\x01\x00" + bytes(4) + struct.pack("<II", 21000, job) + b"\x00" + struct.pack("<I", 31000)
    for items in (worn, nx):
        b += b"".join(struct.pack("<BI", slot, i) for slot, i in items) + b"\xff"
    return b + bytes(25) + struct.pack("<I", pet) + bytes(256) + struct.pack("<I", 0) + (name.encode() + bytes(13))[:13]


def members(*people):
    b = b"\x76\x05" + struct.pack("<II", 0, len(people))
    for name, cid, lk in people:
        b += struct.pack("<II", cid, 555) + text(name) + (b"\x01" + lk if lk else b"\x00")
    return b


name, p = ps.entered_player(enter("Buyer01", 47, "Crew", -3))
checks.append(("user_enter_field: level, guild, fame", (name, p), ("Buyer01", {"character_id": 1234, "level": 47,
                                                                                "guild": "Crew", "fame": -3})))
checks.append(("... an escaped id (0, then the id)", ps.entered_player(
    b"\x29\x02" + struct.pack("<IIII", 999, 0, 62, 0) + struct.pack("<I", 9) + text("Esc") + text("") + struct.pack("<I", 0)
    + text("") + bytes(6) + b"\x00" + struct.pack("<i", 0) + bytes(40))[1]["character_id"], 62))
body = members(("Owner", 1, look("Owner", 0, [], [], 0)), ("Buyer01", 1234,
                                                            look("Buyer01", 420, [(1, 1002144), (11, 1472007)],
                                                                 [(1, 1002186)], 5000005)), ("", 0, None))
got = ps.shop_members(body)
checks.append(("mini_room_member action 0: each visitor's job, gender, items worn (NX too) and pet",
               got["Buyer01"], {"gender": "F", "job": 420, "items": [1002144, 1472007, 1002186], "pet": 5000005,
                                "character_id": 1234}))
checks.append(("... the empty slot skipped, the owner kept", sorted(got), ["Buyer01", "Owner"]))

f = ps.Feed(tempfile.mkdtemp())
f._note_person("Buyer01", p, 1)
f._note_person("Buyer01", got["Buyer01"], 2)
ps.FEED = f
checks.append(("both kept together by name", (ps.person("Buyer01")["level"], ps.person("Buyer01")["pet"]), (47, 5000005)))
store_policy_profile = store_policy.profile({"at": "2026-11-29T08:31:08-06:00", "buyer": "Buyer01", "item_id": 2044702,
                                             "name": "Claw Attack Scroll: Greater", "units": 1, "each": 83_999,
                                             "paid": 83_999})
checks.append(("a sale's profile: the sale, the buyer's level, job, pet and every item worn by name",
               (store_policy_profile["known"], store_policy_profile["level"], store_policy_profile["job"],
                store_policy_profile["pet"], len(store_policy_profile["wears"]), "account" in str(store_policy_profile)),
               (True, 47, 420, "White Bunny", 3, False)))
checks.append(("a buyer the game told us nothing about: known False",
               store_policy.profile({"at": "x", "buyer": "Nobody", "item_id": 1, "name": "x", "units": 1, "each": 1,
                                     "paid": 1})["known"], False))
ps.PEOPLE_MAX, f.people = 3, {}
for i in range(5):
    f._note_person(f"p{i}", {"level": i}, i)
checks.append(("the oldest dropped past PEOPLE_MAX", sorted(f.people), ["p2", "p3", "p4"]))

bad = 0
for n, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), n, "" if ok else f"(got {got_!r}, want {want!r})")
print("FAILURES:", bad)

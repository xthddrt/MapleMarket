"""Who is in a shop we enter, from the game's messages (packet_shop.shop_people, Feed.alone_in_shop; owner, 2026-11-28:
a buy order's buy a touch slower only while nobody else is in the shop). Made-up messages in the 2026-11-24 build's
numbers; the layout as client-server's s-shops.md, checked on all 97 of :8's entries 2026-11-27/28. No game."""
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402

T0 = 1_795_900_000 * 10**9   # (the 2026-11-24 build's time: its numbers)
s = lambda text: struct.pack("<H", len(text)) + text.encode()   # noqa: E731


def look(name):
    worn = bytes([5]) + struct.pack("<I", 1040002) + b"\xff"   # (one item worn, no cash items)
    return (bytes(19) + worn + b"\xff" + bytes(25) + bytes(5) + struct.pack("<I", 0) + bytes(256) + bytes(4)
            + (name.encode() + bytes(13))[:13])


def slot(name):
    return struct.pack("<II", 7, 8) + s(name) + (b"\x01" + look(name) if name else b"\x00")


def header(*names):
    names = list(names) + [""] * (4 - len(names))
    return (struct.pack("<HIIII", 0x577, 2, 0, 3, 555) + s("Cheap scrolls") + struct.pack("<III", 2, 11, 12)
            + s(names[0]) + struct.pack("<III", 5140000, 12, 4) + b"".join(slot(n) for n in names) + struct.pack("<H", 0))


msg = lambda t, op, body: {"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": t,  # noqa: E731
                           "opcode": hex(op), "body_hex": body.hex()}
checks = [("the owner and we: 2", ps.shop_people(header("Owner", "Brahma")), 2),
          ("and one more: 3", ps.shop_people(header("Owner", "Brahma", "Someone")), 3)]
try:
    ps.shop_people(header("Owner", "Brahma")[:60])
    checks.append(("a cut message: Unknown", False, True))
except ps.Unknown:
    checks.append(("a cut message: Unknown", True, True))
f = ps.Feed(tempfile.mkdtemp())
f.poll = lambda: None
f._take(msg(T0, 0x577, header("Owner", "Brahma")))
checks.append(("entered with nobody else: alone", f.alone_in_shop(), True))
f._take(msg(T0 + 10**9, 0x576, struct.pack("<HI", 0x576, 3) + struct.pack("<II", 2, 2)))   # (one leaving: still alone)
checks.append(("... one leaving: still alone", f.alone_in_shop(), True))
f._take(msg(T0 + 2 * 10**9, 0x576, struct.pack("<HI", 0x576, 0) + bytes(8)))   # (the member list: someone came in)
checks.append(("... someone comes in: not alone", f.alone_in_shop(), False))
f._take(msg(T0 + 3 * 10**9, 0x577, header("Other", "Brahma", "Someone")))
checks.append(("the next shop with someone in it: not alone", f.alone_in_shop(), False))
f._take(msg(T0 + 4 * 10**9, 0x577, header("Third", "Brahma")))
checks.append(("the next, nobody else (an earlier walk-in doesn't count): alone", f.alone_in_shop(), True))
bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)

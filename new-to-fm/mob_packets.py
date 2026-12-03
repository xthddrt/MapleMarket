"""Mobs, our attacks, drops and pick-ups from the game's messages (the owner's Maple Island run, 2026-11-27, segment
2e of new-to-fm/docs/LEVEL15_RECORDING.md: captures/level15/seg2e-20261127-141154/packets-decoded.jsonl; findings
in the side-session note logic2-fight.md). Numbers are build 2026-11-24's (packet_numbers.py: client-server decodes
the client's wire opcodes to these). Every body here is the whole message: its 2-byte opcode first (the client's: its
wire opcode), as the recordings hold it. Mob ids are object ids (per map visit), not template ids: the spawn's mob kind
is a small per-map number (spawn byte 8), its template id wasn't found in plain.

  S 0x3c4 mob_enter / S 0x3d0 mob_control (313 bytes): u8 at 2 (0x3d0: 1 = we control it), u32 mob id at 3, u8 kind
          at 8, ... x, y (int16) at 206, u8 move action, u16 foothold. S 0x3d0 of 7 bytes: control taken away.
  S 0x3cf mob_leave (16): u32 mob id, u8 how: 1 killed, 0 gone (out of the map / we left).
  S 0x3ee mob_hp (11): u32 mob id, u8 HP left in percent (after our hit).
  C 0x2fc mob_move (we control the mob, as the only player near it): u32 mob id at 2; its path as our own move's
          (packet_shop.own_move): x, y at 53, u16 count at 61, 21-byte fragments from 63 (command 0: x, y at +1).
          Each starts where the last one ended (15,736 of 15,736 within the run, 99% exactly).
  C 0xe1  melee_attack: u8 at 3 mobs hit (0: a swing at nothing); u8 at 18 1 = facing left (276/277 by the mob's
          side); x, y of us at 36; per mob (from 125): u32 mob id,
          damage u32 at +11, the mob's x, y at +23. Holds the text "User Melee".
  S 0x46c drop_enter (126 mesos / 134 items): u8 at 3 (1: dropping now), u32 drop id at 4, u8 at 8 1 = mesos, u32 at 21
          mesos or item id, u32 at 25 owner's character id, x, y at 30, u32 at 42 the mob it came from.
  S 0x46f drop_leave (11): u32 drop id, u8 how (2: picked up by the character id that follows; 7 bytes: gone).
  C 0x329 pick_up (36): x, y of us at 11, u32 drop id at 15.
  S 0x7e  own_stat_changed, the EXP-only form (19 bytes, bytes 3-8 = 00 01 00 00 01 00): our EXP so far, u32 at 9.
"""
import struct

KILLED, GONE = 1, 0
EXP_ONLY = bytes.fromhex("000100000100")


def mob_enter(b):
    """S 0x3c4 / S 0x3d0 (313 bytes): (mob id, kind, x, y), or None (S 0x3d0's 7 bytes: control taken away)."""
    if len(b) < 313:
        return None
    return struct.unpack_from("<I", b, 3)[0], b[8], *struct.unpack_from("<hh", b, 206)


def mob_leave(b):
    """S 0x3cf: (mob id, KILLED or GONE)."""
    return struct.unpack_from("<I", b, 2)[0], b[6]


def mob_hp(b):
    """S 0x3ee: (mob id, HP left %)."""
    return struct.unpack_from("<I", b, 2)[0], b[6]


def mob_move(b):
    """C 0x2fc: (mob id, x, y) where its path ends."""
    x, y = struct.unpack_from("<hh", b, 53)
    off = 63
    for _ in range(struct.unpack_from("<H", b, 61)[0]):
        if off + 21 > len(b) or b[off] != 0:
            break
        x, y = struct.unpack_from("<hh", b, off + 1)
        off += 21
    return struct.unpack_from("<I", b, 2)[0], x, y


def mob_move_other(b):
    """S 0x3d7, a mob moved by another player (its controller): (mob id, x, y, vx, foothold) where its path ends.
    Layout as our own C 0x2fc's path: start x, y, vx, vy at 30, u16 count at 38, 21-byte fragments from 40 (cmd 0:
    x, y, vx, vy, foothold at +1); each starts where the last ended (356 of 363, 2026-11-27 18:07). Without these
    another player's mobs stood still at their spawn for us, and we chased them (18:00)."""
    mob = struct.unpack_from("<I", b, 2)[0]
    x, y = struct.unpack_from("<hh", b, 30)
    vx, fh, off = 0, None, 40
    for _ in range(struct.unpack_from("<H", b, 38)[0]):
        if off + 21 > len(b) or b[off] != 0:
            break
        x, y, vx, _, fh = struct.unpack_from("<hhhhH", b, off + 1)
        off += 21
    return mob, x, y, vx, fh


def attack(b):
    """C 0xe1: (our x, our y, facing left, [(mob id, damage, mob x, mob y)])."""
    x, y = struct.unpack_from("<hh", b, 36)
    hits = []
    if b[3] and len(b) >= 152:
        mob, = struct.unpack_from("<I", b, 125)
        dmg, = struct.unpack_from("<I", b, 136)
        hits.append((mob, dmg, *struct.unpack_from("<hh", b, 148)))
    return x, y, b[18] == 1, hits


def drop_enter(b):
    """S 0x46c: (drop id, mesos?, amount or item id, owner id, x, y, from mob id)."""
    return (struct.unpack_from("<I", b, 4)[0], b[8] == 1, struct.unpack_from("<I", b, 21)[0],
            struct.unpack_from("<I", b, 25)[0], *struct.unpack_from("<hh", b, 30), struct.unpack_from("<I", b, 42)[0])


def drop_leave(b):
    """S 0x46f: (drop id, how, by character id or None)."""
    return struct.unpack_from("<I", b, 2)[0], b[6], struct.unpack_from("<I", b, 7)[0] if len(b) >= 11 else None


def pick_up(b):
    """C 0x329: (our x, our y, drop id)."""
    return *struct.unpack_from("<hh", b, 11), struct.unpack_from("<I", b, 15)[0]


def exp(b):
    """S 0x7e: our EXP so far when it's the EXP-only form, else None."""
    return struct.unpack_from("<I", b, 9)[0] if len(b) == 19 and b[3:9] == EXP_ONLY else None


def selfcheck():
    """Real bodies from the owner's recording (seg2e, 2026-11-27)."""
    other = bytes.fromhex("d703a6238b0100ff00000000000000000000000000000000000000000000cd08230000000000040000ba082300d5ff00009800000000000000"
                          "03c2010000b7082300000000009800000000000000025a")
    assert mob_move_other(other)[:3] == (0x18b23a6, 2234, 35), mob_move_other(other)
    h = bytes.fromhex
    assert mob_enter(h(SPAWN)) == (0x0171063D, 2, 611, -218)
    assert mob_enter(h(CONTROL)) == (0x0174A8B4, 2, 138, -265)
    assert mob_enter(h("d00300b4a87401")) is None
    assert mob_leave(h("cf031c43750101000000000000000000")) == (0x0175431C, KILLED)
    assert mob_hp(h("ee031c4375013500000000")) == (0x0175431C, 53)
    assert attack(h(ATTACK)) == (812, 395, False, [(0x0175431C, 19, 873, 395)])
    assert attack(h("dd5501000000000000000000000000000000000111000000") + bytes(106))[3] == []
    assert mob_move(h(MOVE)) == (0x01726C4C, 29, -305)
    assert drop_enter(h(DROP)) == (0x1B3B, False, 4000001, 0x1064B1, 2443, -685, 0x0174BB94)
    assert drop_leave(h("6f04381b000002b1641000")) == (0x1B38, 2, 0x1064B1)
    assert pick_up(h("8e3d0193345c0000000000cf0abbfe381b0000000000000100010200000102000c000000")) == (2767, -325, 0x1B38)
    assert exp(h("7e000000010000010002000000000000000000")) == 2
    print("mob_packets selfcheck: ok")


# (bodies for the selfcheck, whole messages from the recording)
MOVE = "d6ec4c6c7201010000ff00000000000000000000000000000000000001000000ccddff00ccddff005087d93c0000000001000000004300e8fe000000000100001d00cffedcffe8ff68000000000000000338040000000faa8ebe790af8ee68000000d6907fd1000000000300000000010000fd7f5b00"
SPAWN = "c403003d0671010102000000000000e0ff00000000830000000080ffff000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035850000000000000000000000000000000000000000000000000000000000000000000000358500000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003585000000000000000000000000630226ff026900660000ff9500f7fe640000002d0000000000000000000000000000000000000000000000ffffffff000000000000000022000000006400000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
CONTROL = "d00301b4a874010102000000000000e0ff00000000830000000080ffff0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000358500000000000000000000000000000000000000000000000000000000000000000000003585000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035850000000000000000000000008a00f7fe056600680000ff1900cbfe640000002d0000000000000000000000000000000000000000000000ffffffff00000000010000003000000000640000000000000000000000000000000000000000000000000000000000000000000000000000000000b164100000"
ATTACK = "dd550101000000000000000000000000000000060000009fae3408010500000013a65b002c038b01000000002c038b010000000000000000000000000000000000000000000000000000000100000001000000000a0055736572204d656c6565a5010000000000000000000000000000000100000000000000000000001c4375010200000001000013000000000000000107000769038b0169038b0162037a01a501000000000000010000020000000000010154036a017f038b0146ebc14f9d3a855a46ebc14f03000000000085656212010000002b9cb5b9070000000110007b000080e8da8f00"
DROP = "6c0400013b1b0000000000000000a00f000000000001093d00b1641000008b0953fd000000000000000094bb740100000000000000000000000000000000000000000000000000000000000000000000000000000000810953fd470100000000008005bb46e617020100000000000000000000000000000000000000b1641000000000000000"


if __name__ == "__main__":
    selfcheck()

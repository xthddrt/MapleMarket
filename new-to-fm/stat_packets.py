"""Our own character's stats, AP and SP spending, item use and key bindings, read from the game's messages (bodies as
client-server's proxy-decode gives them: the 2-byte opcode first). From the owner's level 1-9 play on 2026-11-27
(captures/level15/seg2e-20261127-141154; new-to-fm/docs/LEVEL15_RECORDING.md), so the C numbers here are
the 2026-11-24 build's (AP spend is 0x137 since 2026-12-09: packet_numbers.py). Pure functions on bytes.

    python new-to-fm/stat_packets.py      (the self-check, on bodies from that recording)
"""
import struct

# S 0x7e own_stat_changed: u8 unlock, u8, u8, u32 mask, the masked stats in bit order, u8 has_d [u8 d], u8 has_pair
# [i32 i32]. Sizes as seen 2026-11-27 (client-server's parser lays out only mask 0): level is 4 bytes here.
STATS = [(0x10, "level", "<I"), (0x20, "job", "<H"), (0x40, "str", "<H"), (0x80, "dex", "<H"), (0x100, "int", "<H"),
         (0x200, "luk", "<H"), (0x400, "hp", "<I"), (0x800, "max_hp", "<I"), (0x1000, "mp", "<I"),
         (0x2000, "max_mp", "<I"), (0x4000, "ap", "<H"), (0x8000, "sp", None), (0x10000, "exp", "<q"),
         (0x40000, "mesos", "<q")]
KNOWN = sum(bit for bit, _, _ in STATS)
DEX = 0x80


def stat_changed(b):
    """{stat: value} of an S 0x7e (sp: {job slot: points}); ValueError for a mask bit not laid out or bytes left over."""
    mask = struct.unpack_from("<I", b, 5)[0]
    if mask & ~KNOWN:
        raise ValueError(f"stat mask {mask:#x}: bits {mask & ~KNOWN:#x} not laid out")
    out, off = {"unlock": b[2]}, 9
    for bit, name, fmt in STATS:
        if not mask & bit:
            continue
        if fmt is None:   # SP: u8 n, then n x (u8 job slot, u32 points)
            n, off = b[off], off + 1
            out[name] = {b[off + 5 * i]: struct.unpack_from("<I", b, off + 5 * i + 1)[0] for i in range(n)}
            off += 5 * n
        else:
            out[name] = struct.unpack_from(fmt, b, off)[0]
            off += struct.calcsize(fmt)
    off += 2 if b[off] else 1        # has_d [d]
    off += 9 if b[off] else 1        # has_pair [i32 i32]
    if off != len(b):
        raise ValueError(f"stat mask {mask:#x}: {len(b) - off} bytes left over")
    return out


def ap_spend(b):
    """C 0x13b: [(stat mask, points)] (the owner: DEX 0x80, all 5, one message a level)."""
    n = struct.unpack_from("<I", b, 6)[0]
    return [struct.unpack_from("<II", b, 10 + 8 * i) for i in range(n)]


def skill_up(b):
    """C 0x13d: (skill id, points): 1000 Three Snails, 1001 Recovery, 1002 Nimble Feet."""
    return struct.unpack_from("<II", b, 6)


def item_use(b):
    """C 0x110: (inventory slot, item id): 2010002 Egg (+60 HP)."""
    return struct.unpack_from("<HI", b, 6)


def key_map(b):
    """C 0x199 key bindings change: [(scancode, type, action)]; type 0 nothing, 1 skill (id), 2 item (id), 5 action
    (0x34 attack, 0x35 jump). Scancodes: 0x02 '1', 0x1d Ctrl, 0x29 `, 0x2a Shift, 0x2e C, 0x38 Alt."""
    n = b[12]   # (after the opcode, u16 0 and 8 x ff)
    return [struct.unpack_from("<BBI", b, 13 + 6 * i) for i in range(n)]


if __name__ == "__main__":
    h = bytes.fromhex
    assert stat_changed(h("7e00" "0000010000010002000000000000000000")) == {"unlock": 0, "exp": 2}
    assert stat_changed(h("7e00" "000001000400003f0000000000")) == {"unlock": 0, "hp": 63}
    assert stat_changed(h("7e00" "0100010000040005000000000000000000")) == {"unlock": 1, "mesos": 5}
    assert stat_changed(h("7e00" "0100018040000011000000010500")) == {"unlock": 1, "dex": 17, "ap": 0}
    assert stat_changed(h("7e00" "000001008000000100010000000000")) == {"unlock": 0, "sp": {0: 1}}
    assert stat_changed(h("7e00" "00000110fc010002000000420000004200000011000000110000000500010001000000010000000000"
                          "00000000")) == {"unlock": 0, "level": 2, "hp": 66, "max_hp": 66, "mp": 17, "max_mp": 17,
                                              "ap": 5, "sp": {0: 1}, "exp": 1}
    assert ap_spend(h("97aec5c55c00010000008000000005000000")) == [(DEX, 5)]
    assert skill_up(h("2d511bd95c00ea03000001000000")) == (1002, 1)
    assert item_use(h("a62e67d36100010092ab1e0001000000")) == (1, 2010002)
    assert key_map(h("32720000ffffffffffffffff01020292ab1e00")) == [(0x02, 2, 2010002)]
    assert key_map(h("ec690000ffffffffffffffff041d00000000002a05350000002e0534000000380000000000")) == [
        (0x1d, 0, 0), (0x2a, 5, 0x35), (0x2e, 5, 0x34), (0x38, 0, 0)]
    print("stat_packets selfcheck: ok")

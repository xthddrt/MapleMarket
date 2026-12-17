"""The game's channel-server messages recorded for packet_shop.py: the bare minimum of client-server's proxy
(github.com/xthddrt/client-server: traffic/proxy.py, traffic/stream.py, traffic/transport.py,
foundations/transport-cipher.py), so this repo stands alone (owner, 2026-11-16).

A transparent TCP proxy: linux/packet_redirect.sh sends the game's connections to ports 8400-8999 here (an nftables
redirect inside the game's sandbox network); each goes on to where the game meant it to go (SO_ORIGINAL_DST), its
bytes passed through as they are. Only the server's side is decoded, and only on channel servers, where shops are:
  - the server speaks first, unencrypted: u16 length + body (19 bytes on channel servers; 52 on the login server,
    whose replies are AES and aren't read here); two 4-byte windows of the body are the starting IVs, and the server's
    is the one that fits its first frame header;
  - each frame: u16 w0 = IV's high short ^ 0xFFFE, u16 w1 = w0 ^ length, then the body, each byte minus iv[0];
    the IV rolls after every frame (get_new_iv).
The client's side (owner, 2026-11-17: "pivot away from ocr and more to packet logic"; client-server
traffic/transport.py and traffic/stream.py): each frame's header is the IV's high short ^ 0x00DF; the body is AES-256-OFB
with a fixed key from the IV repeated four times, restarting at every block (the first min(len, 1456) bytes, then 1460
at a time); the client's IV is the handshake window that fits its first frame headers. Client opcodes below 0xC7 go out
as they are; the rest through the connection's table, sent by the server as message 0x32 (DES-EDE2 text "n|v1|v2|...":
entry i is the wire value of opcode 0xC7 + i). Needs the cryptography package; without it the client's side is skipped.
The messages packet_shop.py reads go to captures/packets/proxy-<time>.jsonl as client-server wrote them ({"kind":
"message", "direction": "server_to_client" or "client_to_server", "conn", "time_ns", "opcode": "0x578", "body_hex"});
the file is touched every 20 s while the proxy runs, which is how packet_shop.py tells it's live.
Their numbers are the game build's (packet_numbers.py: an update can renumber them, 2026-11-18): each connection
starts with {"kind": "build", "build": "0x6afd0604", "known": true, "numbers": "2026-11-18"}; a build that isn't in
packet_numbers.py ("known": false) has none of its messages recorded, and a channel connection whose first
UNREAD_AFTER messages bring no set field of its build's numbers gets {"kind": "numbers_unknown"}: packet_shop.py then
reads shops off the screen and raises the alert, instead of taking a login with no map for a cut connection.

    python packet_proxy.py [--port 18400] [--until-gone PID]   (linux/packet_redirect.sh starts it)
    python packet_proxy.py --selfcheck
"""
import argparse
import asyncio
import json
import os
import socket
import struct
import sys
import time

import packet_numbers

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(ROOT, "captures", "packets")
# Every message recorded, not only the build's known ones, on a connection made while this file is there (owner,
# 2026-12-10: new-to-fm after the 12-09 patch, "make it robust so future patches it can still functional or be easily made
# functional"): what tools/remap_packets.py needs to place numbers no recording before had (the island's mobs, drops,
# attacks: an FM recording has none). new-to-fm/new_to_fm.py makes it when its build has no island numbers and takes it
# away after; by hand: touch it, start the game (a connection already open stays as it was). Heavy (others' mob moves alone
# are thousands a minute): never left on.
RECORD_ALL = os.path.join(OUT_DIR, "RECORD_ALL")
MARK = 0x4D4D            # the proxy's own connections: not redirected back here (linux/packet_redirect.sh)
SO_ORIGINAL_DST = 80
LOOK_S = 20               # between two looks at packet_numbers' file, for an open connection (an update's new numbers)
UNREAD_AFTER = 400       # a channel connection's first set field comes within ~160 messages (2026-11-17/18)
RECV_MASK = 0xFFFE
SEND_MASK = 0x00DF
SEND_KEY = bytes.fromhex("0f0000001b000000c500000046000000f3000000be000000ff00000075000000")   # AES-256, client sends
TABLE_KEY = b"G0dD@mnN#H@ckEr!"   # DES-EDE2, the opcode table
LOGIN_HANDSHAKE_BYTES = 52
CHECK_FRAMES = 4         # frames whose opcodes must all look like opcodes (below 0x1000) before decoding
SHUFFLE = bytes.fromhex(
    "ec3f77a445d071bfb79820fc4be9b3e15c22f70c441b81bd638dd4c3f21019e0fba16e66eaaed6ce06184eeb7895dbba"
    "b6427a2a830b54676de865e72f07f3aa277b85b026fd8ba9fabea8d7cbcc92daf993602dddd2a29b395f82214c69f831"
    "87ee8ead8c6abcb56b5913f10400f65a3579488f15cd9757123e37ff9d4f51f5a370bb1475c2b872c0ed7d68c92e0d62"
    "4617114d6cc47e53c125c79a1c88582c89dc026440015d38a5e2af55d5ef1a7ca75ba66f869f73e60ade2b994a479cdf"
    "09769e300ee4b294a03b341d280f36e323b403d890c83cfe5e3224501f3a438a964174ac5233f0d92980b116d3ab91b9"
    "847f611ecfc5d1563dcaf405c6e50849")


def get_new_iv(iv):
    """The next 4-byte IV (client-server foundations/transport-cipher.py getNewIv)."""
    new = bytearray((0xF2, 0x53, 0x50, 0xC6))
    for b in iv:
        new[0] = (new[0] + SHUFFLE[new[1]] - b) & 0xFF
        new[1] = (new[1] - (new[2] ^ SHUFFLE[b])) & 0xFF
        new[2] = (new[2] ^ ((SHUFFLE[new[3]] + b) & 0xFF)) & 0xFF
        new[3] = (new[3] - new[0] + SHUFFLE[b]) & 0xFF
        v = int.from_bytes(new, "little")
        new[:] = (((v << 3) | (v >> 29)) & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(new)


def header_of(iv):
    return ((iv[3] << 8) | iv[2]) ^ RECV_MASK


def decrypt(iv, body):
    return bytes((b - iv[0]) & 0xFF for b in body)


class ServerSide:
    """A channel server's replies, from the connection's first byte: feed() returns (opcode, body) per message.
    Anything that doesn't fit (not a channel server, a frame of 0xff00 bytes or more, a header off) ends the
    decoding of that connection; its bytes are still passed through by the proxy."""

    def __init__(self):
        self.buf, self.pending, self.iv, self.handshake, self.dead = bytearray(), [], None, None, False
        self.login = False   # the login server's greeting (LOGIN_HANDSHAKE_BYTES): the game is back at its login screens

    def feed(self, data):
        if self.dead:
            return []
        self.buf.extend(data)
        if self.handshake is None:
            if len(self.buf) < 2:
                return []
            n = struct.unpack_from("<H", self.buf)[0]
            if not 8 <= n <= 0x200 or n == LOGIN_HANDSHAKE_BYTES:
                self.dead, self.login = True, n == LOGIN_HANDSHAKE_BYTES
                return []
            if len(self.buf) < 2 + n:
                return []
            self.handshake = bytes(self.buf[2:2 + n])
            del self.buf[:2 + n]
        while len(self.buf) >= 4:
            w0, w1 = struct.unpack_from("<HH", self.buf)
            n = w0 ^ w1
            if not 2 <= n < 0xFF00:
                self.dead = True
                return []
            if len(self.buf) < 4 + n:
                break
            self.pending.append((w0, bytes(self.buf[4:4 + n])))
            del self.buf[:4 + n]
        if self.iv is None:
            if len(self.pending) < CHECK_FRAMES:
                return []
            fits = {self.handshake[i:i + 4] for i in range(len(self.handshake) - 3)}
            fits = [iv for iv in fits if self._plausible(iv)]
            if len(fits) != 1:
                self.dead = True
                return []
            self.iv = fits[0]
        out = []
        for w0, body in self.pending:
            if header_of(self.iv) != w0:
                self.dead = True
                break
            body = decrypt(self.iv, body)
            out.append((struct.unpack_from("<H", body)[0], body))
            self.iv = get_new_iv(self.iv)
        self.pending = []
        return out

    def _plausible(self, iv):
        """iv fits the first frames' headers, and their bodies start with opcodes below 0x1000."""
        for w0, body in self.pending[:CHECK_FRAMES]:
            if header_of(iv) != w0 or struct.unpack_from("<H", decrypt(iv, body[:2]))[0] >= 0x1000:
                return False
            iv = get_new_iv(iv)
        return True


def send_header(iv):
    return ((iv[3] << 8) | iv[2]) ^ SEND_MASK


def decrypt_send(iv, body):
    """A client frame's body: AES-256-OFB from the IV repeated four times, restarting at every block."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    aes = Cipher(algorithms.AES(SEND_KEY), modes.ECB()).encryptor()
    out, i, first = bytearray(), 0, True
    while i < len(body):
        n = min(len(body) - i, 0x5B0 if first else 0x5B4)
        stream, block = bytearray(), bytes(iv) * 4
        while len(stream) < n:   # (OFB: each keystream block is the previous one encrypted)
            block = aes.update(block)
            stream += block
        out += bytes(a ^ b for a, b in zip(body[i:i + n], stream))
        i, first = i + n, False
    return bytes(out)


def opcode_table(body, base):
    """The server's opcode table (0x32: u16 opcode, u32 size, DES-EDE2 ECB text "n|v1|v2|...") as {wire value: opcode},
    entry i the opcode base + i (the build's client_table_base), else None."""
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
    from cryptography.hazmat.primitives.ciphers import Cipher, modes
    if len(body) < 14 or struct.unpack_from("<I", body, 2)[0] != len(body) - 6 or (len(body) - 6) % 8:
        return None
    d = Cipher(TripleDES(TABLE_KEY + TABLE_KEY[:8]), modes.ECB()).decryptor()
    text = (d.update(body[6:]) + d.finalize()).split(b"\0", 1)[0]   # (the padding after the NUL isn't always zero)
    try:
        values = [int(v) for v in text.decode("ascii").split("|")]
    except (UnicodeDecodeError, ValueError):
        return None
    if not values or values[0] != len(values) - 1:
        return None
    return {wire: base + i for i, wire in enumerate(values[1:])}


class ClientSide:
    """The client's messages on a channel connection: feed() returns (opcode, body) per message (opcode None: renamed
    and the table not here yet). Its IV is the server's handshake window that fits its first frame headers; anything
    that doesn't fit ends the decoding of this side only."""

    def __init__(self, server, base=0xC7):
        self.server, self.buf, self.pending, self.iv, self.table, self.dead = server, bytearray(), [], None, None, False
        self.base = base   # (client opcodes from here on go out renamed by the connection's table)
        self.table_body = None

    def take_table(self, body):
        self.table_body, self.table = body, opcode_table(body, self.base) or self.table

    def rebase(self, base):
        """Other numbers from here on (Numbers midway): the table read again when its first opcode is another."""
        if base != self.base:
            self.base, self.table = base, None
            if self.table_body is not None:
                self.take_table(self.table_body)

    def feed(self, data):
        if self.dead or self.server.dead and self.server.handshake is None:
            return []
        self.buf.extend(data)
        while len(self.buf) >= 4:
            w0, w1 = struct.unpack_from("<HH", self.buf)
            n = w0 ^ w1
            if not 2 <= n < 0xFF00:
                self.dead = True
                return []
            if len(self.buf) < 4 + n:
                break
            self.pending.append((w0, bytes(self.buf[4:4 + n])))
            del self.buf[:4 + n]
        if self.iv is None:
            hs = self.server.handshake
            if hs is None or not self.pending:
                return []
            p = self.pending
            fits = [iv for iv in {hs[i:i + 4] for i in range(len(hs) - 3)} if send_header(iv) == p[0][0]
                    and (len(p) < 2 or send_header(get_new_iv(iv)) == p[1][0])]
            if len(fits) > 1 and len(p) < 2:
                return []   # (the second frame decides)
            if len(fits) != 1:
                self.dead = True
                return []
            self.iv = fits[0]
        out = []
        for w0, body in self.pending:
            if send_header(self.iv) != w0:
                self.dead = True
                break
            body = decrypt_send(self.iv, body)
            wire = struct.unpack_from("<H", body)[0]
            out.append((wire if wire < self.base else (self.table or {}).get(wire), body))
            self.iv = get_new_iv(self.iv)
        self.pending = []
        return out


class Numbers:
    """A connection's message numbers, its build's set (packet_numbers.py; None: an unknown build, nothing kept):
    keeps(op) for the server's messages, client_keeps for the client's, and saw(op) the safety net: the reason, once,
    when UNREAD_AFTER messages brought no set field of these numbers."""

    def __init__(self, nums, midway=False):
        # (midway: taken while the connection was open, in some room: its next set field comes with the next room, so a
        #  long wait for one says nothing; wrong numbers bring none, and packet_shop goes on reading the screen)
        self.nums, self.seen, self.told = nums, 0, midway
        s = nums["server"] if nums else {}
        self.keep = set(s.values()) - {s["opcode_table"]} if nums else set()
        self.table_msg, self.set_field = s.get("opcode_table", 0x32), s.get("set_field")   # (0x32 in every build so far:
        # the client's table read even for a build with no numbers, when RECORD_ALL records it)
        self.client_keep = set(nums["client"].values()) if nums else set()
        self.base = nums["client_table_base"] if nums else 0xC7

    def saw(self, op):
        self.seen = -1 if op == self.set_field or self.seen < 0 else self.seen + 1
        if self.nums and self.seen >= UNREAD_AFTER and not self.told:
            self.told = True
            return f"{self.seen} messages and no set field 0x{self.set_field:x} (numbers {self.nums['name']}): renumbered?"
        return None


class Recording:
    def __init__(self):
        os.makedirs(OUT_DIR, exist_ok=True)
        self.path = os.path.join(OUT_DIR, time.strftime("proxy-%Y%m%d-%H%M%S.jsonl"))
        self.f = open(self.path, "a", buffering=1)

    def write(self, conn, opcode, body, direction="server_to_client"):
        self.f.write(json.dumps({"kind": "message", "direction": direction, "conn": conn,
                                 "time_ns": time.time_ns(), "opcode": f"0x{opcode:x}", "body_hex": body.hex()}) + "\n")

    def login_server(self, conn):
        """The game connected to the login server: at the game's start, or after its channel server cut it off (the
        "Unable to connect to the game server" box). packet_shop.login_since() reads it, so the scraper logs back in at
        once, not after its next steps fail one by one (2026-11-17 07:58: 22 s of floor changes on the login screen)."""
        self.f.write(json.dumps({"kind": "login_server", "direction": "server_to_client", "conn": conn,
                                 "time_ns": time.time_ns()}) + "\n")

    def build(self, conn, build, numbers):
        """The game's build at this connection and whether its message numbers are known (packet_numbers.py)."""
        self.f.write(json.dumps({"kind": "build", "conn": conn, "time_ns": time.time_ns(),
                                 "build": None if build is None else f"0x{build:x}", "known": numbers is not None,
                                 "numbers": numbers and numbers["name"]}) + "\n")

    def numbers_unknown(self, conn, why):
        """This connection's messages don't fit its build's numbers (a set of packet_numbers.py that is wrong)."""
        self.f.write(json.dumps({"kind": "numbers_unknown", "conn": conn, "time_ns": time.time_ns(), "why": why}) + "\n")

    def touch(self):
        os.utime(self.path)


async def serve(port, until_gone, log):
    rec, count, told_builds, open_now = Recording(), 0, set(), {}

    def new_numbers():
        """packet_numbers' file changed: every open connection goes on with the new ones, without a new sign-in."""
        if packet_numbers.refresh():
            for renumber in list(open_now.values()):
                renumber()

    log(f"packet_proxy: listening on 127.0.0.1:{port}, recording to {rec.path}")
    try:
        import cryptography  # noqa: F401
        client_side = True
    except ImportError:
        client_side = False
        log("packet_proxy: no cryptography package (pip install -r requirements-linux.txt): the client's side not read")

    async def handle(reader, writer):
        nonlocal count
        count += 1
        conn = count
        try:
            raw = writer.get_extra_info("socket").getsockopt(socket.SOL_IP, SO_ORIGINAL_DST, 16)
            dport, addr = struct.unpack_from("!2xH4s", raw)
            host = socket.inet_ntoa(addr)
            up = socket.socket()
            up.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, MARK)
            up.setblocking(False)
            await asyncio.get_running_loop().sock_connect(up, (host, dport))
            ur, uw = await asyncio.open_connection(sock=up)
        except OSError as e:
            log(f"packet_proxy: connection {conn}: {e}")
            writer.close()
            return
        log(f"packet_proxy: connection {conn} to {host}:{dport}")
        new_numbers()
        build = packet_numbers.game_build()
        nums = packet_numbers.for_build(build)
        rec.build(conn, build, nums)
        if nums is None and build not in told_builds:
            told_builds.add(build)
            if build is None:   # (the launcher's connection while it downloads the game: no file yet, no build to know)
                log("packet_proxy: the game's file isn't there yet (being installed?): this connection's messages aren't "
                    "recorded")
            else:
                log(f"packet_proxy: the game's build {hex(build)} isn't in packet_numbers.py: its messages aren't "
                    "recorded (a game update: tools/remap_packets.py, then a set in packet_numbers.py)")
        numbers = Numbers(nums)
        every = os.path.exists(RECORD_ALL)   # (every message of this connection: RECORD_ALL above)
        if every:
            log(f"packet_proxy: connection {conn}: {RECORD_ALL} is there: every message recorded")
        side, told = ServerSide(), False
        client = ClientSide(side, numbers.base)
        client.dead = not client_side   # (read for an unknown build too, kept nowhere: its numbers may come midway)

        def renumber():
            nonlocal numbers
            nums = packet_numbers.for_build(build)
            if nums == numbers.nums:
                return
            numbers = Numbers(nums, midway=True)
            client.rebase(numbers.base)
            rec.build(conn, build, nums)
            log(f"packet_proxy: connection {conn}: from here on with the numbers of {nums['name'] if nums else 'no build'} "
                f"(build {build:#x})" if build else f"packet_proxy: connection {conn}: new numbers, no build")
        open_now[conn] = renumber

        async def pipe(src, dst, server):
            nonlocal told
            try:
                while data := await src.read(65536):
                    dst.write(data)          # passed on first: decoding never holds the game up
                    await dst.drain()
                    if server:
                        try:
                            for op, body in side.feed(data):
                                if op in numbers.keep or (every and op != numbers.table_msg):
                                    rec.write(conn, op, body)
                                elif op == numbers.table_msg and not client.dead:
                                    client.take_table(body)
                                why = numbers.saw(op)
                                if why:
                                    why = f"{why} (build {build:#x})"
                                    rec.numbers_unknown(conn, why)
                                    log(f"packet_proxy: connection {conn}: {why} (tools/remap_packets.py)")
                            if side.login and not told:
                                told = True
                                rec.login_server(conn)
                        except Exception as e:   # (never let a decoding error cut the game's connection)
                            side.dead = True
                            log(f"packet_proxy: connection {conn}: decoding stopped ({e!r})")
                    else:
                        try:
                            for op, body in client.feed(data):
                                if op in numbers.client_keep or (every and op is not None):
                                    rec.write(conn, op, body, "client_to_server")
                        except Exception as e:
                            client.dead = True
                            log(f"packet_proxy: connection {conn}: the client's side stopped ({e!r})")
            except OSError:
                pass
            finally:
                dst.close()

        try:
            await asyncio.gather(pipe(reader, uw, False), pipe(ur, writer, True))
        finally:
            open_now.pop(conn, None)

    server = await asyncio.start_server(handle, "127.0.0.1", port)
    async with server:
        while True:   # (until_gone: ends with the sandbox that started it)
            if until_gone:
                try:
                    os.kill(until_gone, 0)
                except ProcessLookupError:
                    return
            rec.touch()
            try:
                new_numbers()
            except Exception as e:   # (never ends the proxy: the game's connections run through it)
                log(f"packet_proxy: new numbers not taken ({e!r})")
            await asyncio.sleep(LOOK_S)


def _selfcheck():
    """A made-up channel connection, encrypted the way the server does, comes back out as its messages."""
    iv = bytes((1, 2, 3, 4))
    hs = struct.pack("<HH", 19, 83) + b"x" * 7 + bytes(4) + iv + b"yy"   # (u16 length + a 19-byte body, IV inside)
    stream, msgs, v = bytearray(hs), [(0x1A5, b"map"), (0x578, b"shop"), (0x10, b""), (0x579, b"slots")], iv
    for op, payload in msgs:
        body = struct.pack("<H", op) + payload
        w0 = header_of(v)
        stream += struct.pack("<HH", w0, w0 ^ len(body)) + bytes((b + v[0]) & 0xFF for b in body)
        v = get_new_iv(v)
    side, got = ServerSide(), []
    for i in range(0, len(stream), 7):   # (in pieces, as TCP delivers it)
        got += side.feed(bytes(stream[i:i + 7]))
    assert [(op, body[2:]) for op, body in got] == msgs, got
    login = ServerSide()
    assert login.feed(struct.pack("<H", 52) + bytes(52)) == [] and login.login and not side.login and get_new_iv(iv) != iv
    try:
        import cryptography  # noqa: F401
    except ImportError:
        print("packet_proxy self-check: ok (the client's side not checked: no cryptography package)")
        return
    # The client's side: its IV is the handshake's other window; 0xd3 renamed to wire 0x280a by the server's table.
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
    from cryptography.hazmat.primitives.ciphers import Cipher, modes
    text = b"3|7|10250|9" + b"\0" * 5   # (3 entries: opcodes 0xc7, 0xc8, 0xc9 go out as wire 7, 0x280a, 9)
    e = Cipher(TripleDES(TABLE_KEY + TABLE_KEY[:8]), modes.ECB()).encryptor()
    enc = e.update(text) + e.finalize()
    table = opcode_table(struct.pack("<HI", 0x32, len(enc)) + enc, 0xC7)
    assert table == {7: 0xC7, 0x280A: 0xC8, 9: 0xC9}, table
    # (the client's IV: "xxxx", a window of the handshake above; a 1500-byte body spans two cipher blocks)
    cstream, cv, sent = bytearray(), b"xxxx", [(0x280A, b"\x05\x00out00"), (0x70, b"ping"), (0x280A, b"x" * 1500)]
    for wire, payload in sent:
        body = struct.pack("<H", wire) + payload
        w0 = send_header(cv)
        cstream += struct.pack("<HH", w0, w0 ^ len(body)) + decrypt_send(cv, body)   # (OFB: the same both ways)
        cv = get_new_iv(cv)
    client = ClientSide(side)
    client.table = table
    got = []
    for i in range(0, len(cstream), 11):
        got += client.feed(bytes(cstream[i:i + 11]))
    assert [(op, body[2:]) for op, body in got] == [(0xC8, sent[0][1]), (0x70, b"ping"), (0xC8, sent[2][1])], got
    assert ClientSide(login).feed(bytes(cstream)) == []   # (the login server: not read)
    print("packet_proxy self-check: ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18400)
    ap.add_argument("--until-gone", type=int, default=0, help="exit once this process is gone")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        _selfcheck()
    else:
        asyncio.run(serve(a.port, a.until_gone, lambda s: print(time.strftime("%F %T ") + s, flush=True)))

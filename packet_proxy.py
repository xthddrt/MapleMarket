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
The messages packet_shop.py reads (OPCODES, CLIENT_OPCODES) go to captures/packets/proxy-<time>.jsonl as client-server
wrote them ({"kind": "message", "direction": "server_to_client" or "client_to_server", "conn", "time_ns", "opcode":
"0x578", "body_hex"}); the file is touched every 20 s while the proxy runs, which is how packet_shop.py tells it's live.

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

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(ROOT, "captures", "packets")
MARK = 0x4D4D            # the proxy's own connections: not redirected back here (linux/packet_redirect.sh)
SO_ORIGINAL_DST = 80
# The server's numbers move with game updates. 2026-11-18's patch: set field 0x1a9 -> 0x1a5, a player entering /
# leaving 0x22d/0x22e -> 0x229/0x22a, the channel refusal 0x1b8 -> 0x1b4 (not seen yet: placed by its run, 0x1a8..
# 0x1ca all -4), the shop header/list 0x57a/0x57b -> 0x578/0x579; layouts unchanged, the client's 0xd3 unchanged.
# Every message: tools/packet_numbers_2026-11-18.md. After an update: tools/remap_packets.py on a recording from
# before and one from after, check the ones read here on their bodies (tests/test_opcodes_20261118.py), and change
# them here, in packet_shop.py and in the tests.
OPCODES = {0x1A5, 0x229, 0x22A, 0x1B4, 0x578, 0x579}   # the ones packet_shop.py reads
CLIENT_OPCODES = {0xD3}  # the client's: enter a map portal (its name, 'in05', 'out00'); packet_shop.portal_since
OPCODE_TABLE_MSG = 0x32  # the server's message carrying the connection's client opcode table
RECV_MASK = 0xFFFE
SEND_MASK = 0x00DF
SEND_KEY = bytes.fromhex("0f0000001b000000c500000046000000f3000000be000000ff00000075000000")   # AES-256, client sends
TABLE_KEY = b"G0dD@mnN#H@ckEr!"   # DES-EDE2, the opcode table
OPCODE_TABLE_BASE = 0xC7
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


def opcode_table(body):
    """The server's 0x32 (u16 opcode, u32 size, DES-EDE2 ECB text "n|v1|v2|...") as {wire value: opcode}, else None."""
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
    return {wire: OPCODE_TABLE_BASE + i for i, wire in enumerate(values[1:])}


class ClientSide:
    """The client's messages on a channel connection: feed() returns (opcode, body) per message (opcode None: renamed
    and the table not here yet). Its IV is the server's handshake window that fits its first frame headers; anything
    that doesn't fit ends the decoding of this side only."""

    def __init__(self, server):
        self.server, self.buf, self.pending, self.iv, self.table, self.dead = server, bytearray(), [], None, None, False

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
            out.append((wire if wire < OPCODE_TABLE_BASE else (self.table or {}).get(wire), body))
            self.iv = get_new_iv(self.iv)
        self.pending = []
        return out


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

    def touch(self):
        os.utime(self.path)


async def serve(port, until_gone, log):
    rec, count = Recording(), 0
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
        side, told = ServerSide(), False
        client = ClientSide(side)
        client.dead = not client_side

        async def pipe(src, dst, server):
            nonlocal told
            try:
                while data := await src.read(65536):
                    dst.write(data)          # passed on first: decoding never holds the game up
                    await dst.drain()
                    if server:
                        try:
                            for op, body in side.feed(data):
                                if op in OPCODES:
                                    rec.write(conn, op, body)
                                elif op == OPCODE_TABLE_MSG and not client.dead:
                                    client.table = opcode_table(body) or client.table
                            if side.login and not told:
                                told = True
                                rec.login_server(conn)
                        except Exception as e:   # (never let a decoding error cut the game's connection)
                            side.dead = True
                            log(f"packet_proxy: connection {conn}: decoding stopped ({e!r})")
                    else:
                        try:
                            for op, body in client.feed(data):
                                if op in CLIENT_OPCODES:
                                    rec.write(conn, op, body, "client_to_server")
                        except Exception as e:
                            client.dead = True
                            log(f"packet_proxy: connection {conn}: the client's side stopped ({e!r})")
            except OSError:
                pass
            finally:
                dst.close()

        await asyncio.gather(pipe(reader, uw, False), pipe(ur, writer, True))

    server = await asyncio.start_server(handle, "127.0.0.1", port)
    async with server:
        while True:   # (until_gone: ends with the sandbox that started it)
            if until_gone:
                try:
                    os.kill(until_gone, 0)
                except ProcessLookupError:
                    return
            rec.touch()
            await asyncio.sleep(20)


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
    table = opcode_table(struct.pack("<HI", OPCODE_TABLE_MSG, len(enc)) + enc)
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

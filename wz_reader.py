"""Reader for MapleStory .wz data files (the classic "PKG1" format, as used by MapleStory Classic
World). Lists a file's directories/images and parses an image's property tree into nested dicts.
Pictures and sounds aren't decoded (they're skipped).

    wz = WzFile(r"C:\\Nexon\\Library\\maplestorycw\\appdata\\Data\\String\\String_000.wz")
    for path, (offset, size) in wz.images.items(): ...
    tree = wz.read_image("Eqp.img")   # {"Eqp": {"Cap": {"1002140": {"name": "...", ...}}}}
"""
import struct

import numpy as np

AES_USER_KEY = None   # strings in these files aren't key-encrypted, only XOR-masked (see _read_enc_str)


class _Reader:
    def __init__(self, data):
        self.d, self.pos = data, 0

    def u8(self):
        v = self.d[self.pos]
        self.pos += 1
        return v

    def s8(self):
        v = struct.unpack_from("<b", self.d, self.pos)[0]
        self.pos += 1
        return v

    def unpack(self, fmt):
        v = struct.unpack_from(fmt, self.d, self.pos)
        self.pos += struct.calcsize(fmt)
        return v[0] if len(v) == 1 else v

    def cint(self):
        """Compressed int: one signed byte, or -128 followed by an int32."""
        b = self.s8()
        return self.unpack("<i") if b == -128 else b

    def clong(self):
        b = self.s8()
        return self.unpack("<q") if b == -128 else b

    def enc_str(self):
        """Encrypted string: XOR with an incrementing mask (no key in these files)."""
        n = self.s8()
        if n == 0:
            return ""
        if n > 0:   # UTF-16
            if n == 127:
                n = self.unpack("<i")
            raw = np.frombuffer(self.d, "<u2", n, self.pos)
            self.pos += 2 * n
            mask = (np.arange(n, dtype=np.uint32) + 0xAAAA).astype(np.uint16)
            return (raw ^ mask).tobytes().decode("utf-16-le", "replace")
        n = -n
        if n == 128:
            n = self.unpack("<i")
        raw = np.frombuffer(self.d, np.uint8, n, self.pos)
        self.pos += n
        mask = ((np.arange(n, dtype=np.uint32) + 0xAA) & 0xFF).astype(np.uint8)
        return (raw ^ mask).tobytes().decode("latin-1")


class WzFile:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        if self.data[:4] != b"PKG1":
            raise ValueError(f"{path}: not a PKG1 .wz file")
        self.start = struct.unpack_from("<I", self.data, 12)[0]
        self.enc_version = struct.unpack_from("<H", self.data, self.start)[0]
        self.images = {}   # "Dir/Sub/Name.img" -> (offset, size)
        for version in range(1, 2000):   # the stored version is hashed; find the one whose offsets work
            hash_ = self._version_hash(version)
            if hash_ is None:
                continue
            try:
                images = {}
                self._read_dir(self.start + 2, hash_, "", images)
            except (struct.error, ValueError, IndexError, UnicodeDecodeError):
                continue
            if images and all(0 < o < len(self.data) and o + s <= len(self.data) for o, s in images.values()):
                self.images, self.version = images, version
                break

    def _version_hash(self, version):
        h = 0
        for c in str(version):
            h = (32 * h + ord(c) + 1) & 0xFFFFFFFF
        enc = 0xFF ^ (h >> 24 & 0xFF) ^ (h >> 16 & 0xFF) ^ (h >> 8 & 0xFF) ^ (h & 0xFF)
        return h if enc == self.enc_version else None

    def _offset(self, r, hash_):
        pos = r.pos
        off = ((pos - self.start) ^ 0xFFFFFFFF) & 0xFFFFFFFF
        off = (off * hash_) & 0xFFFFFFFF
        off = (off - 0x581C3F6D) & 0xFFFFFFFF
        s = off & 0x1F
        off = ((off << s) | (off >> (32 - s))) & 0xFFFFFFFF if s else off
        off ^= r.unpack("<I")
        return (off + self.start * 2) & 0xFFFFFFFF

    def _read_dir(self, pos, hash_, prefix, out):
        r = _Reader(self.data)
        r.pos = pos
        count = r.cint()
        if not 0 <= count < 100000:
            raise ValueError("bad directory")
        subdirs = []
        for _ in range(count):
            kind = r.u8()
            if kind == 1:   # unknown/padding entry
                r.pos += 10
                continue
            if kind == 2:   # name stored elsewhere
                name_at = self.start + r.unpack("<i")
                back = r.pos
                r.pos = name_at
                kind = r.u8()
                name = r.enc_str()
                r.pos = back
            elif kind in (3, 4):
                name = r.enc_str()
            else:
                raise ValueError("bad entry")
            size = r.cint()
            r.cint()   # checksum
            offset = self._offset(r, hash_)
            if kind == 3:
                subdirs.append((prefix + name + "/", offset))
            else:
                out[prefix + name] = (offset, size)
        for sub, offset in subdirs:
            self._read_dir(offset, hash_, sub, out)

    # ---------- images ----------

    def read_image(self, name, only=None):
        """Parse an .img into nested dicts. only: optional set of top-level keys to keep (others
        are skipped without parsing, which is much faster for big images)."""
        offset, _ = self.images[name]
        r = _Reader(self.data)
        r.pos = offset
        tag = self._img_str(r, offset)
        if tag != "Property":
            raise ValueError(f"{name}: unexpected image start {tag!r}")
        r.pos += 2
        return self._prop_list(r, offset, only)

    def _img_str(self, r, base):
        kind = r.u8()
        if kind in (0x00, 0x73):
            return r.enc_str()
        if kind in (0x01, 0x1B):
            at = base + r.unpack("<i")
            back, r.pos = r.pos, at
            s = r.enc_str()
            r.pos = back
            return s
        raise ValueError(f"bad string block 0x{kind:02x}")

    def _prop_list(self, r, base, only=None):
        out = {}
        for _ in range(r.cint()):
            name = self._img_str(r, base)
            kind = r.u8()
            if kind == 0:
                out[name] = None
            elif kind in (2, 11):
                out[name] = r.unpack("<h")
            elif kind in (3, 19):
                out[name] = r.cint()
            elif kind == 20:
                out[name] = r.clong()
            elif kind == 4:
                out[name] = r.unpack("<f") if r.u8() == 0x80 else 0.0
            elif kind == 5:
                out[name] = r.unpack("<d")
            elif kind == 8:
                out[name] = self._img_str(r, base)
            elif kind == 9:
                length = r.unpack("<I")
                end = r.pos + length
                if only is None or name in only:
                    out[name] = self._extended(r, base)
                r.pos = end
            else:
                raise ValueError(f"bad property type {kind}")
        return out

    def _extended(self, r, base):
        kind = self._img_str(r, base)
        if kind == "Property":
            r.pos += 2
            return self._prop_list(r, base)
        if kind == "Shape2D#Vector2D":
            return (r.cint(), r.cint())
        if kind == "UOL":
            r.pos += 1
            return {"_uol": self._img_str(r, base)}
        return {"_type": kind}   # Canvas, Sound_DX8, Convex: not decoded

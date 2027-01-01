"""Minimal MessagePack encoder/decoder for client cmsgpack data.

The game client stores mail detail/cover payloads with Lua cmsgpack
(MailData.ctor/SetContent).  Only the types used by server mail content are
implemented: nil, bool, int, float, str, binary (bytes), array, map.
"""
from __future__ import annotations

import struct


def pack(value) -> bytes:
    out = bytearray()
    _pack(value, out)
    return bytes(out)


def _pack(v, out: bytearray) -> None:
    if v is None:
        out.append(0xC0)
        return
    if v is True:
        out.append(0xC3)
        return
    if v is False:
        out.append(0xC2)
        return
    if isinstance(v, int):
        if 0 <= v <= 0x7F:
            out.append(v)
        elif -32 <= v < 0:
            out.append(0x100 + v)
        elif 0 <= v <= 0xFF:
            out += b"\xcc" + struct.pack(">B", v)
        elif 0 <= v <= 0xFFFF:
            out += b"\xcd" + struct.pack(">H", v)
        elif 0 <= v <= 0xFFFFFFFF:
            out += b"\xce" + struct.pack(">I", v)
        elif 0 <= v <= 0xFFFFFFFFFFFFFFFF:
            out += b"\xcf" + struct.pack(">Q", v)
        elif -0x80 <= v < 0:
            out += b"\xd0" + struct.pack(">b", v)
        elif -0x8000 <= v < 0:
            out += b"\xd1" + struct.pack(">h", v)
        elif -0x80000000 <= v < 0:
            out += b"\xd2" + struct.pack(">i", v)
        elif -0x8000000000000000 <= v < 0:
            out += b"\xd3" + struct.pack(">q", v)
        else:
            raise OverflowError("int out of msgpack range")
        return
    if isinstance(v, float):
        out += b"\xcb" + struct.pack(">d", v)
        return
    if isinstance(v, str):
        b = v.encode("utf-8")
        n = len(b)
        if n <= 31:
            out.append(0xA0 | n)
        elif n <= 0xFF:
            out += b"\xd9" + struct.pack(">B", n)
        elif n <= 0xFFFF:
            out += b"\xda" + struct.pack(">H", n)
        else:
            out += b"\xdb" + struct.pack(">I", n)
        out += b
        return
    if isinstance(v, (bytes, bytearray, memoryview)):
        b = bytes(v)
        n = len(b)
        if n <= 0xFF:
            out += b"\xc4" + struct.pack(">B", n)
        elif n <= 0xFFFF:
            out += b"\xc5" + struct.pack(">H", n)
        else:
            out += b"\xc6" + struct.pack(">I", n)
        out += b
        return
    if isinstance(v, (list, tuple)):
        n = len(v)
        if n <= 15:
            out.append(0x90 | n)
        elif n <= 0xFFFF:
            out += b"\xdc" + struct.pack(">H", n)
        else:
            out += b"\xdd" + struct.pack(">I", n)
        for x in v:
            _pack(x, out)
        return
    if isinstance(v, dict):
        n = len(v)
        if n <= 15:
            out.append(0x80 | n)
        elif n <= 0xFFFF:
            out += b"\xde" + struct.pack(">H", n)
        else:
            out += b"\xdf" + struct.pack(">I", n)
        for k, val in v.items():
            _pack(k, out)
            _pack(val, out)
        return
    raise TypeError("unsupported msgpack type %r" % (type(v).__name__,))


def unpack(data: bytes, offset: int = 0):
    v, pos = _unpack(data, offset)
    return v, pos


def loads(data: bytes):
    v, pos = unpack(data, 0)
    if pos != len(data):
        raise ValueError("trailing msgpack bytes: %d/%d" % (pos, len(data)))
    return v


def _read(data: bytes, pos: int, n: int) -> tuple[bytes, int]:
    if pos + n > len(data):
        raise ValueError("truncated msgpack")
    return data[pos:pos + n], pos + n


def _unpack(data: bytes, pos: int):
    if pos >= len(data):
        raise ValueError("truncated msgpack")
    b = data[pos]
    pos += 1
    if b <= 0x7F:
        return b, pos
    if b >= 0xE0:
        return b - 0x100, pos
    if 0xA0 <= b <= 0xBF:
        n = b & 0x1F
        raw, pos = _read(data, pos, n)
        return raw.decode("utf-8"), pos
    if 0x90 <= b <= 0x9F:
        n = b & 0x0F
        arr = []
        for _ in range(n):
            v, pos = _unpack(data, pos)
            arr.append(v)
        return arr, pos
    if 0x80 <= b <= 0x8F:
        n = b & 0x0F
        mp = {}
        for _ in range(n):
            k, pos = _unpack(data, pos)
            v, pos = _unpack(data, pos)
            mp[k] = v
        return mp, pos
    if b == 0xC0:
        return None, pos
    if b == 0xC2:
        return False, pos
    if b == 0xC3:
        return True, pos
    if b == 0xC4:
        raw, pos = _read(data, pos, 1)
        return _read(data, pos, raw[0])
    if b == 0xC5:
        raw, pos = _read(data, pos, 2)
        return _read(data, pos, struct.unpack(">H", raw)[0])
    if b == 0xC6:
        raw, pos = _read(data, pos, 4)
        return _read(data, pos, struct.unpack(">I", raw)[0])
    if b == 0xCA:
        raw, pos = _read(data, pos, 4)
        return struct.unpack(">f", raw)[0], pos
    if b == 0xCB:
        raw, pos = _read(data, pos, 8)
        return struct.unpack(">d", raw)[0], pos
    if b == 0xCC:
        raw, pos = _read(data, pos, 1)
        return raw[0], pos
    if b == 0xCD:
        raw, pos = _read(data, pos, 2)
        return struct.unpack(">H", raw)[0], pos
    if b == 0xCE:
        raw, pos = _read(data, pos, 4)
        return struct.unpack(">I", raw)[0], pos
    if b == 0xCF:
        raw, pos = _read(data, pos, 8)
        return struct.unpack(">Q", raw)[0], pos
    if b == 0xD0:
        raw, pos = _read(data, pos, 1)
        return struct.unpack(">b", raw)[0], pos
    if b == 0xD1:
        raw, pos = _read(data, pos, 2)
        return struct.unpack(">h", raw)[0], pos
    if b == 0xD2:
        raw, pos = _read(data, pos, 4)
        return struct.unpack(">i", raw)[0], pos
    if b == 0xD3:
        raw, pos = _read(data, pos, 8)
        return struct.unpack(">q", raw)[0], pos
    if b == 0xD9:
        raw, pos = _read(data, pos, 1)
        s, pos = _read(data, pos, raw[0])
        return s.decode("utf-8"), pos
    if b == 0xDA:
        raw, pos = _read(data, pos, 2)
        s, pos = _read(data, pos, struct.unpack(">H", raw)[0])
        return s.decode("utf-8"), pos
    if b == 0xDB:
        raw, pos = _read(data, pos, 4)
        s, pos = _read(data, pos, struct.unpack(">I", raw)[0])
        return s.decode("utf-8"), pos
    if b == 0xDC:
        raw, pos = _read(data, pos, 2)
        n = struct.unpack(">H", raw)[0]
        arr = []
        for _ in range(n):
            v, pos = _unpack(data, pos)
            arr.append(v)
        return arr, pos
    if b == 0xDD:
        raw, pos = _read(data, pos, 4)
        n = struct.unpack(">I", raw)[0]
        arr = []
        for _ in range(n):
            v, pos = _unpack(data, pos)
            arr.append(v)
        return arr, pos
    if b == 0xDE:
        raw, pos = _read(data, pos, 2)
        n = struct.unpack(">H", raw)[0]
        mp = {}
        for _ in range(n):
            k, pos = _unpack(data, pos)
            v, pos = _unpack(data, pos)
            mp[k] = v
        return mp, pos
    if b == 0xDF:
        raw, pos = _read(data, pos, 4)
        n = struct.unpack(">I", raw)[0]
        mp = {}
        for _ in range(n):
            k, pos = _unpack(data, pos)
            v, pos = _unpack(data, pos)
            mp[k] = v
        return mp, pos
    raise ValueError("unsupported msgpack byte 0x%02x" % b)

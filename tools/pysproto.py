"""Python implementation of the cloudwu sproto wire format used by Whiteout Survival.

Implements:
  * schema text parser (same grammar as game.proto.sprotoparser)
  * struct encode / decode
  * zero-packing pack / unpack
  * XOR / RC4 crypto used by game.proto.sproto_crypt
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field as dc_field
from typing import Any, Dict, List, Optional, Tuple, Union

BUILTIN = {
    "integer": ("integer", 0),
    "boolean": ("boolean", 0),
    "string": ("string", 0),
    "binary": ("binary", 1),   # string with extra=1
    "double": ("double", 0),
}

UINT16 = struct.Struct("<H")
UINT32 = struct.Struct("<I")
INT32 = struct.Struct("<i")
INT64 = struct.Struct("<q")
DOUBLE = struct.Struct("<d")


class SprotoError(Exception):
    pass


@dataclass
class Field:
    name: str
    tag: int
    typename: str            # raw type reference from schema
    array: bool = False
    key_name: Optional[str] = None   # named key or "" for auto map
    key_number: Optional[int] = None
    decimal: Optional[int] = None    # integer(N)
    # resolved:
    kind: str = ""           # integer|boolean|string|binary|double|struct
    extra: int = 0           # decimal multiplier for integer / 1 for binary
    subtype: Optional["Type"] = None
    key_tag: int = -1
    is_map: bool = False


@dataclass
class Type:
    name: str
    fields: List[Field] = dc_field(default_factory=list)
    fields_by_tag: Dict[int, Field] = dc_field(default_factory=dict)
    fields_by_name: Dict[str, Field] = dc_field(default_factory=dict)
    base: int = -1
    max_tag: int = 0


@dataclass
class Protocol:
    tag: int
    name: str
    request: Optional[str] = None
    response: Optional[str] = None
    confirm: bool = False


_ident_re = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_dotted_re = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_num_re = re.compile(r"\d+")


class Parser:
    def __init__(self, text: str):
        self.s = text
        self.n = len(text)
        self.i = 0
        self.types: Dict[str, Type] = {}
        self.protocols: Dict[str, Protocol] = {}
        self.protocols_by_tag: Dict[int, Protocol] = {}

    # -- lexical ---------------------------------------------------------
    def error(self, msg: str):
        line = self.s.count("\n", 0, self.i) + 1
        raise SprotoError(f"syntax error at line {line}: {msg} (near {self.s[self.i:self.i+40]!r})")

    def ws(self):
        s, n = self.s, self.n
        i = self.i
        line_start = i
        while i < n:
            c = s[i]
            if c in " \t\r\n":
                i += 1
            elif c == "#":
                j = s.find("\n", i)
                i = n if j < 0 else j
            else:
                break
        self.i = i

    def peek(self) -> str:
        self.ws()
        return self.s[self.i:self.i+1]

    def eat(self, ch: str) -> bool:
        self.ws()
        if self.s.startswith(ch, self.i):
            self.i += len(ch)
            return True
        return False

    def expect(self, ch: str):
        if not self.eat(ch):
            self.error(f"expected {ch!r}")

    def ident(self) -> str:
        self.ws()
        m = _ident_re.match(self.s, self.i)
        if not m:
            self.error("expected identifier")
        self.i = m.end()
        return m.group(0)

    def dotted(self) -> str:
        self.ws()
        m = _dotted_re.match(self.s, self.i)
        if not m:
            self.error("expected type name")
        self.i = m.end()
        return m.group(0)

    def number(self) -> int:
        self.ws()
        m = _num_re.match(self.s, self.i)
        if not m:
            self.error("expected number")
        self.i = m.end()
        return int(m.group(0))

    # -- grammar ---------------------------------------------------------
    def parse(self) -> "Proto":
        while True:
            self.ws()
            if self.i >= self.n:
                break
            if self.peek() == ".":
                self.parse_type_definition(prefix="")
            else:
                # protocol or type definition (top-level names without dot also accepted by parser)
                self.parse_protocol()
        return Proto(self.types, self.protocols, self.protocols_by_tag, self)

    def parse_type_definition(self, prefix: str):
        self.expect(".")
        name = self.dotted()
        full = f"{prefix}.{name}" if prefix else name
        if full in self.types:
            self.error(f"redefined {full}")
        t = Type(full)
        self.types[full] = t
        self.parse_struct_into(t, full)
        return full

    def parse_struct_into(self, t: Type, full_name: str):
        self.expect("{")
        fields: List[Field] = []
        seen_names = set()
        seen_tags = set()
        while True:
            self.ws()
            c = self.peek()
            if c == "}":
                self.i += 1
                break
            if c == ".":
                # nested type definition
                self.i += 1
                nested = self.dotted()
                nested_full = f"{full_name}.{nested}"
                if nested_full in self.types:
                    self.error(f"redefined {nested_full}")
                nt = Type(nested_full)
                self.types[nested_full] = nt
                self.parse_struct_into(nt, nested_full)
                continue
            # field
            fname = self.ident()
            tag = self.number()
            self.expect(":")
            array = self.eat("*")
            typename = self.dotted()
            bases: List[Tuple[Optional[str], Optional[int]]] = []
            while self.eat("("):
                self.ws()
                if self.s[self.i:self.i+1].isdigit():
                    v = self.number()
                    bases.append(("num", v))
                else:
                    m = _ident_re.match(self.s, self.i)
                    if m:
                        self.i = m.end()
                        bases.append(("name", m.group(0)))
                    else:
                        bases.append(("name", ""))
                self.expect(")")
            if fname in seen_names:
                self.error(f"redefine {fname} in type {full_name}")
            if tag in seen_tags:
                self.error(f"redefine tag {tag} in type {full_name}")
            seen_names.add(fname)
            seen_tags.add(tag)
            f = Field(name=fname, tag=tag, typename=typename, array=array)
            for kind, val in bases:
                if val == "" and not f.array:
                    continue
                if kind == "num":
                    if typename == "integer":
                        f.decimal = int(val)  # type: ignore[arg-type]
                    else:
                        if not f.array:
                            self.error("key without array")
                        f.key_number = int(val)  # type: ignore[arg-type]
                else:
                    if typename == "integer":
                        # parser treats integer(key)? as decimal capture only for number; name not allowed by grammar
                        self.error("invalid integer suffix")
                    if not f.array:
                        self.error("key without array")
                    f.key_name = val  # type: ignore[assignment]
            fields.append(f)
        fields.sort(key=lambda x: x.tag)
        t.fields = fields
        t.fields_by_tag = {f.tag: f for f in fields}
        t.fields_by_name = {f.name: f for f in fields}
        if fields:
            t.base = fields[0].tag
            t.max_tag = fields[-1].tag

    def parse_protocol(self):
        name = self.ident()
        tag = self.number()
        self.expect("{")
        request: Optional[str] = None
        response: Optional[str] = None
        confirm = False
        while True:
            self.ws()
            if self.peek() == "}":
                self.i += 1
                break
            kw = self.ident()
            if kw not in ("request", "response"):
                self.error(f"expected request/response, got {kw}")
            self.ws()
            if self.peek() == "{":
                tname = f"{name}.{kw}"
                if tname in self.types:
                    self.error(f"redefined {tname}")
                nt = Type(tname)
                self.types[tname] = nt
                self.parse_struct_into(nt, tname)
                ref = tname
            else:
                ref = self.dotted()
            if ref == "nil":
                if kw == "response":
                    confirm = True
            elif kw == "request":
                if request is not None:
                    self.error(f"redefine request in protocol {name}")
                request = ref
            else:
                if response is not None:
                    self.error(f"redefine response in protocol {name}")
                response = ref
        if name in self.protocols:
            self.error(f"redefined protocol {name}")
        if tag in self.protocols_by_tag:
            self.error(f"redefined protocol tag {tag}")
        p = Protocol(tag=tag, name=name, request=request, response=response, confirm=confirm)
        self.protocols[name] = p
        self.protocols_by_tag[tag] = p


class Proto:
    def __init__(self, types: Dict[str, Type], protocols: Dict[str, Protocol],
                 protocols_by_tag: Dict[int, Protocol], parser: Parser):
        self.types = types
        self.protocols = protocols
        self.protocols_by_tag = protocols_by_tag
        self.parser = parser
        # validate protocol types
        for p in protocols.values():
            if p.request is not None and p.request not in types:
                raise SprotoError(f"Undefined request type {p.request} in protocol {p.name}")
            if p.response is not None and p.response not in types:
                raise SprotoError(f"Undefined response type {p.response} in protocol {p.name}")
        self._resolve_all()

    # -- type resolution ------------------------------------------------
    def _lookup(self, parent: str, ref: str) -> Optional[str]:
        if ref in BUILTIN:
            return None
        cand = f"{parent}.{ref}"
        if cand in self.types:
            return cand
        # walk up parent scopes
        cur = parent
        while "." in cur:
            cur = cur.rsplit(".", 1)[0]
            cand = f"{cur}.{ref}"
            if cand in self.types:
                return cand
        if ref in self.types:
            return ref
        raise SprotoError(f"Undefined type {ref} in type {parent}")

    def _resolve_all(self):
        for tname, t in self.types.items():
            for f in t.fields:
                if f.typename in BUILTIN:
                    kind, extra = BUILTIN[f.typename]
                    f.kind = kind
                    f.extra = extra
                    if f.decimal is not None:
                        f.extra = 10 ** f.decimal  # decimal multiplier
                else:
                    f.kind = "struct"
                    resolved = self._lookup(tname, f.typename)
                    f.subtype = self.types[resolved]
                    f.typename = resolved
                # keys / maps
                if f.array:
                    if f.key_name is not None:
                        if f.key_name == "":
                            # auto map: struct must have exactly two fields; key = lowest tag field
                            if f.kind != "struct" or f.subtype is None:
                                raise SprotoError(f"Invalid map definition: {f.name}")
                            if len(f.subtype.fields) != 2:
                                raise SprotoError(
                                    f"Invalid map definition: {f.name}, must only have two fields")
                            f.is_map = True
                            f.key_tag = f.subtype.fields[0].tag
                        else:
                            if f.kind != "struct" or f.subtype is None or f.key_name not in f.subtype.fields_by_name:
                                raise SprotoError(f"Invalid map index : {f.key_name}")
                            f.key_tag = f.subtype.fields_by_name[f.key_name].tag
                    elif f.key_number is not None:
                        # numeric key = field tag in subtype; sanity check
                        if f.kind != "struct" or f.subtype is None or f.key_number not in f.subtype.fields_by_tag:
                            raise SprotoError(f"Invalid map index : {f.key_number}")
                        f.key_tag = f.key_number
            # precompute direct-index info similar to C (optional; lookup is dict anyway)

    # -- public helpers ---------------------------------------------------
    def get_type(self, name: str) -> Type:
        if isinstance(name, Type):
            return name
        if name not in self.types:
            raise SprotoError(f"type not found: {name}")
        return self.types[name]

    def get_protocol(self, name_or_tag: Union[str, int]) -> Protocol:
        if isinstance(name_or_tag, int):
            if name_or_tag not in self.protocols_by_tag:
                raise SprotoError(f"protocol tag not found: {name_or_tag}")
            return self.protocols_by_tag[name_or_tag]
        if name_or_tag not in self.protocols:
            raise SprotoError(f"protocol not found: {name_or_tag}")
        return self.protocols[name_or_tag]

    def proto_tag(self, name_or_tag: Union[str, int]) -> int:
        return self.get_protocol(name_or_tag).tag

    def proto_name(self, tag: int) -> Optional[str]:
        p = self.protocols_by_tag.get(tag)
        return p.name if p else None

    def request_type(self, name_or_tag: Union[str, int]) -> Optional[Type]:
        p = self.get_protocol(name_or_tag)
        return self.types[p.request] if p.request else None

    def response_type(self, name_or_tag: Union[str, int]) -> Optional[Type]:
        p = self.get_protocol(name_or_tag)
        return self.types[p.response] if p.response else None

    # -- encode -----------------------------------------------------------
    def encode(self, type_name: Union[str, Type], data: Optional[Dict[str, Any]]) -> bytes:
        t = self.get_type(type_name)
        if data is None:
            return b""
        return self._encode_struct(t, data)

    def _int_to_wire(self, f: Field, v: Any) -> int:
        if isinstance(v, bool):
            v = int(v)
        if f.extra and f.kind == "integer":
            # decimal fixed point
            return int(round(float(v) * f.extra))
        return int(v)

    def _encode_struct(self, t: Type, data: Dict[str, Any]) -> bytes:
        headers: List[int] = []
        payloads: List[bytes] = []
        lasttag = -1
        for f in t.fields:
            if f.name not in data:
                continue
            v = data[f.name]
            if v is None:
                continue
            header_word = 0
            payload = b""
            if f.array:
                payload = self._encode_array(f, v)
                header_word = 0
                payload = UINT32.pack(len(payload)) + payload
            else:
                if f.kind == "integer":
                    iv = self._int_to_wire(f, v)
                    if 0 <= iv <= 32766:
                        header_word = (iv + 1) * 2
                    else:
                        if -0x80000000 <= iv <= 0x7FFFFFFF:
                            payload = INT32.pack(iv)
                        elif -0x8000000000000000 <= iv <= 0x7FFFFFFFFFFFFFFF:
                            payload = INT64.pack(iv)
                        else:
                            raise SprotoError(f"integer out of range for {f.name}: {iv}")
                        payload = UINT32.pack(len(payload)) + payload
                elif f.kind == "boolean":
                    header_word = ((1 if v else 0) + 1) * 2
                elif f.kind == "double":
                    p = DOUBLE.pack(float(v))
                    payload = UINT32.pack(len(p)) + p
                elif f.kind in ("string", "binary"):
                    if isinstance(v, str):
                        b = v.encode("utf-8")
                    else:
                        b = bytes(v)
                    payload = UINT32.pack(len(b)) + b
                elif f.kind == "struct":
                    b = self._encode_struct(f.subtype, v)  # type: ignore[arg-type]
                    payload = UINT32.pack(len(b)) + b
                else:
                    raise SprotoError(f"unknown field kind {f.kind}")
            # skip record for gap
            gap = f.tag - lasttag - 1
            if gap > 0:
                sw = (gap - 1) * 2 + 1
                if sw > 0xFFFF:
                    raise SprotoError("tag gap too large")
                headers.append(sw)
            headers.append(header_word)
            lasttag = f.tag
            if payload:
                payloads.append(payload)
        out = bytearray()
        out += UINT16.pack(len(headers))
        for h in headers:
            out += UINT16.pack(h)
        for p in payloads:
            out += p
        return bytes(out)

    def _encode_array(self, f: Field, value: Any) -> bytes:
        # keyed array represented as dict -> values are elements (map: key/value entry)
        if isinstance(value, dict):
            elems = list(value.values())
        else:
            elems = list(value)
        if not elems:
            return b""
        if f.kind in ("integer", "double"):
            if f.kind == "integer":
                ints = [self._int_to_wire(f, e) for e in elems]
                need64 = any(iv < -0x80000000 or iv > 0x7FFFFFFF for iv in ints)
                if need64:
                    out = bytearray(b"\x08")
                    for iv in ints:
                        out += INT64.pack(iv)
                else:
                    out = bytearray(b"\x04")
                    for iv in ints:
                        out += INT32.pack(iv)
                return bytes(out)
            else:
                out = bytearray(b"\x08")
                for e in elems:
                    out += DOUBLE.pack(float(e))
                return bytes(out)
        if f.kind == "boolean":
            return bytes(1 if e else 0 for e in elems)
        # string / binary / struct
        out = bytearray()
        for e in elems:
            if f.kind in ("string", "binary"):
                b = e.encode("utf-8") if isinstance(e, str) else bytes(e)
            elif f.kind == "struct":
                b = self._encode_struct(f.subtype, e)  # type: ignore[arg-type]
            else:
                raise SprotoError(f"bad array kind {f.kind}")
            out += UINT32.pack(len(b))
            out += b
        return bytes(out)

    # -- decode -----------------------------------------------------------
    def decode(self, type_name: Union[str, Type], buf: bytes, offset: int = 0) -> Tuple[Dict[str, Any], int]:
        t = self.get_type(type_name)
        return self._decode_struct(t, buf, offset)

    def _decode_struct(self, t: Type, buf: bytes, offset: int = 0) -> Tuple[Dict[str, Any], int]:
        n = len(buf)
        if offset + 2 > n:
            raise SprotoError("truncated struct header")
        fn = UINT16.unpack_from(buf, offset)[0]
        header_start = offset + 2
        data_pos = header_start + fn * 2
        if data_pos > n:
            raise SprotoError("truncated field headers")
        res: Dict[str, Any] = {}
        tag = -1
        for i in range(fn):
            word = UINT16.unpack_from(buf, header_start + i * 2)[0]
            tag += 1
            if word & 1:
                tag += word >> 1
                continue
            value = word // 2 - 1
            f = t.fields_by_tag.get(tag)
            if value >= 0:
                if f is None:
                    continue
                if f.kind == "integer":
                    if f.array:
                        raise SprotoError("inline value for array")
                    if f.extra and f.extra != 1:
                        res[f.name] = value / f.extra
                    else:
                        res[f.name] = value
                elif f.kind == "boolean":
                    res[f.name] = bool(value)
                else:
                    raise SprotoError(f"inline value for non-integer field {f.name}")
            else:
                if data_pos + 4 > n:
                    raise SprotoError("truncated data field length")
                sz = UINT32.unpack_from(buf, data_pos)[0]
                data_pos += 4
                if data_pos + sz > n:
                    raise SprotoError("truncated data field")
                payload = buf[data_pos:data_pos + sz]
                data_pos += sz
                if f is None:
                    continue
                res[f.name] = self._decode_value(f, payload)
        return res, data_pos - offset

    def _decode_value(self, f: Field, payload: bytes) -> Any:
        if f.array:
            return self._decode_array(f, payload)
        if f.kind == "integer":
            if len(payload) == 4:
                v = INT32.unpack(payload)[0]
            elif len(payload) == 8:
                v = INT64.unpack(payload)[0]
            else:
                raise SprotoError(f"bad integer data length {len(payload)} for {f.name}")
            if f.extra and f.extra != 1:
                return v / f.extra
            return v
        if f.kind == "double":
            if len(payload) != 8:
                raise SprotoError("bad double length")
            return DOUBLE.unpack(payload)[0]
        if f.kind == "string":
            try:
                return payload.decode("utf-8")
            except UnicodeDecodeError:
                return payload.decode("latin1")
        if f.kind == "binary":
            return bytes(payload)
        if f.kind == "struct":
            val, used = self._decode_struct(f.subtype, payload)  # type: ignore[arg-type]
            if used != len(payload):
                raise SprotoError("struct field length mismatch")
            return val
        raise SprotoError(f"unknown kind {f.kind}")

    def _decode_array(self, f: Field, payload: bytes) -> Any:
        sz = len(payload)
        if f.kind in ("integer", "double"):
            if sz == 0:
                elems: List[Any] = []
            else:
                if sz < 1:
                    raise SprotoError("bad integer array")
                esz = payload[0]
                body = payload[1:]
                if len(body) == 0:
                    elems = []
                elif f.kind == "integer":
                    mult = f.extra if f.extra else 1
                    if esz == 4:
                        if len(body) % 4 != 0:
                            raise SprotoError("bad int32 array length")
                        elems = [INT32.unpack_from(body, i)[0] for i in range(0, len(body), 4)]
                    elif esz == 8:
                        if len(body) % 8 != 0:
                            raise SprotoError("bad int64 array length")
                        elems = [INT64.unpack_from(body, i)[0] for i in range(0, len(body), 8)]
                    else:
                        raise SprotoError(f"bad integer array element size {esz}")
                    if f.extra and f.extra != 1:
                        elems = [x / mult for x in elems]
                else:
                    if esz != 8 or len(body) % 8 != 0:
                        raise SprotoError("bad double array")
                    elems = [DOUBLE.unpack_from(body, i)[0] for i in range(0, len(body), 8)]
        elif f.kind == "boolean":
            elems = [bool(b) for b in payload]
        elif f.kind in ("string", "binary", "struct"):
            elems = []
            pos = 0
            while pos < sz:
                if pos + 4 > sz:
                    raise SprotoError("bad object array")
                l = UINT32.unpack_from(payload, pos)[0]
                pos += 4
                if pos + l > sz:
                    raise SprotoError("bad object array element")
                b = payload[pos:pos + l]
                pos += l
                if f.kind == "string":
                    try:
                        elems.append(b.decode("utf-8"))
                    except UnicodeDecodeError:
                        elems.append(b.decode("latin1"))
                elif f.kind == "binary":
                    elems.append(bytes(b))
                else:
                    v, used = self._decode_struct(f.subtype, b)  # type: ignore[arg-type]
                    if used != l:
                        raise SprotoError("element struct length mismatch")
                    elems.append(v)
        else:
            raise SprotoError(f"bad array kind {f.kind}")

        # keyed array / map -> dict keyed by key field value (Lua wrapper semantics)
        if f.key_tag >= 0 and f.kind == "struct":
            key_name = None
            if f.subtype is not None:
                kf = f.subtype.fields_by_tag.get(f.key_tag)
                if kf:
                    key_name = kf.name
            if key_name:
                d = {}
                for i, e in enumerate(elems):
                    if isinstance(e, dict) and key_name in e:
                        k = e[key_name]
                    else:
                        k = i
                    d[k] = e
                return d
        return elems

    # -- protocol helpers -------------------------------------------------
    def encode_package(self, type_tag: Optional[int] = None, session: Optional[int] = None,
                       crypt_method: Optional[int] = None) -> bytes:
        hdr: Dict[str, Any] = {}
        if type_tag is not None:
            hdr["type"] = type_tag
        if session is not None:
            hdr["session"] = session
        if crypt_method is not None:
            hdr["ud"] = {"crypt_method": crypt_method}
        return self.encode("package", hdr)

    def decode_package(self, buf: bytes, offset: int = 0) -> Tuple[Dict[str, Any], int]:
        return self.decode("package", buf, offset)


# ------------------------- zero packing -------------------------------

def sproto_pack(src: bytes) -> bytes:
    out = bytearray()
    n = len(src)
    for off in range(0, n, 8):
        chunk = src[off:off + 8]
        if len(chunk) < 8:
            chunk = chunk + b"\x00" * (8 - len(chunk))
        mask = 0
        for i, b in enumerate(chunk):
            if b:
                mask |= 1 << i
        if mask == 0xFF:
            out.append(0xFF)
            out.append(0)  # 1 word raw run
            out += chunk
        else:
            out.append(mask)
            for i, b in enumerate(chunk):
                if mask & (1 << i):
                    out.append(b)
    return bytes(out)


def sproto_unpack(src: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        header = src[i]
        i += 1
        if header == 0xFF:
            if i >= n:
                raise SprotoError("missing raw-run length")
            count = (src[i] + 1) * 8
            i += 1
            if i + count > n:
                raise SprotoError("truncated raw run")
            out += src[i:i + count]
            i += count
        else:
            for bit in range(8):
                if header & (1 << bit):
                    if i >= n:
                        raise SprotoError("truncated packed word")
                    out.append(src[i])
                    i += 1
                else:
                    out.append(0)
    return bytes(out)


# ------------------------- crypto -------------------------------------

def xor_crypt(data: bytes, key: bytes, offset: int = 1) -> bytes:
    """XOR as in game.proto.sproto_crypt (key index restarts at offset start)."""
    if offset < 1:
        offset = 1
    out = bytearray(data)
    klen = len(key)
    if klen == 0:
        raise SprotoError("empty crypt key")
    start = offset - 1
    for idx in range(len(data) - start):
        out[start + idx] = data[start + idx] ^ key[idx % klen]
    return bytes(out)


def rc4_ksa(key: bytes) -> bytearray:
    s = bytearray(range(256))
    j = 0
    klen = len(key)
    if klen == 0:
        raise SprotoError("empty RC4 key")
    for i in range(256):
        j = (j + s[i] + key[i % klen]) & 0xFF
        s[i], s[j] = s[j], s[i]
    return s


def rc4_crypt(data: bytes, state: bytearray, length: Optional[int] = None,
              offset: int = 1) -> bytes:
    """Stateful RC4 PRGA as in game.proto.sproto_crypt. Mutates `state`."""
    if offset < 1:
        offset = 1
    start = offset - 1
    out_len = len(data) - start
    if out_len < 0:
        out_len = 0
    if length is not None:
        out_len = min(length, out_len)
    s = state
    i = 0
    j = 0
    out = bytearray(out_len)
    for k in range(out_len):
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        ks = s[(s[i] + s[j]) & 0xFF]
        out[k] = data[start + k] ^ ks
    return bytes(out)


def rc4_crypt_pad(data: bytes, state: bytearray, pad_extra: int) -> bytes:
    """Game-style RC4 call over `data` that then runs `pad_extra` more PRGA
    steps *inside the same call* (i and j are not reset in between).

    The game's crypt.Decrypt is invoked on the whole unpacked content
    (ciphertext followed by 0..7 zero bytes added by sproto_pack), so those
    padding bytes consume keystream from the same call. A server that encrypts
    a response must advance its state the same way to stay aligned.
    Mutates `state` (the S box, which is the only persisted state)."""
    s = state
    i = 0
    j = 0
    out = bytearray(len(data))
    for k in range(len(data)):
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        out[k] = data[k] ^ s[(s[i] + s[j]) & 0xFF]
    for _ in range(pad_extra):
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
    return bytes(out)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    for tag in ("c2s", "s2c"):
        p = Path(f"research/game_proto_game_proto_{tag}.txt")
        if not p.exists():
            # allow running from tools/
            p = Path(f"../research/game_proto_game_proto_{tag}.txt")
        text = p.read_text("utf8")
        pr = Parser(text).parse()
        print(tag, "types", len(pr.types), "protocols", len(pr.protocols))
        if tag == "c2s":
            for nm in ["loginauth", "req_loaddata", "req_heartbeat", "req_battle_by_key",
                       "req_world_march", "req_world_map_info", "req_arena_fight"]:
                if nm in pr.protocols:
                    prot = pr.protocols[nm]
                    print(nm, prot.tag, "req=", prot.request, "resp=", prot.response)
